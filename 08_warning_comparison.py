# Step 8 - final comparison of outbreak early-warning methods, 1 week ahead, on the SAME weeks.
import json
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

import config as C
from cholerawatch.backtest import outbreak_threshold
from cholerawatch.features import make_features
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

OUT = C.RESULTS / "warning_comparison"
OUT.mkdir(parents=True, exist_ok=True)
INK, MUTED, BLUE, ORANGE, GREEN, RED = "#191919", "#666666", "#257de0", "#f47230", "#008a17", "#ec4647"

# ----- inputs
t = pd.read_csv(C.RESULTS / "final" / "test_predictions_2019_2024.csv", parse_dates=["origin", "target_date"])
t = t[t.h == 1].sort_values("target_date").reset_index(drop=True)
main_line = json.load(open(C.RESULTS / "alarm_threshold" / "alarm_rule.json"))["h1"]["alarm_if_probability_at_least"]

P = pd.read_csv(C.RESULTS / "climate_flood" / "onset_warning_predictions.csv", parse_dates=["origin"])
P = P[(P.h == 1) & (P.model == "logistic") & (P.set == "cases only")]
valid = P[P.year <= 2018]
onset_lines = {fa: float(np.quantile(valid.loc[valid.event == 0, "p"], 1 - fa)) for fa in (0.05, 0.10)}
t = t.merge(P[["origin", "p"]].rename(columns={"p": "p_onset"}), on="origin", how="left")

event = t["above_normal"].to_numpy().astype(bool)
in_outbreak_now = (t["persistence"] > t["threshold"]).to_numpy()        # this week already above the line
assert t.loc[~in_outbreak_now, "p_onset"].notna().all(), "onset model must cover every at-risk week"
years = len(t) / 52.0

main = t["p_above_normal"].to_numpy() >= main_line
onset = {fa: (~in_outbreak_now) & (t["p_onset"].fillna(0).to_numpy() > cut) for fa, cut in onset_lines.items()}
METHODS = {
    "1. Simple rule (this week above the line)": in_outbreak_now,
    f"2. Main model (line {main_line:.0%})": main,
    "   Main model, default 50% line": t["p_above_normal"].to_numpy() >= 0.5,
    "3. Onset model only (5% false-alarm line)": onset[0.05],
    "   Onset model only (10% false-alarm line)": onset[0.10],
    "4. Combined: onset (5%) + main model": np.where(in_outbreak_now, main, onset[0.05]),
    "   Combined: onset (10%) + main model": np.where(in_outbreak_now, main, onset[0.10]),
}

# outbreaks = runs of consecutive above-normal weeks
episodes, i = [], 0
while i < len(event):
    if event[i]:
        j = i
        while j + 1 < len(event) and event[j + 1]:
            j += 1
        episodes.append((i, j)); i = j + 1
    else:
        i += 1


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; m = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - m, c + m


def runs(mask):
    return int(np.sum(mask[1:] & ~mask[:-1]) + mask[0])


rows = []
for name, a in METHODS.items():
    tp = int((a & event).sum()); fn = int((~a & event).sum()); fp = int((a & ~event).sum()); tn = int((~a & ~event).sum())
    lo, hi = wilson(tp, tp + fn)
    # McNemar exact test on outbreak weeks vs the main model (discordant pairs)
    b = int((a & ~main & event).sum()); c = int((~a & main & event).sum())
    p_mc = stats.binomtest(min(b, c), b + c, 0.5).pvalue if b + c > 0 else 1.0
    rows.append({
        "method": name.strip(), "TP": tp, "FN": fn, "FP": fp, "TN": tn,
        "sensitivity": tp / (tp + fn), "sens_95CI_low": lo, "sens_95CI_high": hi,
        "specificity": tn / (tn + fp), "precision": tp / (tp + fp) if tp + fp else np.nan,
        "accuracy": (tp + tn) / len(a),
        "false_alarm_weeks_per_year": fp / years,
        "false_alarm_episodes_per_year": runs(a & ~event) / years,
        "outbreaks": len(episodes),
        "first_weeks_caught": int(sum(a[s] for s, e in episodes)),
        "continuing_weeks_caught": int(sum(a[k] for s, e in episodes for k in range(s + 1, e + 1))),
        "continuing_weeks": int(sum(e - s for s, e in episodes)),
        "outbreaks_with_any_alarm": int(sum(a[s:e + 1].any() for s, e in episodes)),
        "vs_main_model_extra_caught": b - c, "vs_main_model_McNemar_p": p_mc,
    })
