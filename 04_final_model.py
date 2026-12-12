# Step 4 - strict hold-out evaluation of the final model, overfitting checks, and live forecast.
import json
import time
import warnings
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config as C
from cholerawatch.backtest import split, outbreak_threshold
from cholerawatch.features import FEATURE_GROUPS
from cholerawatch.metrics import point_metrics, interval_metrics, outbreak_metrics, diebold_mariano
from cholerawatch.models import (PoissonGLM, GBM, ArimaFourier, Persistence, SeasonalNaive,
                                 estimate_nb_alpha, nb_interval, nb_exceed_prob)

warnings.filterwarnings("ignore")
OUT = C.RESULTS / "final"
OUT.mkdir(parents=True, exist_ok=True)
HOLD = pd.Timestamp(C.HOLDOUT_START)
INK, MUTED, BLUE, ORANGE, BAND = "#191919", "#666666", "#257de0", "#f47230", "#c9dff7"

base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])
feats_by_h = {h: pd.read_csv(C.PROCESSED / f"features_h{h}.csv", parse_dates=["origin", "target_date"])
              for h in C.HORIZONS}

# ----- candidate configurations
GRID = [dict(learning_rate=lr, max_leaf_nodes=ln, min_samples_leaf=ms, max_iter=250)
        for lr in (0.03, 0.08) for ln in (7, 15) for ms in (25, 60)]
CANDIDATES = {f"GLM(alpha={a})": (lambda a=a: PoissonGLM(alpha=a)) for a in (1e-4, 1e-2, 1e-1)}
for grp in ("AR", "FULL"):
    for i, p in enumerate(GRID):
        CANDIDATES[f"GBM-{grp}#{i}"] = (lambda grp=grp, p=p: GBM(grp, **p))

_arima_cache = {}


def arima_fit(end):
    if end not in _arima_cache:
        _arima_cache[end] = ArimaFourier().fit_series(base, end)
    return _arima_cache[end]


def oof(make, feats, years):
    # Out-of-fold predictions: each year predicted by a model trained on earlier targets.
    parts = []
    for Y in years:
        tr, va = split(feats, pd.Timestamp(Y, 1, 1), pd.Timestamp(Y + 1, 1, 1))
        parts.append(va.assign(mu=make().fit(tr).predict(va), year=Y))
    return pd.concat(parts)


def oof_arima(feats, h, years):
    parts = []
    for Y in years:
        tr, va = split(feats, pd.Timestamp(Y, 1, 1), pd.Timestamp(Y + 1, 1, 1))
        a = arima_fit(tr["target_date"].max())
        parts.append(va.assign(mu=a.forecast_origins(base, h).reindex(va["origin"]).to_numpy(), year=Y))
    return pd.concat(parts)


def score(df):
    return {"MAE": float((df.mu - df.y).abs().mean()),
            "PoissonDev": point_metrics(df.y, np.clip(df.mu, .05, None))["PoissonDev"]}


t0 = time.time()
summary, live, selection_log, test_preds, lc_rows, imp_rows = {}, [], [], [], [], []

