from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# ── Holding schemas ────────────────────────────────────────────────────────────

class HoldingCreate(BaseModel):
    broker: str
    account_type: str
    ticker: str
    name: Optional[str] = None
    shares: float
    cost_basis_total: Optional[float] = None
    cost_basis_per_share: Optional[float] = None
    cost_basis_method: str = "exact"


class HoldingUpdate(BaseModel):
    cost_basis_total: Optional[float] = None
    cost_basis_per_share: Optional[float] = None
    shares: Optional[float] = None


class HoldingResponse(BaseModel):
    id: int
    broker: str
    account_type: str
    ticker: str
    name: Optional[str]
    shares: float
    cost_basis_total: Optional[float]
    cost_basis_per_share: Optional[float]
    cost_basis_method: str

    # Enriched market data (populated at query time)
    current_price: Optional[float] = None
    market_value: Optional[float] = None
    total_return_dollar: Optional[float] = None
    total_return_pct: Optional[float] = None
    day_return_dollar: Optional[float] = None
    day_return_pct: Optional[float] = None
    week_return_pct: Optional[float] = None
    ytd_return_pct: Optional[float] = None
    one_year_return_pct: Optional[float] = None
    five_year_return_pct: Optional[float] = None
    weight_pct: Optional[float] = None          # % of total portfolio

    class Config:
        from_attributes = True


# ── Portfolio summary schemas ──────────────────────────────────────────────────

class PortfolioSummary(BaseModel):
    total_market_value: float
    total_cost_basis: float
    total_return_dollar: float
    total_return_pct: float
    day_return_dollar: float
    day_return_pct: float
    week_return_dollar: float
    week_return_pct: float
    ytd_return_dollar: float
    ytd_return_pct: float
    one_year_return_dollar: float
    one_year_return_pct: float
    five_year_return_dollar: float
    five_year_return_pct: float
    holding_count: int
    brokers: List[str]


# ── Chart schemas ──────────────────────────────────────────────────────────────

class ChartPoint(BaseModel):
    date: str
    value: float


class ChartResponse(BaseModel):
    ticker: str
    period: str
    data: List[ChartPoint]


class AllocationItem(BaseModel):
    ticker: str
    name: Optional[str]
    market_value: float
    weight_pct: float
    broker: str


# ── Upload response ────────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    message: str
    holdings_added: int
    tickers: List[str]
    errors: List[str] = []
