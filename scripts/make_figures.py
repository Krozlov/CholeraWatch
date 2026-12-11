"""
Paper figures from the latest results.

Writes 300-dpi PNGs to paper/figures/:
    fig1_monthly_series.png      monthly confirmed V. cholerae O1, 2000–2021
    fig2_seasonality.png         mean cases and mean rainfall by calendar month
    fig3_model_comparison.png    MAE by lead time, baselines vs ML (CV)
    fig4_lag_rate_ratios.png     NB rate ratios per 1 SD by lag, with 95% CI

Usage: python scripts/make_figures.py [--cv results/two_site_.../cv_summary.csv]
                                      [--lags results/lag_analysis_.../nb_lag_rate_ratios.csv]
"""

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.config import PAPER_FIGURES, PROJECT_ROOT  # noqa: E402

# Validated categorical palette (fixed order) + text inks
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
MONTHS = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "legend.frameon": False, "savefig.dpi": 300, "savefig.bbox": "tight",
})


def latest(pattern: str) -> Path:
    hits = sorted((PROJECT_ROOT / "results").glob(pattern))
    if not hits:
        raise FileNotFoundError(pattern)
    return hits[-1]


def fig1(panel: pd.DataFrame, out: Path):
    p = panel.sort_values("date")
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ax.axvspan(pd.Timestamp("2020-04-01"), pd.Timestamp("2021-12-31"), color=GRID, lw=0)
    ax.text(pd.Timestamp("2020-12-01"), ax.get_ylim()[1] if False else p.cholera_cases.max() * 0.95,
            "COVID-19", ha="center", va="top", color=INK2, fontsize=8)
    ax.plot(p["date"], p["cholera_cases"], color=BLUE, lw=1.2)
    means = []
    for (a, b), lbl in [(("2000-01-01", "2010-12-01"), "2000–10"), (("2011-01-01", "2021-12-01"), "2011–21")]:
        m = p[(p.date >= a) & (p.date <= b)].cholera_cases.mean()
        ax.hlines(m, pd.Timestamp(a), pd.Timestamp(b), colors=INK, linestyles="--", lw=0.9)
        means.append(f"{lbl}: {m:.0f}")
    ax.set_ylabel("Confirmed V. cholerae O1\n(cases per month)")
    ax.set_title("Monthly confirmed cholera, icddr,b hospitals, 2000–2021")
    ax.set_ylim(0, None)
    fig.text(0, -0.03, f"Dashed lines: period mean cases per month ({'; '.join(means)}).\n"
             "Source: Das et al. 2023, Sci Rep 13:6411, Supp. Table 3 (Dhaka 2% systematic sample). "
             "2000 derived from the table's overall column.", color=INK2, fontsize=7, va="top", linespacing=1.5)
    fig.savefig(out / "fig1_monthly_series.png"); plt.close(fig)


def fig2(panel: pd.DataFrame, out: Path):
    by = panel.groupby("month").agg(cases=("cholera_cases", "mean"), rain=("precipitation_mm", "mean"))
    fig, axes = plt.subplots(2, 1, figsize=(5, 4), sharex=True)
    x = np.arange(1, 13)
    for ax, col, color, label in [(axes[0], "cases", BLUE, "Mean cases per month"),
                                  (axes[1], "rain", AQUA, "Mean rainfall (mm)")]:
        ax.bar(x, by[col], color=color, width=0.75)
        ax.set_ylabel(label)
        ax.grid(axis="x", visible=False)
    axes[1].set_xticks(x, MONTHS)
    axes[0].set_title("Seasonality: cholera peaks before and after the monsoon")
    fig.text(0, -0.02, "Rainfall: NASA POWER (MERRA-2) at Dhaka, 2000–2021.", color=INK2, fontsize=7)
    fig.savefig(out / "fig2_seasonality.png"); plt.close(fig)