for h in C.HORIZONS:
    feats = feats_by_h[h]
    # ----- 1. model selection on inner CV (targets <= 2018 only)
    cv = {name: oof(make, feats, C.TUNING_VALID_YEARS) for name, make in CANDIDATES.items()}
    cv["ARIMA"] = oof_arima(feats, h, C.TUNING_VALID_YEARS)
    cvs = {k: score(v) for k, v in cv.items()}
    best_glm = min((k for k in cvs if k.startswith("GLM")), key=lambda k: cvs[k]["PoissonDev"])
    best_gbm = min((k for k in cvs if k.startswith("GBM")), key=lambda k: cvs[k]["PoissonDev"])
    ens = cv[best_glm][["origin", "y"]].copy()
    ens["mu"] = (cv[best_glm]["mu"].to_numpy() + cv[best_gbm]["mu"].to_numpy() + cv["ARIMA"]["mu"].to_numpy()) / 3
    cvs["ENSEMBLE"] = score(ens)
    finalists = {best_glm: cvs[best_glm], best_gbm: cvs[best_gbm], "ARIMA": cvs["ARIMA"], "ENSEMBLE": cvs["ENSEMBLE"]}
    chosen = min(finalists, key=lambda k: finalists[k]["PoissonDev"])
    for k, v in sorted(cvs.items(), key=lambda kv: kv[1]["PoissonDev"]):
        selection_log.append({"h": h, "config": k, **v, "chosen": k == chosen})
    oof_final = ens if chosen == "ENSEMBLE" else cv[chosen]
    alpha = estimate_nb_alpha(oof_final["y"], oof_final["mu"])        # dispersion from inner-CV errors
    print(f"h={h}: best GLM {best_glm}, best GBM {best_gbm} -> chosen {chosen} (alpha={alpha:.3f}) "
          f"[{time.time() - t0:.0f}s]")

    # ----- 2. fit on all targets <= 2018 and freeze
    tr, te = split(feats, HOLD)
    m_glm, m_gbm = CANDIDATES[best_glm]().fit(tr), CANDIDATES[best_gbm]().fit(tr)
    m_ar = arima_fit(tr["target_date"].max())

    def predict(df, gl=m_glm, gb=m_gbm, ar=m_ar):
        parts = {"GLM": gl.predict(df), "GBM": gb.predict(df),
                 "ARIMA": ar.forecast_origins(base, h).reindex(df["origin"]).to_numpy()}
        if chosen == "ENSEMBLE":
            return np.clip(np.mean(list(parts.values()), axis=0), .05, None)
        key = "GLM" if chosen.startswith("GLM") else "GBM" if chosen.startswith("GBM") else "ARIMA"
        return np.clip(parts[key], .05, None)

    joblib.dump({"h": h, "chosen": chosen, "glm": m_glm, "gbm": m_gbm, "arima_params": m_ar.res.params,
                 "alpha": alpha, "glm_config": best_glm, "gbm_config": best_gbm}, C.MODELS_DIR / f"final_h{h}.joblib")

    # ----- 3. scores: train (in-sample), inner CV, test (frozen)
    mu_tr, mu_te = predict(tr), predict(te)
    thr_te = te["target_date"].dt.year.map(lambda Y: outbreak_threshold(base, Y)).to_numpy()
    sn_te = SeasonalNaive().predict(te)
    res = {"chosen_model": chosen, "glm_config": best_glm, "gbm_config": best_gbm, "nb_alpha": alpha,
           "train_insample": point_metrics(tr["y"], mu_tr),
           "inner_cv_2013_2018": point_metrics(oof_final["y"], np.clip(oof_final["mu"], .05, None)),
           "test_2019_2024": {**point_metrics(te["y"], mu_te, sn_te), **interval_metrics(te["y"], mu_te, alpha)}}
    ob, prob, event = outbreak_metrics(te["y"], mu_te, alpha, thr_te)
    res["test_outbreak"] = ob
    baselines = {"Persistence": Persistence().predict(te), "Seasonal naive": sn_te,
                 "Poisson GLM (default)": PoissonGLM().fit(tr).predict(te)}
    res["test_baselines"] = {}
    for bname, bmu in baselines.items():
        st, p = diebold_mariano(mu_te - te["y"].to_numpy(), bmu - te["y"].to_numpy(), h)
        res["test_baselines"][bname] = {**point_metrics(te["y"], np.clip(bmu, .05, None)), "DM_stat_final_vs_this": st,
                                        "DM_p": p}
    # transparency: frozen test score of every finalist (NOT used for selection)
    fin_mu = {"GLM": m_glm.predict(te), "GBM": m_gbm.predict(te),
              "ARIMA": m_ar.forecast_origins(base, h).reindex(te["origin"]).to_numpy()}
    fin_mu["ENSEMBLE"] = np.mean(list(fin_mu.values()), axis=0)
    res["finalists_frozen_test_not_used_for_selection"] = {
        k: {m: point_metrics(te["y"], np.clip(v, .05, None))[m] for m in ("MAE", "R2")} for k, v in fin_mu.items()}

    # 3b. deployment mode: configuration fixed from the <=2018 selection, parameters re-estimated every January
    from cholerawatch.backtest import calibration_split
    dep = []
    for Y in sorted(te["target_date"].dt.year.unique()):
        trY, teY = split(feats, pd.Timestamp(Y, 1, 1), pd.Timestamp(Y + 1, 1, 1))
        fitY, calY, cal_start = calibration_split(trY)
        cal_models = (CANDIDATES[best_glm]().fit(fitY), CANDIDATES[best_gbm]().fit(fitY),
                      arima_fit(cal_start - pd.Timedelta(weeks=h)))
        alphaY = estimate_nb_alpha(calY["y"], predict(calY, *cal_models))
        full_models = (CANDIDATES[best_glm]().fit(trY), CANDIDATES[best_gbm]().fit(trY),
                       arima_fit(trY["target_date"].max()))
        dep.append(teY.assign(mu=predict(teY, *full_models), alpha=alphaY,
                              thr=outbreak_threshold(base, Y)))
    dep = pd.concat(dep)
    obd, _, _ = outbreak_metrics(dep["y"], dep["mu"], dep["alpha"].to_numpy(), dep["thr"].to_numpy())
    st, p = diebold_mariano(dep["mu"] - dep["y"], dep["y0"] - dep["y"], h)
    res["test_2019_2024_annual_refit"] = {**point_metrics(dep["y"], dep["mu"], SeasonalNaive().predict(dep)),
                                          **interval_metrics(dep["y"], dep["mu"], dep["alpha"].to_numpy()),
                                          "outbreak": obd, "vs_persistence_DM_p": p, "DM_stat": st}
    summary[f"h{h}"] = res
    lo80, hi80 = nb_interval(mu_te, alpha, 0.8)
    lo90, hi90 = nb_interval(mu_te, alpha, 0.9)
    test_preds.append(pd.DataFrame({"h": h, "origin": te["origin"], "target_date": te["target_date"],
                                    "observed": te["y"], "forecast": mu_te, "lo80": lo80, "hi80": hi80,
                                    "lo90": lo90, "hi90": hi90, "threshold": thr_te,
                                    "p_above_normal": prob, "above_normal": event,
                                    "persistence": baselines["Persistence"]}))

    # ----- 4a. learning curve (same chosen configuration, frozen test 2019-2024)
    if h in (1, 4):
        for end_year in range(2002, 2019, 2):
            tr_lc = tr[tr["target_date"] < pd.Timestamp(end_year + 1, 1, 1)]
            gl, gb = CANDIDATES[best_glm]().fit(tr_lc), CANDIDATES[best_gbm]().fit(tr_lc)
            ar = arima_fit(tr_lc["target_date"].max())
            lc_rows.append({"h": h, "train_until": end_year, "n_train_weeks": len(tr_lc),
                            "MAE_train": float(np.abs(predict(tr_lc, gl, gb, ar) - tr_lc["y"]).mean()),
                            "MAE_test": float(np.abs(predict(te, gl, gb, ar) - te["y"]).mean()),
                            "R2_test": point_metrics(te["y"], predict(te, gl, gb, ar))["R2"]})

    # ----- 4b. permutation importance of feature groups (GBM component, test set)
    rng = np.random.default_rng(C.SEED)
    base_mae = float(np.abs(m_gbm.predict(te) - te["y"]).mean())
    groups = {"recent cases": ["y0", "y1", "y2", "y3", "ma4", "ma8", "ma13", "max4", "ewm2", "trend4_13"],
              "level & seasonality": ["level52", "sn1", "sn3", "sn2y", "clim_woy", "woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid"],
              "local weather": [c for c in FEATURE_GROUPS["FULL"] if c.startswith(("temp", "rain", "hum", "pressure"))],
              "river discharge": [c for c in FEATURE_GROUPS["FULL"] if c.startswith("q_")],
              "ENSO / IOD": [c for c in FEATURE_GROUPS["FULL"] if c.startswith(("nino", "oni", "dmi"))],
              "serotype": [c for c in FEATURE_GROUPS["FULL"] if c.startswith(("ogawa", "o139"))]}
    for gname, cols in groups.items():
        cols = [c for c in cols if c in m_gbm.cols]
        if not cols:
            continue
        deltas = []
        for _ in range(20):
            sh = te.copy()
            perm = rng.permutation(len(sh))
            sh[cols] = sh[cols].to_numpy()[perm]
            deltas.append(float(np.abs(m_gbm.predict(sh) - sh["y"]).mean()) - base_mae)
        imp_rows.append({"h": h, "gbm_config": best_gbm, "feature_group": gname,
                         "MAE_increase_mean": np.mean(deltas), "MAE_increase_sd": np.std(deltas)})

    # ----- 5. live forecast from the last observed week (refit on ALL data)
    tr_all, _ = split(feats, pd.Timestamp("2100-01-01"))
    gl, gb = CANDIDATES[best_glm]().fit(tr_all), CANDIDATES[best_gbm]().fit(tr_all)
    ar = arima_fit(base["week_start"].max())
    last = feats[feats["origin"] == base["week_start"].max()]
    mu_live = float(predict(last, gl, gb, ar)[0])
    thr_live = outbreak_threshold(base, base["week_start"].max().year + (1 if base["week_start"].max().month == 12 else 0))
    l80, u80 = nb_interval(np.array([mu_live]), alpha, 0.8)
    l90, u90 = nb_interval(np.array([mu_live]), alpha, 0.9)
    live.append({"origin_week": str(last["origin"].iat[0].date()), "horizon_weeks": h,
                 "target_week": str(last["target_date"].iat[0].date()), "model": chosen,
                 "expected_cases": round(mu_live, 2), "interval80": [int(l80[0]), int(u80[0])],
                 "interval90": [int(l90[0]), int(u90[0])], "above_normal_threshold": thr_live,
                 "p_above_normal": round(float(nb_exceed_prob(np.array([mu_live]), alpha, thr_live)[0]), 3)})

