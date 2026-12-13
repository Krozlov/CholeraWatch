# Forecast grounding for the chatbot: forecast questions get one passage built from the weekly model's saved forecast (cited as FORECAST_SOURCE).

from __future__ import annotations

import logging
import re
from typing import Callable

logger = logging.getLogger(__name__)

FORECAST_SOURCE = "cholerawatch_forecast_api"

_FORECAST_PATTERNS = [
    r"\bforecast", r"\bpredict", r"\bprojection", r"\boutlook\b", r"\bexpected (number of )?cases\b",
    r"\bnext (month|months|quarter|season)\b", r"\bupcoming\b", r"\bhow many cases (will|should we expect)\b",
    r"\bwill (there|cases|cholera)\b", r"\brisk level\b",
    r"\bnext (week|weeks|few weeks)\b", r"\bweeks? ahead\b", r"\balarm\b", r"\bearly warning\b",
]


def is_forecast_question(question: str) -> bool:
    q = question.lower()
    return any(re.search(p, q) for p in _FORECAST_PATTERNS)


def weekly_forecast_passage(fc: dict) -> str:
    # Plain-text passage from a cholerawatch.service.forecast() result.
    lines = [f"CholeraWatch weekly forecast. Last observed week starts {fc['last_observed_week']} "
             f"(icddr,b Dhaka weekly series). Intervals are 80% prediction intervals."]
    for r in fc["horizons"]:
        lo, hi = r["interval80"]
        lines.append(f"- {r['horizon_weeks']} week(s) ahead, week of {r['week']} ({r['model']}): about "
                     f"{r['expected_cases']} cases (interval {lo}-{hi}); outbreak line {r['outbreak_line']:g} cases; "
                     f"chance of an outbreak week {round(100 * r['p_above_normal'])}%; alarm {'on' if r['alarm'] else 'off'}.")
    rec = fc.get("recommended_alarm")
    if rec:
        lines.append(f"Recommended alarm for the week of {rec['week']}: {'ON' if rec['on'] else 'off'}. Rule: {rec['rule']} "
                     f"Onset probability {rec['onset_probability']} vs line {rec['onset_alarm_line']}; "
                     f"the last observed week had {rec['current_week_cases']} cases.")
    lines += [f"Caveat: {c}" for c in fc.get("caveats", [])]
    return "\n".join(lines)


def forecast_passage(fc: dict) -> str:
    return weekly_forecast_passage(fc)


def _default_forecast() -> dict:
    from cholerawatch import service as ws
    return ws.forecast()


def forecast_source(question: str,
                    get_forecast: Callable[[], dict] | None = None) -> dict | None:
    # A retrieval-style source for a forecast question, else None; None too if the forecast is unavailable.
    if not is_forecast_question(question):
        return None
    try:
        fc = (get_forecast or _default_forecast)()
    except Exception as exc:
        logger.warning("Forecast grounding unavailable: %s", exc)
        return None
    return {"text": forecast_passage(fc), "source": FORECAST_SOURCE, "score": 1.0,
            "rank_source": "forecast"}
