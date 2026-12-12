# Step 6 - choose the outbreak-alarm probability line automatically, without touching the test set.
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config as C
from cholerawatch.models import nb_exceed_prob

OUT = C.RESULTS / "alarm_threshold"
OUT.mkdir(parents=True, exist_ok=True)
TARGET_SENSITIVITY = 0.80
COST_MISS = 5.0
GRID = np.round(np.arange(0.01, 0.991, 0.01), 2)
VALID_YEARS = range(2011, 2019)
N_BOOT = 1000
rng = np.random.default_rng(C.SEED)
INK, MUTED, BLUE, ORANGE, GREEN = "#191919", "#666666", "#257de0", "#f47230", "#008a17"

final = json.load(open(C.RESULTS / "final" / "final_metrics.json"))
FAMILY = {"ENSEMBLE": "Ensemble (GLM + GBM-full + ARIMA)", "ARIMA": "ARIMA(1,1,1) + Fourier"}
bench = pd.read_csv(C.RESULTS / "benchmark" / "predictions.csv")
test_all = pd.read_csv(C.RESULTS / "final" / "test_predictions_2019_2024.csv")


def confusion(p, ev, cut):
    a = p >= cut
    tp = int((a & (ev == 1)).sum()); fn = int((~a & (ev == 1)).sum())
    fp = int((a & (ev == 0)).sum()); tn = int((~a & (ev == 0)).sum())
    return tp, fn, fp, tn


def rates(tp, fn, fp, tn, years):
    return {"sensitivity": tp / max(tp + fn, 1), "specificity": tn / max(tn + fp, 1),
            "precision": tp / max(tp + fp, 1) if tp + fp else np.nan,
            "false_alarms_per_year": fp / years, "missed": fn, "caught": tp, "false_alarms": fp,
            "events": tp + fn}


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    m = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return (float(c - m), float(c + m))


def choose(p, ev):
    # Return the line chosen by each rule on the given (validation) forecasts.
    sens, cost, youden, f2 = [], [], [], []
    for c in GRID:
        tp, fn, fp, tn = confusion(p, ev, c)
        s = tp / max(tp + fn, 1); sp = tn / max(tn + fp, 1)
        sens.append(s); cost.append(fp + COST_MISS * fn); youden.append(s + sp - 1)
        f2.append(5 * tp / max(5 * tp + 4 * fn + fp, 1))
    sens = np.array(sens)
    ok = np.where(sens >= TARGET_SENSITIVITY)[0]
    return {"PRIMARY: catch >= 80%": float(GRID[ok.max()]) if len(ok) else float(GRID[0]),
            f"min cost (miss = {COST_MISS:g} false alarms)": float(GRID[int(np.argmin(cost))]),
            "Youden's J": float(GRID[int(np.argmax(youden))]),
            "F2 score": float(GRID[int(np.argmax(f2))]),
            "fixed 0.5": 0.5}


