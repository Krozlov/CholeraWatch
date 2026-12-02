"""
Tests for the forecast API contract.

These lock in the honesty rules that replaced the earlier placeholders:
  - a district that does not exist is a 404, never a guessed number;
  - the response says which horizon the loaded model was actually trained for;
  - the panel's provenance is reported so synthetic data can be labelled;
  - uncertainty comes from the model, not a fixed multiplier.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import pytest

fastapi = pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from app.api import main as api_main  # noqa: E402


@pytest.fixture()
def client():
    return TestClient(api_main.app)


@pytest.fixture()
def panel():
    """Small two-district panel in the shape the real pipeline produces."""
    rows = []
    for district, base in (("dhaka", 80.0), ("sylhet", 40.0)):
        for week in range(1, 13):
            rows.append({
                "district": district,
                "date": f"2023-{(week // 4) + 1:02d}-{week:02d}",
                "year": 2023,
                "month": (week // 4) + 1,
                "week": week,
                "precipitation_mm": 5.0 + week,
                "temp_c": 26.0 + week * 0.2,
                "dewpoint_c": 20.0,
                "rh_pct": 75.0,
                "discharge_mean_m3s": 500.0 + week * 10,
                "flood_flag": int(week > 8),
                "population": 1_000_000,
                "density_per_sqkm": 1000.0,
                "safely_managed_sanitation_pct": 70.0,
                "is_synthetic_benchmark": 1,
                "awd_cases": base + week,
            })
    return pd.DataFrame(rows)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_unknown_district_is_404(client, panel, monkeypatch):
    monkeypatch.setattr(api_main, "get_processed_data", lambda: panel)
    res = client.post("/api/forecast", json={"district": "Atlantis", "lead_weeks": 4})
    assert res.status_code == 404
    assert "Unknown district" in res.json()["detail"]


def test_empty_panel_is_503(client, monkeypatch):
    monkeypatch.setattr(api_main, "get_processed_data", lambda: pd.DataFrame())
    res = client.post("/api/forecast", json={"district": "Dhaka", "lead_weeks": 4})
    assert res.status_code == 503


def test_no_model_is_503_not_a_guess(client, panel, monkeypatch):
    monkeypatch.setattr(api_main, "get_processed_data", lambda: panel)
    monkeypatch.setattr(api_main, "_load_forecast_model", lambda lead: (None, None, None))
    res = client.post("/api/forecast", json={"district": "Dhaka", "lead_weeks": 4})
    assert res.status_code == 503
    assert "No trained forecast model" in res.json()["detail"]


def test_horizon_mismatch_is_reported(client, panel, monkeypatch):
    """A 4-week model asked for 1 week must say so rather than pretend."""
    monkeypatch.setattr(api_main, "get_processed_data", lambda: panel)

    class StubModel:
        feature_names_in_ = ["precipitation_mm"]

        def predict(self, X):
            return [42.0]

    monkeypatch.setattr(
        api_main, "_load_forecast_model", lambda lead: (StubModel(), "rf_4w", 4)
    )

    res = client.post("/api/forecast", json={"district": "Dhaka", "lead_weeks": 1})
    body = res.json()
    assert res.status_code == 200
    assert body["horizon_matched"] is False
    assert body["model_horizon_weeks"] == 4
    assert body["lead_weeks"] == 1


def test_provenance_is_reported(client, panel, monkeypatch):
    monkeypatch.setattr(api_main, "get_processed_data", lambda: panel)

    class StubModel:
        feature_names_in_ = ["precipitation_mm"]

        def predict(self, X):
            return [42.0]

    monkeypatch.setattr(
        api_main, "_load_forecast_model", lambda lead: (StubModel(), "rf_4w", 4)
    )

    body = client.post("/api/forecast", json={"district": "Dhaka", "lead_weeks": 4}).json()
    assert body["data_source"] == "synthetic_benchmark"
    assert body["model_name"] == "rf_4w"


def test_uncertainty_band_comes_from_forest_spread():
    import numpy as np

    class FakeTree:
        def __init__(self, value):
            self.value = value

        def predict(self, X):
            return np.array([self.value])

    class FakeForest:
        estimators_ = [FakeTree(v) for v in (10.0, 20.0, 30.0, 40.0, 50.0)]

    lo, hi = api_main._quantile_band(FakeForest(), None)
    assert lo < hi
    assert 10.0 <= lo <= 50.0
    assert 10.0 <= hi <= 50.0


def test_quantile_band_none_when_unsupported():
    class NoTrees:
        def predict(self, X):
            return [1.0]

    assert api_main._quantile_band(NoTrees(), None) is None


def test_districts_endpoint_lists_all(client, panel, monkeypatch):
    monkeypatch.setattr(api_main, "get_processed_data", lambda: panel)
    body = client.get("/api/districts").json()
    names = {d["name"] for d in body["districts"]}
    assert names == {"Dhaka", "Sylhet"}
