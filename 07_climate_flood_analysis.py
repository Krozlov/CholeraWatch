# Step 7 - do weather and flooding matter for cholera in Dhaka?
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import statsmodels.api as sm
from patsy import dmatrix
from statsmodels.stats.multitest import multipletests
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

import config as C
from cholerawatch.backtest import outbreak_threshold
from cholerawatch.features import make_features

warnings.filterwarnings("ignore")
OUT = C.RESULTS / "climate_flood"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(C.SEED)
INK, MUTED, BLUE, ORANGE = "#191919", "#666666", "#257de0", "#f47230"

base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])
idx = pd.read_csv(C.INTERIM / "climate_indices_monthly.csv", parse_dates=["month"])
woy = base["week_start"].dt.isocalendar().week.astype(int).clip(upper=52).to_numpy()

# ----- Part A: association
d = base.copy()
d["woy"] = woy
d["nino34"] = d["week_start"].dt.to_period("M").map(idx.assign(p=idx.month.dt.to_period("M")).set_index("p")["nino34"])
d["log_q"] = np.log(d[["q_brahmaputra", "q_ganges", "q_meghna"]].sum(axis=1, min_count=3))
# discharge anomaly vs. the same week of the year (season removed), flood = top 10% of anomalies
d["q_anom"] = d["log_q"] - d.groupby("woy")["log_q"].transform("mean")
d["flood_week"] = (d["q_anom"] > d["q_anom"].quantile(0.90)).astype(float).where(d["q_anom"].notna())
d["heavy_rain_week"] = (d["rain"] > d["rain"].quantile(0.95)).astype(float)
d["rain4"] = d["rain"].rolling(4).sum()

EXPOSURES = {  # name: (column, per-SD?, lags)
    "Rainfall (weekly)": ("rain", True, range(0, 9)),
    "Rainfall (4-week total)": ("rain4", True, range(0, 9)),
    "Heavy-rain week (top 5%)": ("heavy_rain_week", False, range(0, 9)),
    "Temperature": ("temp_mean", True, range(0, 9)),
    "Humidity": ("humidity", True, range(0, 9)),
    "River discharge anomaly": ("q_anom", True, range(0, 9)),
    "Flood week (top 10% discharge anomaly)": ("flood_week", False, range(0, 9)),
    "ENSO (Nino 3.4)": ("nino34", True, range(0, 27, 2)),
}

t = np.arange(len(d))
doy = d["week_start"].dt.dayofyear.to_numpy()
four = np.column_stack([f(2 * np.pi * k * doy / 365.25) for k in (1, 2, 3) for f in (np.sin, np.cos)])
spline = np.asarray(dmatrix("bs(t, df=14, include_intercept=False) - 1", {"t": t}))
covid = d["week_start"].between("2020-04-01", "2021-12-31").astype(float).to_numpy()
ar1 = np.log1p(d["cases"].shift(1)).to_numpy()
y = d["cases"].to_numpy(float)
sample = (d["week_start"] >= "1997-03-01").to_numpy()        # same sample for every exposure (GloFAS + lags)

Xc = np.column_stack([np.ones(len(d)), four, spline, covid, ar1])
ok0 = sample & ~np.isnan(ar1)
nb_alpha = sm.NegativeBinomial(y[ok0], Xc[ok0]).fit(disp=0).params[-1]

rows = []
for name, (col, per_sd, lags) in EXPOSURES.items():
    x = d[col].to_numpy(float)
    sd = np.nanstd(x[sample]) if per_sd else 1.0
    for k in lags:
        xk = pd.Series(x).shift(k).to_numpy() / sd
        ok = ok0 & ~np.isnan(xk)
        X = np.column_stack([Xc[ok], xk[ok]])
        fit = sm.GLM(y[ok], X, family=sm.families.NegativeBinomial(alpha=nb_alpha)).fit(cov_type="HAC", cov_kwds={"maxlags": 4})
        b, se = fit.params[-1], fit.bse[-1]
        rows.append({"exposure": name, "lag_weeks": k, "unit": f"per SD ({sd:.3g})" if per_sd else "yes vs no",
                     "rate_ratio": np.exp(b), "ci_low": np.exp(b - 1.96 * se), "ci_high": np.exp(b + 1.96 * se),
                     "p": fit.pvalues[-1], "n_weeks": int(ok.sum())})
