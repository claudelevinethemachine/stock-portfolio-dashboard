"""
Stock Portfolio Dashboard — FastAPI Backend
Run: uvicorn main:app --reload --port 8000
"""
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional
import json
import threading

from database import get_db, create_tables, SessionLocal, Holding, Transaction
from models import (
    HoldingCreate, HoldingUpdate, HoldingResponse,
    PortfolioSummary, ChartResponse, ChartPoint,
    AllocationItem, UploadResponse
)
from market_data import (
    get_price_metrics, get_chart_data, get_bulk_metrics,
    get_dividend_info, fetch_dividend_info_live,
    get_sector_info, fetch_sector_info_live,
    get_benchmark_chart, prefetch_status,
    _classify_asset_type, KNOWN_BONDS,
)
from calculations import enrich_holding, build_portfolio_summary
from ingestion.schwab import parse_schwab_positions
from ingestion.fidelity import parse_fidelity_positions
from ingestion.robinhood import parse_robinhood_auto

app = FastAPI(title="Portfolio Dashboard API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    create_tables()
    db = SessionLocal()
    try:
        count = db.query(Holding).count()
        if count == 0:
            print("[startup] Database is empty — scanning for CSV files to import...")
            _auto_import_csvs(db)
            count = db.query(Holding).count()
        else:
            print(f"[startup] {count} holdings already in database.")

        # Pre-warm the price cache in a background thread.
        # This fetches all current prices ONCE and stores them in SQLite before
        # the first browser request arrives — eliminates the 429 storm on page load.
        if count > 0:
            tickers = list(set(h.ticker for h in db.query(Holding).all()))
            t = threading.Thread(
                target=_warm_cache_background,
                args=(tickers,),
                daemon=True,
            )
            t.start()
            print(f"[startup] Background price pre-fetch started for {len(tickers)} tickers.")
    finally:
        db.close()


def _warm_cache_background(tickers):
    """
    Background thread: fetches prices for all tickers in batches at startup.
    Waits 3 seconds between batches to stay under Yahoo Finance rate limits.
    Total time: ~30-45 seconds for a full portfolio.
    Open the browser AFTER you see '[market_data] Pre-warm complete' in the terminal.
    """
    import time as _time
    _time.sleep(2)   # Let server fully start before firing yfinance
    from market_data import prefetch_all_prices
    db = SessionLocal()
    try:
        prefetch_all_prices(db, tickers)
        print("[startup] ✓ Prices ready. Open http://localhost:5173 in your browser.")
    except Exception as e:
        print(f"[startup] Background pre-fetch error: {e}")
    finally:
        db.close()


def _auto_import_csvs(db):
    """
    Scan the project root folder for CSV files and auto-import them.
    Detects Schwab, Fidelity, and Robinhood formats by reading the file header.
    Account type for Schwab is inferred from the filename.
    """
    import os
    from ingestion.schwab import parse_schwab_positions
    from ingestion.fidelity import parse_fidelity_positions
    from ingestion.robinhood import parse_robinhood_auto

    # backend/ lives one level below the project root
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    csv_files = [f for f in os.listdir(project_root) if f.lower().endswith(".csv")]
    if not csv_files:
        print("[startup] No CSV files found in project folder.")
        return

    total_imported = 0
    for filename in sorted(csv_files):
        # Skip the mock data CSVs in data/mock/
        filepath = os.path.join(project_root, filename)
        try:
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

            # Detect format by inspecting the first few lines
            preview = "\n".join(content.replace("\ufeff", "").split("\n")[:6]).lower()

            holdings = []
            errors = []
            source = ""

            # ── Schwab format ──────────────────────────────────────────────
            # Header contains "qty (quantity)" or "asset type" alongside "symbol"
            if ("qty (quantity)" in preview or "asset type" in preview) and "symbol" in preview:
                fname_lower = filename.lower()
                if "roth" in fname_lower:
                    acct_type = "Roth IRA"
                elif "ira" in fname_lower:
                    acct_type = "IRA"
                elif "401" in fname_lower:
                    acct_type = "401K"
                else:
                    acct_type = "Individual Brokerage"
                holdings, errors = parse_schwab_positions(content, acct_type)
                source = f"Schwab ({acct_type})"

            # ── Fidelity NetBenefits (401k) ────────────────────────────────
            # Header has "ticker" and "cost basis total"
            elif "ticker" in preview and "cost basis total" in preview:
                holdings, errors = parse_fidelity_positions(content)
                source = "Fidelity 401K"

            # ── Standard Fidelity brokerage export ────────────────────────
            elif "account number" in preview and "symbol" in preview and "cost basis" in preview:
                holdings, errors = parse_fidelity_positions(content)
                source = "Fidelity Brokerage"

            # ── Robinhood (positions or transactions) ─────────────────────
            elif "average cost" in preview and ("equity" in preview or "shares" in preview):
                holdings, errors = parse_robinhood_auto(content)
                source = "Robinhood Positions"

            elif "trans code" in preview or "activity date" in preview:
                holdings, errors = parse_robinhood_auto(content)
                source = "Robinhood Transactions"

            else:
                print(f"[startup] Could not detect format for {filename} — skipping")
                continue

            if holdings:
                count = _upsert_holdings(db, holdings)
                total_imported += count
                print(f"[startup] ✓ {source}: imported {len(holdings)} holdings from {filename}"
                      + (f" ({len(errors)} warnings)" if errors else ""))
            else:
                print(f"[startup] ✗ {source}: 0 holdings parsed from {filename}"
                      + (f" — errors: {errors[:2]}" if errors else ""))

        except Exception as e:
            print(f"[startup] Error reading {filename}: {e}")

    print(f"[startup] Auto-import complete. {total_imported} new holdings added.")


# ── Status endpoint ───────────────────────────────────────────────────────────

@app.get("/api/status")
def get_app_status(db: Session = Depends(get_db)):
    """Returns pre-warm status so the frontend can show a loading indicator."""
    holding_count = db.query(Holding).count()
    return {
        **prefetch_status,
        "holding_count": holding_count,
        "prices_ready": prefetch_status.get("phase") == "complete",
    }


# ── Holdings CRUD ──────────────────────────────────────────────────────────────

@app.get("/api/holdings", response_model=List[HoldingResponse])
def get_holdings(
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    ticker: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    if ticker:
        q = q.filter(Holding.ticker.ilike(f"%{ticker}%"))

    rows = q.all()
    if not rows:
        return []

    tickers = list(set(r.ticker for r in rows))
    all_metrics = get_bulk_metrics(db, tickers)

    enriched = [enrich_holding(r, all_metrics.get(r.ticker, {})) for r in rows]

    # Calculate weights
    total_mv = sum(h.market_value or 0 for h in enriched)
    for h in enriched:
        if total_mv > 0 and h.market_value:
            h.weight_pct = round((h.market_value / total_mv) * 100, 2)

    return enriched


@app.get("/api/holdings/{holding_id}", response_model=HoldingResponse)
def get_holding(holding_id: int, db: Session = Depends(get_db)):
    row = db.query(Holding).filter(Holding.id == holding_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Holding not found")
    metrics = get_price_metrics(db, row.ticker)
    return enrich_holding(row, metrics)


@app.post("/api/holdings", response_model=HoldingResponse)
def add_holding(holding: HoldingCreate, db: Session = Depends(get_db)):
    row = Holding(
        broker=holding.broker,
        account_type=holding.account_type,
        ticker=holding.ticker.upper(),
        name=holding.name,
        shares=holding.shares,
        cost_basis_total=holding.cost_basis_total,
        cost_basis_per_share=holding.cost_basis_per_share,
        cost_basis_method=holding.cost_basis_method or "manual",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    metrics = get_price_metrics(db, row.ticker)
    return enrich_holding(row, metrics)


@app.put("/api/holdings/{holding_id}", response_model=HoldingResponse)
def update_holding(holding_id: int, update: HoldingUpdate, db: Session = Depends(get_db)):
    row = db.query(Holding).filter(Holding.id == holding_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Holding not found")

    if update.cost_basis_total is not None:
        row.cost_basis_total = update.cost_basis_total
        if row.shares:
            row.cost_basis_per_share = update.cost_basis_total / row.shares
        row.cost_basis_method = "manual"
    if update.cost_basis_per_share is not None:
        row.cost_basis_per_share = update.cost_basis_per_share
        if row.shares:
            row.cost_basis_total = update.cost_basis_per_share * row.shares
        row.cost_basis_method = "manual"
    if update.shares is not None:
        row.shares = update.shares

    db.commit()
    db.refresh(row)
    metrics = get_price_metrics(db, row.ticker)
    return enrich_holding(row, metrics)


@app.delete("/api/holdings/{holding_id}")
def delete_holding(holding_id: int, db: Session = Depends(get_db)):
    row = db.query(Holding).filter(Holding.id == holding_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Holding not found")
    db.delete(row)
    db.commit()
    return {"message": "Deleted"}


@app.delete("/api/holdings")
def clear_all_holdings(broker: Optional[str] = Query(None), db: Session = Depends(get_db)):
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    count = q.count()
    q.delete()
    db.commit()
    return {"message": f"Deleted {count} holdings"}


# ── Portfolio summary ──────────────────────────────────────────────────────────

@app.get("/api/portfolio/summary", response_model=PortfolioSummary)
def get_portfolio_summary(
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    rows = q.all()
    if not rows:
        return PortfolioSummary(
            total_market_value=0, total_cost_basis=0,
            total_return_dollar=0, total_return_pct=0,
            day_return_dollar=0, day_return_pct=0,
            week_return_dollar=0, week_return_pct=0,
            ytd_return_dollar=0, ytd_return_pct=0,
            one_year_return_dollar=0, one_year_return_pct=0,
            five_year_return_dollar=0, five_year_return_pct=0,
            holding_count=0, brokers=[],
        )

    tickers = list(set(r.ticker for r in rows))
    all_metrics = get_bulk_metrics(db, tickers)
    enriched = [enrich_holding(r, all_metrics.get(r.ticker, {})) for r in rows]
    return build_portfolio_summary(enriched)


# ── Charts ─────────────────────────────────────────────────────────────────────

@app.get("/api/charts/{ticker}", response_model=ChartResponse)
def get_stock_chart(
    ticker: str,
    period: str = Query("1y", regex="^(1d|7d|ytd|1y|5y)$"),
    db: Session = Depends(get_db),
):
    data = get_chart_data(db, ticker.upper(), period)
    return ChartResponse(
        ticker=ticker.upper(),
        period=period,
        data=[ChartPoint(date=d["date"], value=d["close"]) for d in data],
    )


@app.get("/api/charts/portfolio/value")
def get_portfolio_value_chart(
    period: str = Query("1y", regex="^(1d|7d|ytd|1y|5y)$"),
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns portfolio total value over time by summing individual stock charts
    weighted by current share count.
    """
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    holdings = q.all()

    if not holdings:
        return {"period": period, "data": []}

    # Get chart data for each unique ticker
    from collections import defaultdict
    ticker_shares = defaultdict(float)
    for h in holdings:
        ticker_shares[h.ticker] += h.shares

    # Aggregate price series
    date_totals: dict = {}
    for ticker, shares in ticker_shares.items():
        chart = get_chart_data(db, ticker, period)
        for point in chart:
            dt = point["date"]
            if dt not in date_totals:
                date_totals[dt] = 0.0
            date_totals[dt] += point["close"] * shares

    sorted_data = [
        {"date": dt, "value": round(val, 2)}
        for dt, val in sorted(date_totals.items())
    ]

    return {"period": period, "data": sorted_data}


# ── Allocation ─────────────────────────────────────────────────────────────────

@app.get("/api/allocation", response_model=List[AllocationItem])
def get_allocation(
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    rows = q.all()
    if not rows:
        return []

    tickers = list(set(r.ticker for r in rows))
    all_metrics = get_bulk_metrics(db, tickers)

    items = []
    for r in rows:
        metrics = all_metrics.get(r.ticker, {})
        price = metrics.get("current_price")
        mv = (price * r.shares) if price else 0.0
        items.append({"ticker": r.ticker, "name": r.name, "mv": mv, "broker": r.broker})

    total = sum(i["mv"] for i in items)
    allocation = [
        AllocationItem(
            ticker=i["ticker"],
            name=i["name"],
            market_value=round(i["mv"], 2),
            weight_pct=round((i["mv"] / total * 100), 2) if total > 0 else 0,
            broker=i["broker"],
        )
        for i in items
    ]
    return sorted(allocation, key=lambda x: x.market_value, reverse=True)


# ── Asset Type Allocation ──────────────────────────────────────────────────────

@app.get("/api/asset-allocation")
def get_asset_allocation(
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Groups holdings by asset type (Stock / ETF / Mutual Fund).
    asset_type comes from the metrics cache (set by yfinance fast_info.quote_type
    during pre-warm). Falls back to 'Stock' if not yet cached.
    """
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    rows = q.all()
    if not rows:
        return []

    tickers     = list(set(r.ticker for r in rows))
    all_metrics = get_bulk_metrics(db, tickers)

    # Map internal yfinance type codes → user-friendly labels
    TYPE_LABELS = {
        "EQUITY":     "Stock",
        "ETF":        "ETF",
        "MUTUALFUND": "Mutual Fund",
        "BOND":       "Bond",
    }

    buckets: dict = {}   # label → {market_value, count, tickers}
    total_mv = 0.0

    for r in rows:
        metrics = all_metrics.get(r.ticker, {})
        price   = metrics.get("current_price")
        mv      = (price * r.shares) if price else 0.0
        total_mv += mv

        # asset_type may be missing from stale cache entries — fall back to
        # the heuristic classifier so this endpoint always returns real data.
        raw_type = metrics.get("asset_type")
        if not raw_type:
            raw_type = _classify_asset_type(r.ticker)
            if r.ticker in KNOWN_BONDS:
                raw_type = "BOND"
        label = TYPE_LABELS.get(raw_type, "Other")

        if label not in buckets:
            buckets[label] = {"asset_type": label, "market_value": 0.0, "count": 0, "tickers": []}
        buckets[label]["market_value"] += mv
        buckets[label]["count"]        += 1
        buckets[label]["tickers"].append(r.ticker)

    result = []
    for b in buckets.values():
        result.append({
            "asset_type":   b["asset_type"],
            "market_value": round(b["market_value"], 2),
            "weight_pct":   round((b["market_value"] / total_mv * 100), 2) if total_mv > 0 else 0,
            "count":        b["count"],
            "tickers":      sorted(set(b["tickers"])),
        })

    return sorted(result, key=lambda x: x["market_value"], reverse=True)


# ── Benchmark ─────────────────────────────────────────────────────────────────

@app.get("/api/benchmark")
def get_benchmark(
    period: str = Query("1y", regex="^(1d|7d|ytd|1y|5y)$"),
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns portfolio % return vs S&P 500 (SPY) % return, both normalized to
    0% at the start of the period. Used for the benchmark comparison chart.
    """
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    holdings = q.all()

    if not holdings:
        return {"period": period, "portfolio": [], "spy": []}

    # Build portfolio value series
    from collections import defaultdict
    ticker_shares = defaultdict(float)
    for h in holdings:
        ticker_shares[h.ticker] += h.shares

    date_totals: dict = {}
    for ticker, shares in ticker_shares.items():
        chart = get_chart_data(db, ticker, period)
        for point in chart:
            dt = point["date"]
            date_totals[dt] = date_totals.get(dt, 0.0) + point["close"] * shares

    portfolio_series = [{"date": dt, "value": round(val, 2)} for dt, val in sorted(date_totals.items())]

    # Normalize portfolio to % return from first point
    portfolio_pct = []
    if portfolio_series:
        base = portfolio_series[0]["value"]
        if base > 0:
            portfolio_pct = [
                {"date": p["date"], "value": round(((p["value"] - base) / base) * 100, 2)}
                for p in portfolio_series
            ]

    # Get SPY for same period
    spy_raw = get_benchmark_chart(db, period)
    spy_pct = []
    if spy_raw:
        base = spy_raw[0]["close"]
        if base > 0:
            spy_pct = [
                {"date": p["date"], "value": round(((p["close"] - base) / base) * 100, 2)}
                for p in spy_raw
            ]

    return {"period": period, "portfolio": portfolio_pct, "spy": spy_pct}


# ── Dividends ──────────────────────────────────────────────────────────────────

@app.get("/api/dividends/summary")
def get_dividends_summary(
    broker: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns dividend info for every holding: yield, annual income per position,
    and portfolio-level totals.
    """
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    if account_type:
        q = q.filter(Holding.account_type == account_type)
    holdings = q.all()

    if not holdings:
        return {"total_annual_income": 0, "yield_on_cost": 0, "yield_on_value": 0, "holdings": []}

    # Get current prices for yield-on-value calculations
    tickers = list(set(h.ticker for h in holdings))
    all_metrics = get_bulk_metrics(db, tickers)

    results = []
    total_annual_income = 0.0
    total_market_value = 0.0
    total_cost_basis = 0.0

    for h in holdings:
        div_info = fetch_dividend_info_live(db, h.ticker)  # user-triggered, OK to call yfinance
        metrics = all_metrics.get(h.ticker, {})
        current_price = metrics.get("current_price")
        market_value = (current_price * h.shares) if current_price else 0.0

        annual_div_per_share = div_info.get("annual_div_per_share", 0.0)
        annual_income = round(annual_div_per_share * h.shares, 2)

        # Yield on cost = annual income / cost basis
        yoc = 0.0
        if h.cost_basis_total and h.cost_basis_total > 0 and annual_income > 0:
            yoc = round((annual_income / h.cost_basis_total) * 100, 3)

        # Yield on current value
        yov = div_info.get("forward_yield_pct", 0.0)

        total_annual_income += annual_income
        total_market_value += market_value
        total_cost_basis += h.cost_basis_total or 0.0

        results.append({
            "id": h.id,
            "ticker": h.ticker,
            "name": h.name,
            "broker": h.broker,
            "shares": h.shares,
            "annual_div_per_share": annual_div_per_share,
            "annual_income": annual_income,
            "forward_yield_pct": yov,
            "yield_on_cost_pct": yoc,
        })

    # Sort by annual income descending
    results.sort(key=lambda x: x["annual_income"], reverse=True)

    yield_on_value = round((total_annual_income / total_market_value) * 100, 3) if total_market_value > 0 else 0.0
    yield_on_cost = round((total_annual_income / total_cost_basis) * 100, 3) if total_cost_basis > 0 else 0.0

    return {
        "total_annual_income": round(total_annual_income, 2),
        "yield_on_cost": yield_on_cost,
        "yield_on_value": yield_on_value,
        "holdings": results,
    }


# ── Sectors ────────────────────────────────────────────────────────────────────

@app.get("/api/sectors")
def get_sectors(
    broker: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Groups holdings by sector. Returns sector-level allocation data.
    """
    q = db.query(Holding)
    if broker:
        q = q.filter(Holding.broker == broker)
    holdings = q.all()

    if not holdings:
        return []

    tickers = list(set(h.ticker for h in holdings))
    all_metrics = get_bulk_metrics(db, tickers)

    sector_totals: dict = {}
    total_mv = 0.0

    for h in holdings:
        metrics = all_metrics.get(h.ticker, {})
        price = metrics.get("current_price")
        mv = (price * h.shares) if price else 0.0
        total_mv += mv

        sector_info = fetch_sector_info_live(db, h.ticker)  # user-triggered, OK to call yfinance
        sector = sector_info.get("sector", "Unknown")

        if sector not in sector_totals:
            sector_totals[sector] = {"sector": sector, "market_value": 0.0, "tickers": []}
        sector_totals[sector]["market_value"] += mv
        sector_totals[sector]["tickers"].append(h.ticker)

    result = []
    for s in sector_totals.values():
        result.append({
            "sector": s["sector"],
            "market_value": round(s["market_value"], 2),
            "weight_pct": round((s["market_value"] / total_mv) * 100, 2) if total_mv > 0 else 0,
            "tickers": sorted(set(s["tickers"])),
        })

    return sorted(result, key=lambda x: x["market_value"], reverse=True)


# ── Upload endpoints ───────────────────────────────────────────────────────────

@app.post("/api/upload/schwab", response_model=UploadResponse)
async def upload_schwab(
    file: UploadFile = File(...),
    account_type: str = Form("auto"),
    replace: bool = Form(False),
    db: Session = Depends(get_db),
):
    content = (await file.read()).decode("utf-8", errors="replace")

    # Auto-detect account type from filename so the user doesn't have to specify it.
    # "Roth Contributory IRA-Positions-..." → Roth IRA
    # "Individual-Positions-..." → Individual Brokerage
    if account_type in ("auto", "Brokerage", ""):
        fname_lower = (file.filename or "").lower()
        if "roth" in fname_lower:
            account_type = "Roth IRA"
        elif "traditional" in fname_lower or ("ira" in fname_lower and "roth" not in fname_lower):
            account_type = "IRA"
        elif "401" in fname_lower:
            account_type = "401K"
        elif "individual" in fname_lower:
            account_type = "Individual Brokerage"
        else:
            account_type = "Individual Brokerage"

    holdings, errors = parse_schwab_positions(content, account_type)

    if replace:
        db.query(Holding).filter(Holding.broker == "Schwab").delete()
        db.commit()

    added = _upsert_holdings(db, holdings)
    return UploadResponse(
        message=f"Schwab import complete ({account_type}).",
        holdings_added=added,
        tickers=[h["ticker"] for h in holdings],
        errors=errors,
    )


@app.post("/api/upload/fidelity", response_model=UploadResponse)
async def upload_fidelity(
    file: UploadFile = File(...),
    replace: bool = Form(False),
    db: Session = Depends(get_db),
):
    content = (await file.read()).decode("utf-8", errors="replace")
    holdings, errors = parse_fidelity_positions(content)

    if replace:
        db.query(Holding).filter(Holding.broker == "Fidelity").delete()
        db.commit()

    added = _upsert_holdings(db, holdings)
    return UploadResponse(
        message=f"Fidelity import complete.",
        holdings_added=added,
        tickers=[h["ticker"] for h in holdings],
        errors=errors,
    )


@app.post("/api/upload/robinhood", response_model=UploadResponse)
async def upload_robinhood(
    file: UploadFile = File(...),
    replace: bool = Form(False),
    db: Session = Depends(get_db),
):
    content = (await file.read()).decode("utf-8", errors="replace")
    holdings, errors = parse_robinhood_auto(content)

    if replace:
        db.query(Holding).filter(Holding.broker == "Robinhood").delete()
        db.commit()

    added = _upsert_holdings(db, holdings)
    return UploadResponse(
        message=f"Robinhood import complete. Format auto-detected (positions or transaction history).",
        holdings_added=added,
        tickers=[h["ticker"] for h in holdings],
        errors=errors,
    )


@app.post("/api/reset-and-reimport")
def reset_and_reimport(db: Session = Depends(get_db)):
    """
    Clears all holdings and re-runs the CSV auto-import from the project folder.
    Use this if you uploaded files in the wrong order or with wrong account types.
    """
    # Clear everything
    db.query(Holding).delete()
    db.query(Transaction).delete()
    db.commit()

    # Re-import from CSVs
    _auto_import_csvs(db)
    count = db.query(Holding).count()

    # Kick off a background price pre-fetch
    if count > 0:
        tickers = list(set(h.ticker for h in db.query(Holding).all()))
        t = threading.Thread(target=_warm_cache_background, args=(tickers,), daemon=True)
        t.start()

    return {"message": f"Reset complete. {count} holdings imported from CSV files.", "count": count}


@app.post("/api/load-mock-data")
def load_mock_data(db: Session = Depends(get_db)):
    """Load built-in mock data for testing."""
    mock_holdings = [
        # Schwab Brokerage
        {"broker": "Schwab", "account_type": "Brokerage", "ticker": "AAPL", "name": "Apple Inc", "shares": 45.0, "cost_basis_total": 5850.00, "cost_basis_per_share": 130.00, "cost_basis_method": "exact"},
        {"broker": "Schwab", "account_type": "Brokerage", "ticker": "MSFT", "name": "Microsoft Corp", "shares": 20.0, "cost_basis_total": 5600.00, "cost_basis_per_share": 280.00, "cost_basis_method": "exact"},
        {"broker": "Schwab", "account_type": "Brokerage", "ticker": "NVDA", "name": "NVIDIA Corp", "shares": 15.0, "cost_basis_total": 6750.00, "cost_basis_per_share": 450.00, "cost_basis_method": "exact"},
        {"broker": "Schwab", "account_type": "Brokerage", "ticker": "GOOGL", "name": "Alphabet Inc", "shares": 10.0, "cost_basis_total": 1350.00, "cost_basis_per_share": 135.00, "cost_basis_method": "exact"},
        {"broker": "Schwab", "account_type": "Brokerage", "ticker": "AMZN", "name": "Amazon.com Inc", "shares": 12.0, "cost_basis_total": 1980.00, "cost_basis_per_share": 165.00, "cost_basis_method": "exact"},
        # Fidelity 401K
        {"broker": "Fidelity", "account_type": "401K", "ticker": "FXAIX", "name": "Fidelity 500 Index Fund", "shares": 85.234, "cost_basis_total": 12500.00, "cost_basis_per_share": 146.66, "cost_basis_method": "exact"},
        {"broker": "Fidelity", "account_type": "401K", "ticker": "VTI", "name": "Vanguard Total Stock ETF", "shares": 30.0, "cost_basis_total": 6300.00, "cost_basis_per_share": 210.00, "cost_basis_method": "exact"},
        {"broker": "Fidelity", "account_type": "401K", "ticker": "BND", "name": "Vanguard Total Bond ETF", "shares": 50.0, "cost_basis_total": 3750.00, "cost_basis_per_share": 75.00, "cost_basis_method": "exact"},
        # Robinhood
        {"broker": "Robinhood", "account_type": "Brokerage", "ticker": "TSLA", "name": "Tesla Inc", "shares": 8.0, "cost_basis_total": 2000.00, "cost_basis_per_share": 250.00, "cost_basis_method": "fifo"},
        {"broker": "Robinhood", "account_type": "Brokerage", "ticker": "META", "name": "Meta Platforms Inc", "shares": 6.0, "cost_basis_total": 1800.00, "cost_basis_per_share": 300.00, "cost_basis_method": "fifo"},
        {"broker": "Robinhood", "account_type": "Brokerage", "ticker": "SPY", "name": "SPDR S&P 500 ETF", "shares": 5.0, "cost_basis_total": 2250.00, "cost_basis_per_share": 450.00, "cost_basis_method": "exact"},
    ]

    # Clear existing mock data and reload
    db.query(Holding).delete()
    db.commit()

    added = _upsert_holdings(db, mock_holdings)
    return {"message": f"Mock data loaded: {added} holdings added"}


# ── Helpers ────────────────────────────────────────────────────────────────────

def _upsert_holdings(db: Session, holdings: list) -> int:
    """Insert or update holdings. Matches on (broker, account_type, ticker)."""
    count = 0
    for h in holdings:
        existing = (
            db.query(Holding)
            .filter(
                Holding.broker == h["broker"],
                Holding.account_type == h["account_type"],
                Holding.ticker == h["ticker"].upper(),
            )
            .first()
        )
        if existing:
            existing.shares = h["shares"]
            existing.name = h.get("name")
            existing.cost_basis_total = h.get("cost_basis_total")
            existing.cost_basis_per_share = h.get("cost_basis_per_share")
            existing.cost_basis_method = h.get("cost_basis_method", "exact")
        else:
            db.add(Holding(
                broker=h["broker"],
                account_type=h["account_type"],
                ticker=h["ticker"].upper(),
                name=h.get("name"),
                shares=h["shares"],
                cost_basis_total=h.get("cost_basis_total"),
                cost_basis_per_share=h.get("cost_basis_per_share"),
                cost_basis_method=h.get("cost_basis_method", "exact"),
            ))
            count += 1
    db.commit()
    return count
