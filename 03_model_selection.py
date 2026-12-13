# Step 3 - model selection: rolling-origin comparison of all candidates on 2011-2018 (re-fitted every year), best one per horizon goes to the final test.
import argparse
import json
import time
import warnings
import numpy as np
import pandas as pd
from scipy import stats

import config as C
from cholerawatch.backtest import outbreak_threshold
from cholerawatch.candidates import (CANDIDATES, BASELINES, GBM_GROUPS, GLM_NAME, ARIMA_NAME, ENSEMBLE_NAME,
                                     gbm_group, describe)
from cholerawatch.metrics import point_metrics, interval_metrics, outbreak_metrics, diebold_mariano
from cholerawatch.models import estimate_nb_alpha
from cholerawatch.parallel import run_jobs, selection_jobs

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(description="Model selection on 2011-2018 (rolling origin).")
ap.add_argument("--workers", type=int, default=0, help="run the model fits on this many Ray workers (0 = here, one by one)")
ap.add_argument("--ray-address", default=None, help="join an existing Ray cluster, e.g. 'auto'")
args = ap.parse_args()

OUT = C.RESULTS / "selection"
OUT.mkdir(parents=True, exist_ok=True)
YEARS = C.VALID_YEARS
base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])


def score(y, mu):
    pm = point_metrics(y, np.clip(mu, .05, None))
    return {"MAE": pm["MAE"], "PoissonDev": pm["PoissonDev"], "R2": pm["R2"]}


t0 = time.time()
mode = f"{args.workers} Ray workers" if args.workers else f"Ray cluster {args.ray_address}" if args.ray_address else "one process"

# ----- 1. every candidate forecasts each year 2011-2018 from a model trained on earlier weeks only.
# Each (horizon, year, candidate) is an independent job, so they can run in parallel.
fit_jobs, arima_jobs, info = selection_jobs(C.HORIZONS, YEARS)
for (h, Y), I in info.items():
    I["thr"] = outbreak_threshold(base, Y)
results = run_jobs(fit_jobs + arima_jobs, workers=args.workers, address=args.ray_address)
fit_out = {j[1:4]: r for j, r in zip(fit_jobs, results)}
arima_out = {pd.Timestamp(j[1]): r for j, r in zip(arima_jobs, results[len(fit_jobs):])}
print(f"{len(fit_jobs) + len(arima_jobs)} model fits done on {mode} ({time.time() - t0:.0f}s)")

rep_frames, scores, chosen_info, state = [], [], {}, {}
for h in C.HORIZONS:
    va_all = pd.concat([info[h, Y]["va"].assign(year=Y) for Y in YEARS])
    y = va_all["y"].to_numpy()
    mu = {name: np.concatenate([fit_out[h, Y, name] for Y in YEARS]) for name in {**BASELINES, **CANDIDATES}}
    mu["ARIMA"] = np.concatenate([arima_out[info[h, Y]["end_va"]][h].reindex(info[h, Y]["va"]["origin"]).to_numpy()
                                  for Y in YEARS])

    # ----- 2. score and pick (Poisson deviance, lower is better)
    sc = {k: score(y, v) for k, v in mu.items()}
    best_glm = min((k for k in sc if k.startswith("GLM")), key=lambda k: sc[k]["PoissonDev"])
    best_gbm = {g: min((k for k in sc if k.startswith("GBM") and gbm_group(k) == g), key=lambda k: sc[k]["PoissonDev"])
                for g in GBM_GROUPS}
    best_gbm_all = min(best_gbm.values(), key=lambda k: sc[k]["PoissonDev"])
    mu["ENSEMBLE"] = (mu[best_glm] + mu[best_gbm_all] + mu["ARIMA"]) / 3
    sc["ENSEMBLE"] = score(y, mu["ENSEMBLE"])
    pickable = [k for k in sc if k not in BASELINES]
    chosen = min(pickable, key=lambda k: sc[k]["PoissonDev"])
    for k, v in sorted(sc.items(), key=lambda kv: kv[1]["PoissonDev"]):
        fam = ("Baseline" if k in BASELINES else "Poisson GLM" if k.startswith("GLM") else
               f"Gradient boosting ({gbm_group(k)})" if k.startswith("GBM") else ARIMA_NAME if k == "ARIMA" else ENSEMBLE_NAME)
        scores.append({"h": h, "config": k, "family": fam, "description": describe(k), **v, "chosen": k == chosen})
    reps = {**{b: b for b in BASELINES}, GLM_NAME: best_glm,
            **{f"Gradient boosting ({g})": best_gbm[g] for g in GBM_GROUPS}, ARIMA_NAME: "ARIMA", ENSEMBLE_NAME: "ENSEMBLE"}
    members = (best_glm, best_gbm_all, "ARIMA")
    state[h] = dict(va_all=va_all, y=y, mu=mu, sc=sc, chosen=chosen, reps=reps, members=members,
                    best_glm=best_glm, best_gbm_all=best_gbm_all)
    print(f"h={h}: best GLM {best_glm}, best boosting {best_gbm_all} -> chosen {chosen}")

