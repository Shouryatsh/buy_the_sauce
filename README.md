# buy_the_sauce 🥫

> Automated US equities **buy-the-dip** trading system.  
> Broker: Interactive Brokers (IBKR) via `ib_insync` · Fundamentals: SEC XBRL · Storage: SQLite

---

## ⚠️ Safety First

- **Always start with paper trading** (IB Gateway on port `4002`).
- The system defaults to **dry-run** mode — no orders are placed unless you explicitly pass `--execute`.
- A `kill_switch: true` flag in `strategy.yaml` halts all order placement instantly.
- Read the [Safety Notes](#safety-notes) section before going live.

---

## Architecture

```
buy_the_sauce/
│
├── cli.py                   ← Typer CLI (daily-run / fetch-sec / signals / execute)
├── config/
│   ├── strategy.yaml        ← All strategy parameters
│   ├── watchlist.csv        ← Ticker universe (~50 symbols)
│   └── cik_map.csv          ← Ticker → SEC CIK mapping
│
├── storage/
│   ├── schema.sql           ← SQLite table definitions
│   └── db.py                ← CRUD helpers
│
├── sec/                     ← SEC EDGAR / XBRL pipeline
│   ├── edgar_client.py      ← Rate-limited HTTP client
│   ├── cik_map.py           ← Load / validate ticker→CIK
│   ├── company_facts.py     ← Fetch & normalise XBRL facts
│   └── metrics.py           ← Quality score (Buffett/Munger)
│
├── data/
│   └── prices.py            ← IBKR OHLCV retrieval + SQLite cache
│
├── strategy/
│   ├── indicators.py        ← SMA, RSI, ATR, rolling high
│   ├── dip_signals.py       ← Signal generation pipeline
│   └── risk.py              ← Position sizing & exposure checks
│
├── broker/
│   ├── ibkr.py              ← ib_insync connection wrapper
│   └── orders.py            ← Bracket order placement
│
└── reporting/
    └── trade_plan.py        ← Markdown daily trade plan
```

### Data Flow

```
Daily Run
   │
   ├─ fetch-sec  ─→  SEC EDGAR API ─→ SQLite (sec_facts, quality_scores)
   │
   ├─ prices     ─→  IBKR Gateway  ─→ SQLite (prices)
   │
   ├─ signals    ─→  indicators + quality gate ─→ Signal list
   │
   └─ execute    ─→  IBKR bracket orders ─→ SQLite (orders)
```

---

## Setup

### 1. Prerequisites

```bash
python >= 3.10
Interactive Brokers account (paper or live)
IB Gateway or TWS installed and running
```

### 2. Install

```bash
git clone https://github.com/Shouryatsh/buy_the_sauce.git
cd buy_the_sauce
pip install -e ".[dev]"
```

### 3. IB Gateway / TWS (Paper Trading)

1. Download [IB Gateway](https://www.interactivebrokers.com/en/trading/ibgateway.php).
2. Log in with your paper-trading credentials.
3. Go to **Configure → Settings → API → Settings**:
   - Enable *Active X and Socket Clients*.
   - Socket port: `4002` (paper) or `4001` (live).
   - Allow connections from `127.0.0.1`.
4. Leave IB Gateway running before executing any CLI commands that touch IBKR.

### 4. Environment Variables

No secrets are embedded in code. Override via environment or a `.env` file (never commit `.env`):

```bash
# SEC EDGAR user-agent (required – SEC policy)
export BTS_SEC_USER_AGENT="YourName YourApp contact@youremail.com"

# IBKR connection (optional overrides for config values)
export IB_HOST=127.0.0.1
export IB_PORT=4002
export IB_CLIENT_ID=1

# SQLite DB location (default: bts.db in working directory)
export BTS_DB_PATH=/path/to/bts.db
```

---

## Configuration

Edit `src/buy_the_sauce/config/strategy.yaml` to change any parameter:

```yaml
# Strategy defaults (all overridable)
sma_period: 200           # Trend gate
rsi_threshold: 40.0       # Confirmation
dip_atr_multiplier: 2.0   # Dip trigger: close ≤ (20D high − 2×ATR14)
stop_atr_multiplier: 2.0  # Stop-loss: entry − 2×ATR14
take_profit_r: 2.0        # Take-profit: entry + 2R
cooldown_trading_days: 10 # No re-entry within N trading days
time_stop_days: 25        # Force exit after N trading days

risk_per_trade_pct: 1.0   # % of equity to risk per trade
max_positions: 10         # Max concurrent open positions
account_equity: 100000.0  # Fallback if broker query fails

kill_switch: false        # true → halt all order execution
```

### Watchlist & CIK Map

- **`config/watchlist.csv`** – one ticker per line (header: `ticker`). Default: ~50 large-cap US equities.
- **`config/cik_map.csv`** – `ticker,cik` pairs for SEC lookups. Add rows for any new tickers:

```csv
ticker,cik
AAPL,320193
MSFT,789019
```

Find a company's CIK at [efts.sec.gov](https://efts.sec.gov/LATEST/search-index).

---

## Running the System

### Dry-Run (default – safe, no orders)

```bash
# End-to-end pipeline, prints trade plan, places NO orders
bts daily-run

# Just see today's signals
bts signals

# Refresh the SEC fundamentals cache only
bts fetch-sec
```

### Execute Mode (places real / paper orders)

```bash
# Explicitly enable order placement
bts daily-run --execute

# Or run only the order step
bts execute
```

### Verbose Logging

```bash
bts daily-run --verbose
```

---

## Strategy Logic

### Signal Conditions (all must be true)

| # | Condition | Default |
|---|-----------|---------|
| 1 | **Fundamentals pass** | Quality score ≥ 0.6 |
| 2 | **Trend gate** | Close > SMA(200) |
| 3 | **Dip trigger** | Close ≤ 20D-High − 2×ATR14 |
| 4 | **Confirmation** | RSI(14) < 40 |
| 5 | **Cooldown** | No order in same symbol within 10 trading days |

### Exit Rules (Bracket Order)

| Exit | Logic |
|------|-------|
| Stop-loss | Entry − 2×ATR14 |
| Take-profit | Entry + 2R (R = stop distance) |
| Time-stop | 25 trading days (Good-Till-Date on parent order) |

### Position Sizing

```
risk_dollar = account_equity × (risk_per_trade_pct / 100)
shares      = floor(risk_dollar / stop_distance_per_share)
```

---

## Fundamentals Quality Gate (SEC XBRL)

The quality score (0–1) is a weighted average of five Buffett/Munger-inspired sub-scores:

| Metric | Weight | Source Tag |
|--------|--------|-----------|
| ROIC / ROE | 45% | `NetIncomeLoss`, `StockholdersEquity` |
| FCF consistency | 20% | `NetCashProvidedByUsedInOperatingActivities`, CapEx |
| Leverage / interest coverage | 15% | `OperatingIncomeLoss`, `InterestExpense` |
| Gross margin stability | 10% | `Revenues`, `GrossProfit` |
| Share count trend | 10% | `CommonStockSharesOutstanding` |

Data is fetched from `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json` and cached locally in SQLite.

---

## SEC Data Usage

SEC EDGAR requires a descriptive `User-Agent` header:

```
User-Agent: <Company/Name> <App> <email>
```

Set `BTS_SEC_USER_AGENT` accordingly. The client enforces ≤ 6 requests/second (SEC allows 10/s).

---

## Idempotency

Before placing an order the system checks the `orders` table. If a signal for the same ticker and date already has a recorded order, it is skipped. Safe to re-run multiple times per day.

---

## Safety Notes

1. **Paper trade first.** Validate signals, fills and PnL for at least one month before live trading.
2. **Kill switch.** Set `kill_switch: true` in `strategy.yaml` to stop all order placement immediately without changing code.
3. **No secrets in code.** Use environment variables for any credentials.
4. **IBKR pre-conditions.** Ensure sufficient buying power and margin before executing. The system does not check available margin beyond basic position count.
5. **Liquidity.** The default watchlist contains large-cap US equities; lower-liquidity symbols may have wide spreads that hurt fills.
6. **Not financial advice.** This is a research scaffold. Past backtested performance does not guarantee future results.

---

## Development

```bash
# Run tests
pytest

# Lint
ruff check src/ tests/

# Type-check
mypy src/
```

---

## License

MIT