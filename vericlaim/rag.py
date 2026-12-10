"""Contract retrieval: clause-aware chunking + BM25 / dense / hybrid search.

Dense retrieval (sentence-transformers) and the cross-encoder reranker are
optional and loaded lazily; BM25 is the default and works offline.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from vericlaim.textutils import norm

CLAUSE_RE = re.compile(r"^##\s*Clause\s+(C-\d{2})\s*[-–:]\s*(.+)$", re.M)


@dataclass(frozen=True)
class Clause:
    clause_id: str
    title: str
    text: str

    @property
    def kind(self) -> str:
        t = norm(self.title + " " + self.text)
        if "excluded" in t or "exclu" in t:
            return "exclusion"
        if "deductible" in t or "franchise" in t:
            return "deductible"
        if "fraud" in t:
            return "fraud"
        if "evidence" in t or "preuve" in t:
            return "evidence"
        if "covered" in t or "couvert" in t:
            return "coverage"
        return "other"

    @property
    def slug(self) -> str:
        return self.clause_id.lower()


def parse_contract(path: str | Path) -> list[Clause]:
    """One chunk per clause (never split a clause: meaning lives in the whole clause)."""
    text = Path(path).read_text(encoding="utf-8")
    matches = list(CLAUSE_RE.finditer(text))
    clauses = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end() : end].strip()
        clauses.append(Clause(m.group(1), m.group(2).strip(), re.sub(r"\s+", " ", body)))
    return clauses


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", norm(text).replace("_", " "))


class Retriever:
    def __init__(self, clauses: list[Clause], mode: str | None = None, rerank: bool | None = None):
        from rank_bm25 import BM25Okapi

        self.clauses = clauses
        self.mode = mode or os.getenv("VERICLAIM_RETRIEVER", "bm25")
        self.rerank = rerank if rerank is not None else os.getenv("VERICLAIM_RERANK", "0") == "1"
        self.bm25 = BM25Okapi([_tokens(c.title + " " + c.text) for c in clauses])
        self._emb = None

    # -- dense ---------------------------------------------------------------
    def _dense_scores(self, query: str) -> list[float]:
        model = _embedder()
        e5 = "e5" in os.getenv("VERICLAIM_EMBEDDER", "")
        if self._emb is None:
            docs = [("passage: " if e5 else "") + c.title + ". " + c.text for c in self.clauses]
            self._emb = model.encode(docs, normalize_embeddings=True)
        prefix = "query: " if e5 else "Represent this sentence for searching relevant passages: "
        q = model.encode([prefix + query], normalize_embeddings=True)
        return (self._emb @ q[0]).tolist()

    def search(self, query: str, k: int = 3) -> list[tuple[Clause, float]]:
        bm = list(self.bm25.get_scores(_tokens(query)))
        if self.mode == "bm25":
            scores = bm
        elif self.mode == "dense":
            scores = self._dense_scores(query)
        else:  # hybrid: reciprocal rank fusion
            dn = self._dense_scores(query)
            scores = [0.0] * len(self.clauses)
            for ranking in (bm, dn):
                order = sorted(range(len(ranking)), key=lambda i: -ranking[i])
                for rank, i in enumerate(order):
                    scores[i] += 1.0 / (60 + rank)
        ranked = sorted(zip(self.clauses, scores), key=lambda x: -x[1])
        if self.rerank:
            ranked = _rerank(query, [c for c, _ in ranked[: max(k, 5)]])
        return ranked[:k]


@lru_cache(maxsize=1)
def _embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(os.getenv("VERICLAIM_EMBEDDER", "BAAI/bge-small-en-v1.5"))


@lru_cache(maxsize=1)
def _cross_encoder():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(os.getenv("VERICLAIM_RERANKER", "BAAI/bge-reranker-base"))


def _rerank(query: str, clauses: list[Clause]) -> list[tuple[Clause, float]]:
    scores = _cross_encoder().predict([(query, c.title + ". " + c.text) for c in clauses])
    return sorted(zip(clauses, [float(s) for s in scores]), key=lambda x: -x[1])