assoc = pd.DataFrame(rows)
assoc["p_BH"] = multipletests(assoc["p"], method="fdr_bh")[1]
assoc.to_csv(OUT / "associations_weekly.csv", index=False)

fig, axes = plt.subplots(2, 4, figsize=(14, 6.2), sharey=False)
for ax, (name, g) in zip(axes.ravel(), assoc.groupby("exposure", sort=False)):
    sig = g["p_BH"] < 0.05
    ax.axhline(1, color=MUTED, lw=1)
    ax.errorbar(g["lag_weeks"], g["rate_ratio"], yerr=[g["rate_ratio"] - g["ci_low"], g["ci_high"] - g["rate_ratio"]],
                fmt="none", ecolor=BLUE, elinewidth=1.5, alpha=0.6)
    ax.plot(g["lag_weeks"][~sig], g["rate_ratio"][~sig], "o", color=BLUE, ms=6)
    ax.plot(g["lag_weeks"][sig], g["rate_ratio"][sig], "o", color=ORANGE, ms=8)
    ax.set_title(name, fontsize=9, loc="left", color=INK)
    ax.set_xlabel("lag (weeks)", fontsize=8); ax.tick_params(labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
axes[0, 0].set_ylabel("Rate ratio (95% CI)"); axes[1, 0].set_ylabel("Rate ratio (95% CI)")
fig.suptitle("Weekly cholera vs weather, flooding and ENSO (adjusted for season, trend, COVID, last week's cases); "
             "orange = significant after BH correction", fontsize=10, x=0.01, ha="left")
fig.tight_layout(); fig.savefig(C.FIGURES / "climate_flood_associations.png", dpi=150); plt.close(fig)

# ----- Part B: early warning of onsets
def past_woy_anomaly(series, dates):
    # x minus the mean of x in the same week-of-year (+-1) in PREVIOUS years only.
    w = dates.dt.isocalendar().week.astype(int).clip(upper=52).to_numpy()
    yr = dates.dt.year.to_numpy()
    v = series.to_numpy(float)
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        dd = np.abs(w[:i] - w[i]); dd = np.minimum(dd, 52 - dd)
        m = (dd <= 1) & (yr[:i] < yr[i]) & ~np.isnan(v[:i])
        if m.sum() >= 3 and not np.isnan(v[i]):
            out[i] = v[i] - v[:i][m].mean()
    return out


thr_by_year = {Y: outbreak_threshold(base, Y) for Y in range(2001, 2026)}
SETS = {
    "cases only": ["y0", "y1", "y2", "ma4", "max4", "trend4_13", "level52", "sn1", "sn3", "clim_woy",
                   "woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid", "gap", "ratio"],
}
WEATHER = ["rain", "rain4", "rain8", "rain_anom4", "temp_ma4", "temp_anom4", "humidity", "hum_ma4", "heavy_rain4"]
FLOOD = ["q_total", "q_total_ma4", "q_total_chg4", "q_anom", "q_anom_ma4", "q_brahmaputra", "q_ganges", "q_meghna", "flood_any4"]
ENSO = ["nino34_l2", "nino34_l4", "nino34_l6", "dmi_l2", "dmi_l4", "dmi_l6", "oni_l3"]
SETS["+ weather"] = SETS["cases only"] + WEATHER
SETS["+ flood"] = SETS["cases only"] + FLOOD
SETS["+ ENSO/IOD"] = SETS["cases only"] + ENSO
SETS["+ all climate"] = SETS["cases only"] + WEATHER + FLOOD + ENSO

rain4_s = base["rain"].rolling(4).sum()
extra = pd.DataFrame({
    "origin": base["week_start"],
    "rain_anom4": past_woy_anomaly(rain4_s, base["week_start"]),
    "temp_anom4": past_woy_anomaly(base["temp_mean"].rolling(4).mean(), base["week_start"]),
    "q_anom": past_woy_anomaly(np.log(base[["q_brahmaputra", "q_ganges", "q_meghna"]].sum(axis=1, min_count=3)), base["week_start"]),
})
extra["q_anom_ma4"] = extra["q_anom"].rolling(4).mean()
# flood / heavy-rain flags use thresholds from the PAST only (expanding 90th / 95th percentile)
extra["flood_any4"] = (extra["q_anom"] > extra["q_anom"].expanding(52).quantile(0.9).shift(1)).astype(float).rolling(4).max()
extra["heavy_rain4"] = (base["rain"] > base["rain"].expanding(52).quantile(0.95).shift(1)).astype(float).rolling(4).max()

lr = lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3, max_iter=2000))
gb = lambda: HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200, max_leaf_nodes=7, min_samples_leaf=30,
                                            l2_regularization=1.0, random_state=C.SEED)
