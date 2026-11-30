"""
Ingest flood data — GloFAS river discharge, Global Flood Database, Sentinel-1.

Data sources:
    D1. GloFAS (Copernicus CEMS) — river discharge via CDS API
    D2. Global Flood Database   — historical events via GEE
    D3. Sentinel-1 SAR          — change-detection flood mapping via GEE
"""

import logging
from pathlib import Path

import pandas as pd

from src.config import BANGLADESH_AREA_CDS, CDS_API_KEY, CDS_API_URL, DATA_RAW

logger = logging.getLogger(__name__)


# ── GloFAS — Copernicus CDS ──────────────────────────────────

def download_glofas_discharge(
    years: list[str],
    months: list[str] | None = None,
    out_path: Path | None = None,
) -> Path:
    """
    Download GloFAS river discharge reanalysis for Bangladesh.

    Requires: Copernicus CDS account + cdsapi configured.
    """
    import cdsapi

    months = months or [f"{m:02d}" for m in range(1, 13)]
    days = [f"{d:02d}" for d in range(1, 32)]
    out_path = out_path or DATA_RAW / "glofas_discharge_bgd.grib"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    c = cdsapi.Client(url=CDS_API_URL, key=CDS_API_KEY)
    c.retrieve(
        "cems-glofas-historical",
        {
            "system_version": "version_4_0",
            "hydrological_model": "lisflood",
            "product_type": "consolidated",
            "variable": "river_discharge_in_the_last_24_hours",
            "hyear": years,
            "hmonth": months,
            "hday": days,
            "area": BANGLADESH_AREA_CDS,
            "format": "grib",
        },
        str(out_path),
    )
    logger.info("GloFAS downloaded → %s", out_path)
    return out_path


def process_glofas_by_district(grib_path: Path, boundaries_path: Path) -> pd.DataFrame:
    """
    Open GloFAS GRIB, clip by district, compute daily max/mean discharge.

    Returns DataFrame: district, date, discharge_mean_m3s, discharge_max_m3s.
    """
    import geopandas as gpd
    import rioxarray
    import xarray as xr

    ds = xr.open_dataset(grib_path, engine="cfgrib")
    ds = ds.rio.write_crs("EPSG:4326")

    districts = gpd.read_file(boundaries_path)
    records = []

    for _, row in districts.iterrows():
        name = row.get("ADM2_EN", row.get("NAME_2", "unknown"))
        geom = [row.geometry]
        try:
            clipped = ds["dis24"].rio.clip(geom, ds.rio.crs, all_touched=True)
            daily_mean = clipped.mean(dim=["latitude", "longitude"])
            daily_max = clipped.max(dim=["latitude", "longitude"])
            dates = pd.to_datetime(ds.time.values)
            for i, date in enumerate(dates):
                records.append({
                    "district": name,
                    "date": date,
                    "discharge_mean_m3s": float(daily_mean.values[i]),
                    "discharge_max_m3s": float(daily_max.values[i]),
                })
        except Exception as e:
            logger.warning("Skipping district %s: %s", name, e)

    return pd.DataFrame(records)


# ── Global Flood Database (GEE) ──────────────────────────────

def extract_flood_events_gee(boundaries_asset: str, country_name: str = "Bangladesh"):
    """
    Extract flood event data from the Global Flood Database on GEE.

    Asset: GLOBAL_FLOOD_DB/MODIS_EVENTS/V1
    Bands: flooded (binary), flood_duration (days), jrc_perm_water, clear_views.
    Coverage: 2000–2018.
    """
    import ee
    from src.pipeline.ingest_climate import init_gee
    init_gee()

    gfd = ee.ImageCollection("GLOBAL_FLOOD_DB/MODIS_EVENTS/V1")
    districts = ee.FeatureCollection(boundaries_asset)

    # Get all events that intersect Bangladesh
    bd_events = gfd.filterBounds(districts)
    count = bd_events.size().getInfo()
    logger.info("Found %d flood events intersecting Bangladesh (2000-2018)", count)

    # For each event, compute zonal stats per district
    def reduce_event(image):
        flooded = image.select("flooded")
        duration = image.select("flood_duration")
        event_id = image.get("id")

        flood_stats = flooded.reduceRegions(
            collection=districts,
            reducer=ee.Reducer.sum().combine(ee.Reducer.count(), sharedInputs=True),
            scale=250,
        ).map(lambda f: f.set("event_id", event_id).set("stat_type", "flooded"))

        return flood_stats

    results = bd_events.map(reduce_event).flatten()
    logger.info("Flood event extraction defined. Export via ee.batch.Export.")
    return results


# ── Sentinel-1 SAR Flood Mapping (GEE) ───────────────────────

def compute_sentinel1_flood_extent(
    aoi_asset: str,
    pre_start: str,
    pre_end: str,
    post_start: str,
    post_end: str,
    diff_threshold_db: float = -3.5,
):
    """
    Compute flood extent from Sentinel-1 SAR change detection on GEE.

    Compares pre-flood and post-flood VV backscatter medians.
    Pixels with a drop > threshold (dB) are classified as flooded.
    Permanent water bodies (JRC Global Surface Water) are masked out.
    """
    import ee
    from src.pipeline.ingest_climate import init_gee
    init_gee()

    aoi = ee.FeatureCollection(aoi_asset).geometry()

    s1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(aoi)
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.eq("orbitProperties_pass", "DESCENDING"))
        .select("VV")
    )

    pre = s1.filterDate(pre_start, pre_end).median()
    post = s1.filterDate(post_start, post_end).median()

    # Speckle filtering
    pre_smooth = pre.focal_mean(50, "circle", "meters")
    post_smooth = post.focal_mean(50, "circle", "meters")

    # Change detection
    diff = post_smooth.subtract(pre_smooth)
    flood = diff.lt(diff_threshold_db)

    # Mask permanent water
    jrc = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence")
    permanent_water = jrc.gt(50)
    flood_masked = flood.updateMask(permanent_water.eq(0))

    logger.info(
        "Sentinel-1 flood extent computed (pre: %s–%s, post: %s–%s, threshold: %.1f dB)",
        pre_start, pre_end, post_start, post_end, diff_threshold_db,
    )
    return flood_masked


# ── Convenience ──────────────────────────────────────────────

def ingest_all_flood(years: list[str] | None = None):
    """Run open-access flood data ingestion steps."""
    years = years or [str(y) for y in range(2015, 2026)]

    if CDS_API_KEY:
        download_glofas_discharge(years)
    else:
        logger.warning("CDS_API_KEY not set — skipping GloFAS download.")

    logger.info("GEE-based flood data (Global Flood DB, Sentinel-1) require interactive setup.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_flood()
