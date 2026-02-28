"""Technical indicators: SMA, RSI, ATR, rolling highs.

All functions accept a pandas Series or DataFrame and return a Series
(or scalar for the latest value).  They are intentionally simple and
dependency-free beyond pandas/numpy.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def sma(series: pd.Series, period: int) -> pd.Series:
    """Simple moving average."""
    return series.rolling(window=period, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI (smoothed moving average method)."""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(com=period - 1, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period, adjust=False).mean()

    # When avg_loss is 0, RSI is 100 (no down-days); guard against div-by-zero.
    rs = avg_gain / avg_loss.where(avg_loss != 0, other=np.nan)
    result = 100.0 - (100.0 / (1.0 + rs))
    # Fill positions where avg_loss == 0 → RSI = 100
    result = result.where(avg_loss != 0, other=100.0)
    return result


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range.

    Expects a DataFrame with columns: high, low, close.
    """
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)

    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return tr.ewm(com=period - 1, min_periods=period, adjust=False).mean()


def rolling_high(series: pd.Series, period: int) -> pd.Series:
    """Highest value over the last *period* bars (inclusive of current)."""
    return series.rolling(window=period, min_periods=period).max()


def latest(series: pd.Series) -> float | None:
    """Return the most recent non-NaN value, or None."""
    valid = series.dropna()
    if valid.empty:
        return None
    return float(valid.iloc[-1])
