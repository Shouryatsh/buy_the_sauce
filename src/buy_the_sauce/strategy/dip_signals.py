"""Generate buy-the-dip signals from cached price data.

Signal conditions (all must be true):
  1. Fundamentals pass (quality score ≥ threshold, if enabled)
  2. Trend gate:   Close > SMA200
  3. Dip trigger:  Close ≤ (20D High - 2 * ATR14)
  4. Confirmation: RSI14 < 40
  5. Cooldown:     No open/recent order in same ticker within N trading days
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Iterable

import pandas as pd

from buy_the_sauce.config.loader import StrategyConfig
from buy_the_sauce.data.prices import PriceCache
from buy_the_sauce.strategy.indicators import atr, rsi, rolling_high, sma, latest
from buy_the_sauce.storage.db import recent_order_dates

log = logging.getLogger(__name__)


@dataclass
class Signal:
    ticker: str
    signal_date: str
    close: float
    atr14: float
    sma200: float
    rsi14: float
    dip_level: float        # 20D high - 2*ATR
    stop_price: float       # entry - 2*ATR
    take_profit: float      # entry + 2R
    # populated by risk module
    shares: int = 0
    risk_amount: float = 0.0


def _passes_cooldown(ticker: str, today: str, cooldown_days: int) -> bool:
    """Return True if the ticker is NOT in cooldown."""
    recent = recent_order_dates(ticker, limit=cooldown_days + 5)
    if not recent:
        return True
    # Simple check: most recent order date within cooldown_days trading days
    # We use calendar days as a conservative approximation (≈ 1.4x trading days)
    most_recent = recent[0]  # already sorted DESC
    delta = (
        pd.Timestamp(today) - pd.Timestamp(most_recent)
    ).days
    approx_trading_days = delta * 5 // 7  # rough conversion
    return approx_trading_days >= cooldown_days


def _generate_signal_for(ticker: str, cfg: StrategyConfig, price_cache: PriceCache, today: str) -> Signal | None:
    """Return a Signal if all conditions are met, else None."""
    df = price_cache.get_ohlcv(ticker, min_bars=cfg.sma_period + 10)
    if df is None:
        return None

    close_series = df["close"]

    sma200_series = sma(close_series, cfg.sma_period)
    atr14_series = atr(df, cfg.atr_period)
    rsi14_series = rsi(close_series, cfg.rsi_period)
    high20_series = rolling_high(df["high"], cfg.dip_lookback_days)

    sma200_val = latest(sma200_series)
    atr14_val = latest(atr14_series)
    rsi14_val = latest(rsi14_series)
    high20_val = latest(high20_series)
    close_val = latest(close_series)

    if any(v is None for v in [sma200_val, atr14_val, rsi14_val, high20_val, close_val]):
        log.debug("%s: insufficient indicator data", ticker)
        return None

    # 1. Trend gate
    if close_val <= sma200_val:
        log.debug("%s: below SMA200 (%.2f ≤ %.2f)", ticker, close_val, sma200_val)
        return None

    # 2. Dip trigger
    dip_level = high20_val - cfg.dip_atr_multiplier * atr14_val
    if close_val > dip_level:
        log.debug("%s: not in dip zone (%.2f > %.2f)", ticker, close_val, dip_level)
        return None

    # 3. RSI confirmation
    if rsi14_val >= cfg.rsi_threshold:
        log.debug("%s: RSI %.1f not below %.1f", ticker, rsi14_val, cfg.rsi_threshold)
        return None

    # 4. Cooldown
    if not _passes_cooldown(ticker, today, cfg.cooldown_trading_days):
        log.info("%s: in cooldown period", ticker)
        return None

    stop_distance = cfg.stop_atr_multiplier * atr14_val
    stop_price = close_val - stop_distance
    take_profit = close_val + cfg.take_profit_r * stop_distance

    return Signal(
        ticker=ticker,
        signal_date=today,
        close=round(close_val, 4),
        atr14=round(atr14_val, 4),
        sma200=round(sma200_val, 4),
        rsi14=round(rsi14_val, 2),
        dip_level=round(dip_level, 4),
        stop_price=round(stop_price, 4),
        take_profit=round(take_profit, 4),
    )


def generate_signals(cfg: StrategyConfig, price_cache: PriceCache) -> list[Signal]:
    """Run the signal pipeline for the full watchlist; return passing signals."""
    from buy_the_sauce.sec.metrics import compute_quality
    import csv

    today = date.today().isoformat()

    # Load watchlist
    watchlist_path = cfg.watchlist_path
    tickers: list[str] = []
    try:
        with open(watchlist_path, newline="") as fh:
            reader = csv.DictReader(fh)
            tickers = [row["ticker"].strip().upper() for row in reader if row.get("ticker")]
    except FileNotFoundError:
        log.warning("Watchlist not found at %s", watchlist_path)
        return []

    signals: list[Signal] = []
    for ticker in tickers:
        # Fundamentals gate
        if cfg.fundamentals_enabled:
            try:
                qr = compute_quality(ticker, cfg.min_quality_score)
                if not qr.pass_flag:
                    log.info("%s: failed fundamentals gate (score=%.2f)", ticker, qr.score)
                    continue
            except Exception as exc:
                log.warning("%s: fundamentals check error: %s", ticker, exc)
                continue

        sig = _generate_signal_for(ticker, cfg, price_cache, today)
        if sig:
            log.info("SIGNAL: %s close=%.2f rsi=%.1f", ticker, sig.close, sig.rsi14)
            signals.append(sig)

    return signals
