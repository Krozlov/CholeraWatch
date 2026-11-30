"""
Feature engineering for cholera/AWD forecasting.

Constructs the feature matrix from the merged panel dataset:
    - Rainfall lag features (1–8 weeks)
    - Flood extent / discharge features
    - Temperature anomalies and humidity
    - WASH access indicators
    - Population density
    - Seasonal features (monsoon flag, week-of-year)
    - Prior-period case counts (autoregressive)
    - Zero-shot classifier tag counts (text signals)
"""

import logging

import numpy as np
import pandas as pd

from src.config import MONSOON_MONTHS, RAINFALL_LAG_WEEKS

logger = logging.getLogger(__name__)


def add_rainfall_lags(
    df: pd.DataFrame,
    rainfall_col: str = "precipitation_mm",
    group_col: str = "district",
    lags: list[int] | None = None,
) -> pd.DataFrame:
    """
    Add lagged rainfall features per district.

    Creates columns: rainfall_lag_1, rainfall_lag_2, ..., rainfall_lag_8.
    Literature shows cholera effects at 0–8 week lags.
    """
    lags = lags or RAINFALL_LAG_WEEKS
    df = df.sort_values([group_col, "year", "week"]).copy()

    for lag in lags:
        col_name = f"rainfall_lag_{lag}"
        df[col_name] = df.groupby(group_col)[rainfall_col].shift(lag)
        logger.debug("Added %s", col_name)

    # Rolling cumulative rainfall (4-week window)
    df["rainfall_cumulative_4w"] = (
        df.groupby(group_col)[rainfall_col]
        .transform(lambda x: x.rolling(window=4, min_periods=1).sum())
    )
    return df


def add_flood_features(
    df: pd.DataFrame,
    discharge_col: str = "discharge_mean_m3s",
    group_col: str = "district",
) -> pd.DataFrame:
    """
    Add flood-related features:
        - discharge_anomaly: deviation from district long-term mean
        - flood_flag: binary flag if discharge exceeds 90th percentile
        - discharge_lag_1, discharge_lag_2: lagged discharge
    """
    df = df.copy()
    if discharge_col not in df.columns:
        logger.warning("Column '%s' not found — skipping flood features.", discharge_col)
        return df

    # Anomaly relative to district climatology
    district_mean = df.groupby(group_col)[discharge_col].transform("mean")
    district_std = df.groupby(group_col)[discharge_col].transform("std")
    df["discharge_anomaly"] = (df[discharge_col] - district_mean) / district_std.replace(0, 1)

    # Flood flag (90th percentile threshold per district)
    p90 = df.groupby(group_col)[discharge_col].transform(lambda x: x.quantile(0.90))
    df["flood_flag"] = (df[discharge_col] > p90).astype(int)

    # Lags
    for lag in [1, 2]:
        df[f"discharge_lag_{lag}"] = df.groupby(group_col)[discharge_col].shift(lag)

    return df


def add_temperature_features(
    df: pd.DataFrame,
    temp_col: str = "temp_c",
    rh_col: str = "rh_pct",
    group_col: str = "district",
) -> pd.DataFrame:
    """
    Add temperature anomaly and humidity features.
    """
    df = df.copy()

    if temp_col in df.columns:
        district_mean_temp = df.groupby(group_col)[temp_col].transform("mean")
        df["temp_anomaly"] = df[temp_col] - district_mean_temp

    if rh_col in df.columns:
        df["rh_lag_1"] = df.groupby(group_col)[rh_col].shift(1)

    return df


def add_seasonal_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add cyclical seasonal encoding and monsoon flag.
    """
    df = df.copy()

    # Cyclical encoding of week-of-year
    df["week_sin"] = np.sin(2 * np.pi * df["week"] / 52)
    df["week_cos"] = np.cos(2 * np.pi * df["week"] / 52)

    # Monsoon flag
    if "month" in df.columns:
        df["is_monsoon"] = df["month"].isin(MONSOON_MONTHS).astype(int)
    elif "is_monsoon" not in df.columns:
        df["is_monsoon"] = 0

    return df


def add_autoregressive_features(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    group_col: str = "district",
    lags: list[int] | None = None,
) -> pd.DataFrame:
    """
    Add lagged target (case count) features for autoregressive modeling.
    """
    lags = lags or [1, 2, 4]
    df = df.sort_values([group_col, "year", "week"]).copy()

    for lag in lags:
        df[f"cases_lag_{lag}"] = df.groupby(group_col)[target_col].shift(lag)

    # Rolling 4-week case mean
    df["cases_rolling_4w"] = (
        df.groupby(group_col)[target_col]
        .transform(lambda x: x.rolling(window=4, min_periods=1).mean())
    )
    return df


def add_wash_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add WASH infrastructure interaction features if WASH columns exist.
    """
    df = df.copy()
    if "safely_managed_sanitation_pct" in df.columns:
        # Sanitation deficit index: (100 - access) / 100
        df["sanitation_deficit"] = (100.0 - df["safely_managed_sanitation_pct"]) / 100.0

        # Flood-sanitation vulnerability interaction
        if "flood_flag" in df.columns:
            df["flood_sanitation_risk_interaction"] = df["flood_flag"] * df["sanitation_deficit"]
    return df


def add_population_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add log-transformed population density features.
    """
    df = df.copy()
    if "density_per_sqkm" in df.columns:
        df["log_population_density"] = np.log1p(df["density_per_sqkm"])
    return df


def add_text_signal_features(df: pd.DataFrame, text_signals_df: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Merge weekly zero-shot text classifier tag frequencies if provided.
    """
    df = df.copy()
    if text_signals_df is not None and not text_signals_df.empty:
        merge_keys = [k for k in ["year", "week", "district"] if k in text_signals_df.columns and k in df.columns]
        if merge_keys:
            df = df.merge(text_signals_df, on=merge_keys, how="left")
            signal_cols = [c for c in text_signals_df.columns if c not in merge_keys]
            df[signal_cols] = df[signal_cols].fillna(0)
    return df


def build_feature_matrix(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    text_signals_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Run the full feature engineering pipeline on a merged panel DataFrame.

    Returns the DataFrame with all derived features appended.
    """
    logger.info("Building feature matrix from %d rows...", len(df))

    df = add_rainfall_lags(df)
    df = add_flood_features(df)
    df = add_temperature_features(df)
    df = add_seasonal_features(df)
    df = add_wash_features(df)
    df = add_population_features(df)
    df = add_text_signal_features(df, text_signals_df=text_signals_df)
    df = add_autoregressive_features(df, target_col=target_col)

    n_features = len([c for c in df.columns if c not in ["district", "date", "year", "month", "week", target_col]])
    logger.info("Feature matrix: %d rows × %d features", len(df), n_features)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Feature engineering module ready. Call build_feature_matrix(df).")
