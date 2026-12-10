"""Experiment: contract clause retrieval - BM25 vs dense vs hybrid (+ reranker).

30 labelled queries (FR + EN paraphrases, incl. negation) -> target clause.
Metrics: recall@1, recall@3, MRR, mean latency. Run with the .venv python:

.venv/Scripts/python experiments/retrieval.py
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from vericlaim import CONTRACT_MD
from vericlaim import rag

QUERIES = [
    ("collision damage covered between policy effective dates", "C-01"),
    ("is a parking collision covered by my policy", "C-01"),
    ("accident with another car during the contract period", "C-01"),
    ("choc avec un autre vehicule pendant la validite du contrat", "C-01"),
    ("la collision est-elle couverte", "C-01"),
    ("damage consistent with the declared event", "C-01"),
    ("mechanical failure excluded from coverage", "C-02"),
    ("engine breakdown without any accident", "C-02"),
    ("panne moteur sans collision", "C-02"),
    ("gearbox failure, nobody hit the car", "C-02"),
    ("is a mechanical breakdown covered", "C-02"),
    ("exclusion for failures not caused by a collision", "C-02"),
    ("missing evidence of the damage requires human review", "C-03"),
    ("the claimant did not send any photo or estimate", "C-03"),
    ("piece manquante dans le dossier", "C-03"),
    ("no description of the incident was provided", "C-03"),
    ("what proof must the policyholder provide", "C-03"),
    ("does missing evidence prove fraud", "C-03"),
    ("contradictions between declared date and repair estimate", "C-04"),
    ("the estimate is dated before the accident", "C-04"),
    ("montant declare tres superieur au devis", "C-04"),
    ("suspicious claim needs a fraud investigation", "C-04"),
    ("incoherence entre la description et les dommages", "C-04"),
    ("history of the claimant shows inconsistencies", "C-04"),
    ("deductible subtracted from eligible repair amount", "C-05"),
    ("how much will be paid after the excess", "C-05"),
    ("franchise deduite du montant du devis", "C-05"),
    ("amount reimbursed for an accepted claim", "C-05"),
    ("policy excess applied to the repair cost", "C-05"),
    ("montant indemnise apres franchise", "C-05"),
]

CONFIGS = [
    ("bm25", "bm25", None, False),
    ("dense bge-small-en-v1.5", "dense", "BAAI/bge-small-en-v1.5", False),
    ("dense multilingual-e5-small", "dense", "intfloat/multilingual-e5-small", False),
    ("hybrid bm25+bge-small (RRF)", "hybrid", "BAAI/bge-small-en-v1.5", False),
    ("hybrid bm25+e5-small (RRF)", "hybrid", "intfloat/multilingual-e5-small", False),
    ("hybrid e5 + reranker bge-reranker-base", "hybrid", "intfloat/multilingual-e5-small", True),
]


def main() -> None:
    clauses = rag.parse_contract(CONTRACT_MD)
    out = {}
    for name, mode, emb, rr in CONFIGS:
        if emb:
            os.environ["VERICLAIM_EMBEDDER"] = emb
            rag._embedder.cache_clear()
        r = rag.Retriever(clauses, mode=mode, rerank=rr)
        r.search("warmup", k=3)
        hits1 = hits3 = 0
        mrr = 0.0
        t = time.perf_counter()
        misses = []
        for q, target in QUERIES:
            ranked = [c.clause_id for c, _ in r.search(q, k=5)]
            hits1 += ranked[0] == target
            hits3 += target in ranked[:3]
            mrr += 1 / (ranked.index(target) + 1) if target in ranked else 0
            if ranked[0] != target:
                misses.append(f"{q!r} -> {ranked[0]} (want {target})")
        n = len(QUERIES)
        out[name] = {
            "recall@1": round(hits1 / n, 3),
            "recall@3": round(hits3 / n, 3),
            "mrr": round(mrr / n, 3),
            "latency_ms_per_query": round((time.perf_counter() - t) * 1000 / n, 2),
            "misses": misses,
        }
        print(name, {k: v for k, v in out[name].items() if k != "misses"}, flush=True)
    p = Path(__file__).resolve().parent.parent / "results" / "experiments"
    p.mkdir(parents=True, exist_ok=True)
    (p / "retrieval.json").write_text(json.dumps({"n_queries": len(QUERIES), "results": out}, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
