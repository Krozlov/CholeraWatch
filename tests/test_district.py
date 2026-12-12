# District map endpoint (BBS-derived yearly counts, 2017-2020).

import pandas as pd
import pytest

from fastapi.testclient import TestClient

from app.api import main as api_main
from cholerawatch import district as ds


@pytest.fixture()
def client():
    return TestClient(api_main.app)


def test_name_aliases_join_the_boundary_spellings():
    assert ds.canonical("Gopalgonj") == "gopalganj"
    assert ds.canonical("Netrokona") == "netrakona"
    assert ds.canonical("Barisal") == "barishal"


def test_districts_returns_all_rows_with_rates_and_climate(client):
    body = client.get("/api/district-annual?year=2017")
    if body.status_code == 503:
        pytest.skip("district data files not present")
    data = body.json()
    assert data["year"] == 2017
    assert data["count"] == 64
    assert data["total_cases"] > 0
    first = data["districts"][0]
    for key in ("district", "cases", "rate_per_100k", "risk"):
        assert key in first
    assert first["risk"] in {"moderate", "high", "very_high"}


def test_missing_files_are_503_not_fake_numbers(client, monkeypatch):
    monkeypatch.setattr(ds, "HealthPath", ds.HealthPath.with_name("__missing__.csv"))
    res = client.get("/api/district-annual")
    assert res.status_code == 503
    assert "District data not available" in res.json()["detail"]


def test_bad_year_falls_back_to_latest(client):
    body = client.get("/api/district-annual?year=1900")
    if body.status_code == 503:
        pytest.skip("district data files not present")
    assert body.json()["year"] in body.json()["years_available"]
