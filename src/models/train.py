"""
Train ML models for cholera/AWD forecasting.

Implements:
    - XGBoost (primary)
    - Random Forest
    - Time-aware cross-validation (rolling-origin / expanding window)
    - Hyperparameter tuning via Optuna (optional)

All validation is time-based — no random shuffling.
"""

import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

from src.config import MODELS_DIR

logger = logging.getLogger(__name__)


# ── Time-aware splits ────────────────────────────────────────

def rolling_origin_splits(
    df: pd.DataFrame,
    date_col: str = "date",
    min_train_weeks: int = 104,   # minimum training periods (weeks for the weekly panel)
    test_weeks: int = 4,          # periods per test window
    step_weeks: int = 4,          # slide forward by this many periods
    gap_weeks: int = 0,           # periods dropped between train and test (set = forecast lead)
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """
    Generate expanding-window train/test splits.

    "Weeks" here means distinct values of ``date_col`` (periods), so the same
    function works for the monthly two-site panel.

    Each fold:
        - Train: periods [0, cutoff - gap)
        - Test:  periods [cutoff, cutoff + test_weeks)

    When the target has been shifted forward by ``lead`` periods, a training
    row dated t carries the outcome at t + lead. Without a gap, the last
    ``lead`` training rows would carry outcomes from inside the test window
    (label leakage). Pass ``gap_weeks=lead`` to rule this out.
    """
    if gap_weeks < 0:
        raise ValueError("gap_weeks must be >= 0")
    df = df.sort_values(date_col).copy()
    dates = np.sort(df[date_col].unique())

    splits = []
    cutoff_idx = min_train_weeks + gap_weeks

    while cutoff_idx + test_weeks <= len(dates):
        train_end_date = dates[cutoff_idx - gap_weeks]          # exclusive
        test_dates = dates[cutoff_idx:cutoff_idx + test_weeks]  # exactly test_weeks periods

        train = df[df[date_col] < train_end_date]
        test = df[df[date_col].isin(test_dates)]

        if len(train) > 0 and len(test) > 0:
            splits.append((train, test))

        cutoff_idx += step_weeks

    logger.info(
        "Generated %d rolling-origin splits (min_train=%d, test=%d, step=%d, gap=%d periods)",
        len(splits), min_train_weeks, test_weeks, step_weeks, gap_weeks,
    )
    return splits


def shift_target(
    df: pd.DataFrame,
    target_col: str,
    lead: int,
    group_col: str = "district",
    date_col: str = "date",
) -> pd.DataFrame:
    """
    Replace ``target_col`` with its value ``lead`` periods ahead, per group.

    Rows are sorted by (group, date) first so the shift follows time order.
    Rows whose future outcome is unknown are dropped.
    """
    out = df.sort_values([group_col, date_col]).copy()
    out[target_col] = out.groupby(group_col)[target_col].shift(-lead)
    return out.dropna(subset=[target_col])


# ── Feature / target separation ──────────────────────────────

EXCLUDE_COLS = {"district", "site", "date", "year", "month", "week", "is_synthetic_benchmark"}


def prepare_xy(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    exclude_cols: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Split DataFrame into feature matrix X and target y."""
    exclude = (exclude_cols or EXCLUDE_COLS) | {target_col}
    feature_cols = [c for c in df.columns if c not in exclude]
    X = df[feature_cols].copy()
    y = df[target_col].copy()

    # Fill remaining NaNs with 0 (from lag features at start of series)
    X = X.fillna(0)
    return X, y


# ── XGBoost ──────────────────────────────────────────────────

def train_xgboost(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame | None = None,
    y_test: pd.Series | None = None,
    params: dict | None = None,
) -> dict:
    """
    Train an XGBoost regressor.

    Args:
        X_train, y_train: Training data.
        X_test, y_test: Optional test data for early stopping.
        params: XGBoost hyperparameters (uses sensible defaults).

    Returns:
        Dict with 'model', 'predictions', 'train_mae'.
    """
    import xgboost as xgb

    default_params = {
        "n_estimators": 500,
        "max_depth": 6,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "min_child_weight": 5,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
        "random_state": 42,
        "n_jobs": -1,
    }
    if params:
        default_params.update(params)

    model = xgb.XGBRegressor(**default_params)

    fit_kwargs = {}
    if X_test is not None and y_test is not None:
        fit_kwargs["eval_set"] = [(X_test, y_test)]
        fit_kwargs["verbose"] = False

    model.fit(X_train, y_train, **fit_kwargs)

    train_pred = model.predict(X_train)
    train_mae = mean_absolute_error(y_train, train_pred)

    result = {
        "model": model,
        "train_mae": train_mae,
        "feature_names": list(X_train.columns),
    }

    if X_test is not None:
        test_pred = model.predict(X_test)
        result["predictions"] = test_pred
        if y_test is not None:
            result["test_mae"] = mean_absolute_error(y_test, test_pred)
            result["test_rmse"] = np.sqrt(mean_squared_error(y_test, test_pred))

    logger.info("XGBoost trained. Train MAE=%.3f", train_mae)
    return result


# ── Random Forest ────────────────────────────────────────────

def train_random_forest(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame | None = None,
    y_test: pd.Series | None = None,
    params: dict | None = None,
) -> dict:
    """
    Train a Random Forest regressor.

    Returns:
        Dict with 'model', 'predictions', 'train_mae'.
    """
    default_params = {
        "n_estimators": 300,
        "max_depth": 12,
        "min_samples_leaf": 5,
        "max_features": 0.7,
        "random_state": 42,
        "n_jobs": -1,
    }
    if params:
        default_params.update(params)

    model = RandomForestRegressor(**default_params)
    model.fit(X_train, y_train)

    train_pred = model.predict(X_train)
    train_mae = mean_absolute_error(y_train, train_pred)

    result = {
        "model": model,
        "train_mae": train_mae,
        "feature_names": list(X_train.columns),
    }

    if X_test is not None:
        test_pred = model.predict(X_test)
        result["predictions"] = test_pred
        if y_test is not None:
            result["test_mae"] = mean_absolute_error(y_test, test_pred)
            result["test_rmse"] = np.sqrt(mean_squared_error(y_test, test_pred))

    logger.info("Random Forest trained. Train MAE=%.3f", train_mae)
    return result


# ── Full cross-validated training pipeline ───────────────────

def run_cv_pipeline(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    lead_weeks: list[int] | None = None,
    group_col: str = "district",
    split_kwargs: dict | None = None,
    model_params: dict[str, dict] | None = None,
    models: tuple[str, ...] = ("xgboost", "random_forest"),
    level_col: str | None = None,
    drop_features: list[str] | None = None,
) -> dict:
    """
    Run the full cross-validated training pipeline.

    level_col: if given, models learn log1p(y[t+lead]) - log1p(level[t]) — the
        change relative to the recent level known at time t — and predictions
        are back-transformed to counts before scoring. This lets tree models
        follow level shifts (e.g. the post-2010 drop) they cannot extrapolate.
    drop_features: feature columns to leave out (for ablations).

    For each lead time, shifts the target forward per group, builds
    rolling-origin folds with a gap equal to the lead (no label leakage),
    and trains each requested model on every fold.

    Args:
        group_col: "district" for the weekly panel, "site" for the two-site panel.
        split_kwargs: overrides for rolling_origin_splits (e.g. monthly sizes).
        model_params: {"xgboost": {...}, "random_forest": {...}} hyperparameter overrides.

    Returns:
        Nested dict: {lead_time: {model_name: [fold_results]}}.
    """
    from src.models.evaluate import outbreak_metrics

    lead_weeks = lead_weeks or [1, 2, 4]
    split_kwargs = dict(split_kwargs or {})
    model_params = model_params or {}
    trainers = {"xgboost": train_xgboost, "random_forest": train_random_forest}
    all_results = {}

    for lead in lead_weeks:
        logger.info("=== Lead time: %d periods ===", lead)

        df_lead = shift_target(df, target_col, lead, group_col=group_col)
        splits = rolling_origin_splits(df_lead, gap_weeks=lead, **split_kwargs)
        lead_results = {m: [] for m in models}

        for fold_idx, (train_df, test_df) in enumerate(splits):
            X_train, y_train = prepare_xy(train_df, target_col)
            X_test, y_test = prepare_xy(test_df, target_col)
            if drop_features:
                X_train = X_train.drop(columns=[c for c in drop_features if c in X_train.columns])
                X_test = X_test.drop(columns=[c for c in drop_features if c in X_test.columns])

            for model_name in models:
                if level_col:
                    lvl_tr = np.log1p(train_df[level_col].clip(lower=0).fillna(y_train.mean()).to_numpy())
                    lvl_te = np.log1p(test_df[level_col].clip(lower=0).fillna(y_train.mean()).to_numpy())
                    y_tr_model = pd.Series(np.log1p(y_train.to_numpy()) - lvl_tr, index=y_train.index)
                    result = trainers[model_name](
                        X_train, y_tr_model, X_test, None, params=model_params.get(model_name),
                    )
                    preds = np.clip(np.expm1(result["predictions"] + lvl_te), 0, None)
                    result["predictions"] = preds
                    result["test_mae"] = mean_absolute_error(y_test, preds)
                    result["test_rmse"] = np.sqrt(mean_squared_error(y_test, preds))
                else:
                    result = trainers[model_name](
                        X_train, y_train, X_test, y_test, params=model_params.get(model_name),
                    )
                result["fold"] = fold_idx
                result["test_start"] = test_df["date"].min()
                result["test_end"] = test_df["date"].max()
                result["y_test"] = y_test.to_numpy()
                # Outbreak threshold comes from the training targets only.
                result.update(outbreak_metrics(
                    y_test.to_numpy(), result["predictions"], y_train=y_train.to_numpy(),
                ))
                lead_results[model_name].append(result)

        all_results[lead] = lead_results

        for model_name in models:
            maes = [r["test_mae"] for r in lead_results[model_name] if "test_mae" in r]
            if maes:
                logger.info(
                    "Lead %d — %s: mean MAE=%.3f ± %.3f across %d folds",
                    lead, model_name, np.mean(maes), np.std(maes), len(maes),
                )

    return all_results


# ── Save / load ──────────────────────────────────────────────

def save_model(model, name: str, out_dir: Path | None = None) -> Path:
    """Persist a trained model to disk."""
    out_dir = out_dir or MODELS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.pkl"
    with open(path, "wb") as f:
        pickle.dump(model, f)
    logger.info("Model saved → %s", path)
    return path


def load_model(name: str, model_dir: Path | None = None):
    """Load a trained model from disk."""
    model_dir = model_dir or MODELS_DIR
    path = model_dir / f"{name}.pkl"
    with open(path, "rb") as f:
        return pickle.load(f)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Training module ready. Call run_cv_pipeline(df) with merged panel data.")
