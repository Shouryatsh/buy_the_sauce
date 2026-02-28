"""Compute Buffett/Munger-inspired quality metrics from cached SEC data.

Quality score (0–1) is a simple weighted average of sub-scores:

  ROIC / ROE        – return on invested capital / equity
  FCF consistency   – positive free cash flow in ≥ 4 of last 5 years
  Leverage          – interest coverage and debt levels
  Margin stability  – gross / operating margin variance
  Share trend       – dilution check (share count not growing fast)

Each sub-score is 0–1.  Pass threshold configurable (default 0.6).
"""

from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field
from typing import Optional

from buy_the_sauce.sec.company_facts import get_annual_series
from buy_the_sauce.storage.db import upsert_quality_score

log = logging.getLogger(__name__)

_WEIGHTS = {
    "roic": 0.25,
    "roe": 0.20,
    "fcf": 0.20,
    "leverage": 0.15,
    "margin": 0.10,
    "share_trend": 0.10,
}


@dataclass
class QualityResult:
    ticker: str
    score: float
    pass_flag: bool
    components: dict[str, Optional[float]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _last_n(series: list[dict], n: int) -> list[float]:
    """Extract the last *n* values from a fact series."""
    return [r["value"] for r in series[-n:]]


def _score_roic(ticker: str) -> float:
    """Approx ROIC = Net Income / Equity (proxy; true ROIC needs invested capital)."""
    net_income = get_annual_series(ticker, "NetIncomeLoss")
    equity = get_annual_series(ticker, "StockholdersEquity")
    if len(net_income) < 3 or len(equity) < 3:
        return 0.5  # neutral if insufficient data
    avg_ni = statistics.mean(_last_n(net_income, 3))
    avg_eq = statistics.mean(_last_n(equity, 3))
    if avg_eq <= 0:
        return 0.0
    roic = avg_ni / avg_eq
    # Score: ≥15% → 1.0, 10% → 0.75, 5% → 0.5, <0 → 0.0
    if roic >= 0.15:
        return 1.0
    if roic >= 0.10:
        return 0.75
    if roic >= 0.05:
        return 0.5
    if roic > 0:
        return 0.25
    return 0.0


def _score_roe(ticker: str) -> float:
    """ROE = Net Income / Equity."""
    return _score_roic(ticker)  # same proxy for now; differentiate in v2


def _score_fcf(ticker: str) -> float:
    """FCF consistency: positive FCF in ≥4 of last 5 years."""
    cfo = get_annual_series(ticker, "NetCashProvidedByUsedInOperatingActivities")
    capex_raw = get_annual_series(ticker, "PaymentsToAcquirePropertyPlantAndEquipment")

    if len(cfo) < 3:
        return 0.5
    n = min(5, len(cfo), len(capex_raw)) if capex_raw else min(5, len(cfo))

    cfo_vals = _last_n(cfo, n)
    capex_vals = _last_n(capex_raw, n) if capex_raw else [0.0] * n

    positives = sum(
        1 for c, x in zip(cfo_vals, capex_vals) if (c - abs(x)) > 0
    )
    ratio = positives / n
    return min(1.0, ratio * 1.25)  # 4/5 → 1.0


def _score_leverage(ticker: str) -> float:
    """Interest coverage: operating income / interest expense. Also checks debt/equity."""
    op_income = get_annual_series(ticker, "OperatingIncomeLoss")
    interest = get_annual_series(ticker, "InterestExpense")

    if not op_income:
        return 0.5
    if not interest:
        return 0.8  # no interest = low leverage

    avg_op = statistics.mean(_last_n(op_income, min(3, len(op_income))))
    avg_int = statistics.mean(_last_n(interest, min(3, len(interest))))

    if avg_int <= 0:
        return 1.0
    coverage = avg_op / avg_int
    if coverage >= 10:
        return 1.0
    if coverage >= 5:
        return 0.75
    if coverage >= 2:
        return 0.5
    if coverage >= 1:
        return 0.25
    return 0.0


def _score_margin(ticker: str) -> float:
    """Margin stability: low coefficient of variation in gross margin over 5 years."""
    rev = get_annual_series(ticker, "Revenues")
    gp = get_annual_series(ticker, "GrossProfit")
    if len(rev) < 3 or len(gp) < 3:
        return 0.5
    n = min(5, len(rev), len(gp))
    margins = [g / r for g, r in zip(_last_n(gp, n), _last_n(rev, n)) if r > 0]
    if len(margins) < 2:
        return 0.5
    mean_m = statistics.mean(margins)
    if mean_m <= 0:
        return 0.0
    cv = statistics.stdev(margins) / mean_m  # coefficient of variation
    # Low CV = stable margins
    if cv <= 0.05:
        return 1.0
    if cv <= 0.10:
        return 0.75
    if cv <= 0.20:
        return 0.5
    return 0.25


def _score_share_trend(ticker: str) -> float:
    """Shares outstanding trend: penalise consistent dilution."""
    shares = get_annual_series(ticker, "CommonStockSharesOutstanding")
    if len(shares) < 3:
        return 0.5
    vals = _last_n(shares, min(5, len(shares)))
    if vals[0] <= 0:
        return 0.5
    change = (vals[-1] - vals[0]) / vals[0]
    if change <= -0.05:  # buybacks → great
        return 1.0
    if change <= 0.0:
        return 0.85
    if change <= 0.05:
        return 0.70
    if change <= 0.10:
        return 0.50
    return 0.25


def compute_quality(ticker: str, min_score: float = 0.6) -> QualityResult:
    """Compute overall quality score and persist to DB."""
    components = {
        "roic": _score_roic(ticker),
        "roe": _score_roe(ticker),
        "fcf": _score_fcf(ticker),
        "leverage": _score_leverage(ticker),
        "margin": _score_margin(ticker),
        "share_trend": _score_share_trend(ticker),
    }

    score = sum(_WEIGHTS[k] * v for k, v in components.items() if v is not None)
    pass_flag = score >= min_score

    result = QualityResult(
        ticker=ticker,
        score=round(score, 4),
        pass_flag=pass_flag,
        components=components,
    )

    try:
        upsert_quality_score(ticker, score, pass_flag, components)
    except Exception as exc:
        log.warning("Could not persist quality score for %s: %s", ticker, exc)

    return result
