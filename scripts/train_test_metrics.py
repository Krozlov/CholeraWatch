"""
Train vs test accuracy of the final forecasting model (SARIMA) on the real monthly series.

Split by time (no shuffling):
    train : Jan 2000 – Dec 2015 (parameters estimated here only)
    test  : Jan 2016 – Dec 2021 (one-month-ahead forecasts, parameters frozen,
            each forecast uses data up to the previous month only)

Train scores are one-step-ahead in-sample predictions after a 13-month warm-up
(the seasonal model needs a year of history). Same model settings as the API
backtest (src/models/monthly_service.py), so the test MAE matches it.

Reports MAE, RMSE, R², correlation and mean bias for SARIMA and two baselines
(seasonal naive = same month last year, persistence = last month), a paired
Wilcoxon test SARIMA vs seasonal naive on test months, and an outbreak table
(months above the training 90th percentile) with the always-"no" accuracy for
comparison.

Usage:
    python scripts/train_test_metrics.py
    python scripts/train_test_metrics.py --cases data/raw/icddrb_monthly_cholera.csv --fit-end 2015-12
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.models.baseline import sarima_origin_forecasts  # noqa: E402
from src.pipeline.two_site import TARGET_COL, load_icddrb_monthly  # noqa: E402

ORDER, SEASONAL_ORDER = (1, 0, 1), (1, 0, 1, 12)
WARMUP = 13
OUTBREAK_QUANTILE = 0.9


def regression_metrics(actual: pd.Series, pred: pd.Series) -> dict:
    """MAE, RMSE, R², Pearson correlation and mean bias (pred − actual), in cases."""
    a = np.asarray(actual, float)
    f = np.asarray(pred, float)
    ok = ~(np.isnan(a) | np.isnan(f))
    a, f = a[ok], f[ok]
    e = f - a
    ss_tot = float(((a - a.mean()) ** 2).sum())
    return {
        "n": int(len(a)),
        "mean_actual": float(a.mean()),
        "mae": float(np.abs(e).mean()),
        "rmse": float(np.sqrt((e ** 2).mean())),
        "r2": float(1 - (e ** 2).sum() / ss_tot) if ss_tot > 0 else float("nan"),
        "correlation": float(np.corrcoef(a, f)[0, 1]) if len(a) > 1 else float("nan"),
        "mean_bias": float(e.mean()),
    }


def outbreak_metrics(actual: pd.Series, pred: pd.Series, threshold: float) -> dict:
    """Accuracy, precision and recall for 'month above threshold', plus always-'no' accuracy."""
    a = np.asarray(actual, float) > threshold
    f = np.asarray(pred, float) > threshold
    tp = int((a & f).sum())
    return {
        "threshold": float(threshold),
        "n": int(len(a)),
        "outbreak_months": int(a.sum()),
        "predicted_outbreaks": int(f.sum()),
        "caught": tp,
        "accuracy": float((a == f).mean()),
        "always_no_accuracy": float((~a).mean()),
        "precision": float(tp / f.sum()) if f.sum() else float("nan"),
        "recall": float(tp / a.sum()) if a.sum() else float("nan"),
    }


def train_test_predictions(series: pd.Series, fit_end: pd.Timestamp) -> pd.DataFrame:
    """One row per month after warm-up: actual, split, SARIMA, seasonal naive, persistence."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    s = series.asfreq("MS").astype(float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = SARIMAX(np.log1p(s[:fit_end]), order=ORDER, seasonal_order=SEASONAL_ORDER,
                      enforce_stationarity=False, enforce_invertibility=False).fit(disp=False, maxiter=200)
        train_pred = np.expm1(res.fittedvalues)
        origins = list(s.index[(s.index >= fit_end) & (s.index < s.index[-1])])
        test_vals = sarima_origin_forecasts(s, fit_end, origins, lead=1,
                                            order=ORDER, seasonal_order=SEASONAL_ORDER)
    test_pred = pd.Series(test_vals, index=[o + pd.DateOffset(months=1) for o in origins])
    df = pd.DataFrame({"actual": s})
    df["split"] = np.where(df.index <= fit_end, "train", "test")
    df["sarima"] = pd.concat([train_pred, test_pred])
    df["seasonal_naive"] = s.shift(12)
    df["persistence"] = s.shift(1)
    return df.iloc[WARMUP:].rename_axis("date")


def summarise(df: pd.DataFrame, fit_end: pd.Timestamp,
              series: pd.Series | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Metric tables. The outbreak threshold uses all training months (warm-up included) when
    ``series`` is given, otherwise the scored training months."""
    from scipy.stats import wilcoxon

    train_values = series[series.index <= fit_end] if series is not None else df.loc[df.index <= fit_end, "actual"]
    threshold = float(train_values.quantile(OUTBREAK_QUANTILE))
    rows, out_rows = [], []
    for split in ("train", "test"):
        d = df[df["split"] == split]
        for model in ("sarima", "seasonal_naive", "persistence"):
            rows.append({"split": split, "model": model, **regression_metrics(d["actual"], d[model])})
        out_rows.append({"split": split, "model": "sarima",
                         **outbreak_metrics(d["actual"], d["sarima"], threshold)})
    test = df[df["split"] == "test"]
    err_s = (test["actual"] - test["sarima"]).abs()
    err_n = (test["actual"] - test["seasonal_naive"]).abs()
    stats = {
        "wilcoxon_p_sarima_vs_seasonal_naive_test": float(wilcoxon(err_s, err_n).pvalue),
        "share_test_months_sarima_closer": float((err_s < err_n).mean()),
        "outbreak_threshold_cases": threshold,
    }
    return pd.DataFrame(rows), pd.DataFrame(out_rows), stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--cases", default=str(ROOT / "data/raw/icddrb_monthly_cholera.csv"))
    ap.add_argument("--fit-end", default="2015-12")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    fit_end = pd.Timestamp(args.fit_end + "-01" if len(args.fit_end) == 7 else args.fit_end)
    cases = load_icddrb_monthly(Path(args.cases))
    series = cases.groupby("date")[TARGET_COL].sum().sort_index()
    df = train_test_predictions(series, fit_end)
    metrics, outbreaks, stats = summarise(df, fit_end, series)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = Path(args.out) if args.out else ROOT / "results" / f"train_test_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "predictions.csv")
    metrics.to_csv(out / "metrics.csv", index=False)
    outbreaks.to_csv(out / "outbreak_metrics.csv", index=False)
    meta = {
        "model": f"SARIMA{ORDER}x{SEASONAL_ORDER} on log1p counts",
        "cases_file": str(Path(args.cases).resolve().relative_to(ROOT)) if ROOT in Path(args.cases).resolve().parents else args.cases,
        "fit_end": fit_end.strftime("%Y-%m"),
        "train_period": f"{df[df.split == 'train'].index.min():%Y-%m} to {df[df.split == 'train'].index.max():%Y-%m}",
        "test_period": f"{df[df.split == 'test'].index.min():%Y-%m} to {df[df.split == 'test'].index.max():%Y-%m}",
        "warmup_months_excluded": WARMUP,
        **stats,
    }
    (out / "run_meta.json").write_text(json.dumps(meta, indent=2))

    pd.set_option("display.width", 160)
    print(metrics.round(3).to_string(index=False))
    print()
    print(outbreaks.round(3).to_string(index=False))
    print()
    print(json.dumps(stats, indent=2))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