MODELS = {"logistic": lr, "gradient boosting": gb}

pred_rows = []
for h in (1, 2, 4):
    f = make_features(base, h).merge(extra, on="origin", how="left")
    f["year"] = f["target_date"].dt.year
    f = f[(f["year"] >= 2001) & f["y"].notna() & f["y0"].notna()].copy()
    f["thr"] = f["year"].map(thr_by_year)
    f["gap"] = f["thr"] - f["y0"]; f["ratio"] = f["y0"] / f["thr"]
    f = f[f["y0"] <= f["thr"]]                        # at risk: not currently above the line
    f["event"] = (f["y"] > f["thr"]).astype(int)
    for Y in range(2006, 2025):
        tr, te = f[f["year"] < Y], f[f["year"] == Y]
        if te.empty:
            continue
        for mname, make in MODELS.items():
            for sname, cols in SETS.items():
                m = make().fit(tr[cols].to_numpy(float), tr["event"])
                pred_rows.append(pd.DataFrame({"h": h, "model": mname, "set": sname, "year": Y,
                                               "origin": te["origin"].to_numpy(), "event": te["event"].to_numpy(),
                                               "p": m.predict_proba(te[cols].to_numpy(float))[:, 1]}))
    print(f"onset warning h={h}: done")
P = pd.concat(pred_rows, ignore_index=True)
P.to_csv(OUT / "onset_warning_predictions.csv", index=False)


def scores(g):
    base_rate = g["event"].mean()
    return {"AUC": roc_auc_score(g["event"], g["p"]), "PR_AUC": average_precision_score(g["event"], g["p"]),
            "Brier_skill": 1 - brier_score_loss(g["event"], g["p"]) / brier_score_loss(g["event"], np.full(len(g), base_rate))}


res = []
for (h, mname), gg in P.groupby(["h", "model"]):
    ref = gg[gg["set"] == "cases only"].sort_values("origin")
    years = ref["year"].unique()
    for sname, g in gg.groupby("set", sort=False):
        g = g.sort_values("origin")
        s = scores(g)
        # paired year-block bootstrap of the AUC / PR-AUC difference vs cases-only
        da, dp = [], []
        for _ in range(1000):
            ys = rng.choice(years, len(years), replace=True)
            gi = pd.concat([g[g.year == yy] for yy in ys]); ri = pd.concat([ref[ref.year == yy] for yy in ys])
            if 0 < gi["event"].sum() < len(gi):
                da.append(roc_auc_score(gi.event, gi.p) - roc_auc_score(ri.event, ri.p))
                dp.append(average_precision_score(gi.event, gi.p) - average_precision_score(ri.event, ri.p))
        # onsets warned at a fixed 10% false-alarm rate among at-risk normal weeks
        cut = np.quantile(g.loc[g.event == 0, "p"], 0.90)
        res.append({"h": h, "model": mname, "features": sname, "n_weeks": len(g), "n_onsets": int(g.event.sum()),
                    **s, "onsets_warned_at_10pct_false_alarms": int(((g.p > cut) & (g.event == 1)).sum()),
                    "AUC_diff_vs_cases": s["AUC"] - scores(ref)["AUC"],
                    "AUC_diff_95CI": [float(np.quantile(da, .025)), float(np.quantile(da, .975))],
                    "PR_AUC_diff_vs_cases": s["PR_AUC"] - scores(ref)["PR_AUC"],
                    "PR_AUC_diff_95CI": [float(np.quantile(dp, .025)), float(np.quantile(dp, .975))]})
