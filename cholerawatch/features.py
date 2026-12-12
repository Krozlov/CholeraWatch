# Leak-free feature construction for direct h-week-ahead forecasting.
import numpy as np
import pandas as pd

AR_COLS = ["y0", "y1", "y2", "y3", "ma4", "ma8", "ma13", "max4", "ewm2", "level52", "trend4_13",
           "sn1", "sn3", "sn2y", "clim_woy"]
CAL_COLS = ["woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid"]
WEATHER_COLS = ["temp_mean", "temp_max", "temp_min", "humidity", "pressure", "rain",
                "rain_l1", "rain_l2", "rain_l3", "rain4", "rain8", "rain13",
                "temp_l1", "temp_l2", "temp_l3", "temp_ma4", "hum_l1", "hum_ma4"]
HYDRO_COLS = ["q_brahmaputra", "q_ganges", "q_meghna", "q_total", "q_total_ma4",
              "q_total_chg4", "q_brahmaputra_ma4", "q_ganges_ma4", "q_meghna_ma4"]
LARGE_COLS = ["nino34_l2", "nino34_l4", "nino34_l6", "oni_l3", "dmi_l2", "dmi_l4", "dmi_l6"]
SERO_COLS = ["ogawa_share_prev", "ogawa_change_prev", "o139_share_prev"]

FEATURE_GROUPS = {
    "AR": AR_COLS + CAL_COLS,
    "AR+weather": AR_COLS + CAL_COLS + WEATHER_COLS,
    "AR+hydro": AR_COLS + CAL_COLS + HYDRO_COLS,
    "FULL": AR_COLS + CAL_COLS + WEATHER_COLS + HYDRO_COLS + LARGE_COLS + SERO_COLS,
}


def _woy(dates):
    return dates.dt.isocalendar().week.astype(int).clip(upper=52).to_numpy()


def _expanding_week_climatology(y, origin_dates, target_dates):
    # Mean of past cases in the same week-of-year (+-1 week) as the target, from earlier years only.
    woy = _woy(pd.Series(origin_dates))
    twoy = _woy(pd.Series(target_dates))
    od = np.asarray(origin_dates, dtype="datetime64[D]")
    td = np.asarray(target_dates, dtype="datetime64[D]")
    out = np.full(len(y), np.nan)
    for i in range(len(y)):
        d = np.abs(woy[: i + 1] - twoy[i])
        d = np.minimum(d, 52 - d)
        mask = (d <= 1) & (od[: i + 1] <= td[i] - np.timedelta64(300, "D"))
        if mask.any():
            out[i] = y[: i + 1][mask].mean()
    return out


def make_features(base: pd.DataFrame, h: int) -> pd.DataFrame:
    # base: one row per week (sorted, consecutive) with cases and covariates.
    b = base.sort_values("week_start").reset_index(drop=True)
    y = b["cases"].astype(float)
    f = pd.DataFrame({"origin": b["week_start"]})
    f["target_date"] = f["origin"] + pd.to_timedelta(7 * h, unit="D")
    f["y"] = y.shift(-h)                      # TARGET (future). Never used as a feature.

    # --- autoregressive (past cases only) ---
    for k in range(4):
        f[f"y{k}"] = y.shift(k)
    f["ma4"] = y.rolling(4, min_periods=4).mean()
    f["ma8"] = y.rolling(8, min_periods=8).mean()
    f["ma13"] = y.rolling(13, min_periods=13).mean()
    f["max4"] = y.rolling(4, min_periods=4).max()
    f["ewm2"] = y.ewm(halflife=2, adjust=False).mean()
    f["level52"] = y.rolling(52, min_periods=26).mean()
    f["trend4_13"] = f["ma4"] - f["ma13"]
    # same week one year before the TARGET -> index i+h-52 (always <= i because h <= 52)
    assert h <= 52
    f["sn1"] = y.shift(52 - h)
    f["sn3"] = y.rolling(3, center=False).mean().shift(52 - h - 1)   # mean of weeks T-53..T-51
    f["sn2y"] = y.shift(104 - h)
    f["clim_woy"] = _expanding_week_climatology(y.to_numpy(), b["week_start"], f["target_date"])

    # --- calendar of the target week (deterministic, known in advance) ---
    doy = f["target_date"].dt.dayofyear.to_numpy()
    for k in (1, 2):
        f[f"woy_s{k}"] = np.sin(2 * np.pi * k * doy / 365.25)
        f[f"woy_c{k}"] = np.cos(2 * np.pi * k * doy / 365.25)
    f["covid"] = f["target_date"].between(pd.Timestamp("2020-04-01"), pd.Timestamp("2021-12-31")).astype(int)

    # --- local weather observed up to the origin ---
    for c in ("temp_mean", "temp_max", "temp_min", "humidity", "pressure", "rain"):
        f[c] = b[c]
    for k in (1, 2, 3):
        f[f"rain_l{k}"] = b["rain"].shift(k)
        f[f"temp_l{k}"] = b["temp_mean"].shift(k)
    f["rain4"] = b["rain"].rolling(4, min_periods=4).sum()
    f["rain8"] = b["rain"].rolling(8, min_periods=8).sum()
    f["rain13"] = b["rain"].rolling(13, min_periods=13).sum()
    f["temp_ma4"] = b["temp_mean"].rolling(4, min_periods=4).mean()
    f["hum_l1"] = b["humidity"].shift(1)
    f["hum_ma4"] = b["humidity"].rolling(4, min_periods=4).mean()

    # --- river discharge (GloFAS) observed up to the origin ---
    for r in ("brahmaputra", "ganges", "meghna"):
        f[f"q_{r}"] = b[f"q_{r}"]
        f[f"q_{r}_ma4"] = b[f"q_{r}"].rolling(4, min_periods=4).mean()
    qt = b[["q_brahmaputra", "q_ganges", "q_meghna"]].sum(axis=1, min_count=3)
    f["q_total"] = qt
    f["q_total_ma4"] = qt.rolling(4, min_periods=4).mean()
    f["q_total_chg4"] = np.log(qt) - np.log(qt.shift(4))

    # --- large-scale climate (already lagged by publication delay in build_base) ---
    for c in LARGE_COLS + SERO_COLS:
        f[c] = b[c]
    return f


def assert_no_future_leak(base: pd.DataFrame, h: int, cut: int = 900) -> None:
    # Scramble every value after row `cut`; features at rows <= cut must not change.
    import warnings
    warnings.filterwarnings("ignore", category=RuntimeWarning)   # log of scrambled negatives
    f1 = make_features(base, h)
    b2 = base.copy()
    rng = np.random.default_rng(0)
    num = b2.select_dtypes("number").columns
    b2[num] = b2[num].astype(float)
    b2.loc[cut + 1:, num] = rng.normal(size=(len(b2) - cut - 1, len(num))) * 1e3
    f2 = make_features(b2, h)
    cols = FEATURE_GROUPS["FULL"]
    a, c = f1.loc[:cut, cols].to_numpy(), f2.loc[:cut, cols].to_numpy()
    same = np.isclose(a, c, equal_nan=True)
    if not same.all():
        bad = [cols[j] for j in np.where(~same.all(axis=0))[0]]
        raise AssertionError(f"h={h}: features change when the future changes: {bad}")
