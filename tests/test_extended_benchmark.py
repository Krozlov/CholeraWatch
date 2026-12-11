"""Extended benchmark: probabilistic scores, fold construction and no use of future data."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import benchmark_extended as bx  # noqa: E402
from src.models import extended as ex  # noqa: E402


def _series(n=96, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2000-01-01", periods=n, freq="MS")
    return pd.Series(rng.poisson(20 + 12 * np.sin(2 * np.pi * idx.month / 12)), index=idx).astype(float)


def test_crps_matches_definition_and_point_mass():
    rng = np.random.default_rng(1)
    x = rng.normal(5, 2, 400)
    brute = np.mean(np.abs(x - 6)) - 0.5 * np.mean(np.abs(x[:, None] - x[None, :]))
    assert ex.crps_ensemble(x, 6) == pytest.approx(brute, rel=1e-9)
    assert ex.crps_ensemble(np.full(50, 3.0), 7.0) == pytest.approx(4.0)   # point forecast → absolute error


def test_winkler_and_coverage():
    assert ex.winkler_score(10, 20, 15) == 10
    assert ex.winkler_score(10, 20, 5) == 10 + 2 / 0.2 * 5
    s = ex.prob_scores(ex.Forecast(10.0, np.log1p(10.0), 0.3), 10.0)
    assert s["covered_80"] == 1.0 and s["width_80"] > 0
    assert ex.prob_scores(ex.Forecast(10.0), 10.0) == {}   # point-only models get no interval scores


def test_folds_match_main_experiment_counts():
    """264 months, 60-month minimum, 3-month windows, gap = lead → 67/66/66 folds as in run_two_site."""
    s = pd.Series(1.0, index=pd.date_range("2000-01-01", periods=264, freq="MS"))
    counts = {lead: sum(1 for _ in bx.folds_for_lead(s, lead)) for lead in (1, 2, 3)}
    assert counts == {1: 67, 2: 66, 3: 66}


def test_fold_origins_come_after_training_labels():
    s = _series()
    for lead in (1, 3):
        for _, fit_end, origins in bx.folds_for_lead(s, lead):
            last_label = fit_end + pd.DateOffset(months=lead)
            assert all(o > last_label - pd.DateOffset(months=1) for o in origins)
            assert min(origins) > fit_end


@pytest.mark.parametrize("model", ["seasonal_naive", "sarima", "ets"])
def test_forecasts_ignore_data_after_origin(model):
    s = _series()
    origin, lead, fit_end = s.index[70], 2, s.index[66]
    s2 = s.copy()
    s2.iloc[71:] = 9999.0
    if model == "sarima":
        a, b = ex.SarimaFold(s, fit_end)(origin, lead), ex.SarimaFold(s2, fit_end)(origin, lead)
    elif model == "ets":
        a, b = ex.ets(s, origin, lead), ex.ets(s2, origin, lead)
    else:
        a, b = ex.seasonal_naive(s, origin, lead, fit_end), ex.seasonal_naive(s2, origin, lead, fit_end)
    assert a.mean == pytest.approx(b.mean) and a.sd == pytest.approx(b.sd)


def test_lstm_ignores_data_after_origin():
    pytest.importorskip("torch")
    s = _series()
    origin, lead, fit_end = s.index[70], 1, s.index[66]
    s2 = s.copy()
    s2.iloc[71:] = 9999.0
    a = ex.LstmFold(s, fit_end, lead, epochs=30)(origin)
    b = ex.LstmFold(s2, fit_end, lead, epochs=30)(origin)
    assert a.mean == pytest.approx(b.mean, rel=1e-5)
