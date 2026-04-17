"""
Market data service using yfinance (Yahoo Finance).

Why yfinance instead of FMP?
  FMP changed their free tier to block /quote/{ticker} with HTTP 403.
  yfinance (Yahoo Finance unofficial API) is free, no API key needed, and
  supports our full ticker universe including ETFs, mutual funds, and OTC stocks.

Design: one yfinance call per ticker fetches 5Y daily history.
  From that single response we derive:
    - Current price + previous close + day change (24h)
    - Week / YTD / 1Y / 5Y return percentages
    - Chart data for all time periods (cached separately)

  For live intraday prices (during market hours), we also call fast_info.
  If that fails, we fall back to the most recent close from history.

  Rate limiting: 0.25s delay between tickers.
  91 tickers ≈ 23s total pre-warm time.
  Subsequent starts within 15 min use zero API calls (SQLite cache).
"""
import re
import json
import time
import datetime
import threading
import numpy as np
from typing import Optional, List, Dict

import yfinance as yf
import pandas as pd

from sqlalchemy.orm import Session
from database import PriceCache

# ── TTLs ──────────────────────────────────────────────────────────────────────
CURRENT_TTL_MINUTES     = 15
HIST_TTL_HOURS          = 24
UNAVAILABLE_TTL_MINUTES = 60

# Delay between individual yfinance calls (seconds).
# 0.25s = 91 tickers in ~23 seconds.
CALL_DELAY = 0.25

# Shared pre-warm status — read by /api/status
prefetch_status: Dict = {
    "phase":       "idle",
    "cached":      0,
    "total":       0,
    "unavailable": 0,
}

_api_lock = threading.Lock()


# ── Ticker validation ─────────────────────────────────────────────────────────

def _is_valid_ticker(ticker: str) -> bool:
    if not ticker:
        return False
    return bool(re.match(r'^[A-Z]{1,6}(\.[A-Z]{1,2})?$', ticker))


def _filter_valid_tickers(tickers: List[str]) -> List[str]:
    valid, skipped = [], []
    for t in tickers:
        (valid if _is_valid_ticker(t) else skipped).append(t)
    if skipped:
        print(f"[market_data] Skipping non-standard symbols: {skipped}")
    return valid


# ── SQLite cache ──────────────────────────────────────────────────────────────

def _cache_get(db: Session, ticker: str, key: str, ttl_minutes: int) -> Optional[dict]:
    entry = (
        db.query(PriceCache)
        .filter(PriceCache.ticker == ticker, PriceCache.cache_key == key)
        .first()
    )
    if not entry:
        return None
    age = (datetime.datetime.utcnow() - entry.cached_at).total_seconds() / 60
    if age > ttl_minutes:
        db.delete(entry)
        db.commit()
        return None
    return json.loads(entry.data)


def _cache_set(db: Session, ticker: str, key: str, data: dict):
    existing = (
        db.query(PriceCache)
        .filter(PriceCache.ticker == ticker, PriceCache.cache_key == key)
        .first()
    )
    payload = json.dumps(data)
    if existing:
        existing.data      = payload
        existing.cached_at = datetime.datetime.utcnow()
    else:
        db.add(PriceCache(ticker=ticker, cache_key=key, data=payload))
    db.commit()


# ── yfinance helpers ──────────────────────────────────────────────────────────

def _get_history_dates(hist: pd.DataFrame) -> np.ndarray:
    """
    Return a numpy array of datetime.date objects from the DataFrame index.
    Handles both timezone-aware and naive DatetimeIndex safely.
    """
    idx = hist.index
    if hasattr(idx, 'tz') and idx.tz is not None:
        converted = idx.tz_convert('America/New_York')
    else:
        converted = idx
    return np.array([ts.date() for ts in converted])


def _pct_return(current_price: float, closes: np.ndarray, dates: np.ndarray,
                ref_date: datetime.date) -> Optional[float]:
    """
    Find the most recent close on or before ref_date,
    return % change from there to current_price.
    """
    mask = dates <= ref_date
    if not mask.any():
        return None
    ref_price = float(closes[mask][-1])
    if ref_price <= 0:
        return None
    return round((current_price - ref_price) / ref_price * 100, 2)


