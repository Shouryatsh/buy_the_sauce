"""Config loader – reads strategy.yaml and exposes a typed Settings object."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class StrategyConfig(BaseModel):
    # Universe
    watchlist_path: str = "src/buy_the_sauce/config/watchlist.csv"
    cik_map_path: str = "src/buy_the_sauce/config/cik_map.csv"

    # Trend gate
    sma_period: int = 200

    # Dip trigger
    dip_lookback_days: int = 20
    dip_atr_multiplier: float = 2.0
    atr_period: int = 14

    # Confirmation
    rsi_period: int = 14
    rsi_threshold: float = 40.0

    # Cooldown
    cooldown_trading_days: int = 10

    # Exit / bracket
    stop_atr_multiplier: float = 2.0  # stop-loss distance = N * ATR
    take_profit_r: float = 2.0        # TP = R * stop distance
    time_stop_days: int = 25          # max holding period in trading days

    # Risk / sizing
    risk_per_trade_pct: float = 1.0   # % of equity to risk per trade
    max_positions: int = 10
    account_equity: float = 100_000.0  # overridden by live account query

    # IBKR connection
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 4002       # 4002 = paper gateway, 4001 = live gateway
    ibkr_client_id: int = 1

    # Safety
    kill_switch: bool = False
    dry_run_default: bool = True

    # Fundamentals quality gate
    fundamentals_enabled: bool = True
    min_quality_score: float = 0.6  # 0–1 composite score


def load_config(path: str | Path = "src/buy_the_sauce/config/strategy.yaml") -> StrategyConfig:
    """Load strategy config from YAML, falling back to defaults for missing keys."""
    p = Path(path)
    if not p.exists():
        return StrategyConfig()
    with p.open() as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}
    return StrategyConfig(**raw)