def fig3(cv: pd.DataFrame, out: Path):
    models = [("seasonal_naive", "Seasonal naive", YELLOW), ("sarima", "SARIMA", BLUE),
              ("xgboost[local]", "XGBoost", ORANGE), ("random_forest[+idx+level]", "Random forest", AQUA)]
    leads = sorted(cv.lead_months.unique())
    fig, ax = plt.subplots(figsize=(6, 3))
    w = 0.2
    for i, (key, label, color) in enumerate(models):
        sub = cv[cv.model == key].set_index("lead_months").reindex(leads)
        xs = np.arange(len(leads)) + (i - 1.5) * w
        bars = ax.bar(xs, sub.mean_mae, width=w - 0.02, color=color, label=label)
        for b, v in zip(bars, sub.mean_mae):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.3, f"{v:.1f}", ha="center", va="bottom",
                    fontsize=7, color=INK)
    ax.set_xticks(np.arange(len(leads)), [f"{l} month{'s' if l > 1 else ''} ahead" for l in leads])
    ax.set_ylabel("Mean absolute error\n(cases per month)")
    ax.grid(axis="x", visible=False)
    ax.set_title("Forecast error by lead time (rolling-origin CV, ~66 folds)")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.15), fontsize=8)
    fig.savefig(out / "fig3_model_comparison.png"); plt.close(fig)


def fig4(lags: pd.DataFrame, out: Path):
    """3 x 2 grid so the figure stays legible at one column of a two-column page."""
    names = {"precipitation_mm": "Rainfall", "temp_c": "Temperature", "rh_pct": "Relative humidity",
             "nino34_anom": "ENSO (Niño 3.4)", "dmi": "IOD (DMI)"}
    fig, axes = plt.subplots(3, 2, figsize=(4.8, 5.6), sharey=True)
    flat = axes.ravel()
    for ax, (var, title) in zip(flat, names.items()):
        d = lags[lags.variable == var]
        ax.axhline(1, color=INK2, lw=0.8)
        ax.errorbar(d.lag_months, d.rate_ratio_per_sd,
                    yerr=[d.rate_ratio_per_sd - d.ci_low, d.ci_high - d.rate_ratio_per_sd],
                    fmt="o", color=BLUE, ms=4, lw=1.2, capsize=0)
        ax.set_title(title, fontsize=9)
        ax.set_xticks(d.lag_months)
        ax.tick_params(labelsize=7)
        ax.set_xlabel("Lag (months)", fontsize=7)
        ax.grid(axis="x", visible=False)
    for ax in axes[:, 0]:
        ax.set_ylabel("Rate ratio per 1 SD", fontsize=7)
    note = flat[5]
    note.axis("off")
    note.text(0.02, 0.5, "Negative binomial regression,\none lag per model, HAC SEs.\n\nNo association significant\n"
              "after Benjamini–Hochberg\ncorrection (28 tests).", fontsize=7.5, color=INK2, va="center")
    fig.suptitle("Climate–cholera associations, adjusted\nfor season, trend and COVID",
                 fontsize=9.5, fontweight="bold", color=INK, x=0.02, ha="left", y=0.995)
    fig.tight_layout()
    fig.subplots_adjust(top=0.88)
    fig.savefig(out / "fig4_lag_rate_ratios.png"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cv", type=Path)
    ap.add_argument("--lags", type=Path)
    ap.add_argument("--out", type=Path, default=PAPER_FIGURES)
    a = ap.parse_args()
    cv_path = a.cv or latest("two_site_2*/cv_summary.csv")
    lag_path = a.lags or latest("lag_analysis_*/nb_lag_rate_ratios.csv")
    panel = pd.read_csv(cv_path.parent / "panel.csv", parse_dates=["date"])
    a.out.mkdir(parents=True, exist_ok=True)
    fig1(panel, a.out)
    fig2(panel, a.out)
    fig3(pd.read_csv(cv_path), a.out)
    fig4(pd.read_csv(lag_path), a.out)
    print(f"Figures → {a.out}  (cv: {cv_path.parent.name}, lags: {lag_path.parent.name})")


if __name__ == "__main__":
    main()
