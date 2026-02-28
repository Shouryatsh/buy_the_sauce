"""SEC EDGAR HTTP client with rate-limiting and proper User-Agent.

SEC requires:
  User-Agent: <Company Name> <App Name> <contact@email.com>
  Max 10 requests/second (we stay well under with a 0.15 s sleep).

Set BTS_SEC_USER_AGENT env var to override the default placeholder.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import httpx

log = logging.getLogger(__name__)

_BASE_URL = "https://data.sec.gov"
_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
_COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
_MIN_INTERVAL = 0.15  # seconds between requests (~6 req/s)


class EdgarClient:
    """Thin wrapper around httpx for SEC EDGAR data endpoints."""

    def __init__(self, user_agent: str | None = None) -> None:
        ua = user_agent or os.environ.get(
            "BTS_SEC_USER_AGENT",
            "BuyTheSauce ResearchBot contact@example.com",
        )
        self._client = httpx.Client(
            headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"},
            timeout=30.0,
        )
        self._last_request_time: float = 0.0

    def _get(self, url: str) -> Any:
        """GET with rate-limiting; returns parsed JSON."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < _MIN_INTERVAL:
            time.sleep(_MIN_INTERVAL - elapsed)
        log.debug("GET %s", url)
        resp = self._client.get(url)
        self._last_request_time = time.monotonic()
        resp.raise_for_status()
        return resp.json()

    def get_submissions(self, cik: int) -> dict:
        """Fetch submissions metadata for a company."""
        url = _SUBMISSIONS_URL.format(cik=cik)
        return self._get(url)

    def get_company_facts(self, cik: int) -> dict:
        """Fetch the full XBRL company-facts blob for a company."""
        url = _COMPANY_FACTS_URL.format(cik=cik)
        return self._get(url)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "EdgarClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
