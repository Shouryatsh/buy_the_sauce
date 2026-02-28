"""Load and validate the ticker → CIK mapping from the bundled CSV file.

The CSV lives at config/cik_map.csv and has two columns: ticker, cik.
Users can extend it freely; CIKs are 10-digit zero-padded integers on SEC
but we store them as plain integers here.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

log = logging.getLogger(__name__)

_DEFAULT_MAP_PATH = Path(__file__).parent.parent / "config" / "cik_map.csv"


def load_cik_map(path: Path | str | None = None) -> dict[str, int]:
    """Return {ticker: cik} from the CSV mapping file.

    Raises FileNotFoundError if the file does not exist.
    Raises ValueError if any row is malformed.
    """
    p = Path(path) if path else _DEFAULT_MAP_PATH
    if not p.exists():
        raise FileNotFoundError(f"CIK map not found: {p}")

    mapping: dict[str, int] = {}
    with p.open(newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            ticker = row.get("ticker", "").strip().upper()
            raw_cik = row.get("cik", "").strip()
            if not ticker or not raw_cik:
                log.warning("Skipping malformed CIK map row: %s", row)
                continue
            try:
                cik = int(raw_cik)
            except ValueError as exc:
                raise ValueError(f"Invalid CIK for {ticker!r}: {raw_cik!r}") from exc
            mapping[ticker] = cik

    log.debug("Loaded %d ticker→CIK mappings from %s", len(mapping), p)
    return mapping


def validate_cik_map(mapping: dict[str, int]) -> list[str]:
    """Return a list of warning strings for suspicious entries."""
    warnings: list[str] = []
    for ticker, cik in mapping.items():
        if cik <= 0:
            warnings.append(f"{ticker}: CIK must be positive (got {cik})")
        if not ticker.isalpha() and "." not in ticker:
            warnings.append(f"Unusual ticker format: {ticker!r}")
    return warnings
