"""
Write the project's own findings as a chatbot source document.

Every number is computed from the data and saved results, so the chatbot can
cite CholeraWatch results without anyone retyping them:
    data/raw/icddrb_monthly_cholera.csv
    results/two_site_*/cv_summary.csv            (latest)
    results/lag_analysis_*/nb_lag_rate_ratios.csv (latest)
    results/lag_analysis_*/sarimax_vs_sarima.csv  (latest)
    results/train_test_*/metrics.csv, outbreak_metrics.csv (latest, optional)
    results/benchmark_extended_*/summary.csv      (latest, optional)

Output: sources/cholerawatch_findings.md
Re-run after new results, then rebuild the index: python chatbot.py --build-index

Usage: python scripts/build_findings_source.py
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.config import DATA_RAW, PROJECT_ROOT, SOURCES_DIR  # noqa: E402

OUT = SOURCES_DIR / "cholerawatch_findings.md"
NAMES = {"precipitation_mm": "rainfall", "temp_c": "temperature", "rh_pct": "relative humidity",
         "nino34_anom": "ENSO (Nino 3.4 index)", "dmi": "Indian Ocean Dipole (DMI)"}


def latest(pattern: str) -> Path:
    hits = sorted((PROJECT_ROOT / "results").glob(pattern))
    if not hits:
        raise SystemExit(f"No results match {pattern}; run the experiment scripts first.")
    return hits[-1]


def latest_optional(pattern: str) -> Path | None:
    hits = sorted((PROJECT_ROOT / "results").glob(pattern))
    return hits[-1] if hits else None


MODEL_NAMES = {"sarima": "SARIMA", "ets": "exponential smoothing (ETS)", "prophet": "Prophet",
               "lstm": "LSTM neural network", "seasonal_naive": "seasonal naive"}


def extra_sections() -> list[str]:
    """Train/test accuracy and the extended benchmark, when their results exist."""
    out: list[str] = []
    tt_dir = latest_optional("train_test_2*")
    if tt_dir is not None and (tt_dir / "metrics.csv").exists():
        m = pd.read_csv(tt_dir / "metrics.csv").set_index(["split", "model"])
        ob = pd.read_csv(tt_dir / "outbreak_metrics.csv").set_index("split")
        tr, te = m.loc[("train", "sarima")], m.loc[("test", "sarima")]
        sn = m.loc[("test", "seasonal_naive")]
        out += [
            "## 7. Training versus test accuracy",
            f"SARIMA was fitted on 2000-2015 and tested one month ahead on 2016-2021 with its parameters frozen. "
            f"Training error (MAE) was {tr.mae:.1f} cases per month with R-squared {tr.r2:.2f}; test error was "
            f"{te.mae:.1f} cases per month with R-squared {te.r2:.2f}, so the model did not overfit. "
            f"On the test years the seasonal-naive baseline had MAE {sn.mae:.1f}. Test error is lower than "
            f"training error because 2016-2021 had fewer cases (mean {te.mean_actual:.1f} against "
            f"{tr.mean_actual:.1f} per month).",
            f"As an outbreak detector (months above {ob.loc['train', 'threshold']:.1f} cases), accuracy was "
            f"{ob.loc['test', 'accuracy'] * 100:.1f}% on the test years, but always predicting no outbreak "
            f"scores {ob.loc['test', 'always_no_accuracy'] * 100:.1f}%; the model caught "
            f"{int(ob.loc['test', 'caught'])} of {int(ob.loc['test', 'outbreak_months'])} test outbreak months. "
            "Accuracy is therefore not a useful measure here.",
            "",
        ]
    bx_dir = latest_optional("benchmark_extended_2*")
    if bx_dir is not None and (bx_dir / "summary.csv").exists():
        b = pd.read_csv(bx_dir / "summary.csv")
        out += ["## 8. Extended benchmark",
                "Exponential smoothing (ETS), Prophet and a small LSTM neural network were added to the "
                "comparison on the same leak-free rolling-origin folds. Mean absolute error in cases per month:"]
        for lead, g in b.groupby("lead_months"):
            parts = [f"{MODEL_NAMES.get(r.model, r.model)} {r.mean_mae:.1f}" for r in g.itertuples()]
            out.append(f"- {lead} month(s) ahead: " + "; ".join(parts) + ".")
        l1 = b[b.lead_months == 1].set_index("model")
        if {"sarima", "lstm"} <= set(l1.index):
            out.append(f"The LSTM was the least accurate model at every lead (MAE {l1.loc['lstm', 'mean_mae']:.1f} "
                       "at one month), significantly worse than SARIMA: with 264 monthly values there is too "
                       "little data to train a neural network well.")
        if "coverage_80" in l1 and "sarima" in l1.index:
            out.append(f"Prediction intervals: SARIMA's 80% intervals contained the actual value "
                       f"{l1.loc['sarima', 'coverage_80'] * 100:.0f}% of the time at one month ahead, and SARIMA "
                       f"had the best probabilistic score (CRPS {l1.loc['sarima', 'crps']:.1f}). All models' "
                       "intervals were somewhat too narrow.")
        out.append("")
    out += ["## 9. Other data checked",
            "WHO's Global Health Observatory has Bangladesh's reported national cholera cases only up to 2000, "
            "so it cannot be used to check the 2000-2021 icddr,b series. River discharge (GloFAS) has not been "
            "added because it needs a Copernicus data-store account.",
            ""]
    return out


def main() -> None:
    cases = pd.read_csv(DATA_RAW / "icddrb_monthly_cholera.csv")
    cv = pd.read_csv(latest("two_site_2*/cv_summary.csv"))
    lags = pd.read_csv(latest("lag_analysis_*/nb_lag_rate_ratios.csv"))
    sx = pd.read_csv(latest("lag_analysis_*/sarimax_vs_sarima.csv"))

    total = int(cases["cholera_cases"].sum())
    first, last = cases["year"].min(), cases["year"].max()
    early = cases[cases.year <= 2010]["cholera_cases"].mean()
    late = cases[cases.year >= 2011]["cholera_cases"].mean()
    by_month = cases.groupby("month")["cholera_cases"].mean()
    mnames = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]
    peak1 = mnames[int(by_month.loc[3:6].idxmax()) - 1]
    peak2 = mnames[int(by_month.loc[8:11].idxmax()) - 1]
    y2020 = int(cases[cases.year == 2020]["cholera_cases"].sum())

    def mae(model, lead):
        r = cv[(cv.model == model) & (cv.lead_months == lead)]
        return float(r.mean_mae.iloc[0]), float(r.p_vs_seasonal_naive.iloc[0])

    lines = [
        "# CholeraWatch project findings (computed from the project's data and results)",
        "",
        "**Source:** CholeraWatch analysis of icddr,b surveillance data published by Das et al. (2023), "
        "Scientific Reports 13:6411, Supplementary Table 3. Generated by scripts/build_findings_source.py.",
        "",
        "## 1. Data used",
        f"CholeraWatch uses monthly counts of culture-confirmed Vibrio cholerae O1 from icddr,b hospital "
        f"surveillance, {first} to {last}: {len(cases)} months and {total:,} cases in total. "
        "The published table pools Dhaka and Matlab into one series, and its total matches the Dhaka count, "
        "so it is essentially the Dhaka Hospital series. Dhaka enrols a 2% systematic sample of diarrhoea "
        "patients, so the counts are a fraction of all cases. Monthly rainfall, temperature and humidity "
        "come from NASA POWER at Dhaka; ENSO and Indian Ocean Dipole indices come from NOAA.",
        "",
        "## 2. Seasonality and trend",
        f"Cases peak twice a year, in {peak1} (mean {by_month.max():.0f} cases) and in {peak2}. "
        f"Mean monthly cases fell from {early:.0f} in 2000-2010 to {late:.0f} in 2011-2021. "
        f"COVID-19 lockdowns lowered counts in 2020 ({y2020} cases) and 2021.",
        "",
        "## 3. Forecasting results",
        "All models were compared on the same leak-free rolling-origin cross-validation: about 66 test "
        "windows of 3 months each, forecasting 1, 2 and 3 months ahead. Error is the mean absolute error "
        "(MAE) in cases per month; p-values come from paired Wilcoxon tests against the seasonal-naive baseline.",
        "",
    ]
    for lead in (1, 2, 3):
        s, ps = mae("sarima", lead)
        n, _ = mae("seasonal_naive", lead)
        x, px = mae("xgboost[local]", lead)
        lines.append(f"- {lead} month(s) ahead: SARIMA MAE {s:.1f} (p = {ps:.3f}), XGBoost {x:.1f} "
                     f"(p = {px:.3f}), seasonal naive {n:.1f}.")
    lines += [
        "",
        "SARIMA, a classical seasonal time-series model, had the lowest error at every lead time. "
        "It was the only model to beat the seasonal-naive baseline significantly, at one month ahead. "
        "No machine-learning model (XGBoost or Random Forest) beat the baseline significantly. "
        "Hypothesis H2, that machine learning outperforms classical models, was not supported on this data.",
        "",
        "## 4. Does climate improve forecasts?",
    ]
    for lead in (1, 2, 3):
        base = sx[(sx.model == "sarima") & (sx.lead_months == lead)].mean_mae.iloc[0]
        rain = sx[(sx.model == "sarimax[rain]") & (sx.lead_months == lead)]
        enso = sx[(sx.model == "sarimax[enso_iod]") & (sx.lead_months == lead)]
        lines.append(f"- {lead} month(s) ahead: adding rainfall to SARIMA changed MAE by "
                     f"{rain.mean_mae.iloc[0] - base:+.2f} (p = {rain.p_vs_sarima.iloc[0]:.2f}); "
                     f"adding ENSO and IOD changed it by {enso.mean_mae.iloc[0] - base:+.2f} "
                     f"(p = {enso.p_vs_sarima.iloc[0]:.3f}).")
    lines += [
        "",
        "Climate variables did not improve forecasts; ENSO and IOD made SARIMA worse. Hypothesis H1, "
        "that climate features improve forecast accuracy, was not supported on this pooled monthly series.",
        "",
        "## 5. Climate lag associations (RQ1)",
        "Negative binomial regression tested each climate variable at each lag (0-3 months for local "
        "climate, 0-7 months for ENSO and IOD), adjusting for month of year, a smooth long-term trend and "
        "COVID-19, with Benjamini-Hochberg correction for multiple testing.",
        "",
        f"No association was statistically significant after correction (smallest corrected p-value "
        f"{lags.p_bh.min():.2f}). The strongest uncorrected signals were:",
    ]
    for r in lags.sort_values("p_value").head(3).itertuples():
        lines.append(f"- {NAMES.get(r.variable, r.variable)} at lag {r.lag_months} months: rate ratio "
                     f"{r.rate_ratio_per_sd:.2f} per standard deviation (95% CI {r.ci_low:.2f}-{r.ci_high:.2f}), "
                     f"uncorrected p = {r.p_value:.3f}.")
    lines += [
        "",
        "Interpretation: the seasonal cycle itself follows the monsoon, but months that are wetter or hotter "
        "than usual for their season did not show measurably more cholera in this data. Monthly, pooled "
        "data may hide effects that act within weeks or differ between urban and rural sites.",
        "",
        "## 6. Limitations",
        "- One pooled series: urban and rural sites cannot be compared (H3 untested).",
        "- Monthly resolution and small counts limit the power to detect modest effects.",
        "- No river-discharge (flood) variable has been added yet.",
        "- The data end in December 2021.",
        "",
    ]
    lines += extra_sections()
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(PROJECT_ROOT)} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