res = pd.DataFrame(rows)
res.to_csv(OUT / "warning_methods_2019_2024.csv", index=False)
json.dump({"test_weeks": len(t), "outbreak_weeks": int(event.sum()), "outbreaks": len(episodes),
           "outbreak_lengths_weeks": [e - s + 1 for s, e in episodes], "main_model_line": main_line,
           "onset_model_lines": onset_lines}, open(OUT / "setup.json", "w"), indent=2)

# per-week alarm log, for inspection
log = t[["target_date", "observed", "threshold", "above_normal", "p_above_normal", "p_onset"]].copy()
for name, a in METHODS.items():
    log[name.strip()] = a.astype(int)
log.to_csv(OUT / "weekly_alarm_log_2019_2024.csv", index=False)

# ----- figure: timeline of alarms
show = ["1. Simple rule (this week above the line)", f"2. Main model (line {main_line:.0%})",
        "3. Onset model only (5% false-alarm line)", "4. Combined: onset (5%) + main model"]
fig, (ax, ax2) = plt.subplots(2, 1, figsize=(12, 5.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.6]})
for s, e in episodes:
    ax.axvspan(t.target_date[s] - pd.Timedelta(days=3), t.target_date[e] + pd.Timedelta(days=3), color="#fde3d7", lw=0)
ax.plot(t.target_date, t.observed, color=INK, lw=1.2, label="Observed cases")
ax.step(t.target_date, t.threshold, where="mid", color=MUTED, lw=1, ls="--", label="Outbreak line")
ax.set_ylabel("Cases per week"); ax.legend(frameon=False, loc="upper left", fontsize=8)
ax.set_title("Outbreak alarms one week ahead, 2019-2024 (shaded = above-normal weeks)", loc="left", color=INK)
for k, name in enumerate(show):
    a = METHODS[name]
    yk = len(show) - 1 - k
    ax2.scatter(t.target_date[a & event], np.full((a & event).sum(), yk), marker="|", s=120, color=GREEN, lw=2)
    ax2.scatter(t.target_date[a & ~event], np.full((a & ~event).sum(), yk), marker="|", s=120, color=RED, lw=2)
    ax2.scatter(t.target_date[~a & event], np.full((~a & event).sum(), yk), marker="x", s=25, color=INK, lw=1)
short = ["Simple rule", "Main model", "Onset model only", "Combined (onset + main)"]
ax2.set_yticks(range(len(show))); ax2.set_yticklabels(short[::-1], fontsize=8)
ax2.set_ylim(-0.6, len(show) - 0.4)
ax2.scatter([], [], marker="|", color=GREEN, s=120, lw=2, label="alarm, outbreak (TP)")
ax2.scatter([], [], marker="|", color=RED, s=120, lw=2, label="alarm, normal week (FP)")
ax2.scatter([], [], marker="x", color=INK, s=25, label="missed outbreak week (FN)")
ax2.legend(frameon=False, ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18))
ax2.xaxis.set_major_locator(mdates.YearLocator())
for a_ in (ax, ax2):
    a_.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(C.FIGURES / "warning_comparison_timeline.png", dpi=150); plt.close(fig)

