"""
Extended forecasting benchmark on the real monthly series (icddr,b, 2000–2021).

Adds exponential smoothing (ETS), Prophet and a small LSTM to the seasonal-naive
and SARIMA reference models, on EXACTLY the same leak-free rolling-origin folds
as scripts/run_two_site.py (60-month minimum training, 3-month test windows,
gap = lead), at leads of 1–3 months. Scores:
    point : MAE, RMSE (cases per month), paired Wilcoxon tests on per-fold MAE
    interval (models with a predictive distribution): 80% coverage, Winkler
            interval score, CRPS

Usage:
    python scripts/benchmark_extended.py
    python scripts/benchmark_extended.py --models seasonal_naive,sarima,ets --leads 1
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.models import extended as ex  # noqa: E402
from src.models.train import rolling_origin_splits, shift_target  # noqa: E402
from src.pipeline.two_site import TARGET_COL, load_icddrb_monthly  # noqa: E402

SPLIT_KWARGS = {"min_train_weeks": 60, "test_weeks": 3, "step_weeks": 3}   # same as run_two_site
ALL_MODELS = ("seasonal_naive", "sarima", "ets", "prophet", "lstm")


def folds_for_lead(series: pd.Series, lead: int):
    """Yield (fold, fit_end, test origins) exactly as run_two_site builds them."""
    df = pd.DataFrame({"site": "combined", "date": series.index, TARGET_COL: series.to_numpy()})
    df["_origin"] = df["date"]
    df_lead = shift_target(df, TARGET_COL, lead, group_col="site")
    for fold, (tr, te) in enumerate(rolling_origin_splits(df_lead, gap_weeks=lead, **SPLIT_KWARGS)):
        yield fold, pd.Timestamp(tr["_origin"].max()), [pd.Timestamp(d) for d in te["_origin"]]


def run(series: pd.Series, leads, models) -> pd.DataFrame:
    rows = []
    for lead in leads:
        t0 = time.time()
        for fold, fit_end, origins in folds_for_lead(series, lead):
            sar = ex.SarimaFold(series, fit_end) if "sarima" in models else None
            lstm = ex.LstmFold(series, fit_end, lead, seed=fold) if "lstm" in models else None
            for origin in origins:
                target = origin + pd.DateOffset(months=lead)
                y = float(series[target])
                for m in models:
                    if m == "seasonal_naive":
                        fc = ex.seasonal_naive(series, origin, lead, fit_end)
                    elif m == "sarima":
                        fc = sar(origin, lead)
                    elif m == "ets":
                        fc = ex.ets(series, origin, lead)
                    elif m == "prophet":
                        fc = ex.prophet(series, origin, lead)
                    elif m == "lstm":
                        fc = lstm(origin)
                    else:
                        raise ValueError(m)
                    rows.append({"lead_months": lead, "model": m, "fold": fold,
                                 "origin": origin.strftime("%Y-%m"), "target": target.strftime("%Y-%m"),
                                 "actual": y, "pred": fc.mean, "abs_err": abs(y - fc.mean),
                                 **ex.prob_scores(fc, y)})
        print(f"lead {lead}: done in {time.time() - t0:.0f}s", flush=True)
    return pd.DataFrame(rows)


def summarise(pred: pd.DataFrame) -> pd.DataFrame:
    from scipy.stats import wilcoxon

    fold = (pred.groupby(["lead_months", "model", "fold"])
            .agg(mae=("abs_err", "mean"), mse=("abs_err", lambda e: float(np.mean(e ** 2))))
            .reset_index())
    out = []
    for (lead, model), g in fold.groupby(["lead_months", "model"]):
        p = pred[(pred.lead_months == lead) & (pred.model == model)]
        row = {"lead_months": lead, "model": model, "n_folds": len(g),
               "mean_mae": g["mae"].mean(), "std_mae": g["mae"].std(),
               "mean_rmse": float(np.sqrt(g["mse"]).mean())}
        for ref in ("seasonal_naive", "sarima"):
            r = fold[(fold.lead_months == lead) & (fold.model == ref)].set_index("fold")["mae"]
            a = g.set_index("fold")["mae"]
            common = a.index.intersection(r.index)
            if model != ref and len(common) > 5 and not np.allclose(a[common], r[common]):
                row[f"p_vs_{ref}"] = float(wilcoxon(a[common], r[common]).pvalue)
                row[f"pct_folds_beating_{ref}"] = float((a[common] < r[common]).mean())
        if "crps" in p and p["crps"].notna().any():
            row.update({"coverage_80": p["covered_80"].mean(), "winkler_80": p["winkler_80"].mean(),
                        "crps": p["crps"].mean(), "width_80": p["width_80"].mean()})
        out.append(row)
    return pd.DataFrame(out).sort_values(["lead_months", "mean_mae"]).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--cases", default=str(ROOT / "data/raw/icddrb_monthly_cholera.csv"))
    ap.add_argument("--models", default=",".join(ALL_MODELS))
    ap.add_argument("--leads", default="1,2,3")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    leads = [int(x) for x in args.leads.split(",")]
    cases = load_icddrb_monthly(Path(args.cases))
    series = cases.groupby("date")[TARGET_COL].sum().sort_index().asfreq("MS").astype(float)

    pred = run(series, leads, models)
    summary = summarise(pred)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = Path(args.out) if args.out else ROOT / "results" / f"benchmark_extended_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    pred.to_csv(out / "predictions.csv", index=False)
    summary.to_csv(out / "summary.csv", index=False)
    (out / "run_meta.json").write_text(json.dumps({
        "models": models, "leads": leads, "split": SPLIT_KWARGS, "gap": "equal to lead",
        "interval": "central 80%, log1p-normal predictive distribution", "crps_samples": ex.N_SAMPLES,
    }, indent=2))
    pd.set_option("display.width", 200)
    print(summary.round(3).to_string(index=False))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
