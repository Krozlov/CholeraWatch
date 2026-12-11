"""
Monthly point climate for the two study sites from NASA POWER (no API key).

NASA POWER serves MERRA-2–based monthly means at a point:
    PRECTOTCORR  precipitation, mm/day (monthly mean)  -> converted to mm/month
    T2M          2 m air temperature, °C
    RH2M         2 m relative humidity, %

This unblocks the two-site study without CDS credentials. ERA5 (ingest_climate.py)
or CHIRPS can replace it later; the output schema stays the same:
    site, year, month, precipitation_mm, temp_c, rh_pct

Usage:
    python -m src.pipeline.ingest_climate_power            # 2000–2021, both sites
    python -m src.pipeline.ingest_climate_power --start 1999 --end 2022
"""

import argparse
import calendar
import logging
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_RAW, STUDY_END_YEAR, STUDY_SITES, STUDY_START_YEAR

logger = logging.getLogger(__name__)

POWER_URL = "https://power.larc.nasa.gov/api/temporal/monthly/point"
PARAMS = {"PRECTOTCORR": "precip_mm_day", "T2M": "temp_c", "RH2M": "rh_pct"}
FILL_VALUE = -999.0
OUT_PATH = DATA_RAW / "climate_power_monthly.csv"


def parse_power_json(payload: dict, site: str) -> pd.DataFrame:
    """Turn a POWER monthly-point JSON payload into tidy site-month rows."""
    params = payload["properties"]["parameter"]
    rows: dict[tuple[int, int], dict] = {}
    for code, col in PARAMS.items():
        for key, value in params[code].items():
            year, month = int(key[:4]), int(key[4:])
            if month == 13:          # annual aggregate row
                continue
            rows.setdefault((year, month), {"site": site, "year": year, "month": month})
            rows[(year, month)][col] = None if value == FILL_VALUE else float(value)
    df = pd.DataFrame(rows.values()).sort_values(["year", "month"]).reset_index(drop=True)
    days = [calendar.monthrange(y, m)[1] for y, m in zip(df["year"], df["month"])]
    df["precipitation_mm"] = (df["precip_mm_day"] * days).round(1)
    return df[["site", "year", "month", "precipitation_mm", "temp_c", "rh_pct"]]


def fetch_site(site: str, lat: float, lon: float, start: int, end: int, timeout: int = 120) -> pd.DataFrame:
    resp = requests.get(POWER_URL, params={
        "parameters": ",".join(PARAMS), "community": "AG",
        "latitude": lat, "longitude": lon, "start": start, "end": end, "format": "JSON",
    }, timeout=timeout)
    resp.raise_for_status()
    return parse_power_json(resp.json(), site)


def ingest(start: int = STUDY_START_YEAR, end: int = STUDY_END_YEAR, out: Path = OUT_PATH) -> pd.DataFrame:
    """Fetch both sites, plus a "combined" copy of Dhaka for the pooled Supp. Table 3 series."""
    frames = []
    for site, info in STUDY_SITES.items():
        logger.info("Fetching NASA POWER %s (%.4f, %.4f) %d–%d", site, info["lat"], info["lon"], start, end)
        frames.append(fetch_site(site, info["lat"], info["lon"], start, end))
    df = pd.concat(frames, ignore_index=True)
    combined = df[df["site"] == "dhaka"].assign(site="combined")
    df = pd.concat([df, combined], ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    logger.info("Saved %d site-months → %s", len(df), out)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=STUDY_START_YEAR)
    ap.add_argument("--end", type=int, default=STUDY_END_YEAR)
    a = ap.parse_args()
    ingest(a.start, a.end)
