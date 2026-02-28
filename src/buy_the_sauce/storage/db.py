"""SQLite database helpers."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from typing import Generator

log = logging.getLogger(__name__)

# Default DB path; override via BTS_DB_PATH env var.
_DEFAULT_DB = Path("bts.db")


def _db_path() -> Path:
    return Path(os.environ.get("BTS_DB_PATH", str(_DEFAULT_DB)))


def _schema_sql() -> str:
    schema = Path(__file__).parent / "schema.sql"
    return schema.read_text()


def init_db(path: Path | None = None) -> None:
    """Create all tables if they don't exist."""
    p = path or _db_path()
    log.debug("Initialising DB at %s", p)
    with sqlite3.connect(p) as conn:
        conn.executescript(_schema_sql())
    log.info("Database ready at %s", p)


@contextmanager
def get_conn(path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a SQLite connection with row_factory set."""
    p = path or _db_path()
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def upsert_price_row(
    ticker: str,
    date: str,
    open_: float | None,
    high: float | None,
    low: float | None,
    close: float,
    volume: int | None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO prices (ticker, date, open, high, low, close, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (ticker, date) DO UPDATE SET
                open=excluded.open, high=excluded.high, low=excluded.low,
                close=excluded.close, volume=excluded.volume
            """,
            (ticker, date, open_, high, low, close, volume),
        )


def fetch_prices(ticker: str, limit: int = 300) -> list[dict]:
    """Return price rows as list of dicts, newest-first."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM prices WHERE ticker=? ORDER BY date DESC LIMIT ?",
            (ticker, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_sec_fact(
    ticker: str,
    cik: str,
    tag: str,
    unit: str,
    period_end: str,
    value: float,
    form: str | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sec_facts (ticker, cik, tag, unit, period_end, value, form)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (ticker, tag, period_end, form) DO UPDATE SET value=excluded.value
            """,
            (ticker, cik, tag, unit, period_end, value, form),
        )


def fetch_sec_facts(ticker: str, tag: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sec_facts WHERE ticker=? AND tag=? ORDER BY period_end",
            (ticker, tag),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_quality_score(ticker: str, score: float, pass_flag: bool, components: dict) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO quality_scores
                (ticker, score, pass_flag, roic_score, roe_score, fcf_score,
                 leverage_score, margin_score, share_trend_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (ticker, computed_at) DO NOTHING
            """,
            (
                ticker,
                score,
                int(pass_flag),
                components.get("roic"),
                components.get("roe"),
                components.get("fcf"),
                components.get("leverage"),
                components.get("margin"),
                components.get("share_trend"),
            ),
        )


def record_signal(ticker: str, signal_date: str, data: dict) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO signals
                (ticker, signal_date, close, atr14, sma200, rsi14,
                 dip_level, stop_price, take_profit, shares, risk_amount)
            VALUES (:ticker, :signal_date, :close, :atr14, :sma200, :rsi14,
                    :dip_level, :stop_price, :take_profit, :shares, :risk_amount)
            ON CONFLICT (ticker, signal_date) DO NOTHING
            """,
            {"ticker": ticker, "signal_date": signal_date, **data},
        )


def record_order(ticker: str, signal_date: str, data: dict) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO orders
                (ticker, ibkr_order_id, signal_date, entry_price, stop_price,
                 take_profit, shares, status, opened_at)
            VALUES (:ticker, :ibkr_order_id, :signal_date, :entry_price,
                    :stop_price, :take_profit, :shares, :status, :opened_at)
            """,
            {"ticker": ticker, "signal_date": signal_date, **data},
        )


def recent_order_dates(ticker: str, limit: int = 30) -> list[str]:
    """Return signal_dates of recent orders for cooldown check."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT signal_date FROM orders WHERE ticker=? ORDER BY signal_date DESC LIMIT ?",
            (ticker, limit),
        ).fetchall()
    return [r["signal_date"] for r in rows]
