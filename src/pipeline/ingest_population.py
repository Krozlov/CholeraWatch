"""
Ingest population and exposure data.

Data sources:
    E1. WorldPop Gridded Population (100m / 1km resolution)
        - Available via Google Earth Engine (`WorldPop/GP/100m/pop`)
        - Open REST API / GeoTIFF downloads
    E2. Bangladesh Bureau of Statistics (BBS) 2022 Census totals
"""

import logging
from pathlib import Path
import pandas as pd
import requests

from src.config import DATA_RAW

logger = logging.getLogger(__name__)

# WorldPop REST API base
WORLDPOP_API = "https://www.worldpop.org/rest/data/pop/wpgp"


HDX_POP_ADM2_RESOURCE_ID = "cod-ps-bgd"


def _hdx_resource_url(package_id: str, name_contains: str, fmt: str = "CSV") -> str:
    resp = requests.get(
        "https://data.humdata.org/api/3/action/package_show",
        params={"id": package_id},
        timeout=60,
    )
    resp.raise_for_status()
    for res in resp.json()["result"].get("resources", []):
        if res.get("format") == fmt and name_contains.lower() in (res.get("name") or "").lower():
            return res["url"]
    raise RuntimeError(f"HDX resource not found: {package_id} / {name_contains}")


def download_hdx_population_adm2(out_dir: Path | None = None) -> Path:
    """Download BBS 2022 district population (HDX cod-ps-bgd, ADM2)."""
    from src.pipeline.ingest_health import download_hdx_resource

    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "bgd_admpop_adm2_2022.csv"
    if target.exists():
        return target
    url = _hdx_resource_url(HDX_POP_ADM2_RESOURCE_ID, "adm2_2022", "CSV")
    return download_hdx_resource(url, "bgd_admpop_adm2_2022.csv", out_dir)


def load_district_population(filepath: Path | None = None) -> pd.DataFrame:
    """Load HDX ADM2 population; returns district, population."""
    from src.pipeline.clean import standardize_district_names

    filepath = filepath or DATA_RAW / "bgd_admpop_adm2_2022.csv"
    if not filepath.exists():
        return pd.DataFrame()
    df = pd.read_csv(filepath)
    name_col = next(
        (c for c in ["ADM2_NAME", "ADM2_EN", "adm2_en", "NAME_2", "District"] if c in df.columns),
        None,
    )
    pop_col = next(
        (c for c in ["T_TL", "population", "POP_TOTAL"] if c in df.columns),
        next((c for c in df.columns if c.lower().endswith("_tl")), None),
    )
    if name_col is None or pop_col is None:
        logger.warning("Unexpected population CSV columns: %s", list(df.columns))
        return pd.DataFrame()
    out = df[[name_col, pop_col]].rename(columns={name_col: "district", pop_col: "population"})
    return standardize_district_names(out)


def fetch_worldpop_district_summary(year: int = 2020, out_dir: Path | None = None) -> pd.DataFrame:
    """Legacy helper — prefer download_hdx_population_adm2()."""
    path = download_hdx_population_adm2(out_dir)
    return load_district_population(path)


def extract_worldpop_gee(boundaries_asset: str, year: int = 2020):
    """
    Extract zonal mean and total population per district using Earth Engine.
    ImageCollection: WorldPop/GP/100m/pop
    """
    import ee
    from src.pipeline.ingest_climate import init_gee
    init_gee()

    pop_image = ee.ImageCollection("WorldPop/GP/100m/pop") \
        .filter(ee.Filter.eq("year", year)) \
        .filter(ee.Filter.eq("country", "BGD")) \
        .first()

    districts = ee.FeatureCollection(boundaries_asset)

    reduced = pop_image.reduceRegions(
        collection=districts,
        reducer=ee.Reducer.sum().combine(ee.Reducer.mean(), sharedInputs=True),
        scale=100
    )

    logger.info("WorldPop GEE reduction defined for year %d. Export via ee.batch.Export.", year)
    return reduced


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    fetch_worldpop_district_summary()