# ----- 3. predictive dispersion per year from the last 2 training years, for intervals and outbreak probabilities
cal_jobs = sorted({("fit", h, Y, k, "cal") for h in C.HORIZONS for Y in YEARS
                   for k in set(state[h]["reps"].values()) | set(state[h]["members"]) if k not in ("ARIMA", "ENSEMBLE")})
cal_out = {j[1:4]: r for j, r in zip(cal_jobs, run_jobs(cal_jobs, workers=args.workers, address=args.ray_address))}
for h in C.HORIZONS:
    S = state[h]
    for Y in YEARS:
        I = info[h, Y]
        cal_mu = {k: cal_out[h, Y, k] for k in set(S["reps"].values()) | set(S["members"]) if k not in ("ARIMA", "ENSEMBLE")}
        cal_mu["ARIMA"] = arima_out[I["end_cal"]][h].reindex(I["cal_rows"]["origin"]).to_numpy()
        cal_mu["ENSEMBLE"] = np.mean([cal_mu[m] for m in S["members"]], axis=0)
        sel = (S["va_all"]["year"] == Y).to_numpy()
        for disp, k in S["reps"].items():
            rep_frames.append(pd.DataFrame({"model": disp, "config": k, "h": h, "year": Y,
                                            "origin": I["va"]["origin"].to_numpy(), "target_date": I["va"]["target_date"].to_numpy(),
                                            "y": I["va"]["y"].to_numpy(), "mu": np.clip(S["mu"][k][sel], .05, None),
                                            "alpha": estimate_nb_alpha(I["cal_rows"]["y"], cal_mu[k]), "threshold": I["thr"]}))
    chosen = S["chosen"]
    chosen_info[f"h{h}"] = {"chosen": chosen, "chosen_description": describe(chosen), "glm_config": S["best_glm"],
                            "gbm_config": S["best_gbm_all"], "ensemble_members": list(S["members"]),
                            "alpha_validation": estimate_nb_alpha(S["y"], np.clip(S["mu"][chosen], .05, None)),
                            "validation_2011_2018": S["sc"][chosen]}
print(f"Dispersion fits done ({time.time() - t0:.0f}s)")

pred = pd.concat(rep_frames, ignore_index=True)
pred.to_csv(OUT / "validation_predictions.csv", index=False)
pd.DataFrame(scores).to_csv(OUT / "selection_scores.csv", index=False)
json.dump(chosen_info, open(OUT / "chosen_models.json", "w"), indent=2, default=float)

# ----- metrics of the best setting of each model type, 2011-2018
rows = []
for (model, h), g in pred.groupby(["model", "h"], sort=False):
    sn = pred[(pred.model == "Seasonal naive") & (pred.h == h)].set_index("origin")["mu"].reindex(g["origin"])
    r = {"model": model, "h": h, "config": g["config"].iat[0], "n_weeks": len(g)}
    r.update(point_metrics(g["y"], g["mu"], sn.to_numpy()))
    r.update(interval_metrics(g["y"], g["mu"], g["alpha"].to_numpy()))
    ob, _, _ = outbreak_metrics(g["y"], g["mu"], g["alpha"].to_numpy(), g["threshold"].to_numpy())
    r.update({f"outbreak_{k}": v for k, v in ob.items() if k in
              ("ROC_AUC", "PR_AUC", "Brier_skill", "Accuracy", "Accuracy_always_no",
               "Balanced_accuracy", "Sensitivity", "Specificity", "Precision", "n_events")})
    r["chosen"] = g["config"].iat[0] == chosen_info[f"h{h}"]["chosen"]
    rows.append(r)
