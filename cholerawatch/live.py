# Live Outlook page: seasonal outlook from the weekly series plus the latest weather, ENSO/IOD and river flow.
from __future__ import annotations

import calendar
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import config as C
from cholerawatch import service as ws

logger = logging.getLogger(__name__)

SEASON_YEARS = (2011, 2023)   # full years of the weekly series after the post-2010 level drop
NORMAL_YEARS = (1997, 2023)   # reference period for "normal" weather and river flow
FETCH_START = date(1997, 1, 1)
MONTH_NAMES = [None, "January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
POWER_PARAMS = {"PRECTOTCORR": "precip_mm", "T2M": "temp_c", "RH2M": "rh_pct"}
NOAA_URLS = {
    "nino34_anom": "https://psl.noaa.gov/data/timeseries/month/data/nino34.long.anom.data",
    "dmi": "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data",
}
FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"


# ----- downloading (run by scripts/update_live.py)

def _get(url: str, params: dict | None = None, timeout: int = 180):
    import requests
    r = requests.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    return r


def power_daily_to_monthly(payload: dict) -> pd.DataFrame:
    # Monthly rain total, mean temperature and humidity; `complete` marks months with every day present.
    params = payload["properties"]["parameter"]
    rows: dict[str, dict] = {}
    for code, col in POWER_PARAMS.items():
        for key, value in params.get(code, {}).items():
            rows.setdefault(key, {"day": key})[col] = None if float(value) <= -999 else float(value)
    if not rows:
        return pd.DataFrame(columns=["year", "month", "precipitation_mm", "temp_c", "rh_pct", "days", "complete"])
    d = pd.DataFrame(rows.values())
    d["date"] = pd.to_datetime(d["day"], format="%Y%m%d")
    d = d.dropna(subset=["precip_mm", "temp_c"], how="all")
    d["year"], d["month"] = d["date"].dt.year, d["date"].dt.month
    m = d.groupby(["year", "month"]).agg(precipitation_mm=("precip_mm", "sum"), temp_c=("temp_c", "mean"),
                                         rh_pct=("rh_pct", "mean"), days=("date", "nunique")).reset_index()
    m["complete"] = [n >= calendar.monthrange(y, mo)[1] for y, mo, n in zip(m["year"], m["month"], m["days"])]
    return m.round({"precipitation_mm": 1, "temp_c": 2, "rh_pct": 2})


def parse_psl_monthly(text: str, name: str) -> pd.DataFrame:
    # NOAA PSL table: rows of 'year v1 ... v12'; values at or below -99 are missing.
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 13 or not (parts[0].isdigit() and len(parts[0]) == 4):
            continue
        try:
            vals = [float(v) for v in parts[1:]]
        except ValueError:
            continue
        rows += [{"year": int(parts[0]), "month": k, name: v} for k, v in enumerate(vals, start=1) if v > -99]
    return pd.DataFrame(rows, columns=["year", "month", name])


def flood_daily_to_monthly(payload: dict, station: str) -> pd.DataFrame:
    # Monthly mean GloFAS discharge from an Open-Meteo flood API daily payload.
    d = pd.DataFrame({"date": pd.to_datetime(payload["daily"]["time"]), "q": payload["daily"]["river_discharge"]})
    d = d.dropna()
    m = d.groupby([d.date.dt.year.rename("year"), d.date.dt.month.rename("month")])["q"].mean().reset_index()
    return m.rename(columns={"q": "discharge_m3s"}).assign(station=station)[["station", "year", "month", "discharge_m3s"]]


def update(out_dir: Path = C.LIVE, today: date | None = None, get=_get) -> dict:
    # Refresh data/live; a source that fails keeps its previous file and the error is recorded in meta.json.
    today = today or date.today()
    end = today - timedelta(days=1)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "sources": {}}

    try:
        payload = get(POWER_URL, {"parameters": ",".join(POWER_PARAMS), "community": "AG",
                                  "latitude": C.DHAKA["lat"], "longitude": C.DHAKA["lon"],
                                  "start": FETCH_START.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"),
                                  "format": "JSON"}).json()
        m = power_daily_to_monthly(payload)
        if m.empty:
            raise ValueError("NASA POWER returned no data")
        m.to_csv(out_dir / "climate_monthly.csv", index=False)
        meta["sources"]["nasa_power"] = {"ok": True, "through": f"{int(m.year.iat[-1])}-{int(m.month.iat[-1]):02d}"}
    except Exception as exc:
        logger.warning("NASA POWER update failed: %s", exc)
        meta["sources"]["nasa_power"] = {"ok": False, "error": str(exc)[:200]}

    try:
        frames = [parse_psl_monthly(get(url, timeout=60).text, name) for name, url in NOAA_URLS.items()]
        idx = frames[0].merge(frames[1], on=["year", "month"], how="outer")
        idx = idx[idx.year >= FETCH_START.year].sort_values(["year", "month"])
        idx.to_csv(out_dir / "climate_indices.csv", index=False)
        last = idx.dropna().iloc[-1]
        meta["sources"]["noaa_psl"] = {"ok": True, "through": f"{int(last.year)}-{int(last.month):02d}"}
    except Exception as exc:
        logger.warning("NOAA PSL update failed: %s", exc)
        meta["sources"]["noaa_psl"] = {"ok": False, "error": str(exc)[:200]}

    try:
        river = pd.concat([flood_daily_to_monthly(get(FLOOD_URL, {
            "latitude": lat, "longitude": lon, "daily": "river_discharge",
            "start_date": FETCH_START.isoformat(), "end_date": end.isoformat()}).json(), name)
            for name, (lat, lon) in C.RIVER_CELLS.items()])
        river.to_csv(out_dir / "river_discharge_monthly.csv", index=False)
        last = river.iloc[-1]
        meta["sources"]["glofas"] = {"ok": True, "through": f"{int(last.year)}-{int(last.month):02d}"}
    except Exception as exc:
        logger.warning("GloFAS update failed: %s", exc)
        meta["sources"]["glofas"] = {"ok": False, "error": str(exc)[:200]}

    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    return meta


