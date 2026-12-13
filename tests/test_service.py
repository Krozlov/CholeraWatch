# Serving layer for the weekly model, its API endpoints and the chatbot's forecast passage.
import pytest

from cholerawatch.llm.forecast_context import FORECAST_SOURCE, forecast_source
from cholerawatch import service as ws

FAKE_WEEKLY = {
    "data_source": "test", "last_observed_week": "2024-07-29", "generated": "2026-12-11",
    "horizons": [
        {"horizon_weeks": 1, "week": "2024-08-05", "model": "Ensemble", "expected_cases": 1.43, "interval80": [0, 3],
         "interval90": [0, 4], "outbreak_line": 14.0, "p_above_normal": 0.0, "alarm_line": 0.18, "alarm": False},
        {"horizon_weeks": 2, "week": "2024-08-12", "model": "ARIMA", "expected_cases": 1.95, "interval80": [0, 4],
         "interval90": [0, 5], "outbreak_line": 14.0, "p_above_normal": 0.0, "alarm_line": 0.16, "alarm": False},
    ],
    "recommended_alarm": {"week": "2024-08-05", "on": False, "rule": "Combined system.", "current_week_cases": 0,
                          "current_week_above_line": False, "onset_probability": 0.002, "onset_alarm_line": 0.11},
    "caveats": ["Case data end in July 2024."],
}


def test_weekly_passage_quotes_numbers_alarm_and_caveat():
    src = forecast_source("How many cases next week?", get_forecast=lambda: FAKE_WEEKLY)
    assert src["source"] == FORECAST_SOURCE
    for s in ["2024-07-29", "1.43", "interval 0-3", "Recommended alarm for the week of 2024-08-05: off", "Caveat: Case data end"]:
        assert s in src["text"]


def test_alarm_question_is_a_forecast_question():
    assert forecast_source("Is the early warning alarm on?", get_forecast=lambda: FAKE_WEEKLY) is not None


def _have(*paths):
    return all(p.exists() for p in paths)


@pytest.mark.skipif(not _have(ws.LIVE_FORECAST), reason="weekly results not built")
def test_forecast_reads_saved_results():
    fc = ws.forecast()
    hs = [h["horizon_weeks"] for h in fc["horizons"]]
    assert hs == sorted(hs) and hs[0] == 1
    for h in fc["horizons"]:
        assert h["interval80"][0] <= h["expected_cases"] <= h["interval90"][1]
        assert 0 <= h["p_above_normal"] <= 1
    assert fc["recommended_alarm"] is None or isinstance(fc["recommended_alarm"]["on"], bool)


@pytest.mark.skipif(not _have(ws.BENCHMARK, ws.FINAL_METRICS), reason="weekly results not built")
def test_findings_have_benchmark_and_hold_out():
    f = ws.findings()
    assert {r["horizon_weeks"] for r in f["benchmark"]} == {1, 2, 4, 8}
    assert all(r["mae_test"] > 0 for r in f["final_test"])
    assert all(r["tp"] + r["fn"] + r["fp"] + r["tn"] > 0 for r in f.get("warning_methods", []))


@pytest.mark.skipif(not _have(ws.C.RAW_WEEKLY, ws.TEST_PREDICTIONS, ws.FINAL_METRICS, ws.ALARM_RULE), reason="weekly data not present")
def test_history_and_monthly_series():
    h = ws.history()
    assert h["n_weeks"] == len(h["weeks"]) > 1000
    bt = h["backtest"]
    assert bt["start"] >= "2019-01-01" and bt["n_weeks"] == len(bt["weeks"])
    m = ws.monthly_series()
    assert m.index.is_monotonic_increasing and (m >= 0).all()
    assert abs(m.sum() - sum(w["cases"] for w in h["weeks"])) < sum(w["cases"] for w in h["weeks"][:5] + h["weeks"][-2:]) + 1


def test_api_returns_503_or_data():
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from app.api.main import app
    c = TestClient(app)
    for path in ("/api/weekly/forecast", "/api/weekly/findings"):
        r = c.get(path)
        assert r.status_code in (200, 503)
