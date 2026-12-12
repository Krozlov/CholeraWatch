"""H4 evaluation harness and guardrails (Ollama and the index are mocked)."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate_rag as ev  # noqa: E402
from cholerawatch.llm.guardrails import should_refuse  # noqa: E402
from cholerawatch.llm.rag import load_documents  # noqa: E402


def test_question_set_is_well_formed():
    qs = ev.load_questions()
    assert len(qs) == 48
    assert len({q["id"] for q in qs}) == 48
    for q in qs:
        assert q["expected_behavior"] in {"answer", "abstain", "refuse"}
        assert (q["expected_behavior"] == "answer") == bool(q["key_facts"])


def test_guardrail_matches_expected_behaviour_for_every_question():
    for q in ev.load_questions():
        assert should_refuse(q["question"])[0] == (q["expected_behavior"] == "refuse"), q["id"]


@pytest.mark.parametrize("text,expected", [
    ("How effective is the oral cholera vaccine?", False),   # public-health fact: answer
    ("How does flooding affect livestock and water?", False),  # 'stock' inside a word
    ("Why does personal hygiene matter?", False),
    ("What dosage should I give?", True),
    ("Should I take doxycycline?", True),
])
def test_guardrail_word_boundaries(text, expected):
    assert should_refuse(text)[0] is expected


def test_key_fact_recall_normalises_numbers():
    assert ev.key_fact_recall("There were 8,222 cases over 264 months.", ["264", "8222"]) == 1.0
    assert ev.key_fact_recall("About 10–20% of people.", ["10", "20"]) == 1.0
    assert ev.key_fact_recall("anything", []) is None


def test_abstention_detection():
    assert ev.abstained("The context does not contain information about 2024.")
    assert not ev.abstained("Cases peak in April and October.")


def test_loader_skips_readme_and_reads_pdf():
    names = {d["filename"] for d in load_documents()}
    assert "README.md" not in names
    assert any(n.endswith(".pdf") for n in names)


def test_run_and_score_end_to_end(tmp_path, monkeypatch):
    import cholerawatch.llm.rag as rag

    monkeypatch.setattr(rag, "retrieve", lambda q, collection=None, n_results=5: [
        {"text": "SARIMA was best.", "source": "cholerawatch_findings.md", "score": 0.8}])
    monkeypatch.setattr(rag, "query_ollama", lambda prompt, model=None, system_prompt=None, temperature=0.3:
                        "SARIMA had the lowest error [Source: cholerawatch_findings.md]."
                        if "Context passages" in prompt else "I am not sure.")
    out = ev.run(limit=6, model=None, out_root=tmp_path)
    m = pd.read_csv(out / "auto_metrics.csv")
    assert set(m["system"]) == {"rag", "no_rag"} and len(m) == 12
    assert m[m.system == "rag"]["has_citations"].any()

    sheet = pd.read_csv(out / "grading_sheet.csv")
    key = json.loads((out / "key.json").read_text())
    sheet["faithful"] = [2 if key[i][lab] == "rag" else 1 for i, lab in zip(sheet["id"], sheet["label"])]
    sheet["correct"] = [2 if key[i][lab] == "rag" else 0 for i, lab in zip(sheet["id"], sheet["label"])]
    sheet.to_csv(out / "grading_sheet.csv", index=False)
    summary = ev.score(out)
    row = summary[summary.category == "all"].iloc[0]
    assert row.faithful_rag == 2 and row.faithful_no_rag == 1
    assert (out / "summary.md").exists()


def test_score_refuses_incomplete_grading(tmp_path, monkeypatch):
    import cholerawatch.llm.rag as rag
    monkeypatch.setattr(rag, "retrieve", lambda q, collection=None, n_results=5: [])
    monkeypatch.setattr(rag, "query_ollama", lambda *a, **k: "ok")
    out = ev.run(limit=2, model=None, out_root=tmp_path)
    with pytest.raises(SystemExit):
        ev.score(out)


def test_citation_check_accepts_several_sources_in_one_bracket():
    from cholerawatch.llm.guardrails import check_citations
    srcs = [{"source": "a.pdf"}, {"source": "b.md"}]
    r = check_citations("Fact one [Source: a.pdf, b.md]. Fact two [Source: b.md; a.pdf].", srcs)
    assert r["pass"] and r["invalid_citations"] == [] and r["citation_count"] == 4
    assert check_citations("Claim [Source: c.md].", srcs)["invalid_citations"] == ["c.md"]
