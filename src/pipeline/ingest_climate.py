"""
Ingest climate data — rainfall and temperature/humidity.

Data sources:
    B1. CHIRPS daily rainfall via Google Earth Engine
    B2. GPM IMERG via NASA GES DISC (fallback / complementary)
    C1. ERA5 temperature & dewpoint via Copernicus CDS API
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import (
    BANGLADESH_AREA_CDS,
    BANGLADESH_BBOX,
    CDS_API_KEY,
    CDS_API_URL,
    DATA_RAW,
)

logger = logging.getLogger(__name__)


# ── Google Earth Engine — CHIRPS rainfall ─────────────────────

def init_gee():
    """Authenticate and initialize Earth Engine."""
    import ee
    try:
        ee.Initialize()
    except Exception:
        ee.Authenticate()
        ee.Initialize()
    logger.info("Earth Engine initialized.")


def extract_chirps_district_rainfall(
    boundaries_asset: str,
    start_date: str,
    end_date: str,
    district_col: str = "ADM2_EN",
    scale: int = 5000,
) -> pd.DataFrame:
    """
    Extract mean daily CHIRPS rainfall per Bangladesh district via GEE.

    Args:
        boundaries_asset: GEE asset path or local GeoJSON for district polygons.
        start_date: ISO date string, e.g. '2015-01-01'.
        end_date: ISO date string, e.g. '2024-12-31'.
        district_col: Column name in boundaries identifying districts.
        scale: Spatial resolution in meters for reduceRegions.

    Returns:
        DataFrame with columns: district, date, precipitation_mm.
    """
    import ee
    init_gee()

    districts = ee.FeatureCollection(boundaries_asset)
    chirps = (
        ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
        .filterDate(start_date, end_date)
    )

    def reduce_image(image):
        date = image.date().format("YYYY-MM-dd")
        reduced = image.reduceRegions(
            collection=districts,
            reducer=ee.Reducer.mean(),
            scale=scale,
            tileScale=4,
        ).map(lambda f: f.set("date", date))
        return reduced

    results = chirps.map(reduce_image).flatten()

    # Export to CSV via Drive or pull small batches
    logger.info(
        "CHIRPS extraction defined for %s to %s. "
        "Use ee.batch.Export or getInfo() for small ranges.",
        start_date, end_date,
    )
    return results  # Returns ee.FeatureCollection; caller exports


def export_chirps_to_drive(
    feature_collection,
    description: str = "CholeraWatch_CHIRPS",
    folder: str = "CholeraWatch_Data",
):
    """Export a GEE FeatureCollection to Google Drive as CSV."""
    import ee
    task = ee.batch.Export.table.toDrive(
        collection=feature_collection,
        description=description,
        folder=folder,
        fileFormat="CSV",
    )
    task.start()
    logger.info("Export task '%s' started → Google Drive/%s", description, folder)
    return task


# ── Copernicus CDS — ERA5 temperature & humidity ──────────────

def download_era5_temperature(
    years: list[str],
    months: list[str] | None = None,
    out_path: Path | None = None,
) -> Path:
    """
    Download ERA5 2m temperature and 2m dewpoint temperature
    for Bangladesh from the Copernicus Climate Data Store.

    Requires: CDS account + cdsapi configured (~/.cdsapirc or env vars).
    """
    import cdsapi

    months = months or [f"{m:02d}" for m in range(1, 13)]
    days = [f"{d:02d}" for d in range(1, 32)]
    out_path = out_path or DATA_RAW / "era5_temp_humidity_bgd.nc"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    c = cdsapi.Client(url=CDS_API_URL, key=CDS_API_KEY)
    c.retrieve(
        "reanalysis-era5-single-levels",
        {
            "product_type": "reanalysis",
            "variable": ["2m_temperature", "2m_dewpoint_temperature"],
            "year": years,
            "month": months,
            "day": days,
            "time": ["00:00", "06:00", "12:00", "18:00"],
            "area": BANGLADESH_AREA_CDS,
            "format": "netcdf",
        },
        str(out_path),
    )
    logger.info("ERA5 downloaded → %s", out_path)
    return out_path


def compute_relative_humidity(temp_c: np.ndarray, dewpoint_c: np.ndarray) -> np.ndarray:
    """
    Compute relative humidity (%) from temperature and dewpoint
    using the Magnus formula.

    RH ≈ 100 × exp((17.625×Td)/(243.04+Td) - (17.625×T)/(243.04+T))
    """
    a, b = 17.625, 243.04
    rh = 100.0 * np.exp((a * dewpoint_c) / (b + dewpoint_c) - (a * temp_c) / (b + temp_c))
    return np.clip(rh, 0, 100)


def process_era5_netcdf(nc_path: Path, boundaries_path: Path) -> pd.DataFrame:
    """
    Open ERA5 NetCDF, compute daily means per district, and return
    a DataFrame with columns: district, date, temp_c, dewpoint_c, rh_pct.

    Args:
        nc_path: Path to downloaded ERA5 .nc file.
        boundaries_path: Path to Bangladesh district GeoJSON/Shapefile.
    """
    import geopandas as gpd
    import rioxarray
    import xarray as xr

    ds = xr.open_dataset(nc_path)
    ds = ds.rio.write_crs("EPSG:4326")

    # Convert from Kelvin to Celsius
    temp_k = ds["t2m"]
    dewpoint_k = ds["d2m"]
    temp_c = temp_k - 273.15
    dewpoint_c = dewpoint_k - 273.15

    # Compute daily mean
    temp_daily = temp_c.resample(time="1D").mean()
    dewpoint_daily = dewpoint_c.resample(time="1D").mean()

    districts = gpd.read_file(boundaries_path)
    records = []

    for _, row in districts.iterrows():
        name = row.get("ADM2_EN", row.get("NAME_2", "unknown"))
        geom = [row.geometry]

        try:
            t_clip = temp_daily.rio.clip(geom, ds.rio.crs, all_touched=True)
            d_clip = dewpoint_daily.rio.clip(geom, ds.rio.crs, all_touched=True)

            t_mean = t_clip.mean(dim=["latitude", "longitude"]).values
            d_mean = d_clip.mean(dim=["latitude", "longitude"]).values
            rh = compute_relative_humidity(t_mean, d_mean)

            dates = pd.to_datetime(temp_daily.time.values)
            for i, date in enumerate(dates):
                records.append({
                    "district": name,
                    "date": date,
                    "temp_c": float(t_mean[i]),
                    "dewpoint_c": float(d_mean[i]),
                    "rh_pct": float(rh[i]),
                })
        except Exception as e:
            logger.warning("Skipping district %s: %s", name, e)

    return pd.DataFrame(records)


# ── Convenience ──────────────────────────────────────────────

def ingest_all_climate(years: list[str] | None = None):
    """
    Run all climate data ingestion steps.
    Call after setting up GEE and CDS credentials.
    """
    years = years or [str(y) for y in range(2015, 2026)]
    logger.info("Starting climate ingestion for years %s", years)

    # ERA5
    if CDS_API_KEY:
        download_era5_temperature(years)
    else:
        logger.warning("CDS_API_KEY not set — skipping ERA5 download.")

    # CHIRPS (via GEE) — requires interactive setup
    logger.info(
        "CHIRPS extraction requires GEE. Use extract_chirps_district_rainfall() "
        "with your boundaries asset."
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_climate()
