"""
Baseline models for cholera/AWD forecasting.

Implements:
    - Seasonal naïve (repeat same week last year)
    - SARIMA via statsmodels
    - Prophet (optional)
"""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class ForecastResult:
    """Container for a single model's forecast output."""
    model_name: str
    predictions: np.ndarray
    actuals: np.ndarray
    dates: pd.DatetimeIndex | None = None


class SeasonalNaive:
    """
    Seasonal naïve baseline: predict this week's value as the
    value from the same week one year ago (52-week lag).

    This is the simplest reasonable baseline for weekly disease data.
    H1 requires ML models to beat this.
    """

    def __init__(self, season_length: int = 52):
        self.season_length = season_length
        self.name = f"SeasonalNaive(lag={season_length})"

    def predict(self, series: pd.Series) -> pd.Series:
        """Return the series shifted by season_length."""
        return series.shift(self.season_length)

    def evaluate(self, series: pd.Series) -> ForecastResult:
        """Compute predictions and return ForecastResult."""
        preds = self.predict(series)
        mask = preds.notna()
        return ForecastResult(
            model_name=self.name,
            predictions=preds[mask].values,
            actuals=series[mask].values,
        )


def fit_sarima(
    series: pd.Series,
    order: tuple = (1, 0, 1),
    seasonal_order: tuple = (1, 0, 1, 52),
    forecast_steps: int = 4,
) -> dict:
    """
    Fit a SARIMA model and produce forecasts.

    Args:
        series: Weekly time series (target variable).
        order: (p, d, q) for non-seasonal ARIMA.
        seasonal_order: (P, D, Q, s) for seasonal component.
        forecast_steps: Number of steps ahead to forecast.

    Returns:
        Dict with 'model', 'fitted_values', 'forecast', 'summary'.
    """
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    model = SARIMAX(
        series.dropna(),
        order=order,
        seasonal_order=seasonal_order,
        enforce_stationarity=False,
        enforce_invertibility=False,
    )
    results = model.fit(disp=False, maxiter=200)

    forecast = results.forecast(steps=forecast_steps)

    logger.info(
        "SARIMA%s×%s fitted. AIC=%.1f. Forecasting %d steps.",
        order, seasonal_order, results.aic, forecast_steps,
    )

    return {
        "model": results,
        "fitted_values": results.fittedvalues,
        "forecast": forecast,
        "summary": results.summary(),
        "aic": results.aic,
    }


def sarima_origin_forecasts(
    series: pd.Series,
    fit_end: pd.Timestamp,
    origins: list[pd.Timestamp],
    lead: int,
    order: tuple = (1, 0, 1),
    seasonal_order: tuple = (1, 0, 1, 12),
    log: bool = True,
    exog: pd.DataFrame | None = None,
) -> np.ndarray:
    """
    Leak-free SARIMA(X) forecasts for a rolling-origin fold.

    exog: optional regressors indexed like ``series``. Every column must already
        be lagged by at least ``lead`` periods, so the values needed for months
        t+1..t+lead are known at origin t (checked: NaNs are not allowed there).

    Parameters are estimated on ``series[:fit_end]``. For each forecast origin
    t, the fitted model is re-filtered (same parameters) on data up to t only
    and forecasts ``lead`` steps ahead, i.e. the value at t + lead.

    Args:
        series: monthly (or weekly) counts indexed by date, regular frequency.
        log: model log1p(counts) and back-transform (counts are skewed).
    """
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    y = np.log1p(series) if log else series.astype(float)
    X = None
    if exog is not None:
        X = exog.reindex(y.index)
        ok = X.notna().all(axis=1)
        y, X = y[ok], X[ok]          # drop leading rows without lagged exog
    model = SARIMAX(y[:fit_end], exog=None if X is None else X[:fit_end], order=order,
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False, enforce_invertibility=False)
    res = model.fit(disp=False, maxiter=200)

    preds = []
    for t in origins:
        if X is None:
            r = res.apply(y[:t])
            f = float(np.asarray(r.forecast(steps=lead))[-1])
        else:
            r = res.apply(y[:t], exog=X[:t])
            future = X[X.index > t].iloc[:lead]
            if len(future) < lead:
                raise ValueError(f"exog missing for {lead} steps after {t}")
            f = float(np.asarray(r.forecast(steps=lead, exog=future))[-1])
        preds.append(np.expm1(f) if log else f)
    return np.clip(np.array(preds), 0, None)


def fit_prophet(
    df: pd.DataFrame,
    date_col: str = "date",
    target_col: str = "awd_cases",
    forecast_periods: int = 4,
    freq: str = "W",
) -> dict:
    """
    Fit a Prophet model (optional baseline).

    Args:
        df: DataFrame with date and target columns.
        date_col: Name of the date column.
        target_col: Name of the target column.
        forecast_periods: Number of periods to forecast.
        freq: Frequency string.

    Returns:
        Dict with 'model', 'forecast_df'.
    """
    from prophet import Prophet

    prophet_df = df[[date_col, target_col]].rename(
        columns={date_col: "ds", target_col: "y"}
    )

    model = Prophet(weekly_seasonality=True, yearly_seasonality=True)
    model.fit(prophet_df)

    future = model.make_future_dataframe(periods=forecast_periods, freq=freq)
    forecast = model.predict(future)

    logger.info("Prophet fitted. Forecasting %d periods.", forecast_periods)

    return {
        "model": model,
        "forecast_df": forecast,
    }
