"""Render the daily trade plan as a Markdown or Rich-formatted string."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from buy_the_sauce.strategy.dip_signals import Signal


_HEADER = """\
# buy_the_sauce – Daily Trade Plan
**Date:** {date}  
**Mode:** {mode}  
**Signals:** {count}

| # | Ticker | Close | ATR14 | RSI14 | Stop | TP | Shares | Risk$ |
|---|--------|-------|-------|-------|------|----|--------|-------|
"""

_ROW = "| {n} | {ticker} | {close:.2f} | {atr14:.2f} | {rsi14:.1f} | {stop:.2f} | {tp:.2f} | {shares} | {risk:.0f} |\n"

_FOOTER = """
---
*Stop = {stop_mult}×ATR below entry · TP = 2R · Time-stop = {time_stop}d*  
*All prices indicative. Confirm in IB TWS before execution.*
"""


def render_trade_plan(signals: list["Signal"], dry_run: bool = True) -> str:
    """Return a Markdown trade plan string."""
    today = date.today().isoformat()
    mode = "DRY-RUN (no orders placed)" if dry_run else "LIVE – orders will be placed"

    header = _HEADER.format(date=today, mode=mode, count=len(signals))
    rows = "".join(
        _ROW.format(
            n=i + 1,
            ticker=sig.ticker,
            close=sig.close,
            atr14=sig.atr14,
            rsi14=sig.rsi14,
            stop=sig.stop_price,
            tp=sig.take_profit,
            shares=sig.shares,
            risk=sig.risk_amount,
        )
        for i, sig in enumerate(signals)
    )
    footer = _FOOTER.format(stop_mult=2, time_stop=25)
    return header + rows + footer