# ----- console
print(f"Test: {len(t)} weeks 2019-2024, {int(event.sum())} outbreak weeks in {len(episodes)} outbreaks "
      f"(lengths {[e - s + 1 for s, e in episodes]}). Lines fixed on earlier years: main {main_line:.0%}, "
      f"onset {onset_lines[0.05]:.3f} (5%) / {onset_lines[0.10]:.3f} (10%).\n")
print(f"{'method':44}{'TP':>4}{'FN':>4}{'FP':>4}{'TN':>5} {'caught (95% CI)':>18} {'spec':>6} {'prec':>6} "
      f"{'FA wk/yr':>9} {'FA ep/yr':>9} {'starts':>7} {'cont.':>7} {'any':>6}")
for _, r in res.iterrows():
    print(f"{r.method:44}{r.TP:>4}{r.FN:>4}{r.FP:>4}{r.TN:>5} {r.sensitivity:6.0%} ({r.sens_95CI_low:.0%}-{r.sens_95CI_high:.0%})"
          f" {r.specificity:6.1%} {r.precision:6.0%} {r.false_alarm_weeks_per_year:9.1f} {r.false_alarm_episodes_per_year:9.1f}"
          f" {r.first_weeks_caught:>3}/{r.outbreaks:<3} {r.continuing_weeks_caught:>3}/{r.continuing_weeks:<3}"
          f" {r.outbreaks_with_any_alarm:>2}/{r.outbreaks}")
print("\nvs main model (outbreak weeks, McNemar exact):")
for _, r in res.iterrows():
    print(f"  {r.method:44} extra caught {r.vs_main_model_extra_caught:+d}, p = {r.vs_main_model_McNemar_p:.3f}")

# ----- live recommended alarm (combined system) from the last observed week
ONSET_COLS = ["y0", "y1", "y2", "ma4", "max4", "trend4_13", "level52", "sn1", "sn3", "clim_woy",
              "woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid", "gap", "ratio"]
base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])
f = make_features(base, 1)
f["year"] = f["target_date"].dt.year
f = f[f["year"] >= 2001].copy()
f["thr"] = f["year"].map(lambda Y: outbreak_threshold(base, Y))
f["gap"] = f["thr"] - f["y0"]
f["ratio"] = f["y0"] / f["thr"]
train = f[f["y"].notna() & f["y0"].notna() & (f["y0"] <= f["thr"])]
onset_model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3, max_iter=2000))
onset_model.fit(train[ONSET_COLS].to_numpy(float), (train["y"] > train["thr"]).astype(int))
last = f[f["origin"] == base["week_start"].max()].iloc[0]
live_path = C.RESULTS / "final" / "live_forecast.json"
live = json.load(open(live_path))
h1 = next(x for x in live["forecasts"] if x["horizon_weeks"] == 1)
above_now = bool(last["y0"] > last["thr"])
p_onset = None if above_now else float(onset_model.predict_proba(last[ONSET_COLS].to_numpy(float).reshape(1, -1))[0, 1])
h1["current_week_cases"] = int(last["y0"])
h1["current_week_above_line"] = above_now
h1["onset_probability"] = None if p_onset is None else round(p_onset, 3)
h1["onset_alarm_line"] = round(onset_lines[0.05], 3)
h1["recommended_alarm"] = bool(h1["alarm"]) if above_now else bool(p_onset > onset_lines[0.05])
h1["recommended_alarm_rule"] = ("Combined system: onset model while cases are below the outbreak line "
                                "(5% false-alarm line), main model while an outbreak is underway.")
json.dump(live, open(live_path, "w"), indent=2)
print(f"\nLive recommended alarm for {h1['target_week']}: {'ON' if h1['recommended_alarm'] else 'off'} "
      f"(this week {h1['current_week_cases']} cases, line {last['thr']:.0f}; onset probability "
      f"{'n/a' if p_onset is None else f'{p_onset:.3f}'} vs line {onset_lines[0.05]:.3f})")
print(f"Saved to {OUT} and {C.FIGURES / 'warning_comparison_timeline.png'}")
