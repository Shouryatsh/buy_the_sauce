"""Position sizing and exposure checks.

Sizing rule: risk a fixed percentage of account equity per trade.
  shares = floor(risk_dollar / stop_distance_per_share)
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from buy_the_sauce.config.loader import StrategyConfig
    from buy_the_sauce.strategy.dip_signals import Signal

log = logging.getLogger(__name__)


def size_position(signal: "Signal", account_equity: float, cfg: "StrategyConfig") -> "Signal":
    """Populate signal.shares and signal.risk_amount in-place and return it."""
    risk_dollar = account_equity * (cfg.risk_per_trade_pct / 100.0)
    stop_distance = signal.close - signal.stop_price

    if stop_distance <= 0:
        log.warning("%s: invalid stop distance (%.4f) – skipping sizing", signal.ticker, stop_distance)
        signal.shares = 0
        signal.risk_amount = 0.0
        return signal

    shares = math.floor(risk_dollar / stop_distance)
    if shares < 1:
        shares = 1

    signal.shares = shares
    signal.risk_amount = round(shares * stop_distance, 2)
    return signal


def check_exposure(existing_positions: int, cfg: "StrategyConfig") -> bool:
    """Return True if we are within the max-positions limit."""
    if existing_positions >= cfg.max_positions:
        log.warning(
            "Max positions reached (%d / %d) – skipping new entry",
            existing_positions,
            cfg.max_positions,
        )
        return False
    return True