summary, rows, alarm_rule = {}, [], {}
for h in C.HORIZONS:
    fam = FAMILY[final[f"h{h}"]["chosen_model"]]
    v = bench[(bench.model == fam) & (bench.h == h) & (bench.year.isin(VALID_YEARS))].copy()
    v["p"] = nb_exceed_prob(v["mu"].to_numpy(), v["alpha"].to_numpy(), v["threshold"].to_numpy())
    v["ev"] = (v["y"] > v["threshold"]).astype(int)
    t = test_all[test_all.h == h].copy()
    t["year"] = t["target_date"].str[:4].astype(int)
    t_years = len(t) / 52.0
    v_years = len(v) / 52.0

    cuts = choose(v["p"].to_numpy(), v["ev"].to_numpy())

    # stability: block bootstrap over validation years
    vy = list(VALID_YEARS)
    boot = []
    for _ in range(N_BOOT):
        ys = rng.choice(vy, size=len(vy), replace=True)
        vb = pd.concat([v[v.year == y] for y in ys])
        if vb["ev"].sum() >= 3:
            boot.append(choose(vb["p"].to_numpy(), vb["ev"].to_numpy())["PRIMARY: catch >= 80%"])
    boot = np.array(boot)

    for rule, cut in cuts.items():
        vr = rates(*confusion(v["p"].to_numpy(), v["ev"].to_numpy(), cut), v_years)
        tr = rates(*confusion(t["p_above_normal"].to_numpy(), t["above_normal"].to_numpy(), cut), t_years)
        # 95% Wilson interval for the test catch rate (caught / outbreak weeks)
        lo, hi = wilson(tr["caught"], tr["events"])
        rows.append({"h": h, "model": fam, "rule": rule, "alarm_line": cut,
                     **{f"valid_{k}": val for k, val in vr.items()},
                     **{f"test_{k}": val for k, val in tr.items()},
                     "test_sensitivity_95CI": [lo, hi]})

    prim = cuts["PRIMARY: catch >= 80%"]
    alarm_rule[f"h{h}"] = {"model": fam, "alarm_if_probability_at_least": prim,
                           "bootstrap_median": float(np.median(boot)),
                           "bootstrap_90pct_range": [float(np.quantile(boot, .05)), float(np.quantile(boot, .95))],
                           "validation_events": int(v["ev"].sum()), "test_events": int(t["above_normal"].sum())}

    # trade-off figure: sensitivity and false alarms/year vs line, validation and test
    fig, ax1 = plt.subplots(figsize=(8, 4.2))
    sv = [rates(*confusion(v.p.to_numpy(), v.ev.to_numpy(), c), v_years) for c in GRID]
    st = [rates(*confusion(t.p_above_normal.to_numpy(), t.above_normal.to_numpy(), c), t_years) for c in GRID]
    ax1.plot(GRID, [r["sensitivity"] for r in sv], color=BLUE, lw=2, ls=":", label="Outbreaks caught, 2011-2018 (choose here)")
    ax1.plot(GRID, [r["sensitivity"] for r in st], color=BLUE, lw=2, label="Outbreaks caught, 2019-2024 (test)")
    ax1.set_ylim(0, 1.02); ax1.set_ylabel("Share of outbreak weeks caught", color=INK)
    ax2 = ax1.twinx()
    ax2.plot(GRID, [r["false_alarms_per_year"] for r in sv], color=ORANGE, lw=2, ls=":", label="False alarms/yr, 2011-2018")
    ax2.plot(GRID, [r["false_alarms_per_year"] for r in st], color=ORANGE, lw=2, label="False alarms/yr, 2019-2024")
    ax2.set_ylabel("False alarms per year", color=INK)
    ax1.axvline(prim, color=GREEN, lw=1.5)
    ax1.axvspan(*alarm_rule[f"h{h}"]["bootstrap_90pct_range"], color=GREEN, alpha=0.08, lw=0)
    ax1.text(prim + 0.01, 0.05, f"chosen line {prim:.0%}", color=GREEN)
    ax1.set_xlabel("Alarm line: raise alarm if P(above-normal week) >= this")
    ax1.set_title(f"{h}-week-ahead alarm trade-off ({fam.split(' (')[0]})", loc="left", color=INK)
    for a in (ax1, ax2):
        a.spines["top"].set_visible(False)
    h1, l1 = ax1.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, frameon=False, fontsize=7.5, loc="center right")
    fig.tight_layout(); fig.savefig(C.FIGURES / f"alarm_tradeoff_h{h}.png", dpi=150); plt.close(fig)

res = pd.DataFrame(rows)
res.to_csv(OUT / "alarm_rules_validation_and_test.csv", index=False)
json.dump(alarm_rule, open(OUT / "alarm_rule.json", "w"), indent=2)

# live forecast: add the alarm decision
live_path = C.RESULTS / "final" / "live_forecast.json"
live = json.load(open(live_path))
for f in live["forecasts"]:
    cut = alarm_rule[f"h{f['horizon_weeks']}"]["alarm_if_probability_at_least"]
    f["alarm_line"] = cut
    f["alarm"] = bool(f["p_above_normal"] >= cut)