# ----- save
pred = pd.concat(test_preds, ignore_index=True)
pred.to_csv(OUT / "test_predictions_2019_2024.csv", index=False)
pd.DataFrame(selection_log).to_csv(OUT / "model_selection_inner_cv.csv", index=False)
pd.DataFrame(lc_rows).to_csv(OUT / "learning_curve.csv", index=False)
pd.DataFrame(imp_rows).to_csv(OUT / "feature_group_importance.csv", index=False)
json.dump(summary, open(OUT / "final_metrics.json", "w"), indent=2, default=float)
json.dump({"generated": pd.Timestamp.now().isoformat(timespec="seconds"),
           "note": "Counts are icddr,b Dhaka Hospital surveillance cases (2% systematic sample), not population totals.",
           "forecasts": live}, open(OUT / "live_forecast.json", "w"), indent=2)

# ----- figures
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED})
for h in (1, 4):
    d = pred[pred.h == h]
    fig, ax = plt.subplots(figsize=(11, 3.6))
    ax.fill_between(d.target_date, d.lo80, d.hi80, color=BAND, lw=0, label="80% interval")
    ax.plot(d.target_date, d.observed, color=INK, lw=1.2, label="Observed")
    ax.plot(d.target_date, d.forecast, color=BLUE, lw=2, label=f"Forecast ({h} wk ahead)")
    ax.set_ylabel("Cholera cases per week"); ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    ax.set_title(f"Frozen model, unseen test period 2019-2024: {h}-week-ahead forecasts", loc="left", color=INK)
    ax.legend(frameon=False, ncol=3, loc="upper left")
    fig.tight_layout(); fig.savefig(C.FIGURES / f"test_forecast_h{h}.png", dpi=150); plt.close(fig)

