"""
Live "cholera outlook" for the dashboard's home page, in the style of a weather outlook.

Two parts, both computed from files, never typed in:

1. Seasonal outlook for the next months from today. Cholera counts end in
   December 2021, so this is what each calendar month typically brings at
   icddr,b Dhaka in the recent era (2011–2021): the median and the 10th–90th
   percentile range, and how the month ranks in the yearly cycle. It is a
   seasonal expectation, like a climate normal, not a forecast of this year.

2. Live conditions: the latest NASA POWER rainfall and temperature at Dhaka,
   ENSO and IOD, and river discharge if downloaded, compared with their
   2000–2021 normals. Shown for awareness only: in this project's research,
   climate did not improve cholera forecasts, so conditions do not change
   the outlook.

Live files come from src/pipeline/update_live.py (data/live/).
"""

from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd

from src.config import DATA_DIR, DATA_RAW
from src.models import monthly_service as ms

LIVE_DIR = DATA_DIR / "live"
NORMAL_YEARS = (2000, 2021)
SEASON_YEARS = ms.RISK_REFERENCE_YEARS          # 2011–2021, after the post-2010 level drop
MONTH_NAMES = [None, "January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]


def _read(path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


def season_levels(series: pd.Series) -> dict[int, dict]:
    """Per calendar month: median and 10–90% range of cases in SEASON_YEARS, and a season label.

    The label ranks the month's median among the 12 monthly medians:
    top 3 = 'peak', next 3 = 'elevated', next 3 = 'moderate', lowest 3 = 'low'.
    """
    lo, hi = SEASON_YEARS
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
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        m += 1
        if m == 13:
            y, m = y + 1, 1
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


def climate_conditions(live: pd.DataFrame | None, normals: pd.DataFrame | None) -> dict | None:
    """Latest complete month vs its 2000–2021 normal, plus the last 12 months for a chart."""
    if live is None or normals is None or live.empty:
        return None
    lo, hi = NORMAL_YEARS
    nrm = normals[(normals.year >= lo) & (normals.year <= hi)]
    if "site" in nrm:
        nrm = nrm[nrm.site == ("combined" if "combined" in set(nrm.site) else nrm.site.iloc[0])]
    clim = nrm.groupby("month").agg(rain_normal=("precipitation_mm", "mean"),
                                    temp_normal=("temp_c", "mean")).round(2)
    done = live[live["complete"].astype(bool)] if "complete" in live else live
    if done.empty:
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
        if col in idx:
            d = idx.dropna(subset=[col])
            if not d.empty:
                r = d.iloc[-1]
                out[col] = {"month": f"{int(r.year)}-{int(r.month):02d}", "value": round(float(r[col]), 2),
                            "state": state(float(r[col]))}
    return out or None


def river_conditions(river: pd.DataFrame | None) -> dict | None:
    """Latest month of GloFAS discharge vs the same month's 2000–2021 mean (from the same file)."""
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
    series = ms._series(ms._key())
    levels = season_levels(series)
    rows = []
    for y, m in next_months(today, months):
        s = levels[m]
        rows.append({"month": f"{y}-{m:02d}", "month_name": MONTH_NAMES[m], "typical_cases": round(s["median"]),
                     "range_low": round(s["p10"]), "range_high": round(s["p90"]), "level": s["level"],
                     "rank_in_year": s["rank"]})
    meta_path = LIVE_DIR / "meta.json"
    return {
        "as_of": today.isoformat(),
        "location": "Dhaka, Bangladesh (icddr,b Dhaka Hospital)",
        "outlook": rows,
        "seasonal_cycle": [{"month": m, "month_name": MONTH_NAMES[m], "typical_cases": round(levels[m]["median"]),
                            "level": levels[m]["level"]} for m in range(1, 13)],
        "conditions": {
            "climate": climate_conditions(_read(LIVE_DIR / "climate_monthly.csv"), _read(DATA_RAW / "climate_power_monthly.csv")),
            "indices": index_conditions(_read(LIVE_DIR / "climate_indices.csv")),
            "river": river_conditions(_read(LIVE_DIR / "river_discharge_monthly.csv")),
        },
        "live_meta": json.loads(meta_path.read_text()) if meta_path.exists() else None,
        "basis": (f"Seasonal outlook: the typical count for each calendar month at icddr,b Dhaka in "
                  f"{SEASON_YEARS[0]}–{SEASON_YEARS[1]} (median, with the 10th–90th percentile range). "
                  f"Case data end in {series.index[-1]:%B %Y}, so this is a seasonal expectation, not a forecast of this year."),
        "conditions_note": ("Conditions are shown for awareness. In this project's research, climate did not "
                            "improve cholera forecasts, so they do not change the outlook."),
    }
