# Expanding-window, year-by-year backtest with a calibration split for predictive dispersion.
import numpy as np
import pandas as pd

import config as C
from .models import (Persistence, SeasonalNaive, MovingAverage, PoissonGLM, GBM, ArimaFourier,
                     estimate_nb_alpha)

ENSEMBLE_MEMBERS = ("Poisson GLM (AR + season)", "Gradient boosting (FULL)", "ARIMA(1,1,1) + Fourier")
ENSEMBLE_NAME = "Ensemble (GLM + GBM-full + ARIMA)"


def table_models():
    # Model constructors that learn from the feature table.
    return [Persistence, SeasonalNaive, MovingAverage, PoissonGLM,
            lambda: GBM("AR"), lambda: GBM("AR+weather"), lambda: GBM("AR+hydro"), lambda: GBM("FULL")]


def outbreak_threshold(base, year):
    # 90th percentile of weekly cases over the five calendar years before `year` (past-only).
    yrs = base["week_start"].dt.year
    past = base.loc[(yrs >= year - C.OUTBREAK_LOOKBACK_YEARS) & (yrs < year), "cases"]
    return float(np.quantile(past, C.OUTBREAK_QUANTILE))


def split(feats, test_start, test_end=None):
    # Train: targets strictly before test_start.
    ok = feats["y"].notna() & feats["y0"].notna()
    tr = feats[ok & (feats["target_date"] < test_start)]
    te = feats[ok & (feats["target_date"] >= test_start)]
    if test_end is not None:
        te = te[te["target_date"] < test_end]
    return tr, te


def calibration_split(tr):
    cal_start = tr["target_date"].max() - pd.Timedelta(weeks=C.CALIBRATION_WEEKS)
    return tr[tr["target_date"] < cal_start], tr[tr["target_date"] >= cal_start], cal_start


def fit_with_calibration(make_model, tr, te):
    # Fit early rows, estimate NB dispersion on the last CALIBRATION_WEEKS, then refit on all rows.
    fit_rows, cal_rows, _ = calibration_split(tr)
    mu_cal = make_model().fit(fit_rows).predict(cal_rows)
    alpha = estimate_nb_alpha(cal_rows["y"], mu_cal)
    m = make_model().fit(tr)
    return m, m.predict(te), alpha, mu_cal


def arima_with_calibration(base, h, tr, te):
    _, cal_rows, cal_start = calibration_split(tr)
    a_cal = ArimaFourier().fit_series(base, cal_start - pd.Timedelta(weeks=h))
    mu_cal = a_cal.forecast_origins(base, h).reindex(cal_rows["origin"]).to_numpy()
    alpha = estimate_nb_alpha(cal_rows["y"], mu_cal)
    a = ArimaFourier().fit_series(base, tr["target_date"].max())
    return a, a.forecast_origins(base, h).reindex(te["origin"]).to_numpy(), alpha, mu_cal


def _frame(name, h, year, te, mu, alpha, thr):
    return pd.DataFrame({"model": name, "h": h, "year": year,
                         "origin": te["origin"].to_numpy(), "target_date": te["target_date"].to_numpy(),
                         "y": te["y"].to_numpy(), "mu": np.clip(mu, 0.05, None),
                         "alpha": alpha, "threshold": thr})


def run_year(base, feats, h, year):
    test_start, test_end = pd.Timestamp(year, 1, 1), pd.Timestamp(year + 1, 1, 1)
    tr, te = split(feats, test_start, test_end)
    if te.empty:
        return []
    thr = outbreak_threshold(base, year)
    _, cal_rows, _ = calibration_split(tr)
    rows, cal_mu = [], {}
    for make in table_models():
        m, mu, alpha, mu_cal = fit_with_calibration(make, tr, te)
        rows.append(_frame(m.name, h, year, te, mu, alpha, thr))
        cal_mu[m.name] = mu_cal
    a, mu, alpha, mu_cal = arima_with_calibration(base, h, tr, te)
    rows.append(_frame(a.name, h, year, te, mu, alpha, thr))
    cal_mu[a.name] = mu_cal
    # ensemble: equal weights (pre-declared); its own dispersion from the calibration weeks
    mu_ens = np.mean([r["mu"].to_numpy() for r in rows if r["model"].iat[0] in ENSEMBLE_MEMBERS], axis=0)
    alpha_ens = estimate_nb_alpha(cal_rows["y"], np.mean([cal_mu[k] for k in ENSEMBLE_MEMBERS], axis=0))
    rows.append(_frame(ENSEMBLE_NAME, h, year, te, mu_ens, alpha_ens, thr))
    return rows
