"""
Monthly cholera experiment (icddr,b; Das et al. 2023 Supp. Table 3).

Compares, on identical leak-free rolling-origin folds (1–3 month leads):
    baselines : persistence, seasonal naive, SARIMA(1,0,1)(1,0,1)12 on log counts
    ML configs: XGBoost / Random Forest with
                  "local"  – local climate + case history
                  "+idx"   – plus ENSO (Niño 3.4) and IOD (DMI) lagged 1–7 months
                  "+idx+level" – plus level-relative target (follows level shifts)
    ablation  : best config without local climate / without indices / without both (H1)
Paired Wilcoxon signed-rank tests on per-fold MAE are reported.

Usage:
    python scripts/run_two_site.py --cases data/raw/icddrb_monthly_cholera.csv \
        --climate data/raw/climate_power_monthly.csv \
        --indices data/raw/climate_indices_monthly.csv
    python scripts/run_two_site.py --synthetic        # pipeline check only
"""

import argparse
import json
import logging
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import PROJECT_ROOT  # noqa: E402
from src.features.build_features import build_feature_matrix  # noqa: E402
from src.models.baseline import sarima_origin_forecasts  # noqa: E402
from src.models.evaluate import CLIMATE_FEATURES, outbreak_metrics  # noqa: E402
from src.models.train import (  # noqa: E402
    prepare_xy, rolling_origin_splits, run_cv_pipeline, save_model, shift_target, train_xgboost,
)
from src.pipeline.two_site import (  # noqa: E402
    TARGET_COL, build_two_site_panel, generate_synthetic_two_site, load_icddrb_monthly,
)

logger = logging.getLogger("run_two_site")

LEADS = [1, 2, 3]
SPLIT_KWARGS = {"min_train_weeks": 60, "test_weeks": 3, "step_weeks": 3}   # periods = months
FEATURE_KWARGS = {"group_col": "site", "rainfall_lags": [1, 2, 3], "case_lags": [1, 2, 3, 12],
                  "rolling_window": 3, "min_history": 12}
PARAMS_COUNT = {
    "xgboost": {"objective": "count:poisson", "n_estimators": 300, "max_depth": 3,
                "learning_rate": 0.05, "min_child_weight": 3},
    "random_forest": {"n_estimators": 300, "max_depth": 6, "min_samples_leaf": 3},
}
PARAMS_LEVEL = {
    "xgboost": {"objective": "reg:squarederror", "n_estimators": 300, "max_depth": 3,
                "learning_rate": 0.05, "min_child_weight": 3},
    "random_forest": PARAMS_COUNT["random_forest"],
}


def local_climate_cols(cols) -> list[str]:
    return [c for c in cols if c in CLIMATE_FEATURES or c.startswith(("rainfall_", "rh_lag_"))]


def index_cols(cols) -> list[str]:
    return [c for c in cols if c.startswith(("nino34_", "dmi_"))]


def baselines(feat: pd.DataFrame, lead: int, with_sarima: bool) -> dict[str, list[dict]]:
    """Persistence, seasonal naive and SARIMA on exactly the CV test rows."""
    df = feat.sort_values(["site", "date"]).copy()
    g = df.groupby("site")[TARGET_COL]
    df["_persistence"] = df[TARGET_COL]
    df["_seasonal_naive"] = g.shift(12 - lead)       # month t+lead-12, known at t
    df["_origin"] = df["date"]
    series = {s: d.set_index("date")[TARGET_COL].asfreq("MS") for s, d in df.groupby("site")}
    df_lead = shift_target(df, TARGET_COL, lead, group_col="site")

    out: dict[str, list[dict]] = {"persistence": [], "seasonal_naive": [], "sarima": []}
    for fold, (train_df, test_df) in enumerate(
            rolling_origin_splits(df_lead, gap_weeks=lead, **SPLIT_KWARGS)):
        y_tr = train_df[TARGET_COL].to_numpy()
        preds = {"persistence": test_df["_persistence"].to_numpy(),
                 "seasonal_naive": test_df["_seasonal_naive"].to_numpy()}
        if with_sarima:
            sar = np.empty(len(test_df))
            for site, idx in test_df.groupby("site").groups.items():
                rows = test_df.loc[idx]
                fit_end = train_df.loc[train_df["site"] == site, "_origin"].max()
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    sar[test_df.index.get_indexer(idx)] = sarima_origin_forecasts(
                        series[site], fit_end, list(rows["_origin"]), lead)
            preds["sarima"] = sar
        y = test_df[TARGET_COL].to_numpy()
        for name, p in preds.items():
            r = {"fold": fold, "test_mae": float(np.mean(np.abs(y - p))),
                 "test_rmse": float(np.sqrt(np.mean((y - p) ** 2)))}
            r.update(outbreak_metrics(y, p, y_train=y_tr))
            out[name].append(r)
    return {k: v for k, v in out.items() if v}


