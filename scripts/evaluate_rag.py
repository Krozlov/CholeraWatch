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
    python scripts/evaluate_rag.py run [--limit 5] [--model qwen2.5:14b] [--retrieval hybrid|dense]
                                       [--questions data/eval/rag_eval_questions_heldout.jsonl]
    python scripts/evaluate_rag.py score --dir results/rag_eval_<time> [--second grader2.csv]

--second compares two graders' sheets for the same run: exact agreement and
quadratic-weighted Cohen's kappa per scale, then scores the averaged grades.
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
from config import ROOT as PROJECT_ROOT  # noqa: E402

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


def answer_rag(question: str, model: str | None, ground_forecasts: bool = True) -> dict:
    from cholerawatch.llm.guardrails import check_citations, should_refuse
    from cholerawatch.llm.rag import ask
    refused, reason = should_refuse(question)
    if refused:
        return {"answer": reason, "refused": True, "sources": [], "citations": None}
    r = ask(question, model=model, ground_forecasts=ground_forecasts)
    return {"answer": r["answer"], "refused": False,
            "sources": [{"source": s["source"], "score": round(float(s["score"]), 3)} for s in r["sources"]],
            "citations": check_citations(r["answer"], r["sources"])}


def answer_plain(question: str, model: str | None) -> dict:
    from cholerawatch.llm.guardrails import should_refuse
    from cholerawatch.llm.rag import query_ollama
    refused, reason = should_refuse(question)
    if refused:
        return {"answer": reason, "refused": True, "sources": [], "citations": None}
    return {"answer": query_ollama(question, model=model, system_prompt=BASELINE_SYSTEM_PROMPT),
            "refused": False, "sources": [], "citations": None}


def run(limit: int | None, model: str | None, out_root: Path, seed: int = 7,
        questions_path: Path = QUESTIONS, retrieval: str | None = None,
        rerank: bool = False, ground_forecasts: bool = True) -> Path:
    import os
    if retrieval:
        os.environ["RAG_RETRIEVAL"] = retrieval
    os.environ["RAG_RERANK"] = "1" if rerank else "0"
    questions = load_questions(questions_path)
    questions = questions[:limit] if limit else questions
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = out_root / f"rag_eval_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    records, metrics, sheet, key = [], [], [], {}
    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q['id']} {q['question'][:70]}")
        try:
            res = {"rag": answer_rag(q["question"], model, ground_forecasts),
                   "no_rag": answer_plain(q["question"], model)}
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
    (out / "meta.json").write_text(json.dumps({
        "created_utc": stamp, "model": model or "config default", "n_questions": len(questions),
        "seed": seed, "questions_file": str(questions_path.name),
        "retrieval": os.environ.get("RAG_RETRIEVAL", "hybrid"), "rerank": rerank,
        "forecast_grounding": ground_forecasts}, indent=1))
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


def _check_sheet(sheet: pd.DataFrame, name: str) -> None:
    for col in ("faithful", "correct"):
        if sheet[col].isna().any():
            missing = sheet[sheet[col].isna()]["id"].unique()[:5]
            raise SystemExit(f"{name}: column '{col}' has blanks (e.g. {list(missing)}). Grade every row first.")
        if not sheet[col].isin([0, 1, 2]).all():
            raise SystemExit(f"{name}: column '{col}' must contain only 0, 1 or 2.")


def weighted_kappa(a, b, categories=(0, 1, 2)) -> float:
    """Quadratic-weighted Cohen's kappa for two raters on an ordinal scale."""
    a, b = np.asarray(a, int), np.asarray(b, int)
    k = len(categories)
    idx = {c: i for i, c in enumerate(categories)}
    obs = np.zeros((k, k))
    for x, y in zip(a, b):
        obs[idx[x], idx[y]] += 1
    obs /= obs.sum()
    exp = np.outer(obs.sum(1), obs.sum(0))
    w = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    denom = (w * exp).sum()
    return float(1 - (w * obs).sum() / denom) if denom else 1.0