# ── Known bond instruments ────────────────────────────────────────────────────
# yfinance quote_type only returns 'ETF' or 'MUTUALFUND' — it doesn't
# distinguish equity from fixed-income. This set overrides to 'BOND'
# so bond ETFs and bond mutual funds get their own allocation slice.
KNOWN_BONDS: set = {
    # Bond ETFs — Vanguard
    'BND', 'BNDX', 'BNDW', 'VGLT', 'VGIT', 'VGSH', 'VCLT', 'VCIT', 'VCSH',
    'BSV', 'BIV', 'BLV', 'VTIP', 'BNDX',
    # Bond ETFs — iShares / BlackRock
    'AGG', 'TLT', 'IEF', 'SHY', 'LQD', 'HYG', 'MBB', 'GOVT', 'SCHI',
    'SCHP', 'TIP', 'EMB', 'IAGG', 'FLOT', 'FLRN', 'SLQD', 'IGSB', 'IGIB',
    # Bond ETFs — SPDR / State Street
    'SPTL', 'SCHR', 'SCHO', 'SRLN', 'SPAB',
    # Bond ETFs — PIMCO
    'BOND', 'MINT', 'LDUR', 'STPZ', 'LTPZ',
    # Bond ETFs — Schwab
    'SCHZ', 'SCHI', 'SCHP',
    # Bond ETFs — Fidelity
    'FBND', 'FLTB', 'FISR',
    # Bond Mutual Funds — PIMCO
    'PTTRX', 'PTTAX', 'PTTPX', 'PTACX', 'PFUIX',
    # Bond Mutual Funds — Fidelity
    'FXNAX', 'FTBFX', 'FIBAX', 'FBIDX', 'FBIIX',
    # Bond Mutual Funds — Vanguard
    'VBTLX', 'VBLAX', 'VBILX', 'VBMFX', 'VBLTX',
    # Bond Mutual Funds — American Funds
    'AMDVX', 'ABNDX', 'BFTHX',
    # Bond Mutual Funds — other common
    'AREDX', 'ESPRX', 'PTTRX',
}


def _classify_asset_type(ticker: str) -> str:
    """
    Heuristic fallback for when yfinance fast_info.quote_type is unavailable.
    BOND check runs first — takes priority over ETF/MUTUALFUND classification.
    """
    if ticker in KNOWN_BONDS:
        return 'BOND'
    known_equity_etfs = {
        'VOO', 'VTI', 'VEA', 'VB', 'VO', 'VONG', 'VIGI',
        'SCHD', 'SCHG', 'DGRO', 'HDV', 'IAU', 'IEFA', 'IUSV',
        'DRIV', 'IDRV', 'ICLN', 'PBW', 'BETZ', 'ARKK', 'FNDF',
        'QQQ', 'SPY', 'IWM', 'GLD', 'SLV',
        'XLK', 'XLF', 'XLE', 'XLV', 'XLI', 'XLY', 'XLP', 'XLB', 'XLU',
    }
    if ticker in known_equity_etfs:
        return 'ETF'
    if len(ticker) == 5 and ticker.endswith('X'):
        return 'MUTUALFUND'
    return 'EQUITY'


def _yf_fetch(ticker: str) -> Optional[dict]:
    """
    Fetch all price data for ONE ticker using yfinance.
    Returns a dict with 'metrics' and 'chart_data' keys, or None on failure.

    One history() call covers metrics + all chart periods.
    We additionally try fast_info for a live price during market hours.
    """
    try:
        t = yf.Ticker(ticker)

        # Fetch 5Y daily history — single call, no API key needed
        hist = t.history(period='5y', interval='1d', auto_adjust=True, actions=False)

        if hist.empty or len(hist) < 2:
            return None

        dates  = _get_history_dates(hist)
        closes = hist['Close'].values.astype(float)

        # ── Live price + asset type from fast_info ────────────────────────────
        price      = None
        prev_close = None
        asset_type = _classify_asset_type(ticker)   # heuristic default
        try:
            fi = t.fast_info
            lp = fi.last_price
            pc = fi.previous_close
            if lp is not None and not np.isnan(float(lp)):
                price = float(lp)
            if pc is not None and not np.isnan(float(pc)):
                prev_close = float(pc)
            # quote_type: 'EQUITY', 'ETF', 'MUTUALFUND', 'CURRENCY', etc.
            qt = getattr(fi, 'quote_type', None)
            if qt:
                asset_type = str(qt).upper()
        except Exception:
            pass

        # Bond override: yfinance doesn't distinguish bond ETFs/funds from
        # equity ones via quote_type alone — apply known-bonds list on top.
        if ticker in KNOWN_BONDS:
            asset_type = 'BOND'

        if price is None:
            price = closes[-1]
        if prev_close is None:
            prev_close = closes[-2] if len(closes) >= 2 else closes[-1]

        day_dollar = price - prev_close
        day_pct    = (day_dollar / prev_close * 100) if prev_close > 0 else 0.0

        # ── Period returns ────────────────────────────────────────────────────
        today        = datetime.date.today()
        week_ago     = today - datetime.timedelta(days=7)
        ytd_start    = datetime.date(today.year, 1, 1)
        one_yr_ago   = today - datetime.timedelta(days=365)
        five_yr_ago  = today - datetime.timedelta(days=1825)

        metrics = {
            "current_price":               round(price,      4),
            "previous_close":              round(prev_close, 4),
            "day_return_dollar_per_share": round(day_dollar, 4),
            "day_return_pct":              round(day_pct,    2),
            "week_return_pct":             _pct_return(price, closes, dates, week_ago),
            "ytd_return_pct":              _pct_return(price, closes, dates, ytd_start),
            "one_year_return_pct":         _pct_return(price, closes, dates, one_yr_ago),
            "five_year_return_pct":        _pct_return(price, closes, dates, five_yr_ago),
            "asset_type":                  asset_type,
        }

        # ── Chart data (built from the same 5Y history) ───────────────────────
        # Store all points; the cache keys are sliced per period on retrieval.
        chart_all = [
            {"date": str(dates[i]) + "T00:00:00", "close": round(float(closes[i]), 4)}
            for i in range(len(dates))
        ]

        return {"metrics": metrics, "chart_all": chart_all}

    except Exception as e:
        print(f"[market_data] yfinance error for {ticker}: {e}")
        return None