def wilcoxon_p(a, b) -> float:
    from scipy.stats import wilcoxon
    a, b = np.asarray(a), np.asarray(b)
    if np.allclose(a, b):
        return 1.0
    return float(wilcoxon(a, b).pvalue)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path)
    ap.add_argument("--climate", type=Path)
    ap.add_argument("--indices", type=Path, help="year,month,nino34_anom,dmi")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--no-sarima", action="store_true")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "results")
    ap.add_argument("--no-save-models", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    if args.synthetic:
        cases, climate = generate_synthetic_two_site()
        indices, source = None, "synthetic_two_site"
    else:
        if not args.cases:
            ap.error("--cases is required unless --synthetic")
        cases = load_icddrb_monthly(args.cases)
        climate = pd.read_csv(args.climate) if args.climate else None
        indices = pd.read_csv(args.indices) if args.indices else None
        source = "icddrb_das2023_supp_table3"

    panel = build_two_site_panel(cases, climate, is_synthetic=args.synthetic, indices=indices)
    feat = build_feature_matrix(panel, target_col=TARGET_COL, **FEATURE_KWARGS)
    loc, idx = local_climate_cols(feat.columns), index_cols(feat.columns)

    configs = {"local": dict(drop_features=idx, level_col=None, params=PARAMS_COUNT)}
    if idx:
        configs["+idx"] = dict(drop_features=[], level_col=None, params=PARAMS_COUNT)
    configs["+idx+level" if idx else "+level"] = dict(drop_features=[], level_col="level_12m",
                                                      params=PARAMS_LEVEL)

    folds: dict[int, dict[str, list[dict]]] = {lead: {} for lead in LEADS}
    for lead in LEADS:
        folds[lead].update(baselines(feat, lead, with_sarima=not args.no_sarima))
    for cname, cfg in configs.items():
        cv = run_cv_pipeline(feat, target_col=TARGET_COL, lead_weeks=LEADS, group_col="site",
                             split_kwargs=SPLIT_KWARGS, model_params=cfg["params"],
                             level_col=cfg["level_col"], drop_features=cfg["drop_features"])
        for lead in LEADS:
            for m, rs in cv[lead].items():
                folds[lead][f"{m}[{cname}]"] = rs

    # Pick the best ML config by mean MAE over leads (XGBoost)
    xgb_names = [f"xgboost[{c}]" for c in configs]
    best = min(xgb_names, key=lambda n: np.mean([np.mean([r["test_mae"] for r in folds[l][n]]) for l in LEADS]))
    best_cfg = configs[best[len("xgboost["):-1]]

    # Ablation on the best config (H1)
    abl_sets = {"no_local_climate": loc}
    if idx and best_cfg["drop_features"] == []:
        abl_sets["no_indices"] = idx
        abl_sets["no_climate_at_all"] = loc + idx
    if climate is not None:
        for aname, drop in abl_sets.items():
            cv = run_cv_pipeline(feat, target_col=TARGET_COL, lead_weeks=LEADS, group_col="site",
                                 split_kwargs=SPLIT_KWARGS, model_params=best_cfg["params"],
                                 level_col=best_cfg["level_col"],
                                 drop_features=best_cfg["drop_features"] + drop, models=("xgboost",))
            for lead in LEADS:
                folds[lead][f"ablation:{aname}"] = cv[lead]["xgboost"]

    # Summary with paired tests
    rows = []
    for lead in LEADS:
        sn = [r["test_mae"] for r in folds[lead]["seasonal_naive"]]
        ref = [r["test_mae"] for r in folds[lead][best]]
        for name, rs in folds[lead].items():
            mae = [r["test_mae"] for r in rs]
            rows.append({
                "lead_months": lead, "model": name,
                "mean_mae": np.mean(mae), "std_mae": np.std(mae),
                "mean_rmse": np.mean([r["test_rmse"] for r in rs]),
                "mean_f1": np.mean([r["f1"] for r in rs]),
                "mean_pr_auc": np.nanmean([r["pr_auc"] for r in rs]) if any(np.isfinite(r["pr_auc"]) for r in rs) else np.nan,
                "pct_folds_beating_seasonal_naive": np.mean(np.array(mae) < np.array(sn)),
                "p_vs_seasonal_naive": wilcoxon_p(mae, sn),
                "p_vs_best": wilcoxon_p(mae, ref) if name.startswith("ablation:") or name != best else np.nan,
                "n_folds": len(rs),
            })
    summary = pd.DataFrame(rows).sort_values(["lead_months", "mean_mae"])

    tag = "_SYNTHETIC" if args.synthetic else ""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = args.out / f"two_site{tag}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    panel.to_csv(out / "panel.csv", index=False)
    summary.to_csv(out / "cv_summary.csv", index=False)
    pd.DataFrame([{"lead_months": l, "model": n, "fold": r["fold"], "mae": r["test_mae"],
                   "rmse": r["test_rmse"], "f1": r["f1"], "pr_auc": r["pr_auc"]}
                  for l in LEADS for n, rs in folds[l].items() for r in rs]).to_csv(out / "cv_folds.csv", index=False)

    saved = []
    if not args.no_save_models:
        for lead in LEADS:
            dfl = shift_target(feat, TARGET_COL, lead, group_col="site")
            X, y = prepare_xy(dfl, TARGET_COL)
            X = X.drop(columns=[c for c in best_cfg["drop_features"] if c in X.columns])
            if best_cfg["level_col"]:
                y = pd.Series(np.log1p(y.to_numpy()) - np.log1p(dfl[best_cfg["level_col"]].clip(lower=0)
                              .fillna(y.mean()).to_numpy()), index=y.index)
            res = train_xgboost(X, y, params=best_cfg["params"]["xgboost"])
            name = f"two_site{tag.lower()}_xgboost_{lead}m"
            save_model({"model": res["model"], "features": list(X.columns),
                        "level_col": best_cfg["level_col"], "lead_months": lead}, name)
            saved.append(name)

    meta = {"data_source": source, "is_synthetic": args.synthetic, "created_utc": stamp,
            "n_months": int(len(panel)), "sites": sorted(panel["site"].unique()),
            "date_range": [str(panel["date"].min().date()), str(panel["date"].max().date())],
            "leads_months": LEADS, "split": SPLIT_KWARGS, "configs": list(configs),
            "best_config": best, "local_climate_features": loc, "index_features": idx,
            "saved_models": saved}
    (out / "run_meta.json").write_text(json.dumps(meta, indent=2, default=str))

    pd.set_option("display.width", 200)
    cols = ["lead_months", "model", "mean_mae", "mean_rmse", "mean_f1",
            "pct_folds_beating_seasonal_naive", "p_vs_seasonal_naive", "p_vs_best"]
    print(summary[cols].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nBest config: {best}\nResults → {out}")
    if args.synthetic:
        print("NOTE: synthetic data — these numbers only show the pipeline runs.")


if __name__ == "__main__":
    main()
