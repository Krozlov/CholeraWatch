# Leakage guards for the weekly model (skipped when data/processed has not been built by steps 01-02).
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from cholerawatch.features import FEATURE_GROUPS, make_features, assert_no_future_leak  # noqa: E402
from cholerawatch.backtest import split, outbreak_threshold  # noqa: E402
from cholerawatch.models import ArimaFourier  # noqa: E402

BASE_PATH = C.PROCESSED / "weekly_base.csv"
pytestmark = pytest.mark.skipif(not BASE_PATH.exists(), reason="weekly data not built (run python run_all.py)")


def _base():
    return pd.read_csv(BASE_PATH, parse_dates=["week_start"])


def test_features_use_only_past_data():
    base = _base()
    for h in C.HORIZONS:
        assert_no_future_leak(base, h, cut=900)
        assert_no_future_leak(base, h, cut=1300)


def test_training_targets_never_reach_test_window():
    base = _base()
    for h in C.HORIZONS:
        tr, te = split(make_features(base, h), pd.Timestamp("2019-01-01"))
        assert tr["target_date"].max() < te["target_date"].min()
        assert (te["origin"].min() + pd.Timedelta(weeks=h)) >= tr["target_date"].max()


def test_target_is_not_a_feature():
    for cols in FEATURE_GROUPS.values():
        assert "y" not in cols and "target_date" not in cols


def test_outbreak_threshold_comes_from_past_years_only():
    base = _base()
    b2 = base.copy()
    b2.loc[b2.week_start.dt.year >= 2019, "cases"] = 10_000
    assert outbreak_threshold(base, 2019) == outbreak_threshold(b2, 2019)


def test_arima_forecast_unchanged_by_future_data():
    base = _base()
    a = ArimaFourier().fit_series(base, pd.Timestamp("2015-12-31"))
    i = 1100
    f1 = a.forecast_origins(base, 4).iloc[i]
    b2 = base.copy()
    b2.loc[i + 1:, "cases"] = 999
    assert np.isclose(f1, a.forecast_origins(b2, 4).iloc[i])


if __name__ == "__main__":
    if not BASE_PATH.exists():
        sys.exit(f"{BASE_PATH} not found: run 01_preprocess.py and 02_build_dataset.py first.")
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