json.dump(live, open(live_path, "w"), indent=2)

pd.set_option("display.width", 220)
for h in C.HORIZONS:
    a = alarm_rule[f"h{h}"]
    print(f"\n----- {h} week(s) ahead ({a['model']}); validation 2011-2018 has {a['validation_events']} outbreak weeks, "
          f"test 2019-2024 has {a['test_events']}")
    print(f"Chosen alarm line (catch >= 80% on validation): {a['alarm_if_probability_at_least']:.0%}  "
          f"[bootstrap 90% range {a['bootstrap_90pct_range'][0]:.0%}-{a['bootstrap_90pct_range'][1]:.0%}]")
    d = res[res.h == h]
    print(f"{'rule':38}{'line':>6} | {'valid: caught':>14}{'FA/yr':>7} | {'TEST: caught':>14}{'missed':>7}{'false al.':>10}{'FA/yr':>7}{'precision':>10}  {'test caught 95% CI':>18}")
    for _, r in d.iterrows():
        print(f"{r.rule:38}{r.alarm_line:6.0%} | {r.valid_caught:>6}/{r.valid_events:<3} ({r.valid_sensitivity:4.0%}){r.valid_false_alarms_per_year:7.1f} | "
              f"{r.test_caught:>6}/{r.test_events:<3} ({r.test_sensitivity:4.0%}){r.test_missed:7}{r.test_false_alarms:10}{r.test_false_alarms_per_year:7.1f}"
              f"{r.test_precision:10.0%}  {r.test_sensitivity_95CI[0]:7.0%}-{r.test_sensitivity_95CI[1]:.0%}")
print(f"\nSaved to {OUT}; figures alarm_tradeoff_h*.png; live_forecast.json now includes the alarm decision.")

# what the 1-week alarm adds: compare with a no-model rule and split outbreaks into first and later weeks
t = test_all[test_all.h == 1].sort_values("target_date").reset_index(drop=True)
cut1 = alarm_rule["h1"]["alarm_if_probability_at_least"]
ev = t["above_normal"].to_numpy()
rules = {f"model (line {cut1:.0%})": t["p_above_normal"].to_numpy() >= cut1,
         "simple rule: this week above the line": (t["persistence"] > t["threshold"]).to_numpy()}
episodes, i = [], 0
while i < len(ev):
    if ev[i]:
        j = i
        while j + 1 < len(ev) and ev[j + 1]:
            j += 1
        episodes.append((i, j)); i = j + 1
    else:
        i += 1
cmp_rows = []
for name, a in rules.items():
    tp, fn, fp, tn = confusion(a.astype(float), ev, 0.5)
    cmp_rows.append({"rule": name, "outbreak_weeks_caught": tp, "missed": fn, "false_alarms": fp,
                     "false_alarms_per_year": fp / (len(t) / 52.0), "outbreaks": len(episodes),
                     "first_weeks_caught": int(sum(a[s] for s, e in episodes)),
                     "later_weeks_caught": int(sum(a[k] for s, e in episodes for k in range(s + 1, e + 1))),
                     "later_weeks": int(sum(e - s for s, e in episodes)),
                     "outbreaks_with_any_alarm": int(sum(a[s:e + 1].any() for s, e in episodes))})
cmp = pd.DataFrame(cmp_rows)
cmp.to_csv(OUT / "alarm_vs_simple_rule_h1.csv", index=False)
print("\nWhat the 1-week alarm adds, 2019-2024 (%d outbreaks, lengths %s weeks):" % (len(episodes), [e - s + 1 for s, e in episodes]))
for _, r in cmp.iterrows():
    print(f"  {r.rule:40} caught {r.outbreak_weeks_caught}/{r.outbreak_weeks_caught + r.missed} weeks, "
          f"{r.false_alarms_per_year:.1f} false alarms/yr | first weeks {r.first_weeks_caught}/{r.outbreaks}, "
          f"later weeks {r.later_weeks_caught}/{r.later_weeks}, outbreaks with any alarm {r.outbreaks_with_any_alarm}/{r.outbreaks}")