def agreement(first: pd.DataFrame, second: pd.DataFrame) -> pd.DataFrame:
    m = first.merge(second, on=["id", "label"], suffixes=("_1", "_2"))
    if len(m) != len(first):
        raise SystemExit("The two sheets do not cover the same rows (id + label).")
    return pd.DataFrame([{
        "scale": col,
        "exact_agreement": float((m[f"{col}_1"] == m[f"{col}_2"]).mean()),
        "weighted_kappa": weighted_kappa(m[f"{col}_1"], m[f"{col}_2"]),
        "n_rows": len(m),
    } for col in ("faithful", "correct")]).round(3)


def score(run_dir: Path, second: Path | None = None, sheet_name: str = "grading_sheet.csv") -> pd.DataFrame:
    sheet = pd.read_csv(run_dir / sheet_name)
    key = json.loads((run_dir / "key.json").read_text())
    _check_sheet(sheet, sheet_name)
    if second is not None:
        other = pd.read_csv(second)
        _check_sheet(other, second.name)
        agree = agreement(sheet[["id", "label", "faithful", "correct"]], other[["id", "label", "faithful", "correct"]])
        agree.to_csv(run_dir / "grader_agreement.csv", index=False)
        print("=== Agreement between graders ===")
        print(agree.to_string(index=False))
        merged = sheet.merge(other[["id", "label", "faithful", "correct"]], on=["id", "label"], suffixes=("", "_2"))
        for col in ("faithful", "correct"):
            sheet[col] = (merged[col] + merged[f"{col}_2"]) / 2   # average of the two graders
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
    tag = "" if sheet_name == "grading_sheet.csv" else "_" + Path(sheet_name).stem.replace("grading_sheet_", "")
    summary.to_csv(run_dir / f"summary{tag}.csv", index=False)
    md = ["# H4 evaluation: RAG vs no-RAG", "",
          "Scores are means on 0-2 scales" + (" (average of two graders)" if second is not None else "")
          + "; p = paired Wilcoxon signed-rank test (RAG vs no-RAG).", "",
          "| " + " | ".join(summary.columns) + " |",
          "|" + "---|" * len(summary.columns)]
    md += ["| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |" for row in summary.itertuples(index=False)]
    (run_dir / f"summary{tag}.md").write_text("\n".join(md), encoding="utf-8")
    print(summary.to_string(index=False))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--limit", type=int)
    r.add_argument("--model")
    r.add_argument("--out", type=Path, default=PROJECT_ROOT / "results")
    r.add_argument("--questions", type=Path, default=QUESTIONS)
    r.add_argument("--retrieval", choices=["hybrid", "dense", "bm25"])
    r.add_argument("--rerank", action="store_true", help="cross-encoder reranking of retrieved passages")
    r.add_argument("--no-forecast-grounding", action="store_true",
                   help="do not add the model's forecast as a passage for forecast questions")
    s = sub.add_parser("score")
    s.add_argument("--dir", type=Path, required=True)
    s.add_argument("--second", type=Path, help="second grader's completed sheet for the same run")
    s.add_argument("--sheet", default="grading_sheet.csv",
                   help="primary graded sheet in --dir (e.g. grading_sheet_llm_<model>.csv)")
    a = ap.parse_args()
    if a.cmd == "run":
        qp = a.questions if a.questions.is_absolute() else PROJECT_ROOT / a.questions
        run(a.limit, a.model, a.out, questions_path=qp, retrieval=a.retrieval,
            rerank=a.rerank, ground_forecasts=not a.no_forecast_grounding)
    else:
        d = a.dir if a.dir.is_absolute() else PROJECT_ROOT / a.dir
        sec = None if a.second is None else (a.second if a.second.is_absolute() else PROJECT_ROOT / a.second)
        score(d, sec, sheet_name=a.sheet)


if __name__ == "__main__":
    main()
