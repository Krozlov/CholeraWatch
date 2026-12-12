# Step 3 - rolling-origin benchmark (re-fitted every year, 2011-2024) of all models at 1, 2, 4 and 8 weeks ahead.
import sys
import time
import numpy as np
import pandas as pd
from scipy import stats

import config as C
from cholerawatch.backtest import run_year
from cholerawatch.metrics import point_metrics, interval_metrics, outbreak_metrics, diebold_mariano

OUT = C.RESULTS / "benchmark"
OUT.mkdir(parents=True, exist_ok=True)

base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])
t0 = time.time()
if "--reuse" in sys.argv and (OUT / "predictions.csv").exists():
    pred = pd.read_csv(OUT / "predictions.csv", parse_dates=["origin", "target_date"])
    print("Re-using saved predictions (metrics only).")
else:
    frames = []
    for h in C.HORIZONS:
        feats = pd.read_csv(C.PROCESSED / f"features_h{h}.csv", parse_dates=["origin", "target_date"])
        for year in C.BENCHMARK_TEST_YEARS:
            frames += run_year(base, feats, h, year)
        print(f"h={h}: done ({time.time() - t0:.0f}s)")
    pred = pd.concat(frames, ignore_index=True)
    pred.to_csv(OUT / "predictions.csv", index=False)

# ----- overall metrics
rows = []
for (model, h), g in pred.groupby(["model", "h"], sort=False):
    sn = pred[(pred.model == "Seasonal naive") & (pred.h == h)].set_index("origin")["mu"].reindex(g["origin"])
    r = {"model": model, "h": h, "n_weeks": len(g)}
    r.update(point_metrics(g["y"], g["mu"], sn.to_numpy()))
    r.update(interval_metrics(g["y"], g["mu"], g["alpha"].to_numpy()))
    ob, _, _ = outbreak_metrics(g["y"], g["mu"], g["alpha"].to_numpy(), g["threshold"].to_numpy())
    r.update({f"outbreak_{k}": v for k, v in ob.items() if k in
              ("ROC_AUC", "PR_AUC", "Brier_skill", "Accuracy", "Accuracy_always_no",
               "Balanced_accuracy", "Sensitivity", "Specificity", "Precision", "n_events")})
    rows.append(r)
overall = pd.DataFrame(rows).sort_values(["h", "MAE"])
overall.to_csv(OUT / "metrics_overall.csv", index=False)

byyear = pred.assign(ae=(pred.mu - pred.y).abs()).groupby(["model", "h", "year"])["ae"].mean().unstack("year")
byyear.round(3).to_csv(OUT / "metrics_by_year.csv")

# ----- significance
sig = []
for h in C.HORIZONS:
    ph = pred[pred.h == h]
    ref = {m: ph[ph.model == m].set_index("origin").sort_index() for m in ph.model.unique()}
    for model, g in ref.items():
        for comp in ("Seasonal naive", "Persistence", "ARIMA(1,1,1) + Fourier"):
            if comp == model:
                continue
            c = ref[comp].reindex(g.index)
            stat, p = diebold_mariano(g["mu"] - g["y"], c["mu"] - c["y"], h)
            ya = byyear.loc[(model, h)].dropna(); yc = byyear.loc[(comp, h)].dropna()
            wins = int((ya < yc).sum())
            w_p = stats.wilcoxon(ya, yc).pvalue if len(ya) > 5 else np.nan
            sig.append({"model": model, "h": h, "vs": comp,
                        "MAE": (g["mu"] - g["y"]).abs().mean(), "MAE_vs": (c["mu"] - c["y"]).abs().mean(),
                        "DM_stat": stat, "DM_p": p, "years_won": f"{wins}/{len(ya)}", "Wilcoxon_years_p": w_p})
sig = pd.DataFrame(sig)
sig.to_csv(OUT / "significance.csv", index=False)

# ----- value of climate / hydrology (H1)
cv = []
for h in C.HORIZONS:
    ph = pred[pred.h == h]
    a = ph[ph.model == "Gradient boosting (AR)"].set_index("origin").sort_index()
    for grp in ("AR+weather", "AR+hydro", "FULL"):
        b = ph[ph.model == f"Gradient boosting ({grp})"].set_index("origin").reindex(a.index)
        stat, p = diebold_mariano(b["mu"] - b["y"], a["mu"] - a["y"], h)
        cv.append({"h": h, "added": grp.replace("AR+", "").replace("FULL", "weather+hydro+ENSO/IOD+serotype"),
                   "MAE_AR_only": (a.mu - a.y).abs().mean(), "MAE_with": (b.mu - b.y).abs().mean(),
                   "change_%": 100 * ((b.mu - b.y).abs().mean() / (a.mu - a.y).abs().mean() - 1),
                   "DM_p": p})
pd.DataFrame(cv).to_csv(OUT / "climate_value.csv", index=False)

# ----- console summary
pd.set_option("display.width", 200, "display.max_columns", 30)
cols = ["model", "MAE", "RMSE", "R2", "MASE_vs_SN", "Cov80", "Cov90", "CRPS", "outbreak_ROC_AUC", "outbreak_Brier_skill"]
for h in C.HORIZONS:
    print(f"\n----- {h} week(s) ahead, test weeks 2011-2024 (n={overall[overall.h == h].n_weeks.iat[0]})")
    print(overall[overall.h == h][cols].round(3).to_string(index=False))
print("\nValue of exogenous data (gradient boosting, vs autoregressive-only):")
print(pd.DataFrame(cv).round(3).to_string(index=False))
print(f"\nTotal time {time.time() - t0:.0f}s. Results in {OUT}")
