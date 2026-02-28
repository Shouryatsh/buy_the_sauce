"""CLI entry-point for buy_the_sauce.

Commands
--------
daily-run   End-to-end pipeline (fetch prices → signals → optional execute)
fetch-sec   Pull/refresh SEC fundamentals cache for the watchlist
signals     Generate and print today's dip signals
execute     Place bracket orders for signalled tickers (requires --execute flag)
"""

from __future__ import annotations

import logging
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.logging import RichHandler

from buy_the_sauce.config.loader import load_config
from buy_the_sauce.storage.db import init_db
from buy_the_sauce.sec.cik_map import load_cik_map
from buy_the_sauce.sec.edgar_client import EdgarClient
from buy_the_sauce.sec.company_facts import fetch_and_cache_facts
from buy_the_sauce.sec.metrics import compute_quality
from buy_the_sauce.data.prices import PriceCache
from buy_the_sauce.strategy.dip_signals import generate_signals
from buy_the_sauce.strategy.risk import size_position
from buy_the_sauce.broker.ibkr import IbkrConnection
from buy_the_sauce.broker.orders import place_bracket_order
from buy_the_sauce.reporting.trade_plan import render_trade_plan

app = typer.Typer(help="buy_the_sauce – automated dip-buying scaffold")
console = Console()


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(rich_tracebacks=True, show_time=False)],
    )


# ---------------------------------------------------------------------------
# daily-run
# ---------------------------------------------------------------------------

@app.command("daily-run")
def daily_run(
    config_path: str = typer.Option("src/buy_the_sauce/config/strategy.yaml", help="Path to strategy config"),
    execute: bool = typer.Option(False, "--execute", help="Actually place orders (default: dry-run)"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run the full end-to-end pipeline."""
    _setup_logging(verbose)
    log = logging.getLogger("bts.daily_run")

    cfg = load_config(config_path)
    if cfg.kill_switch:
        console.print("[bold red]Kill switch is active – exiting.[/bold red]")
        raise typer.Exit(1)

    log.info("Initialising database …")
    init_db()

    log.info("Loading CIK map …")
    cik_map = load_cik_map()

    log.info("Refreshing SEC fundamentals cache …")
    client = EdgarClient()
    for ticker, cik in cik_map.items():
        try:
            fetch_and_cache_facts(client, ticker, cik)
        except Exception as exc:
            log.warning("SEC fetch failed for %s: %s", ticker, exc)

    log.info("Fetching prices …")
    price_cache = PriceCache(cfg)
    price_cache.refresh_all(cik_map.keys())

    log.info("Generating signals …")
    signals = generate_signals(cfg, price_cache)

    if not signals:
        console.print("[green]No signals today.[/green]")
        return

    # Position sizing
    account_equity = cfg.account_equity
    sized = [size_position(s, account_equity, cfg) for s in signals]

    # Render trade plan
    plan_text = render_trade_plan(sized, dry_run=not execute)
    console.print(plan_text)

    if not execute:
        console.print("\n[yellow]Dry-run mode – pass --execute to place orders.[/yellow]")
        return

    log.info("Connecting to IBKR …")
    conn = IbkrConnection(cfg)
    conn.connect()
    for trade in sized:
        place_bracket_order(conn, trade, cfg)
    conn.disconnect()
    log.info("Done.")


# ---------------------------------------------------------------------------
# fetch-sec
# ---------------------------------------------------------------------------

@app.command("fetch-sec")
def fetch_sec(
    config_path: str = typer.Option("src/buy_the_sauce/config/strategy.yaml"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Pull/refresh SEC XBRL fundamentals for all watchlist tickers."""
    _setup_logging(verbose)
    log = logging.getLogger("bts.fetch_sec")

    init_db()
    cik_map = load_cik_map()
    client = EdgarClient()

    for ticker, cik in cik_map.items():
        log.info("Fetching %s (CIK %s) …", ticker, cik)
        try:
            fetch_and_cache_facts(client, ticker, cik)
        except Exception as exc:
            log.warning("Failed %s: %s", ticker, exc)

    console.print("[green]SEC cache refreshed.[/green]")


# ---------------------------------------------------------------------------
# signals
# ---------------------------------------------------------------------------

@app.command("signals")
def signals_cmd(
    config_path: str = typer.Option("src/buy_the_sauce/config/strategy.yaml"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Generate and print today's dip signals (no orders)."""
    _setup_logging(verbose)
    cfg = load_config(config_path)
    price_cache = PriceCache(cfg)
    price_cache.refresh_all(load_cik_map().keys())
    signals = generate_signals(cfg, price_cache)
    if not signals:
        console.print("No signals today.")
        return
    sized = [size_position(s, cfg.account_equity, cfg) for s in signals]
    console.print(render_trade_plan(sized, dry_run=True))


# ---------------------------------------------------------------------------
# execute
# ---------------------------------------------------------------------------

@app.command("execute")
def execute_cmd(
    config_path: str = typer.Option("src/buy_the_sauce/config/strategy.yaml"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Place bracket orders for all current signals. Always requires explicit invocation."""
    _setup_logging(verbose)
    log = logging.getLogger("bts.execute")

    cfg = load_config(config_path)
    if cfg.kill_switch:
        console.print("[bold red]Kill switch is active – exiting.[/bold red]")
        raise typer.Exit(1)

    price_cache = PriceCache(cfg)
    price_cache.refresh_all(load_cik_map().keys())
    signals = generate_signals(cfg, price_cache)

    if not signals:
        console.print("No signals – nothing to execute.")
        return

    sized = [size_position(s, cfg.account_equity, cfg) for s in signals]
    conn = IbkrConnection(cfg)
    conn.connect()
    for trade in sized:
        place_bracket_order(conn, trade, cfg)
    conn.disconnect()
    log.info("All orders submitted.")


if __name__ == "__main__":
    app()
