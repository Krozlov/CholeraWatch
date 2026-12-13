"""
Measure retrieval quality without the language model: for each answerable
question, does a passage that actually contains the answer appear among the
top-k retrieved chunks?

A chunk counts as a hit when it comes from the question's expected source and
contains at least one of its key facts (facts of 2 characters or fewer, and
"no"/"not", are ignored as too unspecific). Questions with no such fact are
skipped, since no passage could ever count as a hit for them.

Runs on the built index (python chatbot.py --build-index); needs the embedding
model for "dense" and "hybrid", nothing else. Takes about a minute.

Usage:
    python scripts/eval_retrieval.py                       # all methods, both question sets
    python scripts/eval_retrieval.py --methods bm25 --k 5
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_rag import _norm, load_questions  # noqa: E402
from config import ROOT as PROJECT_ROOT  # noqa: E402

QUESTION_SETS = [PROJECT_ROOT / "data" / "eval" / "rag_eval_questions.jsonl",
                 PROJECT_ROOT / "data" / "eval" / "rag_eval_questions_heldout.jsonl"]


def usable_facts(q: dict) -> list[str]:
    """Key facts specific enough to locate a passage (drops "14", "1%", "no", ...)."""
    return [f for f in q["key_facts"] if len(f) > 2 and f.lower() not in ("no", "not")]


def is_hit(chunk: dict, q: dict) -> bool:
    facts = usable_facts(q)
    text = _norm(chunk["text"])
    return chunk["source"] == q["expected_source"] and any(_norm(f) in text for f in facts)


def evaluate(methods: list[str], k: int, collection=None, question_sets=QUESTION_SETS) -> pd.DataFrame:
    from cholerawatch.llm.rag import get_vector_store, retrieve
    collection = collection or get_vector_store()
    rows = []
    for path in question_sets:
        if not path.exists():
            continue
        for q in load_questions(path):
            if q["expected_behavior"] != "answer" or not q["expected_source"]:
                continue
            if not usable_facts(q):
                continue   # cannot tell which passage answers it; would count as a miss for every method
            for m in methods:
                got = retrieve(q["question"], collection=collection, n_results=k, method=m)
                rank = next((i + 1 for i, c in enumerate(got) if is_hit(c, q)), None)
                rows.append({"set": path.stem.replace("rag_eval_questions", "main").replace("main_heldout", "heldout"),
                             "id": q["id"], "category": q["category"], "method": m,
                             "hit": rank is not None, "rank": rank})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", nargs="+", default=["dense", "bm25", "hybrid"])
    ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args()
    df = evaluate(a.methods, a.k)
    summary = (df.groupby(["set", "category", "method"])["hit"].mean().unstack("method").round(2))
    overall = df.groupby("method")["hit"].mean().round(3)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = PROJECT_ROOT / "results" / f"retrieval_eval_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "per_question.csv", index=False)
    summary.to_csv(out / "summary.csv")
    (out / "meta.json").write_text(json.dumps({"k": a.k, "methods": a.methods, "created_utc": stamp}, indent=1))
    print(f"=== Share of questions with an answer-bearing chunk in the top {a.k} ===")
    print(summary.to_string())
    print("\nOverall:", overall.to_dict())
    print(f"\nResults -> {out}")


if __name__ == "__main__":
    main()
