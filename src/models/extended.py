"""
Extended benchmark models and probabilistic scores for the monthly series.

Every forecaster here takes the full series and a forecast origin t and uses
only observations dated <= t (the value it forecasts is t + lead). That is
checked by tests that overwrite the future with nonsense and expect the same
forecast.

Models
    seasonal_naive  value 12 months before the target month (needs lead <= 12)
    sarima          SARIMA(1,0,1)(1,0,1)12 on log1p, parameters fitted at the
                    fold's training end, re-filtered to each origin
    ets             additive Holt-Winters (ETS A,N,A) on log1p, refitted at each origin
    prophet         Prophet with yearly seasonality on log1p, refitted at each origin
    lstm            small LSTM on log1p (12-month window + target month), direct
                    multi-step: one network per lead and fold (point forecasts)

Probabilistic forecasts are a mean and standard deviation on the log1p scale
(normal), back-transformed to counts by sampling. Scores: 80% interval
coverage, the Winkler interval score and the CRPS.
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

Z80 = 1.2815515655446004          # standard normal 90th percentile → central 80% interval
N_SAMPLES = 1000


@dataclass
class Forecast:
    mean: float                   # point forecast in cases
    mu: float | None = None       # log1p-scale mean (probabilistic models)
    sd: float | None = None       # log1p-scale standard deviation


# ── probabilistic scores ─────────────────────────────────────

def samples_from_lognormal(mu: float, sd: float, n: int = N_SAMPLES, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.clip(np.expm1(mu + sd * rng.standard_normal(n)), 0, None)


def crps_ensemble(samples: np.ndarray, y: float) -> float:
    """CRPS of an ensemble: E|X − y| − ½ E|X − X'| (sorted-sample formula, O(n log n))."""
    x = np.sort(np.asarray(samples, float))
    n = len(x)
    term1 = np.mean(np.abs(x - y))
    i = np.arange(1, n + 1)
    term2 = np.sum((2 * i - n - 1) * x) / (n * n)
    return float(term1 - term2)


def interval_80(mu: float, sd: float) -> tuple[float, float]:
    return float(max(np.expm1(mu - Z80 * sd), 0.0)), float(np.expm1(mu + Z80 * sd))


def winkler_score(lo: float, hi: float, y: float, alpha: float = 0.2) -> float:
    """Interval score: width plus 2/alpha times any miss (lower is better)."""
    s = hi - lo
    if y < lo:
        s += 2 / alpha * (lo - y)
    elif y > hi:
        s += 2 / alpha * (y - hi)
    return float(s)


def prob_scores(fc: Forecast, y: float) -> dict:
    if fc.mu is None or fc.sd is None or not np.isfinite(fc.sd):
        return {}
    lo, hi = interval_80(fc.mu, fc.sd)
    return {"covered_80": float(lo <= y <= hi), "winkler_80": winkler_score(lo, hi, y),
            "crps": crps_ensemble(samples_from_lognormal(fc.mu, fc.sd), y), "width_80": hi - lo}


# ── forecasters ──────────────────────────────────────────────

def seasonal_naive(s: pd.Series, origin: pd.Timestamp, lead: int, fit_end: pd.Timestamp) -> Forecast:
    target = origin + pd.DateOffset(months=lead)
    point = float(s.get(target - pd.DateOffset(years=1), np.nan))
    # Spread from past seasonal-naive errors on the log scale, training data only.
    ly = np.log1p(s[:fit_end])
    resid = (ly - ly.shift(12)).dropna()
    sd = float(resid.std(ddof=1)) if len(resid) > 2 else np.nan
    return Forecast(point, float(np.log1p(point)), sd)


class SarimaFold:
    """SARIMA fitted once per fold on data up to fit_end; re-filtered to each origin."""

    def __init__(self, s: pd.Series, fit_end: pd.Timestamp,
                 order=(1, 0, 1), seasonal_order=(1, 0, 1, 12)):
        from statsmodels.tsa.statespace.sarimax import SARIMAX
        self.y = np.log1p(s.astype(float))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.res = SARIMAX(self.y[:fit_end], order=order, seasonal_order=seasonal_order,
                               enforce_stationarity=False,
                               enforce_invertibility=False).fit(disp=False, maxiter=200)

    def __call__(self, origin: pd.Timestamp, lead: int) -> Forecast:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fc = self.res.apply(self.y[:origin]).get_forecast(steps=lead)
        mu = float(np.asarray(fc.predicted_mean)[-1])
        sd = float(np.sqrt(np.asarray(fc.var_pred_mean)[-1]))
        return Forecast(float(max(np.expm1(mu), 0.0)), mu, sd)


