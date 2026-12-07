import argparse
import hashlib
import time

from sqlalchemy import delete, select

from .catalog import load_catalog
from .database import destinations, documents, embeddings, engine, upsert

MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def context_for(item):
    headline = f"{item['name']} is in {item['state']}, {item['country']}."
    summary = (
        f"{headline} Interests: {', '.join(item['interests'])}. "
        f"Suggested seasons: {', '.join(item['seasons'])}. "
        f"Suggested duration: {item['recommended_days']} days."
    )
    attractions = f"{headline} Activities and places: {'; '.join(item['activities'])}."
    return {"overview": summary, "attractions": attractions}


def ingest():
    catalog = list(load_catalog())
    ids = {item["id"] for item in catalog}
    if len(ids) != len(catalog):
        raise ValueError("Duplicate IDs in destination catalog")
    with engine.begin() as connection:
        for item in catalog:
            previous = connection.scalar(select(destinations.c.data).where(destinations.c.id == item["id"]))
            if previous != item:
                upsert(connection, destinations, {
                    "id": item["id"], "data": item, "updated_at": int(time.time())
                }, ["id"])
            for kind, content in context_for(item).items():
                document_id = f"{item['id']}:{kind}"
                checksum = hashlib.sha256(content.encode()).hexdigest()
                previous = connection.scalar(select(documents.c.checksum).where(documents.c.id == document_id))
                if previous != checksum:
                    connection.execute(delete(embeddings).where(embeddings.c.document_id == document_id))
                upsert(connection, documents, {
                    "id": document_id, "destination_id": item["id"], "text": content,
                    "source": item["source"], "checksum": checksum,
                }, ["id"])
    return len(catalog)


def embed_documents():
    from .retrieval import model

    with engine.connect() as connection:
        existing = set(connection.scalars(select(embeddings.c.document_id).where(embeddings.c.model == MODEL)))
        pending = [(row.id, row.text, row.checksum) for row in connection.execute(select(documents))
                   if row.id not in existing]
    if not pending:
        return 0
    vectors = model().embed([content for _, content, _ in pending])
    count = 0
    with engine.begin() as connection:
        for (document_id, _, checksum), vector in zip(pending, vectors, strict=True):
            still_current = connection.scalar(select(documents.c.checksum).where(documents.c.id == document_id))
            if still_current == checksum:
                upsert(connection, embeddings, {"document_id": document_id, "model": MODEL,
                                                "vector": vector.tolist()}, ["document_id", "model"])
                count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--embed", action="store_true")
    args = parser.parse_args()
    print(f"Ingested {ingest()} destinations")
    if args.embed:
        print(f"Generated {embed_documents()} document vectors")