def _slice_chart(chart_all: List[dict], period: str) -> List[dict]:
    """
    Slice the full 5Y chart down to the requested period.
    chart_all is sorted oldest-to-newest with ISO date strings.
    """
    if not chart_all:
        return []

    today     = datetime.date.today()
    week_ago  = today - datetime.timedelta(days=7)
    ytd_start = datetime.date(today.year, 1, 1)
    one_yr_ago = today - datetime.timedelta(days=365)

    cutoffs = {
        "7d":  week_ago.isoformat(),
        "ytd": ytd_start.isoformat(),
        "1y":  one_yr_ago.isoformat(),
        "5y":  "1900-01-01",   # all data
        "1d":  None,            # handled separately (intraday)
    }

    cutoff = cutoffs.get(period)
    if cutoff is None:
        return []   # 1d intraday not supported from daily history

    return [p for p in chart_all if p["date"][:10] >= cutoff]


# ── Bulk metrics — CACHE ONLY ─────────────────────────────────────────────────

def get_bulk_metrics(db: Session, tickers: List[str]) -> Dict[str, dict]:
    """
    Returns cached price metrics. NEVER calls any external API.
    Returns partial results while pre-warm is still in progress.
    """
    if not tickers:
        return {}
    results = {}
    for ticker in tickers:
        if not _is_valid_ticker(ticker):
            continue
        cached = _cache_get(db, ticker, "metrics", CURRENT_TTL_MINUTES)
        if cached:
            results[ticker] = cached
    return results


# ── Startup pre-warm ──────────────────────────────────────────────────────────