def ets(s: pd.Series, origin: pd.Timestamp, lead: int) -> Forecast:
    """Additive Holt-Winters (ETS A,N,A) on log1p, fitted on data up to the origin."""
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel
    y = np.log1p(s[:origin].astype(float))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = ETSModel(y, error="add", trend=None, seasonal="add",
                       seasonal_periods=12).fit(disp=False, maxiter=200)
        pred = res.get_prediction(start=len(y), end=len(y) + lead - 1)
        frame = pred.summary_frame(alpha=0.2)
    mu = float(frame["mean"].iloc[-1])
    sd = float((frame["pi_upper"].iloc[-1] - frame["pi_lower"].iloc[-1]) / (2 * Z80))
    return Forecast(float(max(np.expm1(mu), 0.0)), mu, sd)


def prophet(s: pd.Series, origin: pd.Timestamp, lead: int) -> Forecast:
    """Prophet (yearly seasonality, linear trend) on log1p, fitted on data up to the origin."""
    from prophet import Prophet
    logging.getLogger("prophet").setLevel(logging.ERROR)
    logging.getLogger("cmdstanpy").setLevel(logging.ERROR)
    hist = s[:origin]
    df = pd.DataFrame({"ds": hist.index, "y": np.log1p(hist.to_numpy(float))})
    m = Prophet(yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False,
                interval_width=0.8, uncertainty_samples=300)
    m.fit(df)
    target = origin + pd.DateOffset(months=lead)
    out = m.predict(pd.DataFrame({"ds": [target]}))
    mu = float(out["yhat"].iloc[0])
    sd = float((out["yhat_upper"].iloc[0] - out["yhat_lower"].iloc[0]) / (2 * Z80))
    return Forecast(float(max(np.expm1(mu), 0.0)), mu, sd)


# ── LSTM ─────────────────────────────────────────────────────

WINDOW = 12


def _windows(ly: np.ndarray, months: np.ndarray, ends: np.ndarray, lead: int):
    """Inputs for origins at positions ``ends``: last WINDOW log values + target-month sin/cos."""
    X, M = [], []
    for e in ends:
        X.append(ly[e - WINDOW + 1:e + 1])
        tm = (months[e] - 1 + lead) % 12
        M.append([np.sin(2 * np.pi * tm / 12), np.cos(2 * np.pi * tm / 12)])
    return np.asarray(X, np.float32), np.asarray(M, np.float32)


class LstmFold:
    """
    Direct multi-step LSTM for one fold and lead.

    Trained on (window ending at origin t, value at t + lead) pairs for every
    origin t <= fit_end, the fold's last training origin. Their labels end at
    fit_end + lead, which the CV gap keeps before the first test origin: the
    same training labels the tree models use. Point forecasts only (an
    in-sample residual spread would overstate confidence).
    """

    def __init__(self, s: pd.Series, fit_end: pd.Timestamp, lead: int, seed: int = 0,
                 hidden: int = 16, epochs: int = 300):
        import torch
        torch.manual_seed(seed)
        np.random.seed(seed)
        self.s, self.lead = s.astype(float), lead
        ly = np.log1p(self.s.to_numpy())
        self.months = self.s.index.month.to_numpy()
        fit_pos = int(self.s.index.get_loc(fit_end))
        # Origins e with target e + lead inside training (<= fit_end + lead is the
        # gap-respecting label horizon used by the CV: the label at origin fit_end).
        ends = np.arange(WINDOW - 1, fit_pos + 1)
        X, M = _windows(ly, self.months, ends, lead)
        yt = ly[ends + lead].astype(np.float32)
        self.mean, self.std = float(ly[:fit_pos + 1].mean()), float(ly[:fit_pos + 1].std() + 1e-6)

        class Net(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.lstm = torch.nn.LSTM(1, hidden, batch_first=True)
                self.head = torch.nn.Linear(hidden + 2, 1)

            def forward(self, x, m):
                _, (h, _) = self.lstm(x)
                return self.head(torch.cat([h[-1], m], dim=1)).squeeze(1)

        self.net = Net()
        opt = torch.optim.Adam(self.net.parameters(), lr=0.01, weight_decay=1e-4)
        xt = torch.tensor((X - self.mean) / self.std).unsqueeze(-1)
        mt = torch.tensor(M)
        tt = torch.tensor((yt - self.mean) / self.std)
        for _ in range(epochs):
            opt.zero_grad()
            loss = torch.nn.functional.mse_loss(self.net(xt, mt), tt)
            loss.backward()
            opt.step()
        self.net.eval()

    def __call__(self, origin: pd.Timestamp) -> Forecast:
        import torch
        e = int(self.s.index.get_loc(origin))
        # Uses observations up to the origin only.
        ly = np.log1p(self.s[:origin].to_numpy())
        X, M = _windows(ly, self.months[:e + 1], np.array([e]), self.lead)
        with torch.no_grad():
            z = self.net(torch.tensor((X - self.mean) / self.std).unsqueeze(-1), torch.tensor(M))
        mu = float(z.numpy()[0] * self.std + self.mean)
        return Forecast(float(max(np.expm1(mu), 0.0)))
