"""Tests for technical indicators."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from buy_the_sauce.strategy.indicators import atr, latest, rolling_high, rsi, sma


# ── Helpers ──────────────────────────────────────────────────────────────────

def _make_close(values: list[float]) -> pd.Series:
    idx = pd.date_range("2024-01-01", periods=len(values), freq="B")
    return pd.Series(values, index=idx)


def _make_ohlcv(n: int = 50, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    high = close + rng.uniform(0, 2, n)
    low = close - rng.uniform(0, 2, n)
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    return pd.DataFrame({"open": close, "high": high, "low": low, "close": close}, index=idx)


# ── SMA ──────────────────────────────────────────────────────────────────────

def test_sma_simple():
    s = _make_close([1, 2, 3, 4, 5])
    result = sma(s, 3)
    assert np.isnan(result.iloc[0])
    assert np.isnan(result.iloc[1])
    assert result.iloc[2] == pytest.approx(2.0)
    assert result.iloc[4] == pytest.approx(4.0)


def test_sma_period_1():
    s = _make_close([10, 20, 30])
    result = sma(s, 1)
    assert list(result) == pytest.approx([10, 20, 30])


def test_sma_length_preserved():
    s = _make_close(list(range(1, 21)))
    result = sma(s, 5)
    assert len(result) == 20


# ── RSI ──────────────────────────────────────────────────────────────────────

def test_rsi_bounds():
    s = _make_close([float(i) for i in range(1, 101)])
    result = rsi(s, 14).dropna()
    assert (result >= 0).all() and (result <= 100).all()


def test_rsi_uptrend_high():
    """Strongly trending up → RSI should be well above 50."""
    s = _make_close([float(i) for i in range(1, 51)])
    result = rsi(s, 14).dropna()
    assert result.iloc[-1] > 70


def test_rsi_downtrend_low():
    """Strongly trending down → RSI should be well below 50."""
    s = _make_close([float(50 - i) for i in range(50)])
    result = rsi(s, 14).dropna()
    assert result.iloc[-1] < 30


# ── ATR ──────────────────────────────────────────────────────────────────────

def test_atr_positive():
    df = _make_ohlcv(50)
    result = atr(df, 14).dropna()
    assert (result > 0).all()


def test_atr_length():
    df = _make_ohlcv(50)
    result = atr(df, 14)
    assert len(result) == 50


def test_atr_flat_market():
    """Flat market (no range) should give ATR near 0."""
    n = 50
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    df = pd.DataFrame(
        {"open": [100.0] * n, "high": [100.0] * n, "low": [100.0] * n, "close": [100.0] * n},
        index=idx,
    )
    result = atr(df, 14).dropna()
    assert (result < 0.01).all()


# ── Rolling High ─────────────────────────────────────────────────────────────

def test_rolling_high_basic():
    s = _make_close([1, 3, 2, 5, 4])
    result = rolling_high(s, 3)
    assert np.isnan(result.iloc[0])
    assert np.isnan(result.iloc[1])
    assert result.iloc[2] == 3.0
    assert result.iloc[3] == 5.0
    assert result.iloc[4] == 5.0


def test_rolling_high_full_window():
    s = _make_close([10, 20, 15, 5, 25])
    result = rolling_high(s, 5)
    assert result.iloc[4] == 25.0


# ── Latest ───────────────────────────────────────────────────────────────────

def test_latest_returns_last():
    s = _make_close([1.0, 2.0, 3.0])
    assert latest(s) == pytest.approx(3.0)


def test_latest_skips_nan():
    idx = pd.date_range("2024-01-01", periods=4, freq="B")
    s = pd.Series([1.0, 2.0, float("nan"), float("nan")], index=idx)
    assert latest(s) == pytest.approx(2.0)


def test_latest_all_nan():
    idx = pd.date_range("2024-01-01", periods=3, freq="B")
    s = pd.Series([float("nan")] * 3, index=idx)
    assert latest(s) is None
