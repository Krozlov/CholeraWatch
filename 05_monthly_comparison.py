# Step 5 - weekly vs monthly modelling for next month's total.
import json
import warnings
import numpy as np
import pandas as pd

import config as C
from cholerawatch.backtest import split
from cholerawatch.features import make_features
from cholerawatch.metrics import point_metrics, diebold_mariano
from cholerawatch.models import PoissonGLM, GBM, ArimaFourier

from statsmodels.tsa.statespace.sarimax import SARIMAX
warnings.filterwarnings("ignore")   # after the statsmodels import, which sets its own warning filter

OUT = C.RESULTS / "monthly_comparison"
OUT.mkdir(parents=True, exist_ok=True)
TEST_YEARS = range(2001, 2025)

base = pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])
base["month"] = base["week_start"].dt.to_period("M")
base["week_end"] = base["week_start"] + pd.Timedelta(days=6)
monthly = base.groupby("month")["cases"].sum()
months = monthly.index
# drop the final month if its last week is missing (partial month)
if base["week_start"].max() + pd.Timedelta(days=7) <= months[-1].end_time:
    monthly = monthly.iloc[:-1]; months = monthly.index

# origin for each target month m+1 = last week ending inside month m
origin_of = {}
for m in months[1:]:
    prev = m - 1
    cand = base[base["week_end"] <= prev.end_time]
    origin_of[m] = cand["week_start"].max()

# ----- A) monthly approach: seasonal SARIMA
def sarima_monthly_forecasts(year):
    # Fit on months < year, then one-step-ahead forecasts for every month of `year`.
    tr = np.log1p(monthly[monthly.index < pd.Period(f"{year}-01", "M")].to_numpy(float))
    full = np.log1p(monthly[monthly.index <= pd.Period(f"{year}-12", "M")].to_numpy(float))
    res = SARIMAX(tr, order=(1, 0, 1), seasonal_order=(1, 0, 1, 12), trend="c").fit(disp=False)
    r = res.apply(full)
    pr = r.get_prediction()
    mean = np.expm1(pr.predicted_mean + pr.var_pred_mean / 2)
    idx = monthly.index[: len(full)]
    return pd.Series(mean, index=idx)[[p.year == year for p in idx]]

# ----- B) new approach: weekly models summed to months
H_MAX = 6
feats = {h: make_features(base.drop(columns=["month", "week_end"]), h) for h in range(1, H_MAX + 1)}


def weekly_to_monthly(year):
    out = {}
    trained = {}
    for h in range(1, H_MAX + 1):
        tr, _ = split(feats[h], pd.Timestamp(year, 1, 1))
        arima = ArimaFourier().fit_series(base, tr["target_date"].max()) if h == 1 else trained[1][2]
        trained[h] = (PoissonGLM().fit(tr), GBM("FULL").fit(tr), arima)
    fc_arima = {h: trained[h][2].forecast_origins(base, h) for h in trained}
    for m in [p for p in months if p.year == year]:
        o = origin_of[m]
        weeks = base.loc[base["month"] == m, "week_start"]
        total = 0.0
        for wk in weeks:
            h = int(round((wk - o).days / 7))
            row = feats[h][feats[h]["origin"] == o]
            glm, gbm, _ = trained[h]
            total += float(np.mean([glm.predict(row)[0], gbm.predict(row)[0], fc_arima[h].loc[o]]))
        out[m] = total
    return pd.Series(out)


rows = []
for Y in TEST_YEARS:
    s = sarima_monthly_forecasts(Y)
    w = weekly_to_monthly(Y)
    for m in w.index:
        rows.append({"month": str(m), "year": Y, "observed": monthly[m],
                     "monthly_SARIMA": s.get(m, np.nan), "weekly_ensemble_summed": w[m],
                     "seasonal_naive": monthly.get(m - 12, np.nan), "persistence": monthly.get(m - 1, np.nan)})
    print(f"{Y} done")
df = pd.DataFrame(rows).dropna()
df.to_csv(OUT / "monthly_forecasts_2001_2024.csv", index=False)

res = {}
for col in ("weekly_ensemble_summed", "monthly_SARIMA", "seasonal_naive", "persistence"):
    res[col] = {"all_2001_2024": point_metrics(df.observed, df[col]),
                "post2016_like_old_test": point_metrics(df[df.year.between(2016, 2021)].observed,
                                                       df[df.year.between(2016, 2021)][col])}
stat, p = diebold_mariano(df.weekly_ensemble_summed - df.observed, df.monthly_SARIMA - df.observed, 1)
res["DM_weekly_vs_monthlySARIMA"] = {"stat": stat, "p": p}
yr = df.assign(ew=(df.weekly_ensemble_summed - df.observed).abs(), es=(df.monthly_SARIMA - df.observed).abs())
res["years_weekly_better"] = f"{int((yr.groupby('year').ew.mean() < yr.groupby('year').es.mean()).sum())}/{yr.year.nunique()}"
json.dump(res, open(OUT / "monthly_comparison_metrics.json", "w"), indent=2, default=float)

print("\nNext-month total forecasts, re-fitted yearly, test months 2001-2024 (n=%d)" % len(df))
print(f"{'approach':>26} {'MAE':>7} {'RMSE':>7} {'R2':>7} | 2016-2021: {'MAE':>6} {'R2':>6}")
for col in ("weekly_ensemble_summed", "monthly_SARIMA", "seasonal_naive", "persistence"):
    a, b = res[col]["all_2001_2024"], res[col]["post2016_like_old_test"]
    print(f"{col:>26} {a['MAE']:7.2f} {a['RMSE']:7.2f} {a['R2']:7.3f} |            {b['MAE']:6.2f} {b['R2']:6.3f}")
print(f"\nWeekly-summed vs monthly SARIMA: DM p = {p:.4f}; weekly better in {res['years_weekly_better']} years")
