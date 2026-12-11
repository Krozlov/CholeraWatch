"""
Feature engineering for cholera/AWD forecasting.

Constructs the feature matrix from a merged panel. Works for both:
    - the weekly district panel (group_col="district", week column present)
    - the monthly two-site panel (group_col="site", no week column)

Leakage rule: every feature for the row dated t uses only data observed at
or before t. Climatological statistics (means, std, 90th percentiles) are
computed on an expanding window of PAST values per group, never on the full
series, so they are safe regardless of how the data is later split.

Features:
    - Rainfall lags and rolling cumulative rainfall
    - Flood / discharge anomaly, flood flag, lagged discharge
    - Temperature anomaly and humidity lag
    - WASH and population indicators
    - Seasonal encoding (week- or month-of-year) and monsoon flag
    - Prior-period case counts (autoregressive)
    - Zero-shot classifier tag counts (text signals)
"""

import logging

import numpy as np
import pandas as pd

from src.config import MONSOON_MONTHS, RAINFALL_LAG_WEEKS

logger = logging.getLogger(__name__)

# Minimum past observations before a climatological statistic is reported.
DEFAULT_MIN_HISTORY = 12


def _sort_time(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """Sort by group then time (date if present, else year/week)."""
    if "date" in df.columns:
        keys = [group_col, "date"]
    else:
        keys = [group_col] + [c for c in ("year", "week", "month") if c in df.columns]
    return df.sort_values(keys)


def _past_expanding(
    df: pd.DataFrame, col: str, group_col: str, stat: str, min_history: int, q: float = 0.9,
) -> pd.Series:
    """
    Expanding statistic of PAST values per group (excludes the current row).

    stat: "mean", "std" or "quantile".
    """
    def f(x: pd.Series) -> pd.Series:
        exp = x.shift(1).expanding(min_periods=min_history)
        if stat == "mean":
            return exp.mean()
        if stat == "std":
            return exp.std()
        if stat == "quantile":
            return exp.quantile(q)
        raise ValueError(stat)

    return df.groupby(group_col)[col].transform(f)


def add_rainfall_lags(
    df: pd.DataFrame,
    rainfall_col: str = "precipitation_mm",
    group_col: str = "district",
    lags: list[int] | None = None,
    rolling_window: int = 4,
) -> pd.DataFrame:
    """
    Add lagged rainfall features per group.

    Creates rainfall_lag_<k> for each lag and rainfall_cumulative_<w>p, the
    rolling sum over the last ``rolling_window`` periods (including current).
    """
    lags = lags or RAINFALL_LAG_WEEKS
    df = _sort_time(df, group_col).copy()
    if rainfall_col not in df.columns:
        logger.warning("Column '%s' not found — skipping rainfall features.", rainfall_col)
        return df

    for lag in lags:
        df[f"rainfall_lag_{lag}"] = df.groupby(group_col)[rainfall_col].shift(lag)

    # Name kept as "_4w" for the weekly panel so existing models/API keep working.
    name = "rainfall_cumulative_4w" if rolling_window == 4 else f"rainfall_cumulative_{rolling_window}p"
    df[name] = (
        df.groupby(group_col)[rainfall_col]
        .transform(lambda x: x.rolling(window=rolling_window, min_periods=1).sum())
    )
    return df


def add_flood_features(
    df: pd.DataFrame,
    discharge_col: str = "discharge_mean_m3s",
    group_col: str = "district",
    min_history: int = DEFAULT_MIN_HISTORY,
) -> pd.DataFrame:
    """
    Add flood-related features (past-only climatology):
        - discharge_anomaly: z-score vs. the group's PAST mean/std
        - flood_flag: discharge above the group's PAST 90th percentile
        - discharge_lag_1, discharge_lag_2
    """
    df = _sort_time(df, group_col).copy()
    if discharge_col not in df.columns:
        logger.warning("Column '%s' not found — skipping flood features.", discharge_col)
        return df

    past_mean = _past_expanding(df, discharge_col, group_col, "mean", min_history)
    past_std = _past_expanding(df, discharge_col, group_col, "std", min_history)
    df["discharge_anomaly"] = (df[discharge_col] - past_mean) / past_std.replace(0, np.nan)

    past_p90 = _past_expanding(df, discharge_col, group_col, "quantile", min_history, q=0.9)
    df["flood_flag"] = (df[discharge_col] > past_p90).astype(int)  # NaN threshold -> 0

    for lag in [1, 2]:
        df[f"discharge_lag_{lag}"] = df.groupby(group_col)[discharge_col].shift(lag)

    return df


def add_temperature_features(
    df: pd.DataFrame,
    temp_col: str = "temp_c",
    rh_col: str = "rh_pct",
    group_col: str = "district",
    min_history: int = DEFAULT_MIN_HISTORY,
) -> pd.DataFrame:
    """Add temperature anomaly (vs. PAST group mean) and lagged humidity."""
    df = _sort_time(df, group_col).copy()

    if temp_col in df.columns:
        past_mean = _past_expanding(df, temp_col, group_col, "mean", min_history)
        df["temp_anomaly"] = df[temp_col] - past_mean

    if rh_col in df.columns:
        df["rh_lag_1"] = df.groupby(group_col)[rh_col].shift(1)

    return df


def add_seasonal_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add cyclical seasonal encoding and monsoon flag.

    Uses week-of-year when a ``week`` column exists, otherwise month-of-year.
    """
    df = df.copy()

    if "week" in df.columns:
        df["week_sin"] = np.sin(2 * np.pi * df["week"] / 52)
        df["week_cos"] = np.cos(2 * np.pi * df["week"] / 52)
    elif "month" in df.columns:
        df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
        df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)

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
    rolling_window: int = 4,
) -> pd.DataFrame:
    """
    Add lagged target (case count) features.

    cases_rolling_<w> includes the current period's count, which is known at
    forecast time t. Targets are shifted to t+lead later, so this is not leakage.
    """
    lags = lags or [1, 2, 4]
    df = _sort_time(df, group_col).copy()

    for lag in lags:
        df[f"cases_lag_{lag}"] = df.groupby(group_col)[target_col].shift(lag)

    name = "cases_rolling_4w" if rolling_window == 4 else f"cases_rolling_{rolling_window}p"
    df[name] = (
        df.groupby(group_col)[target_col]
        .transform(lambda x: x.rolling(window=rolling_window, min_periods=1).mean())
    )
    return df


def add_wash_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add WASH infrastructure interaction features if WASH columns exist."""
    df = df.copy()
    if "safely_managed_sanitation_pct" in df.columns:
        df["sanitation_deficit"] = (100.0 - df["safely_managed_sanitation_pct"]) / 100.0
        if "flood_flag" in df.columns:
            df["flood_sanitation_risk_interaction"] = df["flood_flag"] * df["sanitation_deficit"]
    return df


def add_population_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add log-transformed population density features."""
    df = df.copy()
    if "density_per_sqkm" in df.columns:
        df["log_population_density"] = np.log1p(df["density_per_sqkm"])
    return df


def add_text_signal_features(
    df: pd.DataFrame, text_signals_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Merge zero-shot text classifier tag frequencies if provided."""
    df = df.copy()
    if text_signals_df is not None and not text_signals_df.empty:
        merge_keys = [
            k for k in ["year", "week", "month", "district", "site"]
            if k in text_signals_df.columns and k in df.columns
        ]
        if merge_keys:
            df = df.merge(text_signals_df, on=merge_keys, how="left")
            signal_cols = [c for c in text_signals_df.columns if c not in merge_keys]
            df[signal_cols] = df[signal_cols].fillna(0)
    return df


def build_feature_matrix(
    df: pd.DataFrame,
    target_col: str = "awd_cases",
    text_signals_df: pd.DataFrame | None = None,
    group_col: str = "district",
    rainfall_lags: list[int] | None = None,
    case_lags: list[int] | None = None,
    rolling_window: int = 4,
    min_history: int = DEFAULT_MIN_HISTORY,
) -> pd.DataFrame:
    """
    Run the full feature engineering pipeline on a merged panel DataFrame.

    Defaults reproduce the weekly district setup. For the monthly two-site
    panel use e.g. group_col="site", rainfall_lags=[1, 2, 3],
    case_lags=[1, 2, 3, 12], rolling_window=3.
    """
    logger.info("Building feature matrix from %d rows...", len(df))

    df = add_rainfall_lags(df, group_col=group_col, lags=rainfall_lags, rolling_window=rolling_window)
    df = add_flood_features(df, group_col=group_col, min_history=min_history)
    df = add_temperature_features(df, group_col=group_col, min_history=min_history)
    df = add_seasonal_features(df)
    df = add_wash_features(df)
    df = add_population_features(df)
    df = add_text_signal_features(df, text_signals_df=text_signals_df)
    df = add_autoregressive_features(
        df, target_col=target_col, group_col=group_col, lags=case_lags, rolling_window=rolling_window,
    )

    id_cols = {"district", "site", "date", "year", "month", "week", target_col}
    n_features = len([c for c in df.columns if c not in id_cols])
    logger.info("Feature matrix: %d rows × %d features", len(df), n_features)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Feature engineering module ready. Call build_feature_matrix(df).")
