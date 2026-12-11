"""
District-level real data for the dashboard map and inspection panels.

Everything here is computed from files in the repository, never typed in:
    data/processed/district_annual_health.csv   published BBS-derived annual
                                                cholera counts, 64 districts, 2017-2020
    data/processed/merged_panel.csv             NASA POWER weekly climate per district
    data/raw/bgd_admpop_adm2_2022.csv           BBS 2022 ADM2 population

The counts are ANNUAL, so this endpoint is an annual descriptive view: it ranks
districts by confirmed annual cholera and by per-capita rate, and reports the
climate that year. It is not a weekly forecast, and the API says so.

District spellings differ between the health file and the HDX boundaries
("gopalgonj" vs "gopalganj", "netrokona" vs "netrakona", ...), so names are
normalised onto the boundary spelling before serving.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_PROCESSED, DATA_RAW

logger = logging.getLogger(__name__)

HealthPath = DATA_PROCESSED / "district_annual_health.csv"
ClimatePath = DATA_PROCESSED / "merged_panel.csv"
PopulationPath = DATA_RAW / "bgd_admpop_adm2_2022.csv"

# Health-file spelling -> boundary (HDX) spelling.
NAME_FIX = {
    "gopalgonj": "gopalganj",
    "jhalokathi": "jhalokati",
    "khagrachari": "khagrachhari",
    "maulvi bazar": "moulvibazar",
    "narshingdi": "narsingdi",
    "nawabganj": "chapainababganj",
    "netrokona": "netrakona",
    "chittagong": "chattogram",
    "comilla": "cumilla",
    "jessore": "jashore",
    "bogra": "bogura",
    # spellings used by the BBS population workbook
    "barisal": "barishal",
    "brahamanbaria": "brahmanbaria",
    "moulavibazar": "moulvibazar",
    "maulvibazar": "moulvibazar",
    "chapai nawabganj": "chapainababganj",
    "chapainawabganj": "chapainababganj",
    "cumilla": "cumilla",
}

SOURCE = "Published district-year waterborne disease dataset (BBS-derived; 2017-2020)"


class DistrictDataMissing(RuntimeError):
    """Raised when the district files are not present."""


def canonical(name: str) -> str:
    key = str(name).strip().lower()
    return NAME_FIX.get(key, key)


def _load_health() -> pd.DataFrame:
    if not HealthPath.exists():
        raise DistrictDataMissing(f"{HealthPath.name} not found")
    df = pd.read_csv(HealthPath)
    required = {"year", "district", "awd_cases"}
    if not required.issubset(df.columns):
        raise DistrictDataMissing(f"{HealthPath.name} missing columns {sorted(required - set(df.columns))}")
    df["district"] = df["district"].map(canonical)
    df["awd_cases"] = pd.to_numeric(df["awd_cases"], errors="coerce")
    return df.dropna(subset=["awd_cases"])


def _load_population() -> dict[str, float]:
    if not PopulationPath.exists():
        return {}
    pop = pd.read_csv(PopulationPath)
    col = "T_TL" if "T_TL" in pop.columns else next(
        (c for c in pop.columns if c.startswith("T_")), None)
    if col is None:
        return {}
    return {canonical(r["ADM2_NAME"]): float(r[col]) for _, r in pop.iterrows()}


def _load_climate() -> tuple[pd.DataFrame, list[int]]:
    """Mean climate per district-year, restricted to years the health data covers."""
    if not ClimatePath.exists():
        return pd.DataFrame(), []
    cl = pd.read_csv(ClimatePath, usecols=lambda c: c in (
        "district", "year", "month", "week", "precipitation_mm", "temp_c", "rh_pct"))
    if cl.empty or "district" not in cl.columns:
        return pd.DataFrame(), []
    cl["district"] = cl["district"].map(canonical)
    years = sorted(int(y) for y in cl["year"].dropna().unique())
    agg = (cl.dropna(subset=["year"])
             .groupby(["district", "year"])
             .agg(rainfall_mm_annual=("precipitation_mm", "sum"),
                  temp_c_mean=("temp_c", "mean"),
                  rh_pct_mean=("rh_pct", "mean"))
             .reset_index())
    agg["year"] = agg["year"].astype(int)
    return agg, years


def _risk(rate: float, p50: float, p90: float) -> str:
    if rate > p90:
        return "very_high"
    if rate > p50:
        return "high"
    return "moderate"


def districts(year: int | None = None) -> dict:
    """Annual district counts, per-capita rate, climate and a relative risk band."""
    health = _load_health()
    years = sorted(health["year"].unique().tolist())
    if not years:
        raise DistrictDataMissing("no annual district counts loaded")

    if year is None or year not in years:
        year = int(max(years))

    pop = _load_population()
    climate, _ = _load_climate()

    df = health[health["year"] == year].copy()
    df["population"] = df["district"].map(pop)
    # Rate per 100,000; fall back to the raw count when population is unknown.
    df["rate_per_100k"] = np.where(
        df["population"].notna() & (df["population"] > 0),
        df["awd_cases"] / df["population"] * 100_000,
        np.nan,
    )
    basis = df["rate_per_100k"] if df["rate_per_100k"].notna().any() else df["awd_cases"]
    p50, p90 = (float(np.percentile(basis.dropna(), 50)), float(np.percentile(basis.dropna(), 90))) \
        if basis.notna().any() else (0.0, 0.0)

    if not climate.empty:
        c = climate[climate["year"] == year].drop(columns=["year"])
        df = df.merge(c, on="district", how="left")

    df["risk"] = [(_risk(r, p50, p90) if pd.notna(r) and p90 > 0 else "moderate")
                  for r in basis]

    df = df.sort_values(["awd_cases"], ascending=False)
    records = []
    for _, r in df.iterrows():
        records.append({
            "district": r["district"],
            "names": [r["district"]],
            "cases": int(r["awd_cases"]) if pd.notna(r["awd_cases"]) else None,
            "population": int(r["population"]) if pd.notna(r["population"]) else None,
            "rate_per_100k": round(float(r["rate_per_100k"]), 2) if pd.notna(r["rate_per_100k"]) else None,
            "rainfall_mm_annual": round(float(r["rainfall_mm_annual"]), 0) if "rainfall_mm_annual" in r and pd.notna(r["rainfall_mm_annual"]) else None,
            "temp_c_mean": round(float(r["temp_c_mean"]), 1) if "temp_c_mean" in r and pd.notna(r["temp_c_mean"]) else None,
            "risk": r["risk"],
        })

    total = int(df["awd_cases"].sum())
    return {
        "year": int(year),
        "years_available": [int(y) for y in years],
        "count": len(records),
        "total_cases": total,
        "mean_rate_per_100k": round(float(np.nanmean(df["rate_per_100k"])), 2) if df["rate_per_100k"].notna().any() else None,
        "source": SOURCE,
        "resolution": "annual",
        "note": ("Annual confirmed waterborne-disease counts per district (2017-2020). "
                 "This is a descriptive annual view, not a weekly forecast; the project's "
                 "forecast model is monthly and covers one hospital."),
        "risk_rule": "rate banded at the median and 90th percentile of the selected year",
        "districts": records,
    }
