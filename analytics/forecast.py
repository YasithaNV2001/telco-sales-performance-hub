"""Monthly order forecasts per product, and a rolling backtest to judge them.

The history is short: 24 months, so each product shows each calendar month only
twice. Holt-Winters cannot estimate a seasonal pattern from one product's own
history at that length, so it starts from a pattern learned on the first year of
all products together, where the noise of each product largely cancels out.
SARIMA learns its seasonality from each product alone, by comparing each month
with the same month a year before.

Every model is a function (history, steps) -> forecasts, so the backtest can
treat them all the same way.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing, HoltWintersResults
from statsmodels.tsa.statespace.sarimax import SARIMAX

from analytics.config import RANDOM_SEED

Forecaster = Callable[[pd.Series, int], np.ndarray]
SEASON = 12


def monthly_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Orders per month (rows) and product (columns), new lines and upgrades together."""
    table = orders.groupby([orders["order_date"].dt.to_period("M").dt.to_timestamp(), "product_code"]).size()
    table = table.unstack(fill_value=0).sort_index()
    table.index = pd.DatetimeIndex(table.index, freq="MS", name="month")
    return table


def seasonal_naive(history: pd.Series, steps: int) -> np.ndarray:
    """The same month a year before: the baseline every model has to beat."""
    return np.array([history.iloc[len(history) - SEASON + i % SEASON] for i in range(steps)], dtype=float)


def pooled_seasonal_index(total: pd.Series) -> np.ndarray:
    """Each calendar month's orders against the average month, from the first year of all products."""
    first_year = total.iloc[:SEASON]
    return (first_year / first_year.mean()).to_numpy()


def fit_holt_winters(history: pd.Series, total: pd.Series, damped: bool = True,
                     learn_seasonal: bool = False) -> HoltWintersResults:
    """Holt-Winters with multiplicative seasonality, started from the pooled seasonal pattern.

    total is the all-product series over the same months, used only for the
    starting pattern. With learn_seasonal=False the pattern stays fixed and the
    model learns only the level and trend of the product.
    """
    index = pooled_seasonal_index(total.loc[history.index])
    level = float((history.iloc[:SEASON] / index).mean())
    model = ExponentialSmoothing(history, trend="add", damped_trend=damped, seasonal="mul",
                                 seasonal_periods=SEASON, initialization_method="known",
                                 initial_level=level, initial_trend=0.0, initial_seasonal=index)
    return model.fit(smoothing_seasonal=0.0) if not learn_seasonal else model.fit()


def holt_winters(total: pd.Series, damped: bool = True, learn_seasonal: bool = False) -> Forecaster:
    def forecast(history: pd.Series, steps: int) -> np.ndarray:
        return fit_holt_winters(history, total, damped, learn_seasonal).forecast(steps).to_numpy()
    return forecast


def sarima(order: tuple[int, int, int], seasonal_order: tuple[int, int, int], trend: str = "n") -> Forecaster:
    def forecast(history: pd.Series, steps: int) -> np.ndarray:
        with warnings.catch_warnings():
            # Short series: statsmodels warns about starting values and convergence on every fit.
            warnings.simplefilter("ignore")
            model = SARIMAX(history, order=order, seasonal_order=(*seasonal_order, SEASON), trend=trend)
            return model.fit(disp=False).forecast(steps).to_numpy()
    return forecast


def backtest(series: pd.DataFrame, models: dict[str, Forecaster], last_training_months: list[str],
             horizon: int = 1) -> pd.DataFrame:
    """Forecast from each origin with only the months up to it, and compare with what happened."""
    rows = []
    for origin in pd.to_datetime(last_training_months):
        future = series.index[series.index > origin][:horizon]
        for product in series.columns:
            history = series.loc[:origin, product]
            for name, model in models.items():
                predicted = model(history, len(future))
                for step, (month, value) in enumerate(zip(future, predicted), start=1):
                    rows.append({"model": name, "product_code": product, "origin": origin, "horizon": step,
                                 "month": month, "forecast": value, "actual": series.loc[month, product]})
    result = pd.DataFrame(rows)
    result["abs_pct_error"] = (result["forecast"] - result["actual"]).abs() / result["actual"] * 100
    return result


def noise_floor_mape(expected_orders: float) -> float:
    """Average % error of a perfect forecast of the expected level, if monthly orders vary like a Poisson count."""
    return float(np.sqrt(2 / (np.pi * expected_orders)) * 100)


def simulate_interval(result: HoltWintersResults, steps: int, low: float = 10, high: float = 90,
                      repetitions: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """Prediction interval from simulated future paths of a fitted Holt-Winters model."""
    paths = result.simulate(steps, repetitions=repetitions, error="mul", anchor="end",
                            rng=np.random.default_rng(RANDOM_SEED))
    paths = np.asarray(paths).reshape(steps, -1)
    return np.percentile(paths, low, axis=1), np.percentile(paths, high, axis=1)
