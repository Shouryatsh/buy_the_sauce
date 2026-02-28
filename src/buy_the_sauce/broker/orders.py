"""Bracket order placement via ib_insync.

A bracket order consists of:
  - Parent:  limit buy at market close (or last close)
  - Child 1: stop-loss order
  - Child 2: take-profit limit order

Idempotency: we check the `orders` table before submitting; if a signal
for the same ticker and date already has a submitted order, we skip it.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import TYPE_CHECKING, Any

from buy_the_sauce.storage.db import record_order, recent_order_dates

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from buy_the_sauce.broker.ibkr import IbkrConnection
    from buy_the_sauce.config.loader import StrategyConfig
    from buy_the_sauce.strategy.dip_signals import Signal


def _already_submitted(ticker: str, signal_date: str) -> bool:
    """Check DB to avoid duplicate order submissions (idempotency guard)."""
    recent = recent_order_dates(ticker, limit=5)
    return signal_date in recent


def place_bracket_order(
    conn: "IbkrConnection",
    signal: "Signal",
    cfg: "StrategyConfig",
) -> None:
    """Place a bracket order for *signal* via *conn*."""
    if signal.shares <= 0:
        log.warning("%s: 0 shares – skipping order.", signal.ticker)
        return

    today = date.today().isoformat()

    if _already_submitted(signal.ticker, today):
        log.info("%s: order already submitted today – skipping (idempotency).", signal.ticker)
        return

    try:
        import ib_insync  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError("ib_insync is not installed") from exc

    ib = conn.ib
    contract = ib_insync.Stock(signal.ticker, "SMART", "USD")
    ib.qualifyContracts(contract)

    # Build bracket: parent market/limit, SL stop, TP limit
    bracket = ib.bracketOrder(
        action="BUY",
        quantity=signal.shares,
        limitPrice=round(signal.close, 2),
        takeProfitPrice=round(signal.take_profit, 2),
        stopLossPrice=round(signal.stop_price, 2),
    )

    parent, take_profit_order, stop_loss_order = bracket

    # Add time-stop as a Good-Till-Date on parent (approximate – N calendar days)
    from datetime import timedelta

    tif_date = (date.today() + timedelta(days=int(cfg.time_stop_days * 1.4))).strftime("%Y%m%d")
    parent.tif = "GTD"
    parent.goodTillDate = tif_date

    submitted_ids: list[int] = []
    for order in bracket:
        trade = ib.placeOrder(contract, order)
        submitted_ids.append(trade.order.orderId)
        log.info(
            "%s: placed order %d (%s qty=%d)",
            signal.ticker,
            trade.order.orderId,
            trade.order.orderType,
            trade.order.totalQuantity,
        )

    # Persist to DB
    record_order(
        ticker=signal.ticker,
        signal_date=today,
        data={
            "ibkr_order_id": submitted_ids[0] if submitted_ids else None,
            "entry_price": signal.close,
            "stop_price": signal.stop_price,
            "take_profit": signal.take_profit,
            "shares": signal.shares,
            "status": "pending",
            "opened_at": today,
        },
    )
    log.info("%s: bracket order submitted (parent_id=%s).", signal.ticker, submitted_ids[0] if submitted_ids else "?")
