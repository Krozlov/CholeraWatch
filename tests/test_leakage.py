"""Guards against temporal leakage in splits, features and metrics."""

import numpy as np
import pandas as pd
import pytest

from src.features.build_features import build_feature_matrix
from src.models.evaluate import outbreak_metrics
from src.models.train import rolling_origin_splits, run_cv_pipeline, shift_target


def _weekly_panel(n_weeks: int = 160, districts=("a", "b"), seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2018-01-01", periods=n_weeks, freq="W-MON")
    rows = []
    for d in districts:
        for t in dates:
            rows.append({
                "district": d, "date": t, "year": t.year, "month": t.month,
                "week": int(t.isocalendar().week),
                "precipitation_mm": rng.gamma(2, 10), "temp_c": 25 + rng.normal(),
                "rh_pct": 80 + rng.normal(), "discharge_mean_m3s": 400 + rng.normal(0, 50),
                "awd_cases": int(rng.poisson(20)),
            })
    return pd.DataFrame(rows)


@pytest.mark.parametrize("lead", [1, 2, 4])
def test_training_labels_never_reach_test_window(lead):
    df = _weekly_panel()
    df = df.sort_values(["district", "date"])
    df["target_date"] = df.groupby("district")["date"].shift(-lead)
    df_lead = shift_target(df, "awd_cases", lead)
    splits = rolling_origin_splits(df_lead, min_train_weeks=52, gap_weeks=lead)
    assert splits
    for train, test in splits:
        assert train["target_date"].max() < test["date"].min()


def test_without_gap_labels_leak():
    """Documents the bug the gap fixes: gap=0 lets training labels into the test window."""
    lead = 4
    df = _weekly_panel().sort_values(["district", "date"])
    df["target_date"] = df.groupby("district")["date"].shift(-lead)
    df_lead = shift_target(df, "awd_cases", lead)
    train, test = rolling_origin_splits(df_lead, min_train_weeks=52, gap_weeks=0)[0]
    assert train["target_date"].max() >= test["date"].min()


def test_test_window_has_exact_length():
    df = _weekly_panel()
    for _, test in rolling_origin_splits(df, min_train_weeks=52, test_weeks=4, step_weeks=4):
        assert test["date"].nunique() == 4


def test_features_use_only_past_data():
    df = _weekly_panel()
    cutoff = df["date"].sort_values().unique()[100]
    base = build_feature_matrix(df.copy())

    changed = df.copy()
    future = changed["date"] > cutoff
    for col in ("precipitation_mm", "temp_c", "rh_pct", "discharge_mean_m3s", "awd_cases"):
        changed.loc[future, col] = changed.loc[future, col] * 50 + 1000
    after = build_feature_matrix(changed)

    key = ["district", "date"]
    a = base[base["date"] <= cutoff].sort_values(key).reset_index(drop=True)
    b = after[after["date"] <= cutoff].sort_values(key).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_outbreak_threshold_comes_from_training_data():
    y_train = np.arange(100)               # 90th pct = 89.1
    y_true = np.array([0, 0, 1000, 1000])  # eval-only threshold would be ~1000
    res = outbreak_metrics(y_true, y_true, y_train=y_train)
    assert res["threshold_source"] == "train"
    assert res["outbreak_threshold"] == pytest.approx(89.1)
    assert res["n_outbreaks"] == 2


def test_cv_pipeline_monthly_two_site_smoke():
    from src.pipeline.two_site import TARGET_COL, build_two_site_panel, generate_synthetic_two_site

    cases, climate = generate_synthetic_two_site(2010, 2016)
    feat = build_feature_matrix(build_two_site_panel(cases, climate, is_synthetic=True),
                                target_col=TARGET_COL, group_col="site",
                                rainfall_lags=[1, 2, 3], case_lags=[1, 2, 3, 12], rolling_window=3)
    res = run_cv_pipeline(
        feat, target_col=TARGET_COL, lead_weeks=[2], group_col="site",
        split_kwargs={"min_train_weeks": 36, "test_weeks": 3, "step_weeks": 12},
        model_params={"xgboost": {"n_estimators": 20}, "random_forest": {"n_estimators": 20}},
    )
    folds = res[2]["xgboost"]
    assert folds and all("test_mae" in f and f["threshold_source"] == "train" for f in folds)
