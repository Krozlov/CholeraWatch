"""Live data: downloaders' parsers, the update step and the outlook (no network needed)."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.models import live_service as ls
from src.pipeline import update_live as ul

PSL_SAMPLE = """ 2021 2026
 2021  -1.00  -0.90  -0.80  -0.70  -0.60  -0.50  -0.40  -0.30  -0.20  -0.10   0.00   0.10
 2026   0.60   0.70   0.80   0.90 -99.99 -99.99 -99.99 -99.99 -99.99 -99.99 -99.99 -99.99
  -99.99
  Nino 3.4 anomaly from HadISST1.1, 1981-2010 climatology
"""


def _power_payload(days):
    return {"properties": {"parameter": {
        "PRECTOTCORR": {d: 2.0 for d in days}, "T2M": {d: 25.0 for d in days}, "RH2M": {d: 80.0 for d in days}}}}


def test_parse_psl_skips_missing_and_notes():
    df = ul.parse_psl_monthly(PSL_SAMPLE, "nino34_anom")
    assert len(df) == 12 + 4
    assert df.iloc[-1].tolist() == [2026, 4, 0.9]


def test_power_daily_to_monthly_totals_and_completeness():
    days = [f"202601{d:02d}" for d in range(1, 32)] + [f"202602{d:02d}" for d in range(1, 11)]
    m = ul.power_daily_to_monthly(_power_payload(days))
    jan, feb = m.iloc[0], m.iloc[1]
    assert jan.precipitation_mm == 62.0 and jan.temp_c == 25.0 and bool(jan.complete)
    assert feb.days == 10 and not bool(feb.complete)


def test_power_fill_values_are_missing():
    p = _power_payload(["20260101", "20260102"])
    p["properties"]["parameter"]["T2M"]["20260102"] = -999.0
    m = ul.power_daily_to_monthly(p)
    assert m.iloc[0].temp_c == 25.0


def test_update_writes_files_and_keeps_old_on_failure(tmp_path):
    days = [f"202601{d:02d}" for d in range(1, 32)]
    meta = ul.update(tmp_path, today=date(2026, 2, 1),
                     power_fetch=lambda *a, **k: _power_payload(days), text_fetch=lambda url: PSL_SAMPLE)
    assert meta["sources"]["nasa_power"]["ok"] and meta["sources"]["noaa_psl"]["ok"]
    assert (tmp_path / "climate_monthly.csv").exists() and (tmp_path / "climate_indices.csv").exists()

    def broken(*a, **k):
        raise ConnectionError("offline")
    meta2 = ul.update(tmp_path, today=date(2026, 2, 1), power_fetch=broken, text_fetch=broken)
    assert not meta2["sources"]["nasa_power"]["ok"]
    assert (tmp_path / "climate_monthly.csv").exists()          # previous file kept


def test_season_levels_rank_months():
    idx = pd.date_range("2011-01-01", "2021-12-01", freq="MS")
    s = pd.Series([10 + 30 * (d.month in (4, 5, 10)) for d in idx], index=idx, dtype=float)
    lv = ls.season_levels(s)
    assert {m for m in lv if lv[m]["level"] == "peak"} == {4, 5, 10}
    assert sum(v["level"] == "low" for v in lv.values()) == 3


def test_next_months_wraps_year():
    assert ls.next_months(date(2026, 11, 15), 3) == [(2026, 12), (2027, 1), (2027, 2)]


def test_states():
    assert ls.enso_state(0.7) == "El Niño" and ls.enso_state(-0.6) == "La Niña" and ls.enso_state(0.1) == "Neutral"
    assert ls.iod_state(0.5) == "Positive" and ls.iod_state(None) is None


def test_climate_conditions_against_normals():
    normals = pd.DataFrame({"site": "combined", "year": [2000, 2001], "month": [1, 1],
                            "precipitation_mm": [10.0, 30.0], "temp_c": [18.0, 20.0], "rh_pct": [70, 70]})
    live = pd.DataFrame({"year": [2026, 2026], "month": [1, 2], "precipitation_mm": [40.0, 5.0],
                         "temp_c": [21.0, 22.0], "rh_pct": [75, 70], "days": [31, 5], "complete": [True, False]})
    c = ls.climate_conditions(live, normals)
    assert c["month"] == "2026-01"                     # the incomplete month is not reported
    assert c["rainfall_pct_of_normal"] == 200 and c["temp_anomaly_c"] == 2.0


def test_river_conditions():
    rows = [{"station": "X", "year": y, "month": 7, "discharge_m3s": 100.0} for y in range(2000, 2022)]
    rows.append({"station": "X", "year": 2026, "month": 7, "discharge_m3s": 150.0})
    r = ls.river_conditions(pd.DataFrame(rows))
    assert r["X"]["pct_of_normal"] == 150


def test_outlook_on_real_series_and_live_files(tmp_path, monkeypatch):
    pytest.importorskip("statsmodels")
    from src.models import monthly_service as ms
    try:
        ms._key()
    except ms.MonthlyDataMissing:
        pytest.skip("real data not present")
    (tmp_path / "climate_indices.csv").write_text("year,month,nino34_anom,dmi\n2026,10,-0.7,0.1\n")
    (tmp_path / "meta.json").write_text(json.dumps({"updated_utc": "2026-12-01T00:00Z"}))
    monkeypatch.setattr(ls, "LIVE_DIR", tmp_path)
    o = ls.outlook(3, today=date(2026, 12, 11))
    assert [r["month"] for r in o["outlook"]] == ["2027-01", "2027-02", "2027-03"]
    assert len(o["seasonal_cycle"]) == 12
    assert o["conditions"]["indices"]["nino34_anom"]["state"] == "La Niña"
    assert o["conditions"]["climate"] is None and o["conditions"]["river"] is None
    assert "2021" in o["basis"]


def test_glofas_monthly_from_dataset():
    xr = pytest.importorskip("xarray")
    from src.pipeline import ingest_glofas as ig
    t = pd.date_range("2026-01-01", "2026-02-28", freq="D")
    lat, lon = np.array([25.15, 24.05]), np.array([89.0, 89.7])
    data = np.ones((len(t), 2, 2)) * 1000.0
    data[t.month == 2] = 2000.0
    ds = xr.Dataset({"dis24": (("valid_time", "latitude", "longitude"), data)},
                    coords={"valid_time": t, "latitude": lat, "longitude": lon})
    m = ig.monthly_from_dataset(ds)
    assert set(m.station) == set(ig.STATIONS) and len(m) == 4
    assert m[m.month == 2].discharge_m3s.eq(2000.0).all()


def test_glofas_requires_key(monkeypatch):
    from src.pipeline import ingest_glofas as ig
    monkeypatch.setattr(ig, "CDS_API_KEY", "")
    with pytest.raises(SystemExit):
        ig.ingest(2026, 2026)


def test_glofas_request_uses_current_catalogue_names():
    from src.pipeline.ingest_glofas import request_for_year
    r = request_for_year(2000, "consolidated")
    assert r["variable"] == ["average_river_discharge_in_the_last_24_hours"]
    assert r["year"] == ["2000"] and len(r["month"]) == 12 and len(r["day"]) == 31
    assert not any(k in r for k in ("hyear", "hmonth", "hday"))
    assert r["timespan"] == ["time_mean"] and "timespan" not in request_for_year(2000, "consolidated", with_timespan=False)
