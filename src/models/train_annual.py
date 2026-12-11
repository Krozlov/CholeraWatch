"""Annual panel models for published Bangladesh district cholera counts."""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import MODELS_DIR
from src.pipeline.clean import build_district_annual_panel

logger = logging.getLogger(__name__)


def evaluate_annual_baseline(df: pd.DataFrame | None = None) -> dict:
    """Leave-one-year-out evaluation; 2017–2020 allows only four folds."""
    panel = build_district_annual_panel(df)
    panel = panel.dropna(subset=["awd_cases", "year", "district"]).copy()
    panel["awd_cases"] = pd.to_numeric(panel["awd_cases"], errors="raise")
    if panel["year"].nunique() < 3 or panel["district"].nunique() < 10:
        raise ValueError("Need multiple years and districts for annual evaluation.")

    feature_cols = [c for c in ["district", "precipitation_mm", "temp_c", "rh_pct", "flood_flag", "population"] if c in panel.columns]
    categorical = [c for c in ["district"] if c in feature_cols]
    numeric = [c for c in feature_cols if c not in categorical]
    years = sorted(panel["year"].unique())
    folds = []

    for year in years:
        train = panel[panel["year"] != year]
        test = panel[panel["year"] == year]
        if train.empty or test.empty:
            continue
        X_train, X_test = train[feature_cols], test[feature_cols]
        y_train, y_test = train["awd_cases"], test["awd_cases"]
        district_means = train.groupby("district")["awd_cases"].mean()
        base_pred = test["district"].map(district_means).fillna(float(train["awd_cases"].mean())).to_numpy()

        ridge_prep = ColumnTransformer([
            ("district", OneHotEncoder(handle_unknown="ignore"), categorical),
            ("numeric", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric),
        ])
        rf_prep = ColumnTransformer([
            ("district", OneHotEncoder(handle_unknown="ignore"), categorical),
            ("numeric", SimpleImputer(strategy="median"), numeric),
        ])
        ridge = make_pipeline(ridge_prep, Ridge(alpha=10.0))
        rf = make_pipeline(rf_prep, RandomForestRegressor(
            n_estimators=300, min_samples_leaf=3, max_features=0.8, random_state=42, n_jobs=-1
        ))
        ridge.fit(X_train, y_train)
        rf.fit(X_train, y_train)
        ridge_pred = np.maximum(0, ridge.predict(X_test))
        rf_pred = np.maximum(0, rf.predict(X_test))

        def metrics(pred):
            return {
                "mae": round(float(mean_absolute_error(y_test, pred)), 3),
                "rmse": round(float(np.sqrt(mean_squared_error(y_test, pred))), 3),
            }

        folds.append({
            "test_year": int(year),
            "n_train": int(len(train)),
            "n_test": int(len(test)),
            "district_mean_baseline": metrics(base_pred),
            "ridge": metrics(ridge_pred),
            "random_forest": metrics(rf_pred),
        })

    result = {
        "outcome": "annual observed cholera case counts by district",
        "source": "published BBS-derived data; see dataset metadata",
        "temporal_resolution": "annual",
        "evaluation": "leave-one-year-out (train on 3 years, test on held-out year)",
        "warning": "Only four years; results are exploratory and not weekly forecasts.",
        "years": [int(y) for y in years],
        "districts": int(panel["district"].nunique()),
        "folds": folds,
    }
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    with open(MODELS_DIR / "annual_evaluation.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    results = evaluate_annual_baseline()
    print(json.dumps(results, indent=2))
