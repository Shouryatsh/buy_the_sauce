"""Tests for position sizing (risk.py)."""

from __future__ import annotations

import math
from unittest.mock import MagicMock

import pytest

from buy_the_sauce.strategy.risk import check_exposure, size_position


def _make_signal(close: float = 100.0, stop: float = 95.0, tp: float = 110.0):
    """Return a minimal Signal-like object."""
    sig = MagicMock()
    sig.ticker = "TEST"
    sig.signal_date = "2024-01-01"
    sig.close = close
    sig.stop_price = stop
    sig.take_profit = tp
    sig.shares = 0
    sig.risk_amount = 0.0
    return sig


def _make_cfg(risk_pct: float = 1.0, max_positions: int = 10):
    cfg = MagicMock()
    cfg.risk_per_trade_pct = risk_pct
    cfg.max_positions = max_positions
    return cfg


# ── size_position ─────────────────────────────────────────────────────────────

def test_size_basic():
    """1% of $100k equity with $5 stop → $1000 risk / $5 = 200 shares."""
    sig = _make_signal(close=100.0, stop=95.0)
    cfg = _make_cfg(risk_pct=1.0)
    result = size_position(sig, 100_000.0, cfg)
    assert result.shares == 200
    assert result.risk_amount == pytest.approx(200 * 5.0)


def test_size_minimum_one_share():
    """Even with tiny equity we get at least 1 share."""
    sig = _make_signal(close=1000.0, stop=999.0)  # $1 stop
    cfg = _make_cfg(risk_pct=1.0)
    result = size_position(sig, 10.0, cfg)  # only $0.10 risk budget
    assert result.shares >= 1


def test_size_floors_to_int():
    """Shares should always be a whole number (floor)."""
    sig = _make_signal(close=100.0, stop=97.0)  # $3 stop
    cfg = _make_cfg(risk_pct=1.0)
    result = size_position(sig, 100_000.0, cfg)
    # 1000 / 3 = 333.33 → 333
    assert result.shares == 333


def test_size_zero_stop_returns_zero_shares():
    """Invalid stop distance → shares=0."""
    sig = _make_signal(close=100.0, stop=100.0)  # zero stop distance
    cfg = _make_cfg(risk_pct=1.0)
    result = size_position(sig, 100_000.0, cfg)
    assert result.shares == 0


def test_size_negative_stop_returns_zero_shares():
    """Stop above entry is invalid → shares=0."""
    sig = _make_signal(close=100.0, stop=105.0)  # stop above close
    cfg = _make_cfg(risk_pct=1.0)
    result = size_position(sig, 100_000.0, cfg)
    assert result.shares == 0


def test_size_scales_with_equity():
    """Doubling equity should double shares (for same stop)."""
    sig1 = _make_signal(close=100.0, stop=95.0)
    sig2 = _make_signal(close=100.0, stop=95.0)
    cfg = _make_cfg(risk_pct=1.0)
    r1 = size_position(sig1, 50_000.0, cfg)
    r2 = size_position(sig2, 100_000.0, cfg)
    assert r2.shares == 2 * r1.shares


def test_size_scales_with_risk_pct():
    """Doubling risk % should double shares."""
    sig1 = _make_signal(close=100.0, stop=95.0)
    sig2 = _make_signal(close=100.0, stop=95.0)
    r1 = size_position(sig1, 100_000.0, _make_cfg(risk_pct=1.0))
    r2 = size_position(sig2, 100_000.0, _make_cfg(risk_pct=2.0))
    assert r2.shares == 2 * r1.shares


# ── check_exposure ────────────────────────────────────────────────────────────

def test_check_exposure_within_limit():
    cfg = _make_cfg(max_positions=10)
    assert check_exposure(5, cfg) is True


def test_check_exposure_at_limit():
    cfg = _make_cfg(max_positions=10)
    assert check_exposure(10, cfg) is False


def test_check_exposure_over_limit():
    cfg = _make_cfg(max_positions=5)
    assert check_exposure(6, cfg) is False


def test_check_exposure_zero_positions():
    cfg = _make_cfg(max_positions=10)
    assert check_exposure(0, cfg) is True
