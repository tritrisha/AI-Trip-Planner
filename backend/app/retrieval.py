import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select, text

from .database import destinations, documents, embeddings, engine
from .ingest import MODEL

WORD = re.compile(r"[^\W_]+")
STOP_WORDS = {"a", "an", "i", "in", "of", "to", "for", "from", "the", "and", "with", "is", "me"}


def tokens(value):
    return [word for word in WORD.findall(value.lower()) if word not in STOP_WORDS]


@lru_cache(maxsize=1)
def model():
    from fastembed import TextEmbedding

    cache = os.getenv("TRIPWISE_MODEL_CACHE") or str(Path(__file__).resolve().parents[2] / ".tripwise/models")
    return TextEmbedding(MODEL, cache_dir=cache, threads=2)


def bm25(query, records):
    corpus = {key: Counter(tokens(content)) for key, content in records.items()}
    lengths = {key: sum(counts.values()) for key, counts in corpus.items()}
    average = sum(lengths.values()) / max(len(lengths), 1) or 1
    scores = Counter()
    for term in set(tokens(query)):
        frequency = sum(term in counts for counts in corpus.values())
        idf = math.log1p((len(corpus) - frequency + 0.5) / (frequency + 0.5))
        for key, counts in corpus.items():
            if count := counts[term]:
                scores[key] += idf * 2.5 * count / (count + 1.5 * (0.25 + 0.75 * lengths[key] / average))
    return scores


def dense_scores(connection, query, eligible):
    vectors = list(connection.execute(
        select(embeddings.c.document_id, embeddings.c.vector)
        .join(documents, documents.c.id == embeddings.c.document_id)
        .where(embeddings.c.model == MODEL, documents.c.destination_id.in_(eligible))
    ))
    if not vectors:
        return {}
    query_vector = next(iter(model().embed([query]))).tolist()
    if connection.dialect.name == "postgresql" and connection.scalar(
        text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')")
    ):
        statement = text("""
            SELECT document_id, 1 - (CAST(CAST(vector AS text) AS vector)
                <=> CAST(:query_vector AS vector)) AS score
            FROM destination_embeddings WHERE model = :model AND document_id IN :ids
        """)
        from sqlalchemy import bindparam

        return dict(connection.execute(
            statement.bindparams(bindparam("ids", expanding=True)),
            {"query_vector": str(query_vector), "model": MODEL, "ids": [row.document_id for row in vectors]},
        ).all())
    query_norm = math.sqrt(sum(value * value for value in query_vector))
    return {
        key: sum(left * right for left, right in zip(query_vector, vector)) /
        ((query_norm * math.sqrt(sum(value * value for value in vector))) or 1)
        for key, vector in vectors
    }


def matches_region(item, region):
    return region == "all" or (item["country"] == "India") == (region == "india")


def retrieve(request, profile=None, history=None):
    profile = profile or {}
    history = history or {}
    with engine.connect() as connection:
        items = {
            item["id"]: item for item in connection.scalars(select(destinations.c.data))
            if matches_region(item, request.region)
            and (not request.state or item["state"].casefold() == request.state.casefold())
            and (not request.season or request.season in item["seasons"])
            and (not request.category or request.category in item["interests"])
            and (not request.activities or all(
                term.casefold() in " ".join(item["activities"]).casefold() for term in request.activities
            ))
            and (not request.budget or item["daily_budget"] * request.days <= request.budget)
        }
        records = {
            row.id: row for row in connection.execute(
                select(documents).where(documents.c.destination_id.in_(items))
            )
        }
        lexical = bm25(request.query, {key: row.text for key, row in records.items()}) if request.query else {}
        vector = (
            dense_scores(connection, request.query, list(items))
            if request.query and request.method in {"dense", "hybrid"} else {}
        )

    if request.query and request.method == "dense" and not vector and items:
        raise LookupError("Dense index is unavailable. Run the embedding ingestion command.")
    ranked = Counter()
    signals = [lexical] if request.method == "keyword" else [vector] if request.method == "dense" else [lexical, vector]
    for signal in signals:
        for rank, key in enumerate(sorted(signal, key=lambda key: (-signal[key], key)), 1):
            ranked[key] += 1 / (60 + rank)

    scores = {}
    for key, relevance in ranked.items():
        destination_id = records[key].destination_id
        scores[destination_id] = max(scores.get(destination_id, 0), relevance)
    max_score = max(scores.values(), default=1)
    wanted = set(profile.get("interests", []))
    results = []
    for key, item in items.items():
        if request.query and key not in scores and not request.personalize:
            continue
        if request.personalize and key in history.get("rejected", []):
            continue
        relevance = scores.get(key, 0) / max_score
        matches = wanted.intersection(item["interests"])
        interest = len(matches) / max(1, len(wanted))
        duration = 1 / (1 + abs(request.days - item["recommended_days"]))
        affordable = 1 - item["daily_budget"] * request.days / request.budget if request.budget else 0.5
        past = 1 if key in history.get("saved", []) else 0 if key in history.get("visited", []) else 0.5
        score = (0.30 * relevance + 0.25 * interest + 0.20 * affordable + 0.15 * duration + 0.10 * past
                 if request.personalize else relevance)
        context = sorted(
            (row for row in records.values() if row.destination_id == key),
            key=lambda row: (-ranked[row.id], row.id),
        )
        results.append({
            **item, "rank_score": round(score, 5), "matched_interests": sorted(matches),
            "estimated_cost": item["daily_budget"] * request.days,
            "context": [{"text": row.text, "source": row.source} for row in context],
        })
    results.sort(key=lambda item: (-item["rank_score"], item["daily_budget"], item["id"]))
    method = "keyword" if request.method == "hybrid" and request.query and not vector else request.method
    return {"results": results[:request.limit], "method": method}
