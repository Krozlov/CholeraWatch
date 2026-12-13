"""Keyword search, hybrid retrieval, retrieval evaluation and grader agreement."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eval_retrieval as er  # noqa: E402
import evaluate_rag as ev  # noqa: E402
import cholerawatch.llm.rag as rag  # noqa: E402
from cholerawatch.llm.keyword_search import BM25, reciprocal_rank_fusion, tokenize  # noqa: E402


class FakeCollection:
    """Minimal stand-in for a ChromaDB collection; 'dense' ranks by a fixed order."""
    name = "fake"

    def __init__(self, docs, sources, dense_order):
        self.docs, self.sources, self.dense_order = docs, sources, dense_order

    def count(self):
        return len(self.docs)

    def get(self, include=None):
        return {"ids": [f"c{i}" for i in range(len(self.docs))], "documents": self.docs,
                "metadatas": [{"source": s} for s in self.sources]}

    def query(self, query_embeddings, n_results, include=None):
        order = self.dense_order[:n_results]
        return {"ids": [[f"c{i}" for i in order]], "distances": [[0.1 * (r + 1) for r in range(len(order))]]}


@pytest.fixture
def fake(monkeypatch):
    class Emb:
        def encode(self, texts):
            return np.zeros((len(texts), 3))
    monkeypatch.setattr(rag, "get_embedding_model", lambda *a, **k: Emb())
    rag._BM25_CACHE.clear()
    docs = ["Rainfall and flooding in the monsoon season.",
            "Doxycycline showed 902 (100%) susceptibility since 2016.",
            "General background on diarrhoeal disease.",
            "Seasonal peaks occur in April and October."]
    return FakeCollection(docs, ["a.md", "paper.pdf", "a.md", "b.md"], dense_order=[0, 2, 3, 1])


def test_tokenize_joins_thousands_and_drops_stopwords():
    assert tokenize("The 8,222 cases of El Tor") == ["8222", "cases", "el", "tor"]


def test_bm25_ranks_exact_term_first():
    bm = BM25(["apples and pears", "doxycycline susceptibility", "pears only"])
    assert bm.top("doxycycline", 3) == [1]


def test_rrf_promotes_items_ranked_high_anywhere():
    assert reciprocal_rank_fusion([[0, 1, 2], [2, 3]])[0] == 2


def test_hybrid_finds_exact_term_dense_misses(fake):
    q = "What susceptibility did doxycycline show since 2016?"
    dense = rag.retrieve(q, collection=fake, n_results=1, method="dense")
    hybrid = rag.retrieve(q, collection=fake, n_results=2, method="hybrid")
    assert dense[0]["source"] == "a.md"
    assert any(h["source"] == "paper.pdf" and "902" in h["text"] for h in hybrid)
    assert {h["rank_source"] for h in hybrid} <= {"dense", "keyword"}


def test_unknown_method_rejected(fake):
    with pytest.raises(ValueError):
        rag.retrieve("x", collection=fake, method="magic")


def test_retrieval_eval_counts_answer_bearing_chunks(fake, tmp_path):
    qfile = tmp_path / "q.jsonl"
    qfile.write_text(json.dumps({"id": "t1", "category": "paper", "question": "doxycycline susceptibility since 2016",
                                 "reference_answer": "100%", "key_facts": ["100%"], "expected_source": "paper.pdf",
                                 "expected_behavior": "answer"}) + "\n")
    df = er.evaluate(["dense", "hybrid"], k=2, collection=fake, question_sets=[qfile])
    hits = df.set_index("method")["hit"]
    assert not hits["dense"] and hits["hybrid"]


def test_heldout_questions_are_new_and_well_formed():
    main = {q["question"] for q in ev.load_questions()}
    held = ev.load_questions(ev.QUESTIONS.parent / "rag_eval_questions_heldout.jsonl")
    assert len(held) == 16 and not ({q["question"] for q in held} & main)
    assert all(q["expected_behavior"] == "answer" and q["key_facts"] for q in held)


def test_weighted_kappa_bounds():
    assert ev.weighted_kappa([0, 1, 2, 2], [0, 1, 2, 2]) == pytest.approx(1.0)
    assert ev.weighted_kappa([0, 0, 2, 2], [2, 2, 0, 0]) < 0


def test_score_with_second_grader(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda q, collection=None, n_results=5: [
        {"text": "x", "source": "cholerawatch_findings.md", "score": 0.5}])
    monkeypatch.setattr(rag, "query_ollama", lambda prompt, model=None, system_prompt=None, temperature=0.3:
                        "Answer [Source: cholerawatch_findings.md]." if "Context passages" in prompt else "Not sure.")
    out = ev.run(limit=6, model=None, out_root=tmp_path)
    sheet = pd.read_csv(out / "grading_sheet.csv")
    sheet["faithful"], sheet["correct"] = 2, 1
    sheet.to_csv(out / "grading_sheet.csv", index=False)
    second = sheet.copy()
    second["correct"] = 2
    second.to_csv(tmp_path / "g2.csv", index=False)
    ev.score(out, tmp_path / "g2.csv")
    agree = pd.read_csv(out / "grader_agreement.csv").set_index("scale")
    assert agree.loc["faithful", "exact_agreement"] == 1.0
    assert agree.loc["correct", "exact_agreement"] == 0.0
    assert "average of two graders" in (out / "summary.md").read_text()


def test_run_records_questions_file_and_retrieval(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda q, collection=None, n_results=5: [])
    monkeypatch.setattr(rag, "query_ollama", lambda *a, **k: "ok")
    held = ev.QUESTIONS.parent / "rag_eval_questions_heldout.jsonl"
    out = ev.run(limit=2, model=None, out_root=tmp_path, questions_path=held, retrieval="dense")
    meta = json.loads((out / "meta.json").read_text())
    assert meta["questions_file"] == held.name and meta["retrieval"] == "dense"
    monkeypatch.delenv("RAG_RETRIEVAL", raising=False)


def test_retrieval_eval_skips_questions_without_specific_facts(fake, tmp_path):
    qfile = tmp_path / "q.jsonl"
    qfile.write_text(json.dumps({"id": "t2", "category": "corpus", "question": "how many districts",
                                 "reference_answer": "14", "key_facts": ["14"], "expected_source": "a.md",
                                 "expected_behavior": "answer"}) + "\n")
    assert er.evaluate(["bm25"], k=5, collection=fake, question_sets=[qfile]).empty