def prefetch_all_prices(db: Session, tickers: List[str]):
    """
    Fetch quotes + return percentages for ALL tickers one at a time via yfinance.
    Also caches chart data for all periods from the same history response —
    charts load instantly after pre-warm with no extra API calls.

    Each ticker = 1 yfinance call (history 5Y).
    With 0.25s delay: 91 tickers ≈ 23 seconds total.
    Subsequent starts within 15 min use zero API calls (SQLite cache).
    """
    global prefetch_status

    valid = _filter_valid_tickers(tickers)
    if not valid:
        prefetch_status["phase"] = "complete"
        return

    # Clear any "unavailable" entries left by a previous (failed) API provider.
    # Without this, tickers that failed with FMP would be silently skipped by
    # on-demand lookups even though yfinance can fetch them.
    try:
        db.query(PriceCache).filter(PriceCache.cache_key == "unavailable").delete()
        db.commit()
    except Exception:
        pass

    # Skip tickers that already have fresh cache entries
    to_fetch       = []
    already_cached = 0
    for ticker in valid:
        if _cache_get(db, ticker, "metrics", CURRENT_TTL_MINUTES):
            already_cached += 1
        else:
            to_fetch.append(ticker)

    if already_cached:
        print(f"[market_data] {already_cached} tickers already cached, fetching {len(to_fetch)} new ones.")

    prefetch_status.update({
        "phase":       "warming",
        "total":       len(valid),
        "cached":      already_cached,
        "unavailable": 0,
    })

    if not to_fetch:
        prefetch_status["phase"] = "complete"
        print(f"[market_data] All {len(valid)} tickers served from cache.")
        return

    print(f"[market_data] Pre-warming {len(to_fetch)} tickers via yfinance...")
    print(f"[market_data] Estimated time: ~{len(to_fetch) * CALL_DELAY:.0f}s")

    total_cached      = already_cached
    total_unavailable = 0

    for i, ticker in enumerate(to_fetch):
        result = _yf_fetch(ticker)
        time.sleep(CALL_DELAY)

        if result is None:
            _cache_set(db, ticker, "unavailable", {"reason": "not found in yfinance"})
            total_unavailable += 1
            prefetch_status["unavailable"] = total_unavailable
            print(f"[market_data]   [{i+1}/{len(to_fetch)}] {ticker}: NOT FOUND")
            continue

        # Cache metrics (short TTL — refreshes every 15 min)
        _cache_set(db, ticker, "metrics", result["metrics"])

        # Cache chart data for all periods (long TTL — 24h)
        chart_all = result.get("chart_all", [])
        for period in ("7d", "ytd", "1y", "5y"):
            sliced = _slice_chart(chart_all, period)
            _cache_set(db, ticker, f"chart_{period}", {"data": sliced})

        total_cached += 1
        prefetch_status["cached"] = total_cached

        if (i + 1) % 10 == 0 or i == len(to_fetch) - 1:
            print(
                f"[market_data]   Progress: {i+1}/{len(to_fetch)} "
                f"({total_cached} cached, {total_unavailable} not found)"
            )

    prefetch_status["phase"] = "complete"
    skipped = len(tickers) - len(valid)
    print(
        f"[market_data] Pre-warm complete: {total_cached}/{len(valid)} tickers cached."
        + (f" {total_unavailable} not in yfinance." if total_unavailable else "")
        + (f" {skipped} non-standard symbols skipped." if skipped else "")
    )


# ── Single-ticker on-demand ───────────────────────────────────────────────────

def get_price_metrics(db: Session, ticker: str) -> dict:
    """For individual holding drilldown. Single ticker, user-triggered."""
    if not _is_valid_ticker(ticker):
        return {}
    if _cache_get(db, ticker, "unavailable", UNAVAILABLE_TTL_MINUTES):
        return {}
    cached = _cache_get(db, ticker, "metrics", CURRENT_TTL_MINUTES)
    if cached:
        return cached

    with _api_lock:
        cached = _cache_get(db, ticker, "metrics", CURRENT_TTL_MINUTES)
        if cached:
            return cached

        result = _yf_fetch(ticker)

        if result is None:
            _cache_set(db, ticker, "unavailable", {"reason": "not found in yfinance"})
            return {}

        _cache_set(db, ticker, "metrics", result["metrics"])

        # Cache chart data opportunistically
        chart_all = result.get("chart_all", [])
        for period in ("7d", "ytd", "1y", "5y"):
            sliced = _slice_chart(chart_all, period)
            _cache_set(db, ticker, f"chart_{period}", {"data": sliced})

        return result["metrics"]


# ── Chart data ────────────────────────────────────────────────────────────────

def get_chart_data(db: Session, ticker: str, period: str) -> List[dict]:
    """
    Per-ticker chart data. Returns list of {date, close} dicts.
    For 7d/ytd/1y/5y: served from cache populated during pre-warm.
    For 1d: fetches intraday data from yfinance on demand.
    """
    if not _is_valid_ticker(ticker):
        return []
    if _cache_get(db, ticker, "unavailable", UNAVAILABLE_TTL_MINUTES):
        return []

    cache_key = f"chart_{period}"
    ttl       = CURRENT_TTL_MINUTES if period == "1d" else HIST_TTL_HOURS * 60
    cached    = _cache_get(db, ticker, cache_key, ttl)
    if cached:
        return cached.get("data", [])

    with _api_lock:
        cached = _cache_get(db, ticker, cache_key, ttl)
        if cached:
            return cached.get("data", [])

        result = []

        if period == "1d":
            # Intraday: fetch 1d with 5m intervals
            try:
                t    = yf.Ticker(ticker)
                hist = t.history(period='1d', interval='5m', auto_adjust=True, actions=False)
                if not hist.empty:
                    dates  = _get_history_dates(hist)
                    closes = hist['Close'].values.astype(float)
                    # Include time for intraday
                    result = [
                        {"date": str(hist.index[i])[:19], "close": round(float(closes[i]), 4)}
                        for i in range(len(closes))
                    ]
            except Exception as e:
                print(f"[market_data] intraday fetch error for {ticker}: {e}")
        else:
            # For daily periods: fetch full history and slice
            try:
                result_full = _yf_fetch(ticker)
                if result_full:
                    chart_all = result_full.get("chart_all", [])
                    result    = _slice_chart(chart_all, period)
                    # Also update metrics and all chart caches
                    _cache_set(db, ticker, "metrics", result_full["metrics"])
                    for p in ("7d", "ytd", "1y", "5y"):
                        _cache_set(db, ticker, f"chart_{p}", {"data": _slice_chart(chart_all, p)})
                    return result
            except Exception as e:
                print(f"[market_data] chart fetch error for {ticker}/{period}: {e}")

        _cache_set(db, ticker, cache_key, {"data": result})
        return result


