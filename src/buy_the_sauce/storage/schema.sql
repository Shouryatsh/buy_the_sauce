-- buy_the_sauce SQLite schema
-- Run via: python -m buy_the_sauce.storage.db  (or called automatically on init)

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- ── Prices ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS prices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker      TEXT    NOT NULL,
    date        TEXT    NOT NULL,   -- ISO-8601 YYYY-MM-DD
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL    NOT NULL,
    volume      INTEGER,
    UNIQUE (ticker, date)
);

CREATE INDEX IF NOT EXISTS idx_prices_ticker_date ON prices (ticker, date);

-- ── SEC fundamentals (raw company-facts cache) ───────────────────────────
CREATE TABLE IF NOT EXISTS sec_facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker      TEXT    NOT NULL,
    cik         TEXT    NOT NULL,
    tag         TEXT    NOT NULL,   -- XBRL tag, e.g. "NetIncomeLoss"
    unit        TEXT    NOT NULL,   -- e.g. "USD"
    period_end  TEXT    NOT NULL,   -- YYYY-MM-DD
    value       REAL    NOT NULL,
    form        TEXT,               -- filing form, e.g. "10-K"
    fetched_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (ticker, tag, period_end, form)
);

CREATE INDEX IF NOT EXISTS idx_sec_facts_ticker ON sec_facts (ticker);

-- ── Quality scores ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS quality_scores (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker          TEXT    NOT NULL,
    computed_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    score           REAL    NOT NULL,   -- 0.0 – 1.0
    pass_flag       INTEGER NOT NULL,   -- 1 = pass, 0 = fail
    roic_score      REAL,
    roe_score       REAL,
    fcf_score       REAL,
    leverage_score  REAL,
    margin_score    REAL,
    share_trend_score REAL,
    UNIQUE (ticker, computed_at)
);

-- ── Signals ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS signals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker          TEXT    NOT NULL,
    signal_date     TEXT    NOT NULL,   -- YYYY-MM-DD
    close           REAL,
    atr14           REAL,
    sma200          REAL,
    rsi14           REAL,
    dip_level       REAL,
    stop_price      REAL,
    take_profit     REAL,
    shares          INTEGER,
    risk_amount     REAL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (ticker, signal_date)
);

-- ── Orders / trades ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker          TEXT    NOT NULL,
    ibkr_order_id   INTEGER,
    signal_date     TEXT    NOT NULL,
    entry_price     REAL,
    stop_price      REAL,
    take_profit     REAL,
    shares          INTEGER,
    status          TEXT    NOT NULL DEFAULT 'pending',  -- pending/filled/cancelled
    opened_at       TEXT,
    closed_at       TEXT,
    pnl             REAL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_orders_ticker ON orders (ticker);