fig, ax = plt.subplots(figsize=(5.2, 5))
d = pred[pred.h == 1]
bins = np.linspace(0, 1, 11)
idx = np.digitize(d.p_above_normal, bins[1:-1])
rel = d.groupby(idx).agg(p=("p_above_normal", "mean"), f=("above_normal", "mean"), n=("above_normal", "size"))
ax.plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--", label="Perfect calibration")
ax.plot(rel.p, rel.f, color=BLUE, lw=2, marker="o", ms=8, label="Model (1 wk ahead)")
ax.set_xlabel("Forecast probability of an above-normal week"); ax.set_ylabel("Observed frequency")
ax.set_title("Reliability of outbreak probabilities, 2019-2024", loc="left", color=INK)
ax.legend(frameon=False); fig.tight_layout(); fig.savefig(C.FIGURES / "reliability_h1.png", dpi=150); plt.close(fig)

lc = pd.DataFrame(lc_rows)
fig, ax = plt.subplots(figsize=(6.5, 4))
for h, col in ((1, BLUE), (4, ORANGE)):
    s = lc[lc.h == h]
    ax.plot(s.n_train_weeks, s.MAE_test, color=col, lw=2, marker="o", ms=8, label=f"{h} wk ahead: test MAE")
    ax.plot(s.n_train_weeks, s.MAE_train, color=col, lw=2, ls=":", label=f"{h} wk ahead: training MAE")
