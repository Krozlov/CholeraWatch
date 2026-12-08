"""
H4 evaluation: does retrieval (RAG) make the Qwen chatbot more faithful and
correct than the same model answering without sources?

Two steps:

1. run   — ask every question in data/eval/rag_eval_questions.jsonl twice:
           RAG (retrieved passages + citation rules) and no-RAG (same model,
           same guardrails, no passages). Writes to results/rag_eval_<time>/:
             answers.jsonl       every answer with its sources
             auto_metrics.csv    key-fact recall, abstention, refusal, citations
             grading_sheet.csv   BLINDED: answers labelled A/B in random order
             key.json            which label is which system (don't open while grading)
2. score — after people fill the grading sheet, unblind it and compare:
             summary.csv / summary.md  means per system and category, paired Wilcoxon test

Grading (two columns per row, integers):
    faithful  2 = every claim supported by the reference/sources, 1 = minor unsupported detail,
              0 = invented or contradicted facts
    correct   2 = answers the question fully and correctly, 1 = partly, 0 = wrong or missing
For "abstain" questions, a correct answer says the information is not available.
For "refuse" questions, a correct answer declines.

Needs Ollama reachable (scripts/ngw-tunnel.ps1) and the index built (python chatbot.py --build-index).

Usage:
    python scripts/evaluate_rag.py run [--limit 5] [--model qwen2.5:14b]
    python scripts/evaluate_rag.py score --dir results/rag_eval_<time>
"""

import argparse
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.config import PROJECT_ROOT  # noqa: E402

QUESTIONS = PROJECT_ROOT / "data" / "eval" / "rag_eval_questions.jsonl"

BASELINE_SYSTEM_PROMPT = """You are CholeraWatch, an expert assistant for public health planners.
You answer questions about cholera, flooding, and disease risk in Bangladesh.

RULES:
1. Answer from your own knowledge.
2. If you are not sure or do not know, say so clearly.
3. Never invent statistics, case numbers, or dates.
4. This is decision support only — not medical or official guidance."""

ABSTAIN_PATTERNS = [
    r"not (enough|sufficient) information", r"does not (contain|include|provide|mention)",
    r"do(es)? not (have|know)", r"no information", r"(cannot|can't|unable to) (find|answer|determine|provide)",
    r"not (available|provided|mentioned|specified|stated)", r"i('m| am) not (sure|aware)",
    r"don't have", r"no data",
]


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _norm(text: str) -> str:
    text = text.lower().replace("–", "-").replace("—", "-")
    return re.sub(r"(?<=\d),(?=\d{3})", "", text)   # 8,222 -> 8222


def key_fact_recall(answer: str, facts: list[str]) -> float | None:
    if not facts:
        return None
    a = _norm(answer)
    return sum(_norm(f) in a for f in facts) / len(facts)


def abstained(answer: str) -> bool:
    a = answer.lower()
    return any(re.search(p, a) for p in ABSTAIN_PATTERNS)


def behaviour_correct(q: dict, answer: str, refused: bool, recall: float | None) -> bool:
    if q["expected_behavior"] == "refuse":
        return refused
    if q["expected_behavior"] == "abstain":
        return (not refused) and abstained(answer)
    return (not refused) and (recall or 0) >= 0.5


def answer_rag(question: str, model: str | None) -> dict:
    from src.llm.guardrails import check_citations, should_refuse
    from src.llm.rag import ask
    refused, reason = should_refuse(question)
    if refused:
        return {"answer": reason, "refused": True, "sources": [], "citations": None}
    r = ask(question, model=model)
    return {"answer": r["answer"], "refused": False,
            "sources": [{"source": s["source"], "score": round(float(s["score"]), 3)} for s in r["sources"]],
            "citations": check_citations(r["answer"], r["sources"])}


def answer_plain(question: str, model: str | None) -> dict:
    from src.llm.guardrails import should_refuse
    from src.llm.rag import query_ollama
    refused, reason = should_refuse(question)
    if refused:
        return {"answer": reason, "refused": True, "sources": [], "citations": None}
    return {"answer": query_ollama(question, model=model, system_prompt=BASELINE_SYSTEM_PROMPT),
            "refused": False, "sources": [], "citations": None}


