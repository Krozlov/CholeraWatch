"""
Model evaluation, comparison, and interpretability.

Implements:
    - Metric computation (MAE, RMSE, F1, PR-AUC)
    - Model comparison tables
    - SHAP analysis and feature importance
    - Ablation study (with vs. without flood/climate features)
    - Visualization exports for the research paper
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    average_precision_score,
)

from src.config import PAPER_FIGURES

logger = logging.getLogger(__name__)


# ── Regression metrics ───────────────────────────────────────

def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Compute MAE and RMSE."""
    return {
        "mae": mean_absolute_error(y_true, y_pred),
        "rmse": np.sqrt(mean_squared_error(y_true, y_pred)),
        "n": len(y_true),
    }


# ── Classification metrics (outbreak flag) ───────────────────

def outbreak_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    threshold_percentile: float = 90,
    y_train: np.ndarray | None = None,
) -> dict:
    """
    Convert regression predictions to outbreak flags and compute
    precision, recall, F1, and PR-AUC.

    An 'outbreak' is defined as cases above the given percentile of the
    TRAINING targets (``y_train``). Setting the threshold from the evaluation
    data itself would use information not available at forecast time; that
    fallback is kept only for backward compatibility and logs a warning.
    """
    if y_train is not None and len(y_train) > 0:
        threshold = float(np.percentile(y_train, threshold_percentile))
        threshold_source = "train"
    else:
        logger.warning("outbreak_metrics: no y_train given; threshold taken from y_true (leaky).")
        threshold = float(np.percentile(y_true, threshold_percentile))
        threshold_source = "eval"

    true_flags = (np.asarray(y_true) > threshold).astype(int)
    pred_flags = (np.asarray(y_pred) > threshold).astype(int)

    prec, rec, f1, _ = precision_recall_fscore_support(
        true_flags, pred_flags, average="binary", zero_division=0,
    )

    # PR-AUC uses continuous predictions; undefined when the window has no outbreaks.
    pr_auc = average_precision_score(true_flags, y_pred) if true_flags.sum() > 0 else np.nan

    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "pr_auc": pr_auc,
        "outbreak_threshold": threshold,
        "threshold_source": threshold_source,
        "n_outbreaks": int(true_flags.sum()),
    }


# ── Model comparison ────────────────────────────────────────

def compare_models(cv_results: dict) -> pd.DataFrame:
    """
    Build a comparison table from run_cv_pipeline() output.

    Returns DataFrame: lead_weeks, model, mean_mae, std_mae, mean_rmse, std_rmse.
    """
    rows = []
    for lead, models in cv_results.items():
        for model_name, folds in models.items():
            maes = [f["test_mae"] for f in folds if "test_mae" in f]
            rmses = [f["test_rmse"] for f in folds if "test_rmse" in f]
            f1s = [f["f1"] for f in folds if "f1" in f]
            praucs = [f["pr_auc"] for f in folds if "pr_auc" in f]
            rows.append({
                "lead_weeks": lead,
                "model": model_name,
                "mean_mae": np.mean(maes) if maes else np.nan,
                "std_mae": np.std(maes) if maes else np.nan,
                "mean_rmse": np.mean(rmses) if rmses else np.nan,
                "std_rmse": np.std(rmses) if rmses else np.nan,
                "mean_f1": np.mean(f1s) if f1s else np.nan,
                "mean_pr_auc": np.nanmean(praucs) if praucs and not np.all(np.isnan(praucs)) else np.nan,
                "n_folds": len(maes),
            })

    df = pd.DataFrame(rows).sort_values(["lead_weeks", "mean_mae"])
    logger.info("Model comparison table:\n%s", df.to_string(index=False))
    return df


# ── SHAP analysis ────────────────────────────────────────────

def compute_shap_values(model, X: pd.DataFrame) -> dict:
    """
    Compute SHAP values for a tree-based model.

    Uses TreeSHAP (fast, exact for tree models).
    Returns dict with 'shap_values', 'feature_names', 'expected_value'.
    """
    import shap

    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X)

    # Feature importance (mean |SHAP|)
    importance = pd.DataFrame({
        "feature": X.columns,
        "mean_abs_shap": np.abs(shap_values).mean(axis=0),
    }).sort_values("mean_abs_shap", ascending=False)

    logger.info("Top 10 SHAP features:\n%s", importance.head(10).to_string(index=False))

    return {
        "shap_values": shap_values,
        "feature_names": list(X.columns),
        "expected_value": explainer.expected_value,
        "importance": importance,
    }


