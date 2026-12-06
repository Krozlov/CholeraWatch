"""
Data cleaning and alignment.

Merges health, climate, flood, and socioeconomic data into a single
district-week (or district-month) panel dataset for modeling.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_PROCESSED, DATA_RAW

logger = logging.getLogger(__name__)


def standardize_district_names(df: pd.DataFrame, col: str = "district") -> pd.DataFrame:
    """Normalize district names: lowercase, strip whitespace, fix known aliases."""
    alias_map = {
        "chittagong": "chattogram",
        "comilla": "cumilla",
        "jessore": "jashore",
        "bogra": "bogura",
        "munshiganj": "munshiganj",
    }
    df = df.copy()
    df[col] = df[col].str.strip().str.lower()
    df[col] = df[col].replace(alias_map)
    return df


def add_time_columns(df: pd.DataFrame, date_col: str = "date") -> pd.DataFrame:
    """Add year, month, week, and monsoon flag columns from a date column."""
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col])
    df["year"] = df[date_col].dt.year
    df["month"] = df[date_col].dt.month
    df["week"] = df[date_col].dt.isocalendar().week.astype(int)
    df["is_monsoon"] = df["month"].isin([6, 7, 8, 9]).astype(int)
    return df


def resample_to_weekly(df: pd.DataFrame, date_col: str = "date", group_col: str = "district") -> pd.DataFrame:
    """Resample daily data to weekly frequency per district."""
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.set_index(date_col)

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    agg_dict = {c: "mean" for c in numeric_cols}

    weekly = (
        df.groupby(group_col)
        .resample("W")
        .agg(agg_dict)
        .reset_index()
    )
    return weekly


def merge_datasets(
    health_df: pd.DataFrame,
    climate_df: pd.DataFrame,
    flood_df: pd.DataFrame | None = None,
    on: list[str] | None = None,
) -> pd.DataFrame:
    """
    Merge health, climate, and flood datasets on shared keys.

    Default merge keys: ['district', 'year', 'week'].
    """
    on = on or ["district", "year", "week"]

    merged = health_df.merge(climate_df, on=on, how="left", suffixes=("", "_climate"))

    if flood_df is not None:
        merged = merged.merge(flood_df, on=on, how="left", suffixes=("", "_flood"))

    logger.info("Merged dataset: %d rows × %d columns", *merged.shape)
    return merged


def save_processed(df: pd.DataFrame, filename: str = "merged_panel.parquet") -> Path:
    """Save processed dataframe to CSV and Parquet in data/processed/."""
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    
    # Save CSV
    csv_filename = Path(filename).with_suffix(".csv")
    csv_path = DATA_PROCESSED / csv_filename
    df.to_csv(csv_path, index=False)
    logger.info("Saved processed CSV: %s (%d rows)", csv_path, len(df))

    # Save Parquet if engine available
    parquet_path = DATA_PROCESSED / filename
    try:
        df.to_parquet(parquet_path, index=False)
        logger.info("Saved processed Parquet: %s (%d rows)", parquet_path, len(df))
    except Exception as e:
        logger.warning("Could not write Parquet (pyarrow/fastparquet not installed): %s", e)

    return csv_path


def load_processed(filename: str = "merged_panel") -> pd.DataFrame:
    """Load processed panel dataset from Parquet or CSV."""
    parquet_path = DATA_PROCESSED / f"{filename}.parquet"
    csv_path = DATA_PROCESSED / f"{filename}.csv"

    if parquet_path.exists():
        try:
            return pd.read_parquet(parquet_path)
        except Exception:
            pass
    if csv_path.exists():
        return pd.read_csv(csv_path)

    logger.warning("No processed dataset found at %s or %s", parquet_path, csv_path)
    return pd.DataFrame()


def _load_climate_panel() -> pd.DataFrame:
    path = DATA_RAW / "nasa_power_weekly_district.csv"
    if not path.exists():
        logger.error("Missing %s — run: python -m src.pipeline.ingest_open_access", path)
        return pd.DataFrame()
    df = pd.read_csv(path)
    df = standardize_district_names(df)
    if "date" in df.columns:
        df = add_time_columns(df)
    elif "year" in df.columns and "week" in df.columns:
        df["date"] = pd.to_datetime(
            df["year"].astype(str) + df["week"].astype(str).str.zfill(2) + "1",
            format="%Y%W%w",
            errors="coerce",
        )
        df = add_time_columns(df)
    return df


def _attach_population(df: pd.DataFrame) -> pd.DataFrame:
    from src.pipeline.ingest_population import load_district_population

    pop = load_district_population()
    if pop.empty:
        return df
    df = df.merge(pop, on="district", how="left")
    if "population" in df.columns:
        by_dist = df.drop_duplicates("district").set_index("district")["population"]
        total = float(by_dist.sum())
        if total > 0:
            df["population_share"] = df["district"].map(by_dist) / total
    return df


def _attach_district_annual_cases(df: pd.DataFrame) -> pd.DataFrame:
    """Merge published district-year cholera counts; never expand to fake weeks."""
    from src.pipeline.ingest_health import load_public_district_waterborne

    health = load_public_district_waterborne()
    if health.empty:
        logger.warning("No public district annual cholera series loaded")
        return df
    health = health.rename(columns={"cholera_cases": "awd_cases"})
    df = df.merge(health, on=["district", "year"], how="left", validate="many_to_one")
    df["health_source"] = df["health_source"].fillna("NASA POWER climate only; no district health outcome")
    df["outcome_temporal_resolution"] = df["outcome_temporal_resolution"].fillna("unavailable")
    return df


def _attach_national_health(df: pd.DataFrame) -> pd.DataFrame:
    """Retain national WHO totals separately; do not allocate them to districts."""
    paths = [DATA_RAW / "who_cholera_bangladesh.csv", DATA_RAW / "who_gho_cholera_bgd.csv"]
    for path in paths:
        if not path.exists():
            continue
        health = pd.read_csv(path)
        if "cases" not in health.columns or "year" not in health.columns:
            continue
        health["cases"] = pd.to_numeric(health["cases"], errors="coerce")
        health = health.dropna(subset=["cases", "year"])
        if health.empty:
            continue
        annual = health.groupby("year", as_index=False)["cases"].sum()
        annual = annual.rename(columns={"cases": "national_cholera_cases"})
        return df.merge(annual, on="year", how="left", validate="many_to_one")
    logger.warning("No national WHO cholera series found")
    return df


def _derive_flood_proxy(df: pd.DataFrame) -> pd.DataFrame:
    """Flood indicator from observed weekly precipitation (until GloFAS ingest runs)."""
    if "precipitation_mm" not in df.columns:
        return df
    df = df.copy()
    p90 = df.groupby("district")["precipitation_mm"].transform(lambda x: x.quantile(0.9))
    df["flood_flag"] = (df["precipitation_mm"] > p90).astype(int)
    df["discharge_mean_m3s"] = df["precipitation_mm"] * 12.0
    return df


def run_cleaning_pipeline(save: bool = True) -> pd.DataFrame:
    """
    Load ingested open-access raw files, merge to district-week panel, save processed.
    """
    df = _load_climate_panel()
    if df.empty:
        return df
    df = _attach_population(df)
    health = _load_public_health_annual()
    df = _attach_national_health(df)

    # Daily/week climate rows remain climate-only. Annual health observations are
    # provided as a separate table to avoid duplicating yearly cases 52 times.
    df["is_synthetic_benchmark"] = 0
    if save:
        save_processed(df)
        if not health.empty:
            save_processed(health, filename="district_annual_health.parquet")
    return df


def _load_public_health_annual() -> pd.DataFrame:
    from src.pipeline.ingest_health import load_public_district_waterborne

    health = load_public_district_waterborne()
    if health.empty:
        return health
    return health.rename(columns={"cholera_cases": "awd_cases"})


def build_district_annual_panel(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return an annual district panel; join climate summaries within same year."""
    if df is None:
        df = load_processed()
    health = _load_public_health_annual()
    if health.empty:
        raise ValueError("No district annual outcome data found.")

    climate_cols = [
        c for c in ["precipitation_mm", "temp_c", "rh_pct", "flood_flag", "population"]
        if c in df.columns
    ]
    climate = df.groupby(["district", "year"], as_index=False)[climate_cols].agg(
        {c: ("sum" if c == "precipitation_mm" else "mean") for c in climate_cols}
    ) if climate_cols else pd.DataFrame(columns=["district", "year"])
    panel = health.merge(climate, on=["district", "year"], how="left", validate="one_to_one")
    return panel


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_cleaning_pipeline()