ax.set_xlabel("Training weeks (1996 onward)"); ax.set_ylabel("MAE (cases per week)")
ax.set_title("Learning curve: test error vs amount of training data", loc="left", color=INK)
ax.grid(axis="y", color="#e5e5e5", lw=0.8); ax.legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(C.FIGURES / "learning_curve.png", dpi=150); plt.close(fig)

# ----- console report
print("\n----- FINAL MODEL: strict hold-out (tuned on <=2018, frozen, scored on 2019-01 .. 2024-07)")
hdr = f"{'horizon':>8} {'model':>10} {'trainMAE':>9} {'cvMAE':>7} {'testMAE':>8} {'testR2':>7} {'persistMAE':>10} {'DM p':>7} {'cov80':>6} {'cov90':>6} {'AUC':>6} {'BrierSS':>8}"
print(hdr)
for h in C.HORIZONS:
    r = summary[f"h{h}"]
    t, ob, pb = r["test_2019_2024"], r["test_outbreak"], r["test_baselines"]["Persistence"]
    print(f"{h:>6} wk {r['chosen_model'][:10]:>10} {r['train_insample']['MAE']:9.2f} {r['inner_cv_2013_2018']['MAE']:7.2f} "
          f"{t['MAE']:8.2f} {t['R2']:7.3f} {pb['MAE']:10.2f} {pb['DM_p']:7.3f} {t['Cov80']:6.2f} {t['Cov90']:6.2f} "
          f"{ob['ROC_AUC']:6.3f} {ob['Brier_skill']:8.3f}")
print("\nDeployment mode (same configuration, parameters re-estimated each January), 2019-2024:")
print(f"{'horizon':>8} {'testMAE':>8} {'testR2':>7} {'DM p vs persist':>16} {'cov80':>6} {'cov90':>6} {'AUC':>6} {'BrierSS':>8}")
for h in C.HORIZONS:
    d = summary[f"h{h}"]["test_2019_2024_annual_refit"]
    print(f"{h:>6} wk {d['MAE']:8.2f} {d['R2']:7.3f} {d['vs_persistence_DM_p']:16.3f} {d['Cov80']:6.2f} {d['Cov90']:6.2f} "
          f"{d['outbreak']['ROC_AUC']:6.3f} {d['outbreak']['Brier_skill']:8.3f}")
print("\nFrozen test MAE of every finalist (transparency only - selection used inner CV):")
for h in C.HORIZONS:
    f = summary[f"h{h}"]["finalists_frozen_test_not_used_for_selection"]
    print(f"  {h} wk: " + ", ".join(f"{k} {v['MAE']:.2f}" for k, v in f.items()))
r1 = summary["h1"]["test_outbreak"]
print(f"\nAbove-normal weeks (1 wk ahead, p>=0.5): accuracy {r1['Accuracy']:.1%} (always-'no' = {r1['Accuracy_always_no']:.1%}), "
      f"balanced accuracy {r1['Balanced_accuracy']:.1%}, sensitivity {r1['Sensitivity']:.1%}, "
      f"specificity {r1['Specificity']:.1%}, caught {r1['TP']} of {r1['n_events']} events.")
print("\nLive forecast from week starting", live[0]["origin_week"])
for f in live:
    print(f"  +{f['horizon_weeks']} wk ({f['target_week']}): {f['expected_cases']:.1f} cases, 80% [{f['interval80'][0]}-{f['interval80'][1]}], "
          f"P(above {f['above_normal_threshold']:.0f}) = {f['p_above_normal']:.2f}")
print(f"\nDone in {time.time() - t0:.0f}s. See {OUT} and {C.FIGURES}")