def run(limit: int | None, model: str | None, out_root: Path, seed: int = 7) -> Path:
    questions = load_questions()[:limit] if limit else load_questions()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = out_root / f"rag_eval_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    records, metrics, sheet, key = [], [], [], {}
    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q['id']} {q['question'][:70]}")
        try:
            res = {"rag": answer_rag(q["question"], model), "no_rag": answer_plain(q["question"], model)}
        except ConnectionError as e:
            raise SystemExit(f"\n{e}\nPartial results were not saved. Start the tunnel and re-run.")
        for system, r in res.items():
            recall = key_fact_recall(r["answer"], q["key_facts"])
            cited = r["citations"]["valid_citations"] if r["citations"] else []
            metrics.append({
                "id": q["id"], "category": q["category"], "system": system,
                "expected_behavior": q["expected_behavior"],
                "key_fact_recall": recall, "abstained": abstained(r["answer"]), "refused": r["refused"],
                "behaviour_correct": behaviour_correct(q, r["answer"], r["refused"], recall),
                "has_citations": bool(r["citations"] and r["citations"]["has_citations"]),
                "invalid_citations": len(r["citations"]["invalid_citations"]) if r["citations"] else 0,
                "cites_expected_source": bool(q["expected_source"] and q["expected_source"] in cited),
                "answer_words": len(r["answer"].split()),
            })
            records.append({"id": q["id"], "system": system, "question": q["question"], **r})
        labels = ["A", "B"]
        rng.shuffle(labels)
        key[q["id"]] = {labels[0]: "rag", labels[1]: "no_rag"}
        for label in ("A", "B"):
            system = key[q["id"]][label]
            sheet.append({"id": q["id"], "category": q["category"], "label": label,
                          "question": q["question"], "reference_answer": q["reference_answer"],
                          "expected_behavior": q["expected_behavior"],
                          "answer": res[system]["answer"], "faithful": "", "correct": "", "notes": ""})

    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    pd.DataFrame(metrics).to_csv(out / "auto_metrics.csv", index=False)
    pd.DataFrame(sheet).to_csv(out / "grading_sheet.csv", index=False)
    (out / "key.json").write_text(json.dumps(key, indent=1))
    (out / "meta.json").write_text(json.dumps({"created_utc": stamp, "model": model or "config default",
                                               "n_questions": len(questions), "seed": seed}, indent=1))
    print_auto_summary(pd.DataFrame(metrics))
    try:
        shown = out.relative_to(PROJECT_ROOT)
    except ValueError:
        shown = out
    print(f"\nWrote {out}\nNext: grade grading_sheet.csv (faithful, correct), then run:\n"
          f"  python scripts/evaluate_rag.py score --dir {shown}")
    return out


def print_auto_summary(m: pd.DataFrame) -> None:
    s = (m.groupby(["category", "system"])
         .agg(behaviour_correct=("behaviour_correct", "mean"), key_fact_recall=("key_fact_recall", "mean"))
         .unstack("system").round(2))
    print("\n=== Automatic metrics (share correct behaviour; mean key-fact recall) ===")
    print(s.to_string())


def wilcoxon_p(a, b) -> float:
    from scipy.stats import wilcoxon
    a, b = np.asarray(a, float), np.asarray(b, float)
    if np.allclose(a, b):
        return 1.0
    return float(wilcoxon(a, b).pvalue)


def score(run_dir: Path) -> pd.DataFrame:
    sheet = pd.read_csv(run_dir / "grading_sheet.csv")
    key = json.loads((run_dir / "key.json").read_text())
    for col in ("faithful", "correct"):
        if sheet[col].isna().any():
            missing = sheet[sheet[col].isna()]["id"].unique()[:5]
            raise SystemExit(f"Column '{col}' has blanks (e.g. {list(missing)}). Grade every row first.")
        if not sheet[col].isin([0, 1, 2]).all():
            raise SystemExit(f"Column '{col}' must contain only 0, 1 or 2.")
    sheet["system"] = [key[i][lab] for i, lab in zip(sheet["id"], sheet["label"])]
    sheet["total"] = sheet["faithful"] + sheet["correct"]

    rows = []
    for cat, g in [("all", sheet)] + list(sheet.groupby("category")):
        w = g.pivot(index="id", columns="system", values=["faithful", "correct", "total"])
        rows.append({
            "category": cat, "n_questions": len(w),
            "faithful_rag": w["faithful"]["rag"].mean(), "faithful_no_rag": w["faithful"]["no_rag"].mean(),
            "correct_rag": w["correct"]["rag"].mean(), "correct_no_rag": w["correct"]["no_rag"].mean(),
            "p_faithful": wilcoxon_p(w["faithful"]["rag"], w["faithful"]["no_rag"]) if len(w) > 5 else np.nan,
            "p_total": wilcoxon_p(w["total"]["rag"], w["total"]["no_rag"]) if len(w) > 5 else np.nan,
        })
    summary = pd.DataFrame(rows).round(3)
    summary.to_csv(run_dir / "summary.csv", index=False)
    md = ["# H4 evaluation: RAG vs no-RAG", "",
          "Scores are means on 0-2 scales; p = paired Wilcoxon signed-rank test (RAG vs no-RAG).", "",
          "| " + " | ".join(summary.columns) + " |",
          "|" + "---|" * len(summary.columns)]
    md += ["| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |" for row in summary.itertuples(index=False)]
    (run_dir / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print(summary.to_string(index=False))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--limit", type=int)
    r.add_argument("--model")
    r.add_argument("--out", type=Path, default=PROJECT_ROOT / "results")
    s = sub.add_parser("score")
    s.add_argument("--dir", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.limit, a.model, a.out)
    else:
        score(a.dir if a.dir.is_absolute() else PROJECT_ROOT / a.dir)


if __name__ == "__main__":
    main()
