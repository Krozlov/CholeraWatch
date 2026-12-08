"""
Climate–cholera lag analysis (RQ1/H1) on the monthly icddr,b series.

Part A — forecasting: does climate improve the BEST model (SARIMA)?
    SARIMAX with exogenous climate, on the same leak-free rolling-origin folds
    as run_two_site.py, paired Wilcoxon test vs plain SARIMA. Each exogenous
    column is lagged by >= the lead, so it is known when the forecast is made.

Part B — explanation: are climate variables associated with cases at lag k?
    Negative binomial regression, one lag at a time:
        log E[cases_t] = month-of-year + spline(time) + covid + beta * x_{t-k}
    with HAC (Newey–West, 3 lags) standard errors for residual autocorrelation.
    Reports rate ratios per 1 SD of x with 95% CI. Many lags are tested, so
    p-values are also Benjamini–Hochberg adjusted.

Usage:
    python scripts/analyze_lags.py --cases data/raw/icddrb_monthly_cholera.csv \
        --climate data/raw/climate_power_monthly.csv --indices data/raw/climate_indices_monthly.csv
"""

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

from src.config import PROJECT_ROOT  # noqa: E402
from src.models.baseline import sarima_origin_forecasts  # noqa: E402
from src.models.train import rolling_origin_splits, shift_target  # noqa: E402
from src.pipeline.two_site import TARGET_COL, build_two_site_panel, load_icddrb_monthly  # noqa: E402

LEADS = [1, 2, 3]
SPLIT_KWARGS = {"min_train_weeks": 60, "test_weeks": 3, "step_weeks": 3}


def exog_sets(panel: pd.DataFrame, lead: int) -> dict[str, pd.DataFrame]:
    """Exogenous designs for SARIMAX, every column lagged >= lead (z-scored)."""
    p = panel.set_index("date")
    def lag(col, k):
        x = p[col].shift(k)
        return (x - x.mean()) / x.std()
    sets = {
        "rain": pd.DataFrame({f"rain_l{k}": lag("precipitation_mm", k) for k in (lead, lead + 1)}),
        "enso_iod": pd.DataFrame({"nino_l": lag("nino34_anom", max(lead, 4)),
                                  "dmi_l": lag("dmi", max(lead, 4))}),
    }
    sets["rain+enso_iod"] = pd.concat([sets["rain"], sets["enso_iod"]], axis=1)
    return sets


def part_a(panel: pd.DataFrame) -> pd.DataFrame:
    from scipy.stats import wilcoxon

    series = panel.set_index("date")[TARGET_COL].asfreq("MS")
    rows = []
    for lead in LEADS:
        df = panel.copy()
        df["_origin"] = df["date"]
        dfl = shift_target(df, TARGET_COL, lead, group_col="site")
        splits = rolling_origin_splits(dfl, gap_weeks=lead, **SPLIT_KWARGS)
        designs = {"sarima": None, **{f"sarimax[{k}]": v for k, v in exog_sets(panel, lead).items()}}
        maes = {k: [] for k in designs}
        for train_df, test_df in splits:
            y = test_df[TARGET_COL].to_numpy()
            fit_end = train_df["_origin"].max()
            for name, X in designs.items():
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    p = sarima_origin_forecasts(series, fit_end, list(test_df["_origin"]), lead, exog=X)
                maes[name].append(float(np.mean(np.abs(y - p))))
        base = np.array(maes["sarima"])
        for name, m in maes.items():
            m = np.array(m)
            rows.append({"lead_months": lead, "model": name, "mean_mae": m.mean(), "std_mae": m.std(),
                         "pct_folds_better_than_sarima": np.mean(m < base) if name != "sarima" else np.nan,
                         "p_vs_sarima": float(wilcoxon(m, base).pvalue) if name != "sarima" else np.nan,
                         "n_folds": len(m)})
    return pd.DataFrame(rows)


def bh_adjust(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, float)
    order = np.argsort(p)
    ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(adj)
    out[order] = np.minimum(adj, 1)
    return out


def part_b(panel: pd.DataFrame) -> pd.DataFrame:
    import statsmodels.api as sm
    from patsy import dmatrix

    p = panel.sort_values("date").reset_index(drop=True).copy()
    p["t"] = np.arange(len(p))
    exposures = {"precipitation_mm": range(0, 4), "temp_c": range(0, 4), "rh_pct": range(0, 4),
                 "nino34_anom": range(0, 8), "dmi": range(0, 8)}
    # nino/dmi need values before 2000: the panel carries lag columns built from 1998 on
    base_X = dmatrix("C(month) + cr(t, df=4) + covid_period", p, return_type="dataframe")
    rows = []
    for var, lags in exposures.items():
        for k in lags:
            if var in ("nino34_anom", "dmi"):
                x = p[f"{var}_lag_{k}"] if k > 0 else p[var]
            else:
                x = p[var].shift(k)
            sd = x.std()
            X = base_X.copy()
            X["x"] = (x - x.mean()) / sd
            ok = X.notna().all(axis=1)
            mod = sm.NegativeBinomial(p.loc[ok, TARGET_COL], X[ok])
            m, method = None, None
            for method in ("newton", "bfgs", "nm"):     # fall back if the Hessian is singular
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    try:
                        cand = mod.fit(method=method, disp=False, maxiter=2000,
                                       cov_type="HAC", cov_kwds={"maxlags": 3})
                    except Exception:
                        continue
                if np.isfinite(cand.bse["x"]):
                    m = cand
                    break
            if m is None:
                raise RuntimeError(f"NB fit failed for {var} lag {k}")
            b, se = m.params["x"], m.bse["x"]
            rows.append({"variable": var, "lag_months": k, "sd_of_x": sd,
                         "rate_ratio_per_sd": np.exp(b), "ci_low": np.exp(b - 1.96 * se),
                         "ci_high": np.exp(b + 1.96 * se), "p_value": float(m.pvalues["x"]),
                         "n": int(ok.sum()), "aic": m.aic, "fit_method": method})
    out = pd.DataFrame(rows)
    out["p_bh"] = bh_adjust(out["p_value"].to_numpy())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--climate", type=Path, required=True)
    ap.add_argument("--indices", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "results")
    a = ap.parse_args()

    idx = pd.read_csv(a.indices)
    panel = build_two_site_panel(load_icddrb_monthly(a.cases), pd.read_csv(a.climate), indices=idx)
    panel = panel.merge(idx, on=["year", "month"], how="left")   # unlagged index values too

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = a.out / f"lag_analysis_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    b = part_b(panel)
    b.to_csv(out / "nb_lag_rate_ratios.csv", index=False)
    a_res = part_a(panel)
    a_res.to_csv(out / "sarimax_vs_sarima.csv", index=False)
    (out / "meta.json").write_text(json.dumps({
        "created_utc": stamp, "n_months": int(len(panel)),
        "nb_model": "NB2; month dummies + natural cubic spline(time, df=4) + covid; HAC(3) SEs; one exposure-lag per model; BH-adjusted",
        "sarimax": "SARIMAX(1,0,1)(1,0,1)12 on log1p counts; exog z-scored, lagged >= lead; same folds as run_two_site.py"},
        indent=2))

    pd.set_option("display.width", 200)
    print("=== Part B: negative binomial lag associations (rate ratio per 1 SD) ===")
    print(b.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\n=== Part A: SARIMAX vs SARIMA (MAE, cases/month) ===")
    print(a_res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nResults → {out}")


if __name__ == "__main__":
    main()
