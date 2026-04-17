"""
Return calculation helpers.
All math lives here so it's testable in isolation.
"""
from typing import Optional, List, Dict
from models import HoldingResponse, PortfolioSummary


def enrich_holding(holding_row, metrics: dict) -> HoldingResponse:
    """
    Take a DB Holding row + price metrics dict → HoldingResponse with all returns.
    """
    h = HoldingResponse(
        id=holding_row.id,
        broker=holding_row.broker,
        account_type=holding_row.account_type,
        ticker=holding_row.ticker,
        name=holding_row.name,
        shares=holding_row.shares,
        cost_basis_total=holding_row.cost_basis_total,
        cost_basis_per_share=holding_row.cost_basis_per_share,
        cost_basis_method=holding_row.cost_basis_method,
    )

    if not metrics:
        return h

    current_price = metrics.get("current_price")
    if current_price is None:
        return h

    shares = holding_row.shares
    cost_basis = holding_row.cost_basis_total

    h.current_price = current_price
    h.market_value = round(current_price * shares, 2)

    # Total return
    if cost_basis and cost_basis > 0:
        h.total_return_dollar = round(h.market_value - cost_basis, 2)
        h.total_return_pct = round(((h.market_value - cost_basis) / cost_basis) * 100, 2)
    else:
        h.total_return_dollar = None
        h.total_return_pct = None

    # Day return
    day_pct = metrics.get("day_return_pct")
    day_dps = metrics.get("day_return_dollar_per_share", 0.0)
    h.day_return_pct = round(day_pct, 2) if day_pct is not None else None
    h.day_return_dollar = round(day_dps * shares, 2) if day_dps is not None else None

    # Period returns (pct only — $ is easy to derive on frontend)
    h.week_return_pct = _round_opt(metrics.get("week_return_pct"))
    h.ytd_return_pct = _round_opt(metrics.get("ytd_return_pct"))
    h.one_year_return_pct = _round_opt(metrics.get("one_year_return_pct"))
    h.five_year_return_pct = _round_opt(metrics.get("five_year_return_pct"))

    return h


def build_portfolio_summary(holdings: List[HoldingResponse]) -> PortfolioSummary:
    total_mv = 0.0
    total_cb = 0.0
    day_dollar = 0.0
    week_mv_change = 0.0
    ytd_mv_change = 0.0
    one_yr_mv_change = 0.0
    five_yr_mv_change = 0.0

    valid_holdings = [h for h in holdings if h.market_value is not None]

    for h in valid_holdings:
        mv = h.market_value or 0.0
        cb = h.cost_basis_total or 0.0
        total_mv += mv
        total_cb += cb

        if h.day_return_dollar is not None:
            day_dollar += h.day_return_dollar

        if h.week_return_pct is not None:
            # Reconstruct $ from pct and current mv
            prev_mv = mv / (1 + h.week_return_pct / 100) if h.week_return_pct != -100 else mv
            week_mv_change += mv - prev_mv

        if h.ytd_return_pct is not None:
            prev_mv = mv / (1 + h.ytd_return_pct / 100) if h.ytd_return_pct != -100 else mv
            ytd_mv_change += mv - prev_mv

        if h.one_year_return_pct is not None:
            prev_mv = mv / (1 + h.one_year_return_pct / 100) if h.one_year_return_pct != -100 else mv
            one_yr_mv_change += mv - prev_mv

        if h.five_year_return_pct is not None:
            prev_mv = mv / (1 + h.five_year_return_pct / 100) if h.five_year_return_pct != -100 else mv
            five_yr_mv_change += mv - prev_mv

    total_return_dollar = total_mv - total_cb if total_cb > 0 else 0.0
    total_return_pct = (total_return_dollar / total_cb * 100) if total_cb > 0 else 0.0

    day_pct = (day_dollar / (total_mv - day_dollar) * 100) if (total_mv - day_dollar) > 0 else 0.0
    week_pct = (week_mv_change / (total_mv - week_mv_change) * 100) if (total_mv - week_mv_change) > 0 else 0.0
    ytd_pct = (ytd_mv_change / (total_mv - ytd_mv_change) * 100) if (total_mv - ytd_mv_change) > 0 else 0.0
    one_yr_pct = (one_yr_mv_change / (total_mv - one_yr_mv_change) * 100) if (total_mv - one_yr_mv_change) > 0 else 0.0
    five_yr_pct = (five_yr_mv_change / (total_mv - five_yr_mv_change) * 100) if (total_mv - five_yr_mv_change) > 0 else 0.0

    brokers = list(set(h.broker for h in valid_holdings))

    return PortfolioSummary(
        total_market_value=round(total_mv, 2),
        total_cost_basis=round(total_cb, 2),
        total_return_dollar=round(total_return_dollar, 2),
        total_return_pct=round(total_return_pct, 2),
        day_return_dollar=round(day_dollar, 2),
        day_return_pct=round(day_pct, 2),
        week_return_dollar=round(week_mv_change, 2),
        week_return_pct=round(week_pct, 2),
        ytd_return_dollar=round(ytd_mv_change, 2),
        ytd_return_pct=round(ytd_pct, 2),
        one_year_return_dollar=round(one_yr_mv_change, 2),
        one_year_return_pct=round(one_yr_pct, 2),
        five_year_return_dollar=round(five_yr_mv_change, 2),
        five_year_return_pct=round(five_yr_pct, 2),
        holding_count=len(valid_holdings),
        brokers=sorted(brokers),
    )


def _round_opt(val: Optional[float], decimals: int = 2) -> Optional[float]:
    return round(val, decimals) if val is not None else None
