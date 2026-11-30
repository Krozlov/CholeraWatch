"""
Data cleaning and alignment.

Merges health, climate, flood, and socioeconomic data into a single
district-week (or district-month) panel dataset for modeling.
"""

import logging
from pathlib import Path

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


def run_cleaning_pipeline() -> pd.DataFrame:
    """
    Full cleaning pipeline: load raw files → standardize → merge → save.

    TODO: Wire up actual file paths once data is downloaded.
    """
    logger.info("Cleaning pipeline: no raw data files found yet — returning empty frame.")
    return pd.DataFrame()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_cleaning_pipeline()
