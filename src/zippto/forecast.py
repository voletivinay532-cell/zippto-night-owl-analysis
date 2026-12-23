"""Bonus: a four-week forecast of night demand.

Deliberately simple: Holt's linear trend on the eight weekly night-order totals
since launch, with the smoothing constants chosen by grid search on one-step
error, and prediction intervals from the residual scale. Eight points is not
enough for anything more elaborate, and a more elaborate model would pretend
to a precision this data cannot support.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .cleaning import CleanData
from .economics import with_economics


def weekly_night_orders(c: CleanData) -> pd.Series:
    d = with_economics(c)
    return d[d["is_night"]].groupby("week").size().sort_index()


def _holt(y: np.ndarray, alpha: float, beta: float) -> tuple[np.ndarray, float]:
    level, trend = y[0], y[1] - y[0]
    fitted = []
    for value in y[1:]:
        prev = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - prev) + (1 - beta) * trend
        fitted.append(prev + trend)
    resid = y[1:] - np.array(fitted)
    return np.array(fitted), float(np.sqrt((resid ** 2).mean()))


def forecast_night_orders(c: CleanData, horizon: int = 4) -> pd.DataFrame:
    series = weekly_night_orders(c)
    y = series.values.astype(float)
    best = None
    for alpha in np.arange(0.1, 0.95, 0.1):
        for beta in np.arange(0.05, 0.65, 0.05):
            _, rmse = _holt(y, alpha, beta)
            if best is None or rmse < best[0]:
                best = (rmse, alpha, beta)
    rmse, alpha, beta = best

    level, trend = y[0], y[1] - y[0]
    for value in y[1:]:
        prev = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - prev) + (1 - beta) * trend

    last_week = int(series.index.max())
    rows = []
    for h in range(1, horizon + 1):
        point = level + h * trend
        band = 1.96 * rmse * np.sqrt(h)
        rows.append(
            {
                "week": last_week + h,
                "forecast_night_orders": max(point, 0.0),
                "low_95": max(point - band, 0.0),
                "high_95": max(point + band, 0.0),
            }
        )
    out = pd.DataFrame(rows)
    out.attrs["alpha"] = float(alpha)
    out.attrs["beta"] = float(beta)
    out.attrs["rmse"] = rmse
    return out
