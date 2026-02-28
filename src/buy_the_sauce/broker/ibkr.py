"""IBKR connection wrapper using ib_insync.

Reads connection settings from StrategyConfig (host, port, client_id).
Credentials are never stored; IBKR authenticates via IB Gateway / TWS
which must be running and configured for API access before calling connect().

Set env vars IB_HOST, IB_PORT, IB_CLIENT_ID to override config defaults.
"""

from __future__ import annotations

import logging
import os
from typing import Any, TYPE_CHECKING

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from buy_the_sauce.config.loader import StrategyConfig


class IbkrConnection:
    """Thin wrapper around ib_insync.IB."""

    def __init__(self, cfg: "StrategyConfig | None" = None) -> None:
        self._cfg = cfg
        self._ib: Any = None

    @property
    def ib(self) -> Any:
        if self._ib is None:
            raise RuntimeError("Not connected. Call connect() first.")
        return self._ib

    def connect(self) -> None:
        """Connect to IB Gateway / TWS."""
        try:
            import ib_insync  # type: ignore[import]
        except ImportError as exc:
            raise RuntimeError("ib_insync is not installed: pip install ib_insync") from exc

        host = os.environ.get("IB_HOST", self._cfg.ibkr_host if self._cfg else "127.0.0.1")
        port = int(os.environ.get("IB_PORT", self._cfg.ibkr_port if self._cfg else 4002))
        client_id = int(os.environ.get("IB_CLIENT_ID", self._cfg.ibkr_client_id if self._cfg else 1))

        log.info("Connecting to IBKR at %s:%d (clientId=%d) …", host, port, client_id)
        ib = ib_insync.IB()
        ib.connect(host, port, clientId=client_id, readonly=False)
        self._ib = ib
        log.info("Connected. Account: %s", ib.wrapper.accounts)

    def disconnect(self) -> None:
        if self._ib is not None:
            self._ib.disconnect()
            self._ib = None
            log.info("Disconnected from IBKR.")

    def fetch_historical_bars(
        self,
        ticker: str,
        duration: str = "1 Y",
        bar_size: str = "1 day",
    ) -> list:
        """Return a list of BarData objects for the given ticker."""
        import ib_insync  # type: ignore[import]

        contract = ib_insync.Stock(ticker, "SMART", "USD")
        bars = self.ib.reqHistoricalData(
            contract,
            endDateTime="",
            durationStr=duration,
            barSizeSetting=bar_size,
            whatToShow="ADJUSTED_LAST",
            useRTH=True,
            formatDate=1,
        )
        return bars

    def get_account_equity(self) -> float:
        """Return net liquidation value from the account summary."""
        values = self.ib.accountSummary()
        for av in values:
            if av.tag == "NetLiquidation":
                return float(av.value)
        return 0.0

    def __enter__(self) -> "IbkrConnection":
        self.connect()
        return self

    def __exit__(self, *args: Any) -> None:
        self.disconnect()
