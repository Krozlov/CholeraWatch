"""
Forecast grounding for the chatbot.

When a question asks for a forecast, prediction or outlook, the RAG pipeline
adds one extra context passage built from the project's own SARIMA forecast
(src/models/monthly_service.forecast), so the answer quotes the model's actual
numbers, interval and caveats instead of guessing. The passage is cited as
FORECAST_SOURCE, which the citation guardrail accepts like any other source.
"""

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
]


def is_forecast_question(question: str) -> bool:
    q = question.lower()
    return any(re.search(p, q) for p in _FORECAST_PATTERNS)


def forecast_passage(forecast: dict) -> str:
    """Plain-text passage from a monthly_service.forecast() result."""
    lines = [
        f"CholeraWatch forecast ({forecast['model']}). Last observed month: "
        f"{forecast['last_observed_month']}. Interval: {int(forecast['interval'] * 100)}% prediction interval.",
    ]
    for r in forecast["forecast"]:
        lines.append(
            f"- {r['month']}: predicted {r['predicted_cases']} cases "
            f"(interval {r['lower']}–{r['upper']}), risk level {r['risk_level'].replace('_', ' ')}; "
            f"same month last year {r['same_month_last_year']:g} cases."
        )
    lines.append(forecast["risk_reference"])
    lines += [f"Caveat: {c}" for c in forecast.get("caveats", [])]
    return "\n".join(lines)


def forecast_source(question: str,
                    get_forecast: Callable[[], dict] | None = None) -> dict | None:
    """A retrieval-style source dict for a forecast question, else None.

    Returns None (and logs) if the forecast cannot be produced, so the chatbot
    falls back to document retrieval rather than failing.
    """
    if not is_forecast_question(question):
        return None
    try:
        if get_forecast is None:
            from src.models.monthly_service import forecast as get_forecast
        fc = get_forecast()
    except Exception as exc:   # data missing, statsmodels error, ...
        logger.warning("Forecast grounding unavailable: %s", exc)
        return None
    return {"text": forecast_passage(fc), "source": FORECAST_SOURCE, "score": 1.0,
            "rank_source": "forecast"}
