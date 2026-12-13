# Forecasting models.
import warnings
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

from .features import FEATURE_GROUPS


# ---------------------------------------------------------------- baselines
class Persistence:
    name = "Persistence"
    def fit(self, df): return self
    def predict(self, df): return df["y0"].to_numpy(float)


class SeasonalNaive:
    name = "Seasonal naive"
    def fit(self, df): return self
    def predict(self, df):
        p = df["sn1"].to_numpy(float)
        return np.where(np.isnan(p), df["ma4"].to_numpy(float), p)


class MovingAverage:
    name = "Moving average (4 wk)"
    def fit(self, df): return self
    def predict(self, df): return df["ma4"].to_numpy(float)


# ---------------------------------------------------------------- Poisson GLM (log-linear AR)
GLM_COLS = ["ly0", "ly1", "lma4", "lma13", "llevel52", "lsn3", "lclim",
            "woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid"]


def _glm_frame(df):
    X = pd.DataFrame(index=df.index)
    for src, dst in [("y0", "ly0"), ("y1", "ly1"), ("ma4", "lma4"), ("ma13", "lma13"),
                     ("level52", "llevel52"), ("sn3", "lsn3"), ("clim_woy", "lclim")]:
        X[dst] = np.log1p(df[src].astype(float))
    for c in ("woy_s1", "woy_c1", "woy_s2", "woy_c2", "covid"):
        X[c] = df[c].astype(float)
    return X[GLM_COLS]


class PoissonGLM:
    name = "Poisson GLM (AR + season)"
    def __init__(self, alpha=1e-3):
        self.pipe = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                  PoissonRegressor(alpha=alpha, max_iter=1000))
    def fit(self, df):
        self.pipe.fit(_glm_frame(df), df["y"].to_numpy(float)); return self
    def predict(self, df):
        return self.pipe.predict(_glm_frame(df))


# ---------------------------------------------------------------- gradient boosting (Poisson loss)
DEFAULT_GBM = dict(learning_rate=0.04, max_iter=300, max_leaf_nodes=15, min_samples_leaf=25,
                   l2_regularization=1.0, max_features=0.6)


class GBM:
    def __init__(self, group="FULL", seed=42, **params):
        self.group, self.cols = group, FEATURE_GROUPS[group]
        p = {**DEFAULT_GBM, **params}
        self.params = p
        self.name = f"Gradient boosting ({group})"
        self.model = HistGradientBoostingRegressor(loss="poisson", random_state=seed,
                                                   early_stopping=False, **p)
    def fit(self, df):
        self.model.fit(df[self.cols].to_numpy(float), df["y"].to_numpy(float)); return self
    def predict(self, df):
        return self.model.predict(df[self.cols].to_numpy(float))


# ---------------------------------------------------------------- ARIMA with Fourier seasonality
class ArimaFourier:
    # ARIMA(1,1,1) on log(1+cases) with yearly Fourier terms (K=3) and a COVID dummy.
    name = "ARIMA(1,1,1) + Fourier"

    def __init__(self, order=(1, 1, 1)):
        self.order = order

    @staticmethod
    def _exog(dates):
        doy = pd.DatetimeIndex(dates).dayofyear.to_numpy()
        cols = [f(2 * np.pi * k * doy / 365.25) for k in (1, 2, 3) for f in (np.sin, np.cos)]
        covid = ((dates >= pd.Timestamp("2020-04-01")) & (dates <= pd.Timestamp("2021-12-31")))
        return np.column_stack(cols + [np.asarray(covid, float)])

    def fit_series(self, weekly: pd.DataFrame, train_end: pd.Timestamp):
        from statsmodels.tsa.statespace.sarimax import SARIMAX
        s = weekly[weekly["week_start"] <= train_end]
        y = np.log1p(s["cases"].to_numpy(float))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.res = SARIMAX(y, exog=self._exog(s["week_start"]), order=self.order,
                               trend="n").fit(disp=False, maxiter=200)
        return self

    def forecast_origins(self, weekly: pd.DataFrame, h: int) -> pd.Series:
        # Mean forecast of cases at origin+h for every origin in `weekly` (index = origin date).
        y = np.log1p(weekly["cases"].to_numpy(float))
        dates = pd.DatetimeIndex(weekly["week_start"])
        future = pd.date_range(dates[-1] + pd.Timedelta(weeks=1), periods=h, freq="7D")
        X_ext = self._exog(dates.append(future))       # calendar exog is known in advance
        X = X_ext[: len(y)]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = self.res.apply(y, exog=X)
        ssm = r.model.ssm
        m2 = lambda k: ssm[k][:, :, 0] if ssm[k].ndim == 3 else ssm[k]
        T, Z, R, Q = m2("transition"), m2("design"), m2("selection"), m2("state_cov")
        RQR = R @ Q @ R.T
        H = float(m2("obs_cov")[0, 0])
        beta = r.params[: X.shape[1]]
        a1 = r.filter_results.predicted_state          # a_{i|i-1}, shape (k, n+1)
        P1 = r.filter_results.predicted_state_cov       # (k, k, n+1)
        Th = np.linalg.matrix_power(T, h - 1)
        # variance propagation T^{h-1} P T'^{h-1} + sum_{j<h-1} T^j RQR T'^j
        acc = np.zeros_like(RQR)
        Tj = np.eye(T.shape[0])
        for _ in range(h - 1):
            acc += Tj @ RQR @ Tj.T
            Tj = T @ Tj
        n = len(y)
        mean = np.full(n, np.nan)
        for i in range(n):                             # includes the last origin (live forecast)
            a = Th @ a1[:, i + 1]
            P = Th @ P1[:, :, i + 1] @ Th.T + acc
            m = (Z @ a).item() + float(X_ext[i + h] @ beta)
            v = (Z @ P @ Z.T).item() + H
            mean[i] = np.expm1(m + v / 2.0)          # log-normal mean back-transform
        return pd.Series(mean, index=weekly["week_start"].to_numpy())


# ---------------------------------------------------------------- predictive distribution
def estimate_nb_alpha(y, mu):
    # Method-of-moments NB dispersion from out-of-sample predictions: Var = mu + alpha*mu^2.
    y, mu = np.asarray(y, float), np.clip(np.asarray(mu, float), 0.05, None)
    ok = ~np.isnan(y) & ~np.isnan(mu)
    num = ((y[ok] - mu[ok]) ** 2 - mu[ok]).sum()
    den = (mu[ok] ** 2).sum()
    return float(np.clip(num / den, 1e-3, 10.0))


def nb_params(mu, alpha):
    mu = np.clip(np.asarray(mu, float), 0.05, None)
    n = 1.0 / alpha
    p = n / (n + mu)
    return n, p


def nb_interval(mu, alpha, level):
    n, p = nb_params(mu, alpha)
    lo = stats.nbinom.ppf((1 - level) / 2, n, p)
    hi = stats.nbinom.ppf(1 - (1 - level) / 2, n, p)
    return lo, hi


def nb_exceed_prob(mu, alpha, threshold):
    # P(Y > threshold).
    n, p = nb_params(mu, alpha)
    return stats.nbinom.sf(np.floor(threshold), n, p)


def nb_crps(y, mu, alpha, kmax=400):
    # CRPS of a negative-binomial forecast, summed over the integer support.
    n, p = nb_params(mu, alpha)
    k = np.arange(kmax + 1)[None, :]
    n = np.broadcast_to(np.asarray(n, float), p.shape)
    F = stats.nbinom.cdf(k, n[:, None], p[:, None])
    ind = (np.asarray(y, float)[:, None] <= k).astype(float)
    return ((F - ind) ** 2).sum(axis=1)