overall = pd.DataFrame(rows).sort_values(["h", "MAE"])
overall.to_csv(OUT / "metrics_overall.csv", index=False)
byyear = pred.assign(ae=(pred.mu - pred.y).abs()).groupby(["model", "h", "year"])["ae"].mean().unstack("year")
byyear.round(3).to_csv(OUT / "metrics_by_year.csv")

# ----- significance against the baselines (Diebold-Mariano on weeks, Wilcoxon on years)
sig = []
for h in C.HORIZONS:
    ph = pred[pred.h == h]
    ref = {m: ph[ph.model == m].set_index("origin").sort_index() for m in ph.model.unique()}
    for model, g in ref.items():
        for comp in ("Seasonal naive", "Persistence", ARIMA_NAME):
            if comp == model:
                continue
            c = ref[comp].reindex(g.index)
            stat, p = diebold_mariano(g["mu"] - g["y"], c["mu"] - c["y"], h)
            ya, yc = byyear.loc[(model, h)].dropna(), byyear.loc[(comp, h)].dropna()
            sig.append({"model": model, "h": h, "vs": comp, "MAE": (g["mu"] - g["y"]).abs().mean(),
                        "MAE_vs": (c["mu"] - c["y"]).abs().mean(), "DM_stat": stat, "DM_p": p,
                        "years_won": f"{int((ya < yc).sum())}/{len(ya)}",
                        "Wilcoxon_years_p": stats.wilcoxon(ya, yc).pvalue if len(ya) > 5 else np.nan})
pd.DataFrame(sig).to_csv(OUT / "significance.csv", index=False)

# ----- value of climate and river data (best gradient boosting of each input set vs past cases only)
cv = []
for h in C.HORIZONS:
    ph = pred[pred.h == h]
    a = ph[ph.model == "Gradient boosting (AR)"].set_index("origin").sort_index()
    for grp in ("AR+weather", "AR+hydro", "FULL"):
        b = ph[ph.model == f"Gradient boosting ({grp})"].set_index("origin").reindex(a.index)
        stat, p = diebold_mariano(b["mu"] - b["y"], a["mu"] - a["y"], h)
        cv.append({"h": h, "added": grp.replace("AR+", "").replace("FULL", "weather+hydro+ENSO/IOD+serotype"),
                   "MAE_AR_only": (a.mu - a.y).abs().mean(), "MAE_with": (b.mu - b.y).abs().mean(),
                   "change_%": 100 * ((b.mu - b.y).abs().mean() / (a.mu - a.y).abs().mean() - 1), "DM_p": p})
pd.DataFrame(cv).to_csv(OUT / "climate_value.csv", index=False)

# ----- console summary
pd.set_option("display.width", 200, "display.max_columns", 30)
sigp = pd.DataFrame(sig).query("vs == 'Persistence'").set_index(["model", "h"])["DM_p"]
cols = ["model", "MAE", "R2", "Cov80", "outbreak_ROC_AUC", "DM_p_vs_persistence"]
for h in C.HORIZONS:
    o = overall[overall.h == h].copy()
    o["DM_p_vs_persistence"] = [sigp.get((m, h), np.nan) for m in o.model]
    print(f"\n----- {h} week(s) ahead, validation weeks 2011-2018 (n={o.n_weeks.iat[0]}), best setting of each model")
    print(o[cols].round(3).to_string(index=False))
    c = chosen_info[f"h{h}"]
    print(f"Chosen: {c['chosen_description']} (Poisson deviance {c['validation_2011_2018']['PoissonDev']:.3f})")
print("\nValue of climate and river data (best gradient boosting of each input set vs past cases only):")
print(pd.DataFrame(cv).round(3).to_string(index=False))
print(f"\nTotal time {time.time() - t0:.0f}s on {mode}. Results in {OUT}")
