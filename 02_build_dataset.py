# Step 2 - merge all cleaned sources into one weekly table and build leak-free feature tables.
import pandas as pd

import config as C
from cholerawatch.features import make_features, assert_no_future_leak, FEATURE_GROUPS


def build_base():
    wk = pd.read_csv(C.INTERIM / "cholera_weather_weekly.csv", parse_dates=["week_start"])
    q = pd.read_csv(C.INTERIM / "river_discharge_weekly.csv", parse_dates=["week_start"])
    idx = pd.read_csv(C.INTERIM / "climate_indices_monthly.csv", parse_dates=["month"])
    se = pd.read_csv(C.INTERIM / "serotype_yearly.csv")

    base = wk.merge(q.drop(columns="n_days"), on="week_start", how="left")

    # monthly indices with publication lag
    month = base["week_start"].dt.to_period("M")
    idx_p = idx.assign(p=idx["month"].dt.to_period("M")).set_index("p")
    for col, lags in (("nino34", (2, 4, 6)), ("dmi", (2, 4, 6)), ("oni", (3,))):
        for L in lags:
            base[f"{col}_l{L}"] = (month - L).map(idx_p[col]).astype(float).to_numpy()

    # serotype of the previous calendar year
    s = se.set_index("year")
    yr = base["week_start"].dt.year
    base["ogawa_share_prev"] = (yr - 1).map(s["ogawa_share"])
    base["ogawa_change_prev"] = (yr - 1).map(s["ogawa_share"]) - (yr - 2).map(s["ogawa_share"])
    base["o139_share_prev"] = (yr - 1).map(s["o139_share"])
    return base


if __name__ == "__main__":
    base = build_base()
    base.to_csv(C.PROCESSED / "weekly_base.csv", index=False)
    print(f"weekly_base.csv: {base.shape[0]} weeks x {base.shape[1]} columns")
    for h in C.HORIZONS:
        assert_no_future_leak(base, h)
        f = make_features(base, h)
        f.to_csv(C.PROCESSED / f"features_h{h}.csv", index=False)
        usable = f.dropna(subset=["y"])
        print(f"features_h{h}.csv: {len(usable)} usable rows, {len(FEATURE_GROUPS['FULL'])} features "
              f"-> leakage check passed")
    print("\nMissing share per FULL feature (first 2 years have no history; GloFAS starts 1997):")
    f = make_features(base, 1)
    miss = f[FEATURE_GROUPS["FULL"]].isna().mean().sort_values(ascending=False)
    print(miss[miss > 0].round(3).to_string())
