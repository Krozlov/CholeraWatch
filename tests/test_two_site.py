"""Two-site loader and NASA POWER parser."""

import pandas as pd
import pytest

from src.pipeline.ingest_climate_power import parse_power_json
from src.pipeline.two_site import build_two_site_panel, load_icddrb_monthly


def test_load_wide_with_month_names(tmp_path):
    p = tmp_path / "wide.csv"
    pd.DataFrame({"Year": [2000, 2000], "Month": ["Jan", "February"],
                  "Dhaka": [12, 30], "Matlab": [3, 4]}).to_csv(p, index=False)
    df = load_icddrb_monthly(p)
    assert len(df) == 4
    assert set(df["site"]) == {"dhaka", "matlab"}
    assert df.loc[(df.site == "dhaka") & (df.month == 2), "cholera_cases"].item() == 30


def test_load_long(tmp_path):
    p = tmp_path / "long.csv"
    pd.DataFrame({"site": ["Dhaka", "Matlab"], "year": [2001, 2001], "month": [5, 5],
                  "cases": [40, 7]}).to_csv(p, index=False)
    df = load_icddrb_monthly(p)
    assert df["date"].tolist() == [pd.Timestamp("2001-05-01")] * 2


@pytest.mark.parametrize("bad", [
    {"site": ["dhaka", "dhaka"], "year": [2000, 2000], "month": [1, 1], "cases": [1, 2]},   # duplicate
    {"site": ["dhaka"], "year": [2000], "month": [1], "cases": [-1]},                        # negative
    {"site": ["sylhet"], "year": [2000], "month": [1], "cases": [1]},                        # unknown site
    {"site": ["dhaka"], "year": [2000], "month": [13], "cases": [1]},                        # bad month
])
def test_load_rejects_bad_rows(tmp_path, bad):
    p = tmp_path / "bad.csv"
    pd.DataFrame(bad).to_csv(p, index=False)
    with pytest.raises(ValueError):
        load_icddrb_monthly(p)


def test_covid_flag_and_climate_merge(tmp_path):
    p = tmp_path / "c.csv"
    pd.DataFrame({"year": [2020, 2020], "month": [1, 5], "dhaka": [5, 1], "matlab": [2, 0]}).to_csv(p, index=False)
    clim = pd.DataFrame({"site": ["dhaka"], "year": [2020], "month": [1], "precipitation_mm": [10.0]})
    panel = build_two_site_panel(load_icddrb_monthly(p), clim)
    assert panel.loc[panel.month == 5, "covid_period"].eq(1).all()
    assert panel.loc[panel.month == 1, "covid_period"].eq(0).all()
    assert panel["precipitation_mm"].notna().sum() == 1


def test_parse_power_json_converts_and_drops_annual():
    payload = {"properties": {"parameter": {
        "PRECTOTCORR": {"200001": 1.0, "200002": 2.0, "200013": 9.9},
        "T2M": {"200001": 18.5, "200002": -999.0, "200013": 25.0},
        "RH2M": {"200001": 70.0, "200002": 72.0, "200013": 80.0},
    }}}
    df = parse_power_json(payload, "dhaka")
    assert len(df) == 2
    assert df.loc[0, "precipitation_mm"] == 31.0      # 1 mm/day × 31 days
    assert df.loc[1, "precipitation_mm"] == 58.0      # 2 × 29 (leap year 2000)
    assert pd.isna(df.loc[1, "temp_c"])


def test_index_lags_use_past_values_only():
    from src.pipeline.two_site import add_index_lags
    idx = pd.DataFrame({"year": [2000] * 12, "month": range(1, 13),
                        "nino34_anom": range(12), "dmi": range(100, 112)})
    lagged = add_index_lags(idx, lags=[1, 3])
    row = lagged[lagged.month == 5].iloc[0]
    assert row["nino34_anom_lag_1"] == 3 and row["nino34_anom_lag_3"] == 1
    assert row["dmi_lag_3"] == 101
    assert pd.isna(lagged.loc[lagged.month == 1, "dmi_lag_1"]).all()


def test_level_relative_target_returns_counts():
    from src.features.build_features import build_feature_matrix
    from src.models.train import run_cv_pipeline
    from src.pipeline.two_site import TARGET_COL, build_two_site_panel, generate_synthetic_two_site

    cases, climate = generate_synthetic_two_site(2010, 2016)
    feat = build_feature_matrix(build_two_site_panel(cases, climate, is_synthetic=True),
                                target_col=TARGET_COL, group_col="site", rolling_window=3)
    res = run_cv_pipeline(
        feat, target_col=TARGET_COL, lead_weeks=[1], group_col="site", level_col="level_12m",
        split_kwargs={"min_train_weeks": 36, "test_weeks": 3, "step_weeks": 12},
        model_params={"xgboost": {"objective": "reg:squarederror", "n_estimators": 20},
                      "random_forest": {"n_estimators": 20}},
    )
    for f in res[1]["xgboost"]:
        assert (f["predictions"] >= 0).all()
        assert f["test_mae"] < 3 * f["y_test"].mean()   # on the count scale, not log scale


def test_sarima_forecast_ignores_data_after_origin():
    import numpy as np
    from src.models.baseline import sarima_origin_forecasts

    rng = np.random.default_rng(1)
    dates = pd.date_range("2000-01-01", periods=96, freq="MS")
    s = pd.Series(rng.poisson(20 + 10 * np.sin(np.arange(96) * 2 * np.pi / 12)), index=dates)
    origin = dates[80]
    a = sarima_origin_forecasts(s, dates[72], [origin], lead=2)
    s2 = s.copy()
    s2[dates > origin] = 10_000            # future values must not matter
    b = sarima_origin_forecasts(s2, dates[72], [origin], lead=2)
    assert np.allclose(a, b)


def test_sarimax_exog_forecast_ignores_future_cases():
    import numpy as np
    from src.models.baseline import sarima_origin_forecasts

    rng = np.random.default_rng(2)
    dates = pd.date_range("2000-01-01", periods=96, freq="MS")
    rain = pd.Series(rng.gamma(2, 50, 96), index=dates)
    s = pd.Series(rng.poisson(20 + 0.05 * rain.shift(1).fillna(100)), index=dates)
    X = pd.DataFrame({"rain_l1": rain.shift(1)})     # lagged >= lead (1)
    origin = dates[80]
    a = sarima_origin_forecasts(s, dates[72], [origin], lead=1, exog=X)
    s2 = s.copy()
    s2[dates > origin] = 10_000
    b = sarima_origin_forecasts(s2, dates[72], [origin], lead=1, exog=X)
    assert np.allclose(a, b)
