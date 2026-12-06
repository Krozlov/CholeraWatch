"""
Open-access weekly climate via NASA POWER API (no API key).

Uses district centroids from HDX boundaries to build district-week
precipitation and temperature panels.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from src.config import DATA_RAW
from src.pipeline.clean import standardize_district_names

logger = logging.getLogger(__name__)

POWER_DAILY_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


def _district_centroids(boundaries_path: Path) -> pd.DataFrame:
    gdf = gpd.read_file(boundaries_path)
    gdf = gdf.to_crs(epsg=4326)
    metric = gdf.to_crs(epsg=3857)
    cent = metric.geometry.centroid.to_crs(epsg=4326)
    name_col = next(
        (c for c in ["adm2_name", "ADM2_NAME", "ADM2_EN", "adm2_en", "NAME_2", "name"] if c in gdf.columns),
        gdf.columns[0],
    )
    gdf["district"] = gdf[name_col].astype(str).str.strip()
    gdf["lon"] = cent.x
    gdf["lat"] = cent.y
    out = gdf[["district", "lat", "lon"]].drop_duplicates("district")
    return standardize_district_names(out)


def fetch_power_weekly(
    lat: float,
    lon: float,
    start: str,
    end: str,
) -> pd.DataFrame:
    """Daily NASA POWER → district-week aggregates (sum precip, mean T/RH)."""
    params = {
        "start": start.replace("-", ""),
        "end": end.replace("-", ""),
        "latitude": lat,
        "longitude": lon,
        "community": "AG",
        "parameters": "PRECTOTCORR,T2M,RH2M",
        "format": "JSON",
    }
    resp = requests.get(POWER_DAILY_URL, params=params, timeout=180)
    resp.raise_for_status()
    data = resp.json()
    param = data["properties"]["parameter"]
    rows = []
    for day, precip in param["PRECTOTCORR"].items():
        if precip in (-999, None):
            continue
        dt = pd.to_datetime(day, format="%Y%m%d")
        rows.append(
            {
                "date": dt,
                "precipitation_mm": float(precip),
                "temp_c": float(param["T2M"].get(day, float("nan"))),
                "rh_pct": float(param["RH2M"].get(day, float("nan"))),
            }
        )
    daily = pd.DataFrame(rows)
    if daily.empty:
        return daily
    daily["year"] = daily["date"].dt.isocalendar().year.astype(int)
    daily["week"] = daily["date"].dt.isocalendar().week.astype(int)
    weekly = (
        daily.groupby(["year", "week"], as_index=False)
        .agg(
            precipitation_mm=("precipitation_mm", "sum"),
            temp_c=("temp_c", "mean"),
            rh_pct=("rh_pct", "mean"),
            date=("date", "min"),
        )
    )
    return weekly


def build_district_climate_panel(
    boundaries_path: Path,
    start: str = "20180101",
    end: str = "20241231",
    rate_limit_s: float = 0.35,
) -> pd.DataFrame:
    centroids = _district_centroids(boundaries_path)
    frames = []
    for i, row in centroids.iterrows():
        dist = row["district"]
        try:
            weekly = fetch_power_weekly(row["lat"], row["lon"], start, end)
            weekly["district"] = dist
            frames.append(weekly)
            logger.info("POWER %s: %d weeks", dist, len(weekly))
        except Exception as e:
            logger.warning("POWER failed for %s: %s", dist, e)
        time.sleep(rate_limit_s)

    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    if "date" not in df.columns or df["date"].isna().all():
        df["date"] = pd.to_datetime(
            df["year"].astype(str) + "-W" + df["week"].astype(str).str.zfill(2) + "-1",
            format="%G-W%V-%u",
            errors="coerce",
        )
    return standardize_district_names(df)


def save_nasa_power_climate(boundaries_path: Path, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    df = build_district_climate_panel(boundaries_path)
    path = out_dir / "nasa_power_weekly_district.csv"
    df.to_csv(path, index=False)
    logger.info("Saved NASA POWER panel → %s (%d rows)", path, len(df))
    return path


if __name__ == "__main__":
    import argparse

    from src.config import DATA_BOUNDARIES
    from src.pipeline.ingest_boundaries import download_boundaries

    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--boundaries", type=Path, default=DATA_BOUNDARIES / "bgd_adm2_districts.geojson")
    args = parser.parse_args()
    if not args.boundaries.exists():
        args.boundaries = download_boundaries()
    save_nasa_power_climate(args.boundaries)
