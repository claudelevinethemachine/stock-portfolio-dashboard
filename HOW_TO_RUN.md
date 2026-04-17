# How to Run the Dashboard — Step by Step

No coding experience needed. Follow this exactly and it'll work.

---

## Before You Start (One-Time Setup)

You need two free programs installed. You probably already have Python.
Check first before installing.

### Check if Python is installed
1. Press **Cmd + Space** to open Spotlight
2. Type **Terminal** and press **Enter** — a black/white text window opens
3. Type this and press Enter:
   ```
   python3 --version
   ```
4. If you see something like `Python 3.11.4` — you're good. Skip to the Node check.
5. If you see an error — go to **https://python.org/downloads**, click the big yellow "Download Python" button, install it like any app.

### Check if Node.js is installed
In Terminal, type:
```
node --version
```
If you see something like `v20.11.0` — you're good.
If you see an error — go to **https://nodejs.org**, click "LTS" (the green button), install it.

---

## Starting the Dashboard

Every time you want to open the dashboard, do these 4 steps:

**Step 1 — Open Terminal**
Press Cmd + Space → type Terminal → press Enter

**Step 2 — Navigate to the folder**
You need to tell Terminal where your project folder is. The easiest way:

- Open **Finder**
- Find your **"Stock Portfolio Dashboard"** folder
- Right-click it (or two-finger click)
- Hold the **Option key** — you'll see "Copy 'Stock Portfolio Dashboard' as Pathname"
- Click that

Now in Terminal, type `cd ` (with a space after it), then paste what you copied (Cmd+V):
```
cd [paste your path here]
```
Press Enter.

**Step 3 — Run the app**
Type this and press Enter:
```
bash run.sh
```
The first time you run this it'll take about 1–2 minutes to download everything it needs. You'll see a lot of text scrolling by — that's normal.

When you see this in the terminal:
```
[startup] Background price pre-fetch started for XX tickers.
```
The app is loading your data. When you see:
```
[market_data] Cache warmed: XX/XX tickers ready.
```
Prices are loaded and ready.

**Step 4 — Open the dashboard**
Open any browser (Chrome, Safari, etc.) and go to:
```
http://localhost:5173
```

**To stop it:** Click back in Terminal and press **Ctrl + C** (hold Control, press C).

---

## Your Holdings — How They Load

Your CSV files are already in the project folder. When the server starts and the database is empty, it automatically imports all 4 files:

| File | Account |
|---|---|
| `Individual-Positions-2026-04-12-152012.csv` | Schwab Individual Brokerage (38 holdings) |
| `Roth Contributory IRA-Positions-2026-04-12-152021.csv` | Schwab Roth IRA (18 holdings) |
| `fidelity.csv` | Fidelity 401K (11 holdings) |
| `robinhood.csv` | Robinhood Brokerage (30 holdings) |

**Total: 97 positions across all accounts.**

You do not need to manually upload anything. Just start the app and wait for prices to load (~30–60 seconds on first launch).

---

## Uploading New CSV Exports

When you export fresh CSVs from your brokerages, you can upload them through the dashboard:

1. Click **"Import Holdings"** near the top of the page
2. Use the appropriate button for each file:
   - **Charles Schwab** — handles any Schwab account (Individual, Roth IRA, etc.). Account type is auto-detected from the filename. Upload each account file separately.
   - **Fidelity 401K** — for the NetBenefits export
   - **Robinhood** — accepts both the positions export and transaction history

3. For each: click the button, pick the file, watch for the green confirmation toast at the bottom right.

**Reset & Re-import button** — If something went wrong or you want to start fresh: click "Import Holdings" → "Reset & Re-import from CSV files". This clears everything and re-imports from the CSV files in the project folder.

---

## What You're Looking At

### The Top Strip (Summary Cards)
Seven cards across the top. Left to right:
- **Portfolio Value** — total current market value of everything
- **Total Return** — how much you've made (or lost) vs what you paid in
- **24h** — how much the whole portfolio moved today
- **7 Day** — last 7 days
- **YTD** — since January 1st
- **1 Year** — last 12 months
- **5 Year** — last 5 years

Green = up, Red = down. The dollar figure is the actual $ gain/loss. The percentage is below it.

### Holdings Table
Every position you own, one row each. The columns:

- **Ticker** — click any ticker to open a chart just for that stock
- **Broker** — color-coded badge (blue=Schwab, green=Fidelity, yellow=Robinhood)
- **Account** — which account type (Individual Brokerage, Roth IRA, 401K)
- **Shares** — how many you own
- **Price** — live current price
- **Mkt Value** — what it's worth right now
- **Cost Basis** — what you paid for it
- **Total Return** — $ and % gain/loss for that position
- **24h through 5Y** — period returns for that stock

Click any **column header** to sort. Click again to reverse.

The **pencil icon** on any row lets you manually correct the cost basis if it's wrong.

### Filters (just above the table)
- **Search box** — type a ticker to find it instantly
- **All Brokers** dropdown — filter by Schwab, Fidelity, or Robinhood
- **All Accounts** dropdown — filter by account type

### Dividend Income (collapsible panel)
Click it to expand. Shows:
- Total estimated annual dividend income
- Monthly equivalent
- Yield on cost (what you're earning vs what you paid)
- Yield on value (what you're earning vs current prices)
- Every dividend-paying position sorted by income

Note: this takes 10–20 seconds on first load because it looks up every ticker.

### Portfolio Value Chart
Your total portfolio value over time. Toggle 1D / 7D / YTD / 1Y / 5Y.

### Allocation Chart
The donut chart — two views:
- **By Position** — how much each stock represents
- **By Sector** — grouped by sector (Technology, Energy, Healthcare, etc.)

### Portfolio vs S&P 500 (bottom chart)
Both lines start at 0% on the left. Blue = your portfolio. Gray dashed = S&P 500. If your line is above the gray, you're beating the market for that period.

---

## Troubleshooting

**"This site can't be reached" when I go to localhost:5173**
The app isn't running. Go back to Terminal and run `bash run.sh` again.

**The numbers say "—" everywhere**
Prices are still loading. Wait 30–60 seconds and refresh (Cmd+R).

**"No holdings found"**
The database is empty and no CSVs were found. Make sure your CSV files are in the "Stock Portfolio Dashboard" folder (same level as `run.sh`), then restart.

**The table loads but prices are wrong or missing for some tickers**
Yahoo Finance doesn't have data on every stock (some OTC stocks, foreign listings, bankruptcies). Those will show "—". Everything else loads correctly.

**I closed Terminal by accident**
Open Terminal again and run `bash run.sh` again from the same folder.

**I want to start fresh / re-import my latest CSVs**
Replace the CSV files in the project folder with your new exports, then:
- Click "Import Holdings" in the dashboard → "Reset & Re-import from CSV files"

OR in Terminal (stop the app first):
```
rm backend/portfolio.db
bash run.sh
```
