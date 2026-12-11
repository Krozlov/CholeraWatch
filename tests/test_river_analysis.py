"""River-flow analysis: anomaly construction and an end-to-end run on synthetic river data."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
CASES = ROOT / "data/raw/icddrb_monthly_cholera.csv"


def _synthetic_river(years=range(2000, 2022), seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for st, base in (("Brahmaputra at Bahadurabad", 9000), ("Ganges at Hardinge Bridge", 4000)):
        for y in years:
            for m in range(1, 13):
                season = 1 + 2.5 * np.exp(-((m - 8) ** 2) / 4)
                rows.append({"station": st, "year": y, "month": m,
                             "discharge_m3s": base * season * np.exp(rng.normal(0, 0.2))})
    return pd.DataFrame(rows)


def test_anomaly_removes_the_seasonal_cycle():
    from analyze_river import river_anomalies
    w = river_anomalies(_synthetic_river())
    assert {"brahmaputra_flow", "brahmaputra_anom", "ganges_flow", "ganges_anom"} <= set(w.columns)
    by_month = w.groupby("month")["brahmaputra_anom"].mean()
    assert np.allclose(by_month, 0, atol=1e-9)
    assert w["brahmaputra_flow"].groupby(w["month"]).mean().idxmax() == 8


@pytest.mark.skipif(not CASES.exists(), reason="icddr,b data not present")
def test_missing_years_are_reported(tmp_path):
    from analyze_river import build_panel
    p = tmp_path / "river.csv"
    _synthetic_river(range(2010, 2022)).to_csv(p, index=False)
    with pytest.raises(SystemExit, match="River data missing"):
        build_panel(CASES, p)


@pytest.mark.skipif(not CASES.exists(), reason="icddr,b data not present")
def test_part_b_runs_on_synthetic_river(tmp_path):
    from analyze_river import build_panel, part_b
    p = tmp_path / "river.csv"
    _synthetic_river().to_csv(p, index=False)
    panel = build_panel(CASES, p)
    b = part_b(panel, lags=range(0, 2))
    assert len(b) == 4 and set(b.station) == {"brahmaputra", "ganges"}
    assert (b.ci_low <= b.rate_ratio_per_sd).all() and (b.rate_ratio_per_sd <= b.ci_high).all()
    assert b.p_bh.between(0, 1).all()
