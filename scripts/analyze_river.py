"""
Does river flow help explain or forecast cholera at icddr,b Dhaka?

Same two tests as analyze_lags.py (which found that rain, ENSO and IOD did not help):

Part A — forecasting: SARIMAX with lagged river flow vs plain SARIMA, on the same
    leak-free rolling-origin folds (60-month minimum training, 3-month test windows,
    gap = lead), paired Wilcoxon test on fold MAEs. River flow enters as its monthly
    anomaly (log flow minus that calendar month's mean), because SARIMA already
    models the seasonal cycle; every column is lagged by >= the lead, so it is
    known when the forecast is made.

Part B — explanation: negative binomial regression, one station and lag at a time:
        log E[cases_t] = month-of-year + spline(time) + covid + beta * anomaly_{t-k}
    HAC(3) standard errors, rate ratio per 1 SD, Benjamini–Hochberg adjusted p.

Input: data/live/river_discharge_monthly.csv from src.pipeline.ingest_glofas
(station, year, month, discharge_m3s), 2000–2021 needed.

Usage:
    python scripts/analyze_river.py
    python scripts/analyze_river.py --river data/live/river_discharge_monthly.csv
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
sys.path.insert(0, str(ROOT / "scripts"))

from analyze_lags import LEADS, SPLIT_KWARGS, bh_adjust  # noqa: E402
from src.config import PROJECT_ROOT  # noqa: E402
from src.pipeline.two_site import TARGET_COL, build_two_site_panel, load_icddrb_monthly  # noqa: E402

SHORT = {"Brahmaputra at Bahadurabad": "brahmaputra", "Ganges at Hardinge Bridge": "ganges"}


def river_anomalies(river: pd.DataFrame) -> pd.DataFrame:
    """Wide table (year, month, <station>_flow, <station>_anom): anomaly = log flow minus the calendar-month mean."""
    r = river.copy()
    r["key"] = r["station"].map(SHORT).fillna(r["station"].str.lower().str.replace(r"\W+", "_", regex=True))
    r["logq"] = np.log(r["discharge_m3s"].clip(lower=1))
    r["anom"] = r["logq"] - r.groupby(["key", "month"])["logq"].transform("mean")
    flow = r.pivot_table(index=["year", "month"], columns="key", values="discharge_m3s")
    anom = r.pivot_table(index=["year", "month"], columns="key", values="anom")
    flow.columns = [f"{c}_flow" for c in flow.columns]
    anom.columns = [f"{c}_anom" for c in anom.columns]
    return flow.join(anom).reset_index()


def stations(panel: pd.DataFrame) -> list[str]:
    return sorted(c[:-5] for c in panel.columns if c.endswith("_anom"))


def exog_sets(panel: pd.DataFrame, lead: int) -> dict[str, pd.DataFrame]:
    p = panel.set_index("date")

    def lag(col, k):
        x = p[col].shift(k)
        return (x - x.mean()) / x.std()
    sets = {s: pd.DataFrame({f"{s}_l{k}": lag(f"{s}_anom", k) for k in (lead, lead + 1)}) for s in stations(panel)}
    if len(sets) > 1:
        sets["both"] = pd.concat(list(sets.values()), axis=1)
    return sets


def part_a(panel: pd.DataFrame) -> pd.DataFrame:
    from scipy.stats import wilcoxon

    from src.models.baseline import sarima_origin_forecasts
    from src.models.train import rolling_origin_splits, shift_target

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


def part_b(panel: pd.DataFrame, lags=range(0, 4)) -> pd.DataFrame:
    import statsmodels.api as sm
    from patsy import dmatrix

    p = panel.sort_values("date").reset_index(drop=True).copy()
    p["t"] = np.arange(len(p))
    base_X = dmatrix("C(month) + cr(t, df=4) + covid_period", p, return_type="dataframe")
    rows = []
    for s in stations(p):
        for k in lags:
            x = p[f"{s}_anom"].shift(k)
            sd = x.std()
            X = base_X.copy()
            X["x"] = (x - x.mean()) / sd
            ok = X.notna().all(axis=1)
            mod = sm.NegativeBinomial(p.loc[ok, TARGET_COL], X[ok])
            m = None
            for method in ("newton", "bfgs", "nm"):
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
                raise RuntimeError(f"NB fit failed for {s} lag {k}")
            b, se = m.params["x"], m.bse["x"]
            rows.append({"station": s, "lag_months": k, "sd_of_log_anomaly": sd,
                         "rate_ratio_per_sd": np.exp(b), "ci_low": np.exp(b - 1.96 * se),
                         "ci_high": np.exp(b + 1.96 * se), "p_value": float(m.pvalues["x"]),
                         "n": int(ok.sum()), "fit_method": method})
    out = pd.DataFrame(rows)
    out["p_bh"] = bh_adjust(out["p_value"].to_numpy())
    return out


def build_panel(cases_path: Path, river_path: Path) -> pd.DataFrame:
    river = pd.read_csv(river_path)
    panel = build_two_site_panel(load_icddrb_monthly(cases_path))
    panel = panel.merge(river_anomalies(river), on=["year", "month"], how="left")
    missing = panel[[c for c in panel.columns if c.endswith("_anom")]].isna().any(axis=1)
    if missing.any():
        raise SystemExit(f"River data missing for {int(missing.sum())} of {len(panel)} months "
                         f"(first: {panel.loc[missing, 'date'].min():%Y-%m}). Download 2000–2021 first: "
                         "python -m src.pipeline.ingest_glofas --start 2000")
    return panel


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--cases", type=Path, default=PROJECT_ROOT / "data/raw/icddrb_monthly_cholera.csv")
    ap.add_argument("--river", type=Path, default=PROJECT_ROOT / "data/live/river_discharge_monthly.csv")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "results")
    a = ap.parse_args()
    if not a.river.exists():
        raise SystemExit(f"{a.river} not found. Run: python -m src.pipeline.ingest_glofas (needs CDS_API_KEY in .env)")

    panel = build_panel(a.cases, a.river)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = a.out / f"river_analysis_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    b = part_b(panel)
    b.to_csv(out / "nb_river_rate_ratios.csv", index=False)
    print("=== Part B: river-flow anomaly vs cases (rate ratio per 1 SD) ===", flush=True)
    print(b.to_string(index=False, float_format=lambda v: f"{v:.3f}"), flush=True)
    print("\nPart A runs SARIMAX on every fold (a few minutes)...", flush=True)
    a_res = part_a(panel)
    a_res.to_csv(out / "sarimax_river_vs_sarima.csv", index=False)
    (out / "meta.json").write_text(json.dumps({
        "created_utc": stamp, "n_months": int(len(panel)), "stations": stations(panel),
        "river_source": "Copernicus GloFAS v4 historical reanalysis (cems-glofas-historical), monthly mean of daily discharge",
        "exposure": "log discharge minus the station's calendar-month mean (2000–2021)",
        "nb_model": "NB2; month dummies + natural cubic spline(time, df=4) + covid; HAC(3) SEs; one station-lag per model; BH-adjusted",
        "sarimax": "SARIMAX(1,0,1)(1,0,1)12 on log1p counts; river anomaly z-scored, lags lead and lead+1; same folds as analyze_lags.py"},
        indent=2))
    print("\n=== Part A: SARIMAX with river flow vs SARIMA (MAE, cases/month) ===")
    print(a_res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nResults → {out}")


if __name__ == "__main__":
    main()
