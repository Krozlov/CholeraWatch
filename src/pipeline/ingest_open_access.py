"""
Orchestrate open-access data ingestion (no mock / synthetic panels).

Run from repo root:
    python -m src.pipeline.ingest_open_access
    python -m src.pipeline.ingest_open_access --climate-only --max-districts 5
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from src.config import DATA_BOUNDARIES, DATA_RAW
from src.pipeline.ingest_boundaries import download_boundaries
from src.pipeline.ingest_health import (
    download_public_district_waterborne,
    ingest_all_health,
)
from src.pipeline.ingest_nasa_power import build_district_climate_panel
from src.pipeline.ingest_population import download_hdx_population_adm2
from src.pipeline.ingest_text import ingest_all_text
from src.pipeline.ingest_worldbank import ingest_all_worldbank

logger = logging.getLogger(__name__)


def run_open_ingestion(
    *,
    skip_climate: bool = False,
    climate_start: str = "20180101",
    climate_end: str = "20241231",
    max_districts: int | None = None,
) -> dict:
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    paths: dict = {}

    paths["boundaries"] = download_boundaries()
    paths.update(ingest_all_health(DATA_RAW))
    paths["district_waterborne"] = download_public_district_waterborne()
    paths["population"] = download_hdx_population_adm2(DATA_RAW)
    paths.update(ingest_all_worldbank(DATA_RAW))
    paths.update(ingest_all_text(DATA_RAW))

    if not skip_climate:
        b_path = paths["boundaries"]
        climate = build_district_climate_panel(
            b_path,
            start=climate_start,
            end=climate_end,
        )
        if max_districts is not None and max_districts > 0:
            keep = climate["district"].unique()[:max_districts]
            climate = climate[climate["district"].isin(keep)]
        out = DATA_RAW / "nasa_power_weekly_district.csv"
        climate.to_csv(out, index=False)
        paths["climate"] = out
        logger.info("Climate panel: %d rows → %s", len(climate), out)

    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    p = argparse.ArgumentParser(description="Ingest open-access CholeraWatch datasets")
    p.add_argument("--skip-climate", action="store_true", help="Skip NASA POWER (slow)")
    p.add_argument("--climate-start", default="20180101")
    p.add_argument("--climate-end", default="20241231")
    p.add_argument("--max-districts", type=int, default=None)
    args = p.parse_args()
    run_open_ingestion(
        skip_climate=args.skip_climate,
        climate_start=args.climate_start,
        climate_end=args.climate_end,
        max_districts=args.max_districts,
    )
