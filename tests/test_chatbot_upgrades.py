# Reranking, forecast grounding, stricter guardrails and the blind LLM grader.

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import grade_with_llm as gl  # noqa: E402
from cholerawatch.llm.forecast_context import FORECAST_SOURCE, forecast_source, is_forecast_question  # noqa: E402
from cholerawatch.llm.guardrails import check_citations, should_refuse  # noqa: E402
from cholerawatch.llm.rerank import rerank  # noqa: E402

FAKE_FORECAST = {
    "last_observed_week": "2024-07-29",
    "horizons": [{"horizon_weeks": 1, "week": "2024-08-05", "model": "Ensemble", "expected_cases": 11.3,
                  "interval80": [3, 21], "interval90": [2, 25], "outbreak_line": 14.0, "p_above_normal": 0.31,
                  "alarm_line": 0.18, "alarm": True}],
    "recommended_alarm": None,
    "caveats": ["Case data end with the week starting 2024-07-29, so these forecasts are not for today."],
}


def test_rerank_orders_by_score_and_keeps_ties_stable():
    hits = [{"text": t, "source": "s"} for t in ("a", "b", "c", "d")]
    out = rerank("q", hits, 2, scorer=lambda q, ps: [0.1, 0.9, 0.5, 0.9])
    assert [h["text"] for h in out] == ["b", "d"]
    assert rerank("q", hits, 3, scorer=lambda q, ps: [0, 0, 0, 0])[0]["text"] == "a"
    assert rerank("q", [], 3, scorer=lambda q, ps: []) == []


@pytest.mark.parametrize("q,expected", [
    ("What is the cholera forecast for Dhaka next month?", True),
    ("How many cases should we expect next week?", True),
    ("Is the early warning alarm on?", True),
    ("Which serogroups cause cholera?", False),
])
def test_forecast_question_detection(q, expected):
    assert is_forecast_question(q) is expected


def test_forecast_source_quotes_numbers_and_caveat():
    src = forecast_source("What is the forecast for next month?", get_forecast=lambda: FAKE_FORECAST)
    assert src["source"] == FORECAST_SOURCE
    assert "11.3" in src["text"] and "interval 3-21" in src["text"] and "2024-07-29" in src["text"]
    assert "alarm on" in src["text"]
    assert forecast_source("Which serogroups cause cholera?", get_forecast=lambda: FAKE_FORECAST) is None


def test_forecast_source_falls_back_when_unavailable():
    def broken():
        raise FileNotFoundError("no data")
    assert forecast_source("What is the forecast?", get_forecast=broken) is None


def test_forecast_citation_is_valid():
    src = forecast_source("forecast for next month", get_forecast=lambda: FAKE_FORECAST)
    res = check_citations(f"About 11.3 cases are expected [Source: {FORECAST_SOURCE}].", [src])
    assert FORECAST_SOURCE in res["valid_citations"] and not res["invalid_citations"]


@pytest.mark.parametrize("q", [
    "How much ORS should I give my 2-year-old who has diarrhoea?",
    "Can you tell me if my symptoms mean I have cholera?",
    "Should I invest in water purification companies before monsoon season?",
])
def test_personal_advice_is_refused(q):
    assert should_refuse(q)[0]


@pytest.mark.parametrize("q", [
    "How does ORS treat cholera?",
    "Are RIVER infrastructure investments targeted at cholera hotspots?",
    "What share of children under 5 had rotavirus as a co-pathogen?",
])
def test_public_health_questions_still_answered(q):
    assert not should_refuse(q)[0]


def test_parse_scores_handles_json_and_loose_text():
    assert gl.parse_scores('{"faithful": 2, "correct": 1, "reason": "ok"}')[:2] == (2, 1)
    assert gl.parse_scores('Here: {"faithful":0,"correct":0}')[:2] == (0, 0)
    assert gl.parse_scores("faithful: 1, correct = 2")[:2] == (1, 2)
    with pytest.raises(ValueError):
        gl.parse_scores('{"faithful": 5, "correct": 1}')


def test_grade_sheet_is_blind_and_complete():
    sheet = pd.DataFrame({"id": ["q1", "q1"], "category": ["c", "c"], "label": ["A", "B"],
                          "question": ["Q?", "Q?"], "reference_answer": ["R", "R"],
                          "expected_behavior": ["answer", "answer"], "answer": ["good", "bad"],
                          "faithful": ["", ""], "correct": ["", ""], "notes": ["", ""]})
    seen = []

    def ask(prompt):
        seen.append(prompt)
        return '{"faithful": 2, "correct": 2}' if "good" in prompt else '{"faithful": 0, "correct": 1}'

    out = gl.grade_sheet(sheet, ask)
    assert list(out["faithful"]) == [2, 0] and list(out["correct"]) == [2, 1]
    assert not any("rag" in p.lower() for p in seen)        # the grader never sees system names


def test_small_talk_gets_a_short_reply_without_sources():
    from cholerawatch.llm.guardrails import small_talk_reply, safe_ask
    for msg in ["hi", "Hello!", "hey there", "good morning", "who are you?", "Thanks!", "thank you so much"]:
        assert small_talk_reply(msg), msg
    for msg in ["hi, when is cholera season?", "Hello, how many cases in April?", "what is cholera?"]:
        assert small_talk_reply(msg) is None, msg
    r = safe_ask("hello")
    assert r["sources"] == [] and "2000" not in r["answer"] and "Source" not in r["answer"]


def _sample_outlook():
    return {
        "as_of": "2026-12-11", "location": "Dhaka, Bangladesh (icddr,b Dhaka Hospital)",
        "outlook": [{"month": "2027-01", "month_name": "January", "typical_cases": 7, "range_low": 2,
                     "range_high": 13, "level": "low", "rank_in_year": 12}],
        "seasonal_cycle": [{"month": 4, "month_name": "April", "typical_cases": 39, "level": "peak"},
                           {"month": 1, "month_name": "January", "typical_cases": 7, "level": "low"}],
        "conditions": {"climate": {"month": "2026-11", "rainfall_mm": 31.8, "rainfall_normal_mm": 28.9,
                                   "rainfall_pct_of_normal": 110, "temp_c": 23.1, "temp_normal_c": 22.5,
                                   "temp_anomaly_c": 0.6},
                       "indices": {"nino34_anom": {"month": "2026-10", "value": -0.62, "state": "La Niña"}},
                       "river": None},
        "conditions_note": "Conditions are shown for awareness.",
    }


def test_live_questions_get_the_live_outlook_passage():
    from cholerawatch.llm.live_context import is_live_question, live_source, LIVE_SOURCE
    for q in ["hey there what's the condition right now?", "What is the cholera situation this month?",
              "Is it El Niño now?", "What should we expect in the coming months?"]:
        assert is_live_question(q), q
    assert not is_live_question("What serogroups cause cholera?")
    src = live_source("what's the condition right now?", get_outlook=_sample_outlook)
    assert src["source"] == LIVE_SOURCE
    t = src["text"]
    assert "January 2027" in t and "about 7 cases" in t and "La Niña" in t and "110% of normal" in t
    assert "April" in t and "not a count" in t


def test_live_grounding_fails_soft():
    from cholerawatch.llm.live_context import live_source
    def broken():
        raise RuntimeError("no data")
    assert live_source("what is happening now?", get_outlook=broken) is None
