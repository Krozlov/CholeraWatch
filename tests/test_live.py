# Live Outlook page: seasonal levels, condition summaries and the updater, all without internet access.
from datetime import date

import numpy as np
import pandas as pd
import pytest

import config as C
from cholerawatch import live


def test_season_levels_rank_months_into_four_bands():
    idx = pd.date_range("2011-01-01", "2023-12-01", freq="MS")
    s = pd.Series([float(d.month) for d in idx], index=idx)
    lv = live.season_levels(s)
    assert [lv[m]["level"] for m in (12, 11, 10)] == ["peak"] * 3
    assert [lv[m]["level"] for m in (1, 2, 3)] == ["low"] * 3
    assert lv[12]["rank"] == 1 and lv[1]["rank"] == 12


def test_next_months_wraps_the_year():
    assert live.next_months(date(2026, 11, 20), 3) == [(2026, 12), (2027, 1), (2027, 2)]


def test_enso_and_iod_states():
    assert live.enso_state(0.7) == "El Niño" and live.enso_state(-0.6) == "La Niña" and live.enso_state(0.1) == "Neutral"
    assert live.iod_state(0.5) == "Positive" and live.iod_state(None) is None


def test_climate_conditions_compare_latest_month_with_its_normal():
    rows = [{"year": y, "month": m, "precipitation_mm": 100.0, "temp_c": 25.0, "rh_pct": 70.0, "complete": True}
            for y in range(1997, 2024) for m in range(1, 13)]
    rows.append({"year": 2026, "month": 11, "precipitation_mm": 150.0, "temp_c": 26.0, "rh_pct": 60.0, "complete": True})
    rows.append({"year": 2026, "month": 12, "precipitation_mm": 5.0, "temp_c": 20.0, "rh_pct": 60.0, "complete": False})
    c = live.climate_conditions(pd.DataFrame(rows))
    assert c["month"] == "2026-11" and c["rainfall_pct_of_normal"] == 150 and c["temp_anomaly_c"] == 1.0
    assert len(c["last_12_months"]) == 12


def test_river_conditions_use_the_same_month_normal():
    rows = [{"station": "Ganges", "year": y, "month": 8, "discharge_m3s": 1000.0} for y in range(1997, 2024)]
    rows.append({"station": "Ganges", "year": 2026, "month": 8, "discharge_m3s": 1500.0})
    r = live.river_conditions(pd.DataFrame(rows))["Ganges"]
    assert r["normal_m3s"] == 1000 and r["pct_of_normal"] == 150


def test_parsers_read_the_source_formats():
    text = "1950 2026\n2025 0.1 0.2 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0 1.1 -99.99\n  -99.99\nnotes"
    p = live.parse_psl_monthly(text, "nino34_anom")
    assert len(p) == 11 and p.nino34_anom.iloc[-1] == 1.1
    power = {"properties": {"parameter": {"PRECTOTCORR": {"20260101": 2.0, "20260102": 3.0},
                                          "T2M": {"20260101": 20.0, "20260102": 22.0},
                                          "RH2M": {"20260101": 70.0, "20260102": -999.0}}}}
    m = live.power_daily_to_monthly(power)
    assert m.precipitation_mm.iat[0] == 5.0 and m.temp_c.iat[0] == 21.0 and not m.complete.iat[0]
    flood = {"daily": {"time": ["2026-01-01", "2026-01-02", "2026-02-01"], "river_discharge": [10.0, 20.0, None]}}
    f = live.flood_daily_to_monthly(flood, "Meghna")
    assert list(f.discharge_m3s) == [15.0] and f.station.iat[0] == "Meghna"


class _Resp:
    def __init__(self, payload=None, text=""):
        self._p, self.text = payload, text

    def json(self):
        return self._p


def _fake_get(url, params=None, timeout=180):
    if "power" in url:
        return _Resp({"properties": {"parameter": {"PRECTOTCORR": {"20260101": 2.0}, "T2M": {"20260101": 20.0},
                                                   "RH2M": {"20260101": 70.0}}}})
    if "flood" in url:
        return _Resp({"daily": {"time": ["2026-01-01"], "river_discharge": [100.0]}})
    return _Resp(text="2026 0.1 0.2 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0 1.1 1.2")


def test_update_writes_all_live_files(tmp_path):
    meta = live.update(tmp_path, today=date(2026, 12, 12), get=_fake_get)
    assert all(s["ok"] for s in meta["sources"].values())
    for f in ("climate_monthly.csv", "climate_indices.csv", "river_discharge_monthly.csv", "meta.json"):
        assert (tmp_path / f).exists()
    assert set(pd.read_csv(tmp_path / "river_discharge_monthly.csv").station) == set(C.RIVER_CELLS)


def test_update_keeps_going_when_a_source_fails(tmp_path):
    def broken(url, params=None, timeout=180):
        if "power" in url:
            raise ConnectionError("offline")
        return _fake_get(url, params, timeout)
    meta = live.update(tmp_path, today=date(2026, 12, 12), get=broken)
    assert not meta["sources"]["nasa_power"]["ok"] and meta["sources"]["noaa_psl"]["ok"]


@pytest.mark.skipif(not C.RAW_WEEKLY.exists(), reason="weekly data not present")
def test_outlook_uses_the_weekly_series():
    o = live.outlook(3, today=date(2026, 12, 12))
    assert [r["month"] for r in o["outlook"]] == ["2027-01", "2027-02", "2027-03"]
    assert o["cases_end"] == "2024-07" and "2011-2023" in o["basis"]
    assert sum(r["level"] == "peak" for r in o["seasonal_cycle"]) == 3
    assert np.isfinite([r["typical_cases"] for r in o["seasonal_cycle"]]).all()
