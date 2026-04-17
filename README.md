# Portfolio Dashboard

Interactive stock portfolio dashboard aggregating holdings across Schwab, Fidelity, and Robinhood. Live prices via Yahoo Finance. No API keys required.

---

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 18 + Vite + Tailwind CSS + Recharts |
| Backend | Python FastAPI + SQLAlchemy |
| Database | SQLite (file: `backend/portfolio.db`) |
| Market Data | yfinance (Yahoo Finance — free, no key) |

---

## Quick Start

**Prerequisites:** Python 3.10+, Node.js 18+

```bash
# One command to start everything:
bash run.sh
```

Then open **http://localhost:5173**

To load test data immediately, click **Import Holdings → Load Mock Data** in the UI, or hit the API directly:
```bash
curl -X POST http://localhost:8000/api/load-mock-data
```

---

## Manual Setup

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r ../requirements.txt
uvicorn main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

API docs auto-generated at **http://localhost:8000/docs**

---

## Uploading Your Data

### Schwab (Positions Export)
1. Log in → Accounts → select account → **Positions** tab
2. Click **Export** (top right of positions table)
3. Save as CSV → upload in dashboard under **Import Holdings → Charles Schwab**

Expected format:
```
"Symbol","Description","Quantity","Price","Price Change $","Price Change %","Market Value","Day Change $","Day Change %","Cost Basis","Gain/Loss $","Gain/Loss %",...
"AAPL","Apple Inc","45","$175.23",...
```

### Fidelity (Portfolio Export)
1. Log in → Accounts → **Portfolio** tab
2. Click **Download** → **Positions** as CSV
3. Upload under **Import Holdings → Fidelity 401K**

Expected format:
```
Account Number,Account Name,Symbol,Description,Quantity,Last Price,...,Cost Basis Total,...
```

### Robinhood (Transaction History)
Robinhood does not export current positions directly — it exports transaction history, which the backend uses to reconstruct positions via **FIFO cost basis**.

1. Log in → Account → **Statements & History** → **Download** CSV
2. Upload under **Import Holdings → Robinhood**

The app will:
- Reconstruct shares held by netting all buys and sells per ticker
- Calculate cost basis using FIFO (first purchased lots are sold first)
- Flag estimated cost basis as "FIFO Est." in the table

---

## Cost Basis Labels

| Label | Meaning |
|---|---|
| **Exact** | Directly from brokerage export |
| **FIFO Est.** | Reconstructed from Robinhood transaction history |
| **Manual** | You edited it directly in the dashboard |
| **Unknown** | No cost basis data available |

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/holdings` | All holdings (filterable by broker, account_type, ticker) |
| POST | `/api/holdings` | Add a holding manually |
| PUT | `/api/holdings/{id}` | Update shares or cost basis |
| DELETE | `/api/holdings/{id}` | Remove a holding |
| GET | `/api/portfolio/summary` | Aggregate portfolio stats |
| GET | `/api/charts/{ticker}?period=1y` | Price chart for a stock |
| GET | `/api/charts/portfolio/value?period=1y` | Portfolio value over time |
| GET | `/api/allocation` | Allocation by position |
| POST | `/api/upload/schwab` | Upload Schwab CSV |
| POST | `/api/upload/fidelity` | Upload Fidelity CSV |
| POST | `/api/upload/robinhood` | Upload Robinhood CSV |
| POST | `/api/load-mock-data` | Load built-in test data |

All period options: `1d`, `7d`, `ytd`, `1y`, `5y`

---

## Project Structure

```
portfolio-dashboard/
├── backend/
│   ├── main.py              # FastAPI app + all routes
│   ├── database.py          # SQLAlchemy models + DB setup
│   ├── models.py            # Pydantic request/response schemas
│   ├── market_data.py       # yfinance wrapper + caching
│   ├── calculations.py      # Return math (isolated, testable)
│   └── ingestion/
│       ├── schwab.py        # Schwab CSV parser
│       ├── fidelity.py      # Fidelity CSV parser
│       └── robinhood.py     # Robinhood transactions → FIFO positions
├── frontend/
│   ├── src/
│   │   ├── App.jsx          # Root component + state management
│   │   ├── api.js           # All axios calls to backend
│   │   └── components/
│   │       ├── SummaryCards.jsx    # Top KPI strip
│   │       ├── HoldingsTable.jsx   # Sortable positions table
│   │       ├── PortfolioChart.jsx  # Area chart: portfolio over time
│   │       ├── AllocationChart.jsx # Donut chart: position weights
│   │       ├── StockModal.jsx      # Drill-down chart per ticker
│   │       ├── EditModal.jsx       # Edit cost basis inline
│   │       ├── FilterBar.jsx       # Broker/account/ticker filters
│   │       └── UploadPanel.jsx     # CSV upload + mock data loader
│   └── ...config files
├── data/mock/               # Sample CSVs for all 3 brokers
├── requirements.txt
└── run.sh
```

---

## Troubleshooting

**"No data" in portfolio chart** — requires holdings loaded first. The chart is built by summing each ticker's historical price × your share count.

**Slow first load** — yfinance fetches 5Y of price history on first request. Subsequent calls use the SQLite cache (5-min TTL for current price, 24h for historical).

**Robinhood shows wrong cost basis** — if your transaction export is incomplete (missing early purchases), the FIFO reconstruction will be off. Use the pencil icon in the table to manually override the cost basis for any position.

**CORS error in browser** — make sure the backend is running on port 8000. Vite proxies `/api` requests automatically.
