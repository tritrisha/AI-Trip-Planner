"""Measure retrieval against the repository's catalog-based relevance judgments."""

import csv
import json
import math
import statistics
from pathlib import Path
from time import perf_counter

from backend.app.retrieval import retrieve
from backend.app.schemas import SearchRequest

K = 5
CASES = Path(__file__).with_name("queries.tsv")


def evaluate(method, personalized=False):
    with CASES.open(encoding="utf-8") as file:
        cases = list(csv.DictReader(file, delimiter="\t"))
    latencies, precisions, recalls, reciprocal, ndcgs = [], [], [], [], []
    for case in cases:
        started = perf_counter()
        response = retrieve(SearchRequest(
            query=case["query"], method=method, limit=K, personalize=personalized,
        ), {"interests": case["interests"].split()})
        if response["method"] != method:
            raise RuntimeError(f"{method} index unavailable")
        latencies.append((perf_counter() - started) * 1000)
        relevant = set(case["relevant"].split())
        ranks = [rank for rank, item in enumerate(response["results"], 1) if item["id"] in relevant]
        precisions.append(len(ranks) / K)
        recalls.append(len(ranks) / len(relevant))
        reciprocal.append(1 / ranks[0] if ranks else 0)
        ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(K, len(relevant)) + 1))
        ndcgs.append(sum(1 / math.log2(rank + 1) for rank in ranks) / ideal)
    return {
        "queries": len(cases), "precision@5": round(statistics.mean(precisions), 4),
        "recall@5": round(statistics.mean(recalls), 4), "mrr@5": round(statistics.mean(reciprocal), 4),
        "ndcg@5": round(statistics.mean(ndcgs), 4), "median_ms": round(statistics.median(latencies), 1),
        "p95_ms": round(statistics.quantiles(latencies, n=20)[18], 1),
    }


if __name__ == "__main__":
    print(json.dumps({
        "keyword": evaluate("keyword"),
        "dense": evaluate("dense"),
        "hybrid": evaluate("hybrid"),
        "hybrid_personalized": evaluate("hybrid", personalized=True),
    }, indent=2))