def get_benchmark_chart(db: Session, period: str) -> List[dict]:
    """SPY as benchmark. Returns list of {date, close} dicts."""
    raw = get_chart_data(db, "SPY", period)
    # get_chart_data returns {date, close} dicts already
    return raw


# ── Dividends ─────────────────────────────────────────────────────────────────

def get_dividend_info(db: Session, ticker: str) -> dict:
    """CACHE ONLY — returns zeros if not yet cached."""
    empty = {"forward_yield_pct": 0.0, "annual_div_per_share": 0.0, "trailing_annual_div": 0.0}
    if not _is_valid_ticker(ticker):
        return empty
    cached = _cache_get(db, ticker, "dividends", HIST_TTL_HOURS * 60)
    return cached if cached else empty


def fetch_dividend_info_live(db: Session, ticker: str) -> dict:
    """Fetch dividend data from yfinance. User-triggered (Dividend Panel)."""
    empty = {"forward_yield_pct": 0.0, "annual_div_per_share": 0.0, "trailing_annual_div": 0.0}
    if not _is_valid_ticker(ticker):
        return empty
    cached = _cache_get(db, ticker, "dividends", HIST_TTL_HOURS * 60)
    if cached:
        return cached

    with _api_lock:
        cached = _cache_get(db, ticker, "dividends", HIST_TTL_HOURS * 60)
        if cached:
            return cached

        try:
            t    = yf.Ticker(ticker)
            info = t.info or {}

            div_yield_pct = float(info.get("dividendYield") or 0) * 100
            fwd_div       = float(info.get("dividendRate")  or 0)

            # Trailing 12-month dividends from dividend history
            trailing = 0.0
            try:
                divs = t.dividends
                if divs is not None and not divs.empty:
                    cutoff = pd.Timestamp.now(tz=divs.index.tz if divs.index.tz else None) \
                             - pd.Timedelta(days=365)
                    trailing = float(divs[divs.index >= cutoff].sum())
            except Exception:
                pass

            result = {
                "forward_yield_pct":    round(div_yield_pct,           3),
                "annual_div_per_share": round(trailing or fwd_div,     4),
                "trailing_annual_div":  round(trailing,                4),
            }
            _cache_set(db, ticker, "dividends", result)
            return result

        except Exception as e:
            print(f"[market_data] dividend fetch error for {ticker}: {e}")
            return empty


# ── Sector info ───────────────────────────────────────────────────────────────

def get_sector_info(db: Session, ticker: str) -> dict:
    """CACHE ONLY — returns Unknown if not yet cached."""
    empty = {"sector": "Unknown", "industry": "Unknown", "name": ticker}
    if not _is_valid_ticker(ticker):
        return empty
    cached = _cache_get(db, ticker, "sector", HIST_TTL_HOURS * 60)
    return cached if cached else empty


def fetch_sector_info_live(db: Session, ticker: str) -> dict:
    """Fetch sector from yfinance company info. User-triggered (By Sector tab)."""
    empty = {"sector": "Unknown", "industry": "Unknown", "name": ticker}
    if not _is_valid_ticker(ticker):
        return empty
    cached = _cache_get(db, ticker, "sector", HIST_TTL_HOURS * 60)
    if cached:
        return cached

    with _api_lock:
        cached = _cache_get(db, ticker, "sector", HIST_TTL_HOURS * 60)
        if cached:
            return cached

        try:
            info   = yf.Ticker(ticker).info or {}
            result = {
                "sector":   info.get("sector")      or "Unknown",
                "industry": info.get("industry")    or "Unknown",
                "name":     info.get("longName") or info.get("shortName") or ticker,
            }
            _cache_set(db, ticker, "sector", result)
            return result

        except Exception as e:
            print(f"[market_data] sector fetch error for {ticker}: {e}")
            return empty


# ── Helpers ───────────────────────────────────────────────────────────────────

def _r(val, d: int = 2) -> Optional[float]:
    return round(float(val), d) if val is not None else None
