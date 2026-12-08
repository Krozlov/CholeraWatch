"""
Serving layer for the real monthly cholera series (icddr,b, 2000–2021).

Used by the API's /api/monthly/* endpoints. Everything here is computed from
files in the repository, never typed in:
    data/raw/icddrb_monthly_cholera.csv     (Das et al. 2023, Supp. Table 3)
    data/raw/climate_power_monthly.csv      (NASA POWER at Dhaka)
    results/two_site_*/cv_summary.csv       (latest model comparison)
    results/lag_analysis_*/nb_lag_rate_ratios.csv

Forecast model: SARIMA(1,0,1)(1,0,1)12 on log1p counts — the best model in the
leak-free cross-validation. Its 90% interval comes from the model's forecast
distribution, back-transformed to counts.

Backtest: parameters estimated on data up to the end of BACKTEST_FIT_END only,
then one-month-ahead forecasts re-filtered month by month (no future data).
"""

from __future__ import annotations

import logging
import warnings
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_RAW, PROJECT_ROOT
from src.models.baseline import sarima_origin_forecasts
from src.pipeline.two_site import TARGET_COL, build_two_site_panel, load_icddrb_monthly

logger = logging.getLogger(__name__)

CASES_PATH = DATA_RAW / "icddrb_monthly_cholera.csv"
CLIMATE_PATH = DATA_RAW / "climate_power_monthly.csv"
ORDER, SEASONAL_ORDER = (1, 0, 1), (1, 0, 1, 12)
BACKTEST_FIT_END = pd.Timestamp("2015-12-01")
RISK_REFERENCE_YEARS = (2011, 2021)   # recent era, after the post-2010 level drop
DATA_SOURCE = "icddrb_das2023_supp_table3"


class MonthlyDataMissing(RuntimeError):
    """Raised when the real monthly data files are not present."""


def _key() -> tuple:
    if not CASES_PATH.exists():
        raise MonthlyDataMissing(f"{CASES_PATH.relative_to(PROJECT_ROOT)} not found")
    files = [CASES_PATH] + ([CLIMATE_PATH] if CLIMATE_PATH.exists() else [])
    return tuple((str(p), p.stat().st_mtime) for p in files)


@lru_cache(maxsize=2)
def _panel(key: tuple) -> pd.DataFrame:
    climate = pd.read_csv(CLIMATE_PATH) if CLIMATE_PATH.exists() else None
    panel = build_two_site_panel(load_icddrb_monthly(CASES_PATH), climate)
    if panel["site"].nunique() != 1:
        # Several sites: serve the pooled total until per-site views exist.
        panel = (panel.groupby("date", as_index=False)
                 .agg(**{TARGET_COL: (TARGET_COL, "sum")},
                      **({c: (c, "mean") for c in ("precipitation_mm", "temp_c") if c in panel})))
    return panel.sort_values("date").reset_index(drop=True)


def _series(key: tuple) -> pd.Series:
    p = _panel(key)
    return p.set_index("date")[TARGET_COL].asfreq("MS").astype(float)


@lru_cache(maxsize=2)
def _fit(key: tuple):
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    y = np.log1p(_series(key))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return SARIMAX(y, order=ORDER, seasonal_order=SEASONAL_ORDER,
                       enforce_stationarity=False, enforce_invertibility=False).fit(disp=False, maxiter=200)


@lru_cache(maxsize=2)
def _backtest(key: tuple) -> pd.DataFrame:
    s = _series(key)
    origins = list(s.index[(s.index >= BACKTEST_FIT_END) & (s.index < s.index[-1])])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        preds = sarima_origin_forecasts(s, BACKTEST_FIT_END, origins, lead=1,
                                        order=ORDER, seasonal_order=SEASONAL_ORDER)
    target_dates = [o + pd.DateOffset(months=1) for o in origins]
    bt = pd.DataFrame({"date": target_dates, "backtest_pred": preds})
    bt["seasonal_naive"] = [s.get(d - pd.DateOffset(years=1), np.nan) for d in target_dates]
    bt["actual"] = [s.get(d, np.nan) for d in target_dates]
    return bt


def _risk_thresholds(key: tuple) -> dict[int, tuple[float, float, float]]:
    s = _series(key)
    lo, hi = RISK_REFERENCE_YEARS
    ref = s[(s.index.year >= lo) & (s.index.year <= hi)]
    return {m: tuple(np.percentile(ref[ref.index.month == m], [50, 75, 90])) for m in range(1, 13)}


def risk_level(value: float, month: int, thresholds: dict) -> str:
    p50, p75, p90 = thresholds[month]
    if value > p90:
        return "very_high"
    if value > p75:
        return "high"
    if value > p50:
        return "moderate"
    return "low"