def plot_shap_summary(shap_result: dict, X: pd.DataFrame, save_path: Path | None = None):
    """Generate SHAP summary plot (beeswarm)."""
    import shap
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    shap.summary_plot(
        shap_result["shap_values"],
        X,
        show=False,
        max_display=15,
    )

    if save_path:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(save_path, dpi=300, bbox_inches="tight")
        logger.info("SHAP summary plot saved → %s", save_path)
    plt.close()


# ── Ablation study ───────────────────────────────────────────

CLIMATE_FEATURES = [
    "precipitation_mm", "temp_c", "dewpoint_c", "rh_pct", "temp_anomaly",
]
FLOOD_FEATURES = [
    "discharge_mean_m3s", "discharge_max_m3s", "discharge_anomaly", "flood_flag",
    "flood_sanitation_risk_interaction",
]


def run_ablation(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    lead_weeks: int = 4,
    group_col: str = "district",
    split_kwargs: dict | None = None,
    model_params: dict | None = None,
) -> pd.DataFrame:
    """
    Ablation study: compare model performance WITH vs WITHOUT
    flood and climate features (tests H1).

    Returns DataFrame with ablation results.
    """
    from src.models.train import prepare_xy, rolling_origin_splits, shift_target, train_xgboost

    # Identify which ablation features exist in the data
    climate_in_data = [c for c in CLIMATE_FEATURES if c in df.columns]
    flood_in_data = [c for c in FLOOD_FEATURES if c in df.columns]
    lag_climate = [c for c in df.columns if c.startswith(("rainfall_lag_", "rainfall_cumulative", "rh_lag_"))]
    lag_flood = [c for c in df.columns if c.startswith("discharge_lag_")]
    all_ablation = set(climate_in_data + flood_in_data + lag_climate + lag_flood)

    scenarios = {
        "all_features": None,  # None = drop nothing
        "no_climate": set(climate_in_data + lag_climate),
        "no_flood": set(flood_in_data + lag_flood),
        "no_climate_no_flood": all_ablation,
    }

    # Shift target
    df_lead = shift_target(df, target_col, lead_weeks, group_col=group_col)
    splits = rolling_origin_splits(df_lead, gap_weeks=lead_weeks, **(split_kwargs or {}))
    rows = []

    for scenario_name, drop_cols in scenarios.items():
        if scenario_name != "all_features" and not drop_cols:
            logger.info("Ablation: skipping '%s' (no such features in data).", scenario_name)
            continue
        maes, rmses = [], []

        for train_df, test_df in splits:
            if drop_cols:
                train_df = train_df.drop(columns=[c for c in drop_cols if c in train_df.columns])
                test_df = test_df.drop(columns=[c for c in drop_cols if c in test_df.columns])

            X_train, y_train = prepare_xy(train_df, target_col)
            X_test, y_test = prepare_xy(test_df, target_col)

            result = train_xgboost(X_train, y_train, X_test, y_test, params=model_params)
            if "test_mae" in result:
                maes.append(result["test_mae"])
                rmses.append(result["test_rmse"])

        rows.append({
            "scenario": scenario_name,
            "mean_mae": np.mean(maes) if maes else np.nan,
            "std_mae": np.std(maes) if maes else np.nan,
            "mean_rmse": np.mean(rmses) if rmses else np.nan,
            "n_folds": len(maes),
        })

    ablation_df = pd.DataFrame(rows)
    logger.info("Ablation results (lead=%dw):\n%s", lead_weeks, ablation_df.to_string(index=False))
    return ablation_df


# ── Export figures ────────────────────────────────────────────

def export_comparison_chart(comparison_df: pd.DataFrame, save_path: Path | None = None):
    """Export a grouped bar chart comparing model MAEs across lead times."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    save_path = save_path or PAPER_FIGURES / "model_comparison.png"
    save_path.parent.mkdir(parents=True, exist_ok=True)

    pivot = comparison_df.pivot(index="lead_weeks", columns="model", values="mean_mae")
    ax = pivot.plot(kind="bar", figsize=(8, 5), rot=0)
    ax.set_xlabel("Lead Time (weeks)")
    ax.set_ylabel("Mean Absolute Error")
    ax.set_title("Model Comparison: MAE by Lead Time")
    ax.legend(title="Model")

    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()
    logger.info("Comparison chart saved → %s", save_path)
