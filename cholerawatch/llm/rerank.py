"""
Optional cross-encoder reranking of retrieved passages.

A cross-encoder reads the question and a passage together and scores how well
the passage answers it. It is slower than embeddings but more precise, so it
re-orders a short candidate list (the hybrid retriever's top 20) and keeps the
best few.

Enable with RAG_RERANK=1 (or rerank=True in retrieve/ask). The model is
downloaded from Hugging Face on first use: cross-encoder/ms-marco-MiniLM-L-6-v2
(about 90 MB, runs on CPU).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Callable, Sequence

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

Scorer = Callable[[str, Sequence[str]], Sequence[float]]


@lru_cache(maxsize=1)
def _cross_encoder(model_name: str = RERANK_MODEL):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(model_name)


def cross_encoder_scores(query: str, passages: Sequence[str]) -> list[float]:
    model = _cross_encoder()
    return [float(s) for s in model.predict([(query, p) for p in passages])]


def rerank(query: str, hits: list[dict], top_n: int, scorer: Scorer | None = None) -> list[dict]:
    """Re-order ``hits`` (dicts with 'text') by cross-encoder score; keep ``top_n``.

    Ties keep the original order, so a scorer that cannot separate passages
    leaves the retriever's ranking unchanged.
    """
    if not hits:
        return []
    scores = (scorer or cross_encoder_scores)(query, [h["text"] for h in hits])
    order = sorted(range(len(hits)), key=lambda i: (-scores[i], i))
    out = []
    for i in order[:top_n]:
        h = dict(hits[i])
        h["rerank_score"] = float(scores[i])
        out.append(h)
    return out
