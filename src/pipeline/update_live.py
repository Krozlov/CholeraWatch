"""
Refresh the live climate data shown on the dashboard's Outlook page.

Downloads, for Dhaka (icddr,b Dhaka Hospital), everything after the research
period (from January 2022 to the latest available day):
    NASA POWER daily rainfall, temperature and humidity → monthly
    NOAA PSL Niño 3.4 anomaly and Dipole Mode Index (HadISST1.1)

Writes data/live/climate_monthly.csv, data/live/climate_indices.csv and
data/live/meta.json. The research data in data/raw/ is never touched, so the
published results stay reproducible. If a source cannot be reached, its old
file is kept and the failure is recorded in meta.json.

Usage (on the server, or anywhere with internet):
    python -m src.pipeline.update_live
"""

from __future__ import annotations

import argparse
import calendar
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src.config import DATA_DIR, STUDY_SITES

logger = logging.getLogger(__name__)

LIVE_DIR = DATA_DIR / "live"
POWER_DAILY_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
POWER_PARAMS = {"PRECTOTCORR": "precip_mm", "T2M": "temp_c", "RH2M": "rh_pct"}
POWER_FILL = -999.0
NOAA_URLS = {
    "nino34_anom": "https://psl.noaa.gov/data/timeseries/month/data/nino34.long.anom.data",
    "dmi": "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data",
}
LIVE_START = date(2022, 1, 1)


# ── NASA POWER daily → monthly ───────────────────────────────

def power_daily_to_monthly(payload: dict) -> pd.DataFrame:
    """Monthly rainfall total, mean temperature and humidity from a POWER daily JSON payload.

    ``days`` counts the days with data and ``complete`` marks months with every day present.
    """
    params = payload["properties"]["parameter"]
    rows: dict[str, dict] = {}
    for code, col in POWER_PARAMS.items():
        for key, value in params.get(code, {}).items():
            rows.setdefault(key, {"day": key})[col] = None if float(value) <= POWER_FILL else float(value)
    if not rows:
        return pd.DataFrame(columns=["year", "month", "precipitation_mm", "temp_c", "rh_pct", "days", "complete"])
    d = pd.DataFrame(rows.values())
    d["date"] = pd.to_datetime(d["day"], format="%Y%m%d")
    d = d.dropna(subset=["precip_mm", "temp_c"], how="all")
    d["year"], d["month"] = d["date"].dt.year, d["date"].dt.month
    m = d.groupby(["year", "month"]).agg(precipitation_mm=("precip_mm", "sum"), temp_c=("temp_c", "mean"),
                                         rh_pct=("rh_pct", "mean"), days=("date", "nunique")).reset_index()
    m["complete"] = [n >= calendar.monthrange(y, mo)[1] for y, mo, n in zip(m["year"], m["month"], m["days"])]
    m["precipitation_mm"] = m["precipitation_mm"].round(1)
    m[["temp_c", "rh_pct"]] = m[["temp_c", "rh_pct"]].round(2)
    return m


def fetch_power_daily(lat: float, lon: float, start: date, end: date, timeout: int = 180) -> dict:
    import requests
    resp = requests.get(POWER_DAILY_URL, params={
        "parameters": ",".join(POWER_PARAMS), "community": "AG", "latitude": lat, "longitude": lon,
        "start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"), "format": "JSON",
    }, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


# ── NOAA PSL text files ──────────────────────────────────────

def parse_psl_monthly(text: str, name: str) -> pd.DataFrame:
    """Parse a NOAA PSL monthly table: a 'first last' year line, then 'year v1 … v12' rows,
    then a missing-value line and free-text notes. Values at or below -99 are missing."""
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 13 or not (parts[0].isdigit() and len(parts[0]) == 4):
            continue
        try:
            vals = [float(v) for v in parts[1:]]
        except ValueError:
            continue
        year = int(parts[0])
        for month, v in enumerate(vals, start=1):
            if v > -99:
                rows.append({"year": year, "month": month, name: v})
    return pd.DataFrame(rows, columns=["year", "month", name])


def fetch_text(url: str, timeout: int = 60) -> str:
    import requests
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.text


# ── update ───────────────────────────────────────────────────

def update(out_dir: Path = LIVE_DIR, today: date | None = None,
           power_fetch=fetch_power_daily, text_fetch=fetch_text) -> dict:
    """Refresh the live files; returns the metadata written to meta.json."""
    today = today or date.today()
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "sources": {}}

    site = STUDY_SITES["dhaka"]
    try:
        payload = power_fetch(site["lat"], site["lon"], LIVE_START, today - timedelta(days=1))
        m = power_daily_to_monthly(payload)
        if m.empty:
            raise ValueError("NASA POWER returned no data")
        m.to_csv(out_dir / "climate_monthly.csv", index=False)
        last = m.iloc[-1]
        meta["sources"]["nasa_power"] = {"ok": True, "through": f"{int(last.year)}-{int(last.month):02d}",
                                         "last_month_complete": bool(last.complete)}
    except Exception as exc:          # keep the previous file
        logger.warning("NASA POWER update failed: %s", exc)
        meta["sources"]["nasa_power"] = {"ok": False, "error": str(exc)[:200]}

    frames, errors = [], {}
    for name, url in NOAA_URLS.items():
        try:
            frames.append(parse_psl_monthly(text_fetch(url), name))
        except Exception as exc:
            logger.warning("NOAA %s update failed: %s", name, exc)
            errors[name] = str(exc)[:200]
    if frames and not errors:
        idx = frames[0]
        for f in frames[1:]:
            idx = idx.merge(f, on=["year", "month"], how="outer")
        idx = idx[idx["year"] >= LIVE_START.year - 1].sort_values(["year", "month"])
        idx.to_csv(out_dir / "climate_indices.csv", index=False)
        last = idx.dropna(subset=list(NOAA_URLS)).iloc[-1]
        meta["sources"]["noaa_psl"] = {"ok": True, "through": f"{int(last.year)}-{int(last.month):02d}"}
    else:
        meta["sources"]["noaa_psl"] = {"ok": False, "error": errors or "no data"}

    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    return meta


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="Refresh live climate data for the dashboard.")
    ap.add_argument("--out", type=Path, default=LIVE_DIR)
    a = ap.parse_args()
    meta = update(a.out)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
