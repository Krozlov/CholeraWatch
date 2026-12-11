"""
River discharge from GloFAS (Copernicus Emergency Management Service) for the
dashboard's live conditions: the Brahmaputra–Jamuna at Bahadurabad and the
Ganges at Hardinge Bridge, the two gauges that drive Bangladesh's floods.

Source: "River discharge and related historical data from the Global Flood
Awareness System" (cems-glofas-historical), GloFAS v4 LISFLOOD reanalysis,
daily, 1979 to near real time, free under the Copernicus licence. Downloads
need a free account on the Copernicus Early Warning Data Store
(https://ewds.climate.copernicus.eu): put your API key in .env as
CDS_API_KEY=... (never commit it).

Output: data/live/river_discharge_monthly.csv with station, year, month,
discharge_m3s (monthly mean of daily discharge).

Usage:
    python -m src.pipeline.ingest_glofas                 # 2000 to this year
    python -m src.pipeline.ingest_glofas --start 2024    # just refresh recent years
    python -m src.pipeline.ingest_glofas --check         # quick test of the key and request settings

The consolidated product lags real time by a few months; the current year is
requested from the "intermediate" product, which is updated more often.
"""

from __future__ import annotations

import argparse
import logging
import os
from datetime import date
from pathlib import Path

import pandas as pd

from src.config import CDS_API_KEY, DATA_DIR

logger = logging.getLogger(__name__)

EWDS_URL = os.getenv("EWDS_API_URL", "https://ewds.climate.copernicus.eu/api")
DATASET = "cems-glofas-historical"
OUT = DATA_DIR / "live" / "river_discharge_monthly.csv"
CACHE = DATA_DIR / "live" / "glofas_cache"

# Gauge locations on the GloFAS 0.05° river network.
STATIONS = {
    "Brahmaputra at Bahadurabad": (25.15, 89.70),
    "Ganges at Hardinge Bridge": (24.07, 89.03),
}
AREA = [25.4, 88.8, 23.8, 89.9]          # North, West, South, East — covers both gauges


SYSTEM_VERSION = os.getenv("GLOFAS_VERSION", "version_4_0")


def request_for_year(year: int, product_type: str, months=range(1, 13), days=range(1, 32)) -> dict:
    return {
        "system_version": [SYSTEM_VERSION],
        "hydrological_model": ["lisflood"],
        "product_type": [product_type],
        "variable": ["river_discharge_in_the_last_24_hours"],
        "hyear": [str(year)],
        "hmonth": [f"{m:02d}" for m in months],
        "hday": [f"{d:02d}" for d in days],
        "data_format": "netcdf",
        "download_format": "unarchived",
        "area": AREA,
    }


def monthly_from_dataset(ds, stations: dict = STATIONS) -> pd.DataFrame:
    """Monthly mean discharge at each station from a GloFAS xarray Dataset (variable dis24)."""
    var = "dis24" if "dis24" in ds else list(ds.data_vars)[0]
    time = "valid_time" if "valid_time" in ds.dims or "valid_time" in ds.coords else "time"
    lat = "latitude" if "latitude" in ds.coords else "lat"
    lon = "longitude" if "longitude" in ds.coords else "lon"
    frames = []
    for name, (la, lo) in stations.items():
        s = ds[var].sel({lat: la, lon: lo}, method="nearest").to_series()
        s.index = pd.to_datetime(s.index)
        m = s.resample("MS").mean().dropna()
        frames.append(pd.DataFrame({"station": name, "year": m.index.year, "month": m.index.month,
                                    "discharge_m3s": m.to_numpy().round(1)}))
    return pd.concat(frames, ignore_index=True)


def download_year(client, year: int, product_type: str, cache: Path = CACHE) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"glofas_{year}_{product_type}.nc"
    if not target.exists() or year >= date.today().year:     # the current year keeps growing
        logger.info("Requesting GloFAS %s %d (this can wait in the Copernicus queue)…", product_type, year)
        client.retrieve(DATASET, request_for_year(year, product_type)).download(str(target))
    return target


def check(year: int = 2000) -> None:
    """Send one tiny request (2 days) and report whether the settings are accepted."""
    if not CDS_API_KEY:
        raise SystemExit("CDS_API_KEY is not set in .env")
    import cdsapi
    client = cdsapi.Client(url=EWDS_URL, key=CDS_API_KEY, quiet=True)
    req = request_for_year(year, "consolidated", months=[1], days=[1, 2])
    print("Request:", req, flush=True)
    target = CACHE / "check.nc"
    CACHE.mkdir(parents=True, exist_ok=True)
    client.retrieve(DATASET, req).download(str(target))
    import xarray as xr
    with xr.open_dataset(target) as ds:
        print(monthly_from_dataset(ds).to_string(index=False))
    print("OK: GloFAS request accepted and the file opens.")


def ingest(start: int = 2000, end: int | None = None, out: Path = OUT) -> pd.DataFrame:
    if not CDS_API_KEY:
        raise SystemExit("CDS_API_KEY is not set. Create a free account at https://ewds.climate.copernicus.eu, "
                         "copy your API key from your profile page, and add CDS_API_KEY=... to .env.")
    import cdsapi
    import xarray as xr

    end = end or date.today().year
    client = cdsapi.Client(url=EWDS_URL, key=CDS_API_KEY, quiet=True)
    frames = []
    for year in range(start, end + 1):
        product = "intermediate" if year >= date.today().year else "consolidated"
        try:
            path = download_year(client, year, product)
        except Exception as exc:
            # Consolidated data lag ~3 months, so only last year's may be missing; for older
            # years a failure is a real problem with the request, so show it instead of hiding it.
            if product == "consolidated" and year >= date.today().year - 1:
                logger.warning("Consolidated %d not available (%s); trying intermediate.", year, exc)
                path = download_year(client, year, "intermediate")
            else:
                raise SystemExit(f"GloFAS request for {year} ({product}) failed:\n{exc}") from exc
        with xr.open_dataset(path) as ds:
            frames.append(monthly_from_dataset(ds))
    new = pd.concat(frames, ignore_index=True)
    if out.exists():                       # keep years outside this run
        old = pd.read_csv(out)
        old = old[(old.year < start) | (old.year > end)]
        new = pd.concat([old, new], ignore_index=True)
    new = new.sort_values(["station", "year", "month"]).reset_index(drop=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(out, index=False)
    logger.info("Saved %d station-months → %s", len(new), out)
    return new


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="Download GloFAS river discharge for Bangladesh's main gauges.")
    ap.add_argument("--start", type=int, default=2000)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--check", action="store_true", help="send one tiny request to test the key and settings")
    a = ap.parse_args()
    if a.check:
        check(a.start)
    else:
        ingest(a.start, a.end)


if __name__ == "__main__":
    main()
