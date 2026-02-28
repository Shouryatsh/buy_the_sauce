"""Retrieve and normalise XBRL company-facts from SEC EDGAR.

We pull the tags we care about for fundamental analysis and store them
in the SQLite cache via storage.db.upsert_sec_fact.
"""

from __future__ import annotations

import logging
from typing import Any

from buy_the_sauce.sec.edgar_client import EdgarClient
from buy_the_sauce.storage.db import upsert_sec_fact

log = logging.getLogger(__name__)

# XBRL tags of interest (us-gaap namespace).
# Extend this list to add more metrics.
TAGS_OF_INTEREST = [
    "NetIncomeLoss",
    "Revenues",
    "GrossProfit",
    "OperatingIncomeLoss",
    "EarningsPerShareDiluted",
    "CommonStockSharesOutstanding",
    "LongTermDebt",
    "CashAndCashEquivalentsAtCarryingValue",
    "NetCashProvidedByUsedInOperatingActivities",
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "StockholdersEquity",
    "InterestExpense",
]


def _extract_annual_series(facts_blob: dict, tag: str) -> list[dict[str, Any]]:
    """Return a list of {period_end, value, form} for a given tag (10-K only)."""
    try:
        units = facts_blob["facts"]["us-gaap"][tag]["units"]
    except KeyError:
        return []

    rows: list[dict] = []
    for unit_key, entries in units.items():
        for entry in entries:
            form = entry.get("form", "")
            if form not in ("10-K", "10-K/A"):
                continue
            end = entry.get("end", "")
            val = entry.get("val")
            if end and val is not None:
                rows.append({"period_end": end, "value": float(val), "unit": unit_key, "form": form})

    # Deduplicate by period_end keeping most recent filing
    seen: dict[str, dict] = {}
    for r in rows:
        key = r["period_end"]
        if key not in seen:
            seen[key] = r
    return sorted(seen.values(), key=lambda r: r["period_end"])


def fetch_and_cache_facts(client: EdgarClient, ticker: str, cik: int) -> None:
    """Fetch company facts for *cik* and store relevant series in SQLite."""
    log.info("Fetching SEC facts for %s (CIK %d) …", ticker, cik)
    blob = client.get_company_facts(cik)

    for tag in TAGS_OF_INTEREST:
        series = _extract_annual_series(blob, tag)
        if not series:
            log.debug("%s: no data for tag %s", ticker, tag)
            continue
        for row in series:
            upsert_sec_fact(
                ticker=ticker,
                cik=str(cik),
                tag=tag,
                unit=row["unit"],
                period_end=row["period_end"],
                value=row["value"],
                form=row["form"],
            )
        log.debug("%s: cached %d rows for %s", ticker, len(series), tag)


def get_annual_series(ticker: str, tag: str) -> list[dict]:
    """Read cached annual series from SQLite (sorted ascending by period_end)."""
    from buy_the_sauce.storage.db import fetch_sec_facts
    return fetch_sec_facts(ticker, tag)
