"""Train/test accuracy script: metric definitions and the time split."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import train_test_metrics as tt  # noqa: E402


def test_regression_metrics_known_values():
    m = tt.regression_metrics(pd.Series([10, 20, 30]), pd.Series([12, 18, 30]))
    assert m["mae"] == pytest.approx(4 / 3)
    assert m["rmse"] == pytest.approx(np.sqrt(8 / 3))
    assert m["r2"] == pytest.approx(1 - 8 / 200)
    assert m["mean_bias"] == pytest.approx(0.0)


def test_outbreak_metrics_compares_with_always_no():
    o = tt.outbreak_metrics(pd.Series([1, 1, 100, 1]), pd.Series([1, 1, 1, 1]), threshold=50)
    assert o["accuracy"] == o["always_no_accuracy"] == 0.75
    assert o["recall"] == 0.0 and np.isnan(o["precision"])


def test_split_by_time_and_test_ignores_future():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2000-01-01", periods=96, freq="MS")
    season = 20 + 15 * np.sin(2 * np.pi * idx.month / 12)
    s = pd.Series(rng.poisson(season), index=idx).astype(float)
    fit_end = pd.Timestamp("2005-12-01")
    df = tt.train_test_predictions(s, fit_end)
    assert (df.loc[df.index <= fit_end, "split"] == "train").all()
    assert (df.loc[df.index > fit_end, "split"] == "test").all()
    assert df["sarima"].notna().all()
    # Changing the last month must not change any earlier forecast.
    s2 = s.copy()
    s2.iloc[-1] = 999
    df2 = tt.train_test_predictions(s2, fit_end)
    pd.testing.assert_series_equal(df["sarima"].iloc[:-1], df2["sarima"].iloc[:-1])