res = pd.DataFrame(res)
res.to_csv(OUT / "onset_warning_results.csv", index=False)

# ----- console summary
pd.set_option("display.width", 220)
print("\nPART A - associations (adjusted). Significant after Benjamini-Hochberg (p_BH < 0.05):")
s = assoc[assoc.p_BH < 0.05]
print(s[["exposure", "lag_weeks", "unit", "rate_ratio", "ci_low", "ci_high", "p", "p_BH"]].round(4).to_string(index=False)
      if len(s) else "  none")
print("\nStrongest per exposure (lowest p):")
best = assoc.loc[assoc.groupby("exposure")["p"].idxmin()]
print(best[["exposure", "lag_weeks", "rate_ratio", "ci_low", "ci_high", "p", "p_BH"]].round(4).to_string(index=False))
print("\nPART B - warning that an outbreak will START (at-risk weeks only), test years 2006-2024:")
for h in (1, 2, 4):
    for mname in MODELS:
        g = res[(res.h == h) & (res.model == mname)]
        print(f"\n h={h} wk, {mname} ({g.n_onsets.iat[0]} onset weeks among {g.n_weeks.iat[0]} at-risk weeks)")
        for _, r in g.iterrows():
            print(f"   {r.features:15} AUC {r.AUC:.3f} (diff {r.AUC_diff_vs_cases:+.3f}, 95% CI {r.AUC_diff_95CI[0]:+.3f} to {r.AUC_diff_95CI[1]:+.3f})"
                  f"  PR-AUC {r.PR_AUC:.3f} (diff {r.PR_AUC_diff_vs_cases:+.3f})  Brier skill {r.Brier_skill:+.3f}"
                  f"  onsets warned @10% FA: {r.onsets_warned_at_10pct_false_alarms}/{r.n_onsets}")
print(f"\nSaved to {OUT}")

# Part C: strict onset check, alarm line fixed on 2006-2018 and scored once on 2019-2024
TEST_YEARS_SPAN = 291 / 52.0          # 2019-01 .. 2024-07, same span as the other test results
strict = []
for (h, mname, sname), g in P.groupby(["h", "model", "set"]):
    v, te = g[g.year <= 2018], g[g.year >= 2019]
    for fa in (0.05, 0.10):
        cut = float(np.quantile(v.loc[v.event == 0, "p"], 1 - fa))
        tp = int(((te.p > cut) & (te.event == 1)).sum()); fp = int(((te.p > cut) & (te.event == 0)).sum())
        strict.append({"h": h, "model": mname, "features": sname, "false_alarm_target": fa, "alarm_line": cut,
                       "test_onsets": int(te.event.sum()), "test_onsets_warned": tp, "test_false_alarms": fp,
                       "test_false_alarms_per_year": fp / TEST_YEARS_SPAN})
strict = pd.DataFrame(strict)
strict.to_csv(OUT / "onset_warning_strict_test_2019_2024.csv", index=False)
print("\nPART C - strict test: alarm line fixed on 2006-2018, applied to 2019-2024 (logistic model):")
for h in (1, 2, 4):
    g = strict[(strict.h == h) & (strict.model == "logistic")]
    for _, r in g.iterrows():
        print(f"  h={h} {r.features:15} FA target {r.false_alarm_target:.0%}: onsets warned {r.test_onsets_warned}/{r.test_onsets}, "
              f"false alarms {r.test_false_alarms} ({r.test_false_alarms_per_year:.1f}/yr)")
