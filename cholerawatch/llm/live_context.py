# Live grounding for the chatbot: questions about now get one passage built from the Outlook page data (cited as LIVE_SOURCE).

from __future__ import annotations

import logging
import re
from typing import Callable

import pandas as pd

logger = logging.getLogger(__name__)

LIVE_SOURCE = "cholerawatch_live_outlook"

_LIVE_PATTERNS = [
    r"\bright now\b", r"\bnow\b", r"\bcurrent(ly)?\b", r"\btoday\b", r"\bthis (month|week|year|season)\b",
    r"\blatest\b", r"\bat the moment\b", r"\bthese days\b", r"\blive\b", r"\bconditions?\b",
    r"\brecent(ly)?\b", r"\bnext (month|months|few months|season)\b", r"\bcoming months?\b", r"\bupcoming\b",
    r"\boutlook\b", r"\bsituation\b", r"\bel ni[nñ]o\b", r"\bla ni[nñ]a\b", r"\benso\b", r"\bindian ocean dipole\b",
    r"\briver (flow|level|discharge)\b", r"\b(brahmaputra|ganges|padma|jamuna)\b",
]

_LEVEL_WORDS = {"low": "low season (quiet)", "moderate": "moderate", "elevated": "elevated (busy)", "peak": "peak season"}


def is_live_question(question: str) -> bool:
    q = question.lower()
    return any(re.search(p, q) for p in _LIVE_PATTERNS)


def live_passage(o: dict) -> str:
    # Plain-text passage from a cholerawatch.live.outlook() result.
    lines = [f"CholeraWatch live outlook for {o['location']}, as of {o['as_of']}."]
    cur_m, cur_y = int(o["as_of"][5:7]), o["as_of"][:4]
    cur = next((x for x in o.get("seasonal_cycle", []) if x["month"] == cur_m), None)
    if cur:
        lines.append(f"This month ({cur['month_name']} {cur_y}): {_LEVEL_WORDS.get(cur['level'], cur['level'])}, "
                     f"usually about {cur['typical_cases']} confirmed cases a month at icddr,b Dhaka.")
    basis_years = re.search(r"(\d{4})\D(\d{4}) \(median", o.get("basis", ""))
    span = f"{basis_years.group(1)}-{basis_years.group(2)}" if basis_years else "2011-2023"
    lines.append(f"Usual cholera level for the coming months (seasonal pattern at icddr,b Dhaka, {span}):")
    for r in o["outlook"]:
        lines.append(f"- {r['month_name']} {r['month'][:4]}: {_LEVEL_WORDS.get(r['level'], r['level'])}, "
                     f"usually about {r['typical_cases']} cases a month (most years {r['range_low']}-{r['range_high']}); "
                     f"ranks {r['rank_in_year']} of 12 in the cholera year.")
    peaks = [s["month_name"] for s in o.get("seasonal_cycle", []) if s["level"] == "peak"]
    if peaks:
        lines.append(f"The yearly peak months are {', '.join(peaks)}.")

    c = o.get("conditions") or {}
    cl = c.get("climate")
    if cl:
        pct = f", {cl['rainfall_pct_of_normal']}% of normal" if cl.get("rainfall_pct_of_normal") is not None else ""
        sign = "+" if cl["temp_anomaly_c"] >= 0 else ""
        lines.append(f"Latest weather in Dhaka ({cl['month']}, NASA POWER): rainfall {cl['rainfall_mm']} mm "
                     f"(normal {cl['rainfall_normal_mm']} mm{pct}); average temperature {cl['temp_c']} °C "
                     f"({sign}{cl['temp_anomaly_c']} °C vs normal).")
    ix = c.get("indices") or {}
    if "nino34_anom" in ix:
        e = ix["nino34_anom"]
        lines.append(f"El Niño-Southern Oscillation ({e['month']}, NOAA): {e['state']}, Niño 3.4 anomaly {e['value']} °C.")
    if "dmi" in ix:
        d = ix["dmi"]
        lines.append(f"Indian Ocean Dipole ({d['month']}, NOAA): {d['state']}, index {d['value']} °C.")
    for station, r in (c.get("river") or {}).items():
        pct = f", {r['pct_of_normal']}% of normal for the month" if r.get("pct_of_normal") is not None else ""
        lines.append(f"River flow, {station} ({r['month']}, GloFAS via Open-Meteo): {r['discharge_m3s']} m³/s{pct}.")
    if not (cl or ix or c.get("river")):
        lines.append("Live weather and river readings are not available right now.")

    end = o.get("cases_end")
    end_text = pd.Timestamp(end).strftime("%B %Y") if end else "July 2024"
    lines.append("Important: Bangladesh does not publish current cholera case counts; the latest case data end in "
                 f"{end_text}. So the levels above are the usual pattern for these months, not a count of "
                 "this year's cases.")
    mf = o.get("model_forecast")
    if mf and mf.get("recommended_alarm"):
        rec = mf["recommended_alarm"]
        lines.append(f"The weekly model's last forecast is for the week of {rec['week']}, right after the data end, "
                     f"and its recommended alarm for that week was {'on' if rec['on'] else 'off'}. "
                     "It is not a forecast for today.")
    lines.append(o.get("conditions_note", ""))
    return "\n".join(x for x in lines if x)


def live_source(question: str, get_outlook: Callable[[], dict] | None = None) -> dict | None:
    # A retrieval-style source for a question about now, else None; None too if the outlook fails.
    if not is_live_question(question):
        return None
    try:
        if get_outlook is None:
            from cholerawatch.live import outlook as get_outlook
        o = get_outlook()
    except Exception as exc:
        logger.warning("Live grounding unavailable: %s", exc)
        return None
    return {"text": live_passage(o), "source": LIVE_SOURCE, "score": 1.0, "rank_source": "live"}