# ----- outlook (served by /api/live/outlook)

def _read(path: Path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


def season_levels(series: pd.Series, years: tuple[int, int] = SEASON_YEARS) -> dict[int, dict]:
    # Per calendar month: median and 10-90% range; months ranked into peak, elevated, moderate and low (3 each).
    lo, hi = years
    ref = series[(series.index.year >= lo) & (series.index.year <= hi)]
    stats = {}
    for m in range(1, 13):
        v = ref[ref.index.month == m].to_numpy(float)
        stats[m] = {"median": float(np.median(v)), "mean": float(np.mean(v)), "p10": float(np.percentile(v, 10)),
                    "p90": float(np.percentile(v, 90)), "years": int(len(v))}
    order = sorted(range(1, 13), key=lambda m: (stats[m]["median"], stats[m]["mean"]), reverse=True)
    for rank, m in enumerate(order):
        stats[m]["level"] = ["peak", "elevated", "moderate", "low"][rank // 3]
        stats[m]["rank"] = rank + 1
    return stats


def next_months(today: date, n: int) -> list[tuple[int, int]]:
    y, m, out = today.year, today.month, []
    for _ in range(n):
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append((y, m))
    return out


def enso_state(v: float | None) -> str | None:
    if v is None or pd.isna(v):
        return None
    return "El Niño" if v >= 0.5 else "La Niña" if v <= -0.5 else "Neutral"


def iod_state(v: float | None) -> str | None:
    if v is None or pd.isna(v):
        return None
    return "Positive" if v >= 0.4 else "Negative" if v <= -0.4 else "Neutral"


def climate_conditions(live: pd.DataFrame | None) -> dict | None:
    # Latest complete month vs its normal (same NASA POWER file, NORMAL_YEARS), plus the last 12 months.
    if live is None or live.empty:
        return None
    lo, hi = NORMAL_YEARS
    clim = (live[(live.year >= lo) & (live.year <= hi)].groupby("month")
            .agg(rain_normal=("precipitation_mm", "mean"), temp_normal=("temp_c", "mean")))
    done = live[live["complete"].astype(bool)] if "complete" in live else live
    if done.empty or clim.empty:
        return None
    last = done.iloc[-1]
    m = int(last.month)
    rn, tn = float(clim.loc[m, "rain_normal"]), float(clim.loc[m, "temp_normal"])
    recent = done.tail(12).merge(clim, left_on="month", right_index=True, how="left")
    return {
        "month": f"{int(last.year)}-{m:02d}",
        "rainfall_mm": round(float(last.precipitation_mm), 1),
        "rainfall_normal_mm": round(rn, 1),
        "rainfall_pct_of_normal": round(100 * float(last.precipitation_mm) / rn) if rn > 0 else None,
        "temp_c": round(float(last.temp_c), 1),
        "temp_normal_c": round(tn, 1),
        "temp_anomaly_c": round(float(last.temp_c) - tn, 1),
        "rh_pct": None if pd.isna(last.get("rh_pct")) else round(float(last.rh_pct)),
        "last_12_months": [{"month": f"{int(r.year)}-{int(r.month):02d}", "rainfall_mm": round(float(r.precipitation_mm), 1),
                            "rainfall_normal_mm": round(float(r.rain_normal), 1)} for r in recent.itertuples()],
    }


def index_conditions(idx: pd.DataFrame | None) -> dict | None:
    if idx is None or idx.empty:
        return None
    out = {}
    for col, state in (("nino34_anom", enso_state), ("dmi", iod_state)):
        d = idx.dropna(subset=[col]) if col in idx else pd.DataFrame()
        if not d.empty:
            r = d.iloc[-1]
            out[col] = {"month": f"{int(r.year)}-{int(r.month):02d}", "value": round(float(r[col]), 2),
                        "state": state(float(r[col]))}
    return out or None


def river_conditions(river: pd.DataFrame | None) -> dict | None:
    # Latest month of GloFAS discharge per river vs the same month's mean over NORMAL_YEARS.
    if river is None or river.empty:
        return None
    lo, hi = NORMAL_YEARS
    out = {}
    for station, g in river.groupby("station"):
        g = g.sort_values(["year", "month"])
        last = g.iloc[-1]
        ref = g[(g.year >= lo) & (g.year <= hi) & (g.month == last.month)]["discharge_m3s"]
        normal = float(ref.mean()) if len(ref) else None
        out[station] = {"month": f"{int(last.year)}-{int(last.month):02d}",
                        "discharge_m3s": round(float(last.discharge_m3s)),
                        "normal_m3s": None if normal is None else round(normal),
                        "pct_of_normal": None if not normal else round(100 * float(last.discharge_m3s) / normal)}
    return out


def outlook(months: int = 3, today: date | None = None) -> dict:
    if not 1 <= months <= 6:
        raise ValueError("months must be between 1 and 6")
    today = today or date.today()
    series = ws.monthly_series()
    levels = season_levels(series)
    rows = [{"month": f"{y}-{m:02d}", "month_name": MONTH_NAMES[m], "typical_cases": round(levels[m]["median"]),
             "range_low": round(levels[m]["p10"]), "range_high": round(levels[m]["p90"]), "level": levels[m]["level"],
             "rank_in_year": levels[m]["rank"]} for y, m in next_months(today, months)]
    try:
        model = ws.forecast()
    except ws.WeeklyDataMissing:
        model = None
    meta = C.LIVE / "meta.json"
    lo, hi = SEASON_YEARS
    return {
        "as_of": today.isoformat(),
        "location": "Dhaka, Bangladesh (icddr,b Dhaka Hospital)",
        "outlook": rows,
        "seasonal_cycle": [{"month": m, "month_name": MONTH_NAMES[m], "typical_cases": round(levels[m]["median"]),
                            "level": levels[m]["level"]} for m in range(1, 13)],
        "conditions": {
            "climate": climate_conditions(_read(C.LIVE / "climate_monthly.csv")),
            "indices": index_conditions(_read(C.LIVE / "climate_indices.csv")),
            "river": river_conditions(_read(C.LIVE / "river_discharge_monthly.csv")),
        },
        "live_meta": json.loads(meta.read_text()) if meta.exists() else None,
        "cases_end": f"{series.index[-1]:%Y-%m}",
        "model_forecast": model,
        "basis": (f"Seasonal outlook: the typical count for each calendar month at icddr,b Dhaka in {lo}-{hi} "
                  f"(median, with the 10th-90th percentile range). Case data end in {series.index[-1]:%B %Y}, "
                  "so this is a seasonal expectation, not a forecast of this year."),
        "conditions_note": ("Conditions are shown for awareness. In this project's research, weather, river flow and "
                            "ENSO did not improve cholera forecasts, so they do not change the outlook."),
    }
