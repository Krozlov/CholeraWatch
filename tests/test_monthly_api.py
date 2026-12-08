"""Real-data monthly endpoints (skipped when the data files are absent)."""

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from src.models import monthly_service as ms

pytestmark = pytest.mark.skipif(not ms.CASES_PATH.exists(), reason="real monthly data not present")
client = TestClient(app)


def test_history_is_complete_and_backtest_beats_nothing_unfairly():
    body = client.get("/api/monthly/history").json()
    assert body["data_source"] == "icddrb_das2023_supp_table3"
    assert len(body["months"]) == 264
    assert sum(m["cases"] for m in body["months"]) == 8222
    bt = body["backtest"]
    assert bt["start"] == "2016-01" and bt["n_months"] > 60
    # backtest predictions only after the fit cut-off
    assert all(m["backtest_pred"] is None for m in body["months"] if m["date"] <= "2015-12")


def test_forecast_shape_and_interval():
    body = client.get("/api/monthly/forecast?months=3").json()
    assert body["last_observed_month"] == "2021-12"
    rows = body["forecast"]
    assert [r["month"] for r in rows] == ["2022-01", "2022-02", "2022-03"]
    for r in rows:
        assert 0 <= r["lower"] <= r["predicted_cases"] <= r["upper"]
        assert r["risk_level"] in {"low", "moderate", "high", "very_high"}


def test_forecast_rejects_bad_horizon():
    assert client.get("/api/monthly/forecast?months=40").status_code == 422


def test_findings_come_from_saved_results():
    body = client.get("/api/monthly/findings").json()
    assert {m["model"] for m in body["models"]} >= {"SARIMA", "Seasonal naive", "XGBoost"}
    assert len(body["lags"]) == 28
    assert body["sources"]["models"].startswith("results/")


def test_backtest_uses_no_future_data():
    import numpy as np
    key = ms._key()
    bt = ms._backtest(key)
    assert bt["date"].min() > ms.BACKTEST_FIT_END
    assert np.isfinite(bt["backtest_pred"]).all()