def history() -> dict:
    key = _key()
    p = _panel(key).merge(_backtest(key)[["date", "backtest_pred"]], on="date", how="left")
    cols = ["date", TARGET_COL] + [c for c in ("precipitation_mm", "temp_c", "backtest_pred") if c in p]
    out = p[cols].copy()
    out["date"] = out["date"].dt.strftime("%Y-%m")
    out = out.rename(columns={TARGET_COL: "cases"}).replace({np.nan: None})
    bt = _backtest(key).dropna(subset=["actual", "seasonal_naive"])
    return {
        "data_source": DATA_SOURCE,
        "months": out.to_dict(orient="records"),
        "first_month": out["date"].iloc[0],
        "last_month": out["date"].iloc[-1],
        "backtest": {
            "description": (f"One-month-ahead SARIMA forecasts; parameters fitted on data up to "
                            f"{BACKTEST_FIT_END:%b %Y} only, then re-filtered month by month."),
            "start": bt["date"].min().strftime("%Y-%m"),
            "end": bt["date"].max().strftime("%Y-%m"),
            "mae_sarima": float(np.mean(np.abs(bt["actual"] - bt["backtest_pred"]))),
            "mae_seasonal_naive": float(np.mean(np.abs(bt["actual"] - bt["seasonal_naive"]))),
            "n_months": int(len(bt)),
        },
    }


def forecast(months: int = 3, interval: float = 0.9) -> dict:
    if not 1 <= months <= 12:
        raise ValueError("months must be between 1 and 12")
    key = _key()
    s = _series(key)
    res = _fit(key)
    fc = res.get_forecast(steps=months)
    mean = np.expm1(np.asarray(fc.predicted_mean))
    ci = np.expm1(np.asarray(fc.conf_int(alpha=1 - interval)))
    thresholds = _risk_thresholds(key)
    dates = pd.date_range(s.index[-1] + pd.DateOffset(months=1), periods=months, freq="MS")
    rows = []
    for d, m, (lo, hi) in zip(dates, mean, ci):
        p50, p75, p90 = thresholds[d.month]
        rows.append({
            "month": d.strftime("%Y-%m"),
            "predicted_cases": round(float(max(m, 0)), 1),
            "lower": round(float(max(lo, 0)), 1),
            "upper": round(float(hi), 1),
            "risk_level": risk_level(m, d.month, thresholds),
            "same_month_last_year": float(s.get(d - pd.DateOffset(years=1), np.nan)),
            "reference_p50": round(float(p50), 1),
            "reference_p90": round(float(p90), 1),
        })
    return {
        "data_source": DATA_SOURCE,
        "model": f"SARIMA{ORDER}x{SEASONAL_ORDER} on log1p counts",
        "last_observed_month": s.index[-1].strftime("%Y-%m"),
        "interval": interval,
        "risk_reference": (f"Risk compares the forecast with the same calendar month in "
                           f"{RISK_REFERENCE_YEARS[0]}–{RISK_REFERENCE_YEARS[1]}: above the median = moderate, "
                           f"above the 75th percentile = high, above the 90th = very high."),
        "caveats": [
            "Data end in December 2021, so these are forecasts for early 2022, not for today.",
            "Counts are culture-confirmed V. cholerae O1 from icddr,b's 2% systematic patient sample, "
            "essentially Dhaka; they are a fraction of true cases.",
            "In cross-validation, adding climate variables did not improve this model.",
        ],
        "forecast": rows,
    }


def _latest(pattern: str) -> Path | None:
    hits = sorted((PROJECT_ROOT / "results").glob(pattern))
    return hits[-1] if hits else None


def findings() -> dict:
    cv_path = _latest("two_site_2*/cv_summary.csv")
    lag_path = _latest("lag_analysis_*/nb_lag_rate_ratios.csv")
    out: dict = {"models": [], "lags": [], "sources": {}}
    if cv_path is not None:
        cv = pd.read_csv(cv_path)
        keep = {"sarima": "SARIMA", "seasonal_naive": "Seasonal naive", "persistence": "Persistence",
                "xgboost[local]": "XGBoost", "random_forest[+idx+level]": "Random forest"}
        cv = cv[cv["model"].isin(keep)]
        out["models"] = [{"model": keep[r.model], "lead_months": int(r.lead_months),
                          "mae": round(float(r.mean_mae), 2),
                          "p_vs_seasonal_naive": round(float(r.p_vs_seasonal_naive), 3),
                          "pct_folds_beating_seasonal_naive": round(float(r.pct_folds_beating_seasonal_naive), 3)}
                         for r in cv.itertuples()]
        out["sources"]["models"] = str(cv_path.relative_to(PROJECT_ROOT))
    if lag_path is not None:
        lg = pd.read_csv(lag_path)
        out["lags"] = [{"variable": r.variable, "lag_months": int(r.lag_months),
                        "rate_ratio": round(float(r.rate_ratio_per_sd), 3),
                        "ci_low": round(float(r.ci_low), 3), "ci_high": round(float(r.ci_high), 3),
                        "p_value": round(float(r.p_value), 3), "p_corrected": round(float(r.p_bh), 3),
                        "sd_of_x": round(float(r.sd_of_x), 3)} for r in lg.itertuples()]
        out["sources"]["lags"] = str(lag_path.relative_to(PROJECT_ROOT))
    return out
