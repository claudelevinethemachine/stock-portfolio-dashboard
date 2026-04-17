"""
Schwab CSV parser.

Schwab exports two formats:
  1. Positions export (Account Summary → Export)
  2. Transaction history export

This parser handles the positions export. The header row starts with
"Symbol","Description","Quantity", etc.

Schwab wraps the file in account metadata rows at the top — we skip until
we hit the header row.
"""
import csv
import io
import re
from typing import List, Dict, Tuple


SCHWAB_HEADERS = {
    "symbol": ["Symbol", "symbol"],
    "description": ["Description", "description"],
    "quantity": ["Quantity", "Qty"],
    "price": ["Price", "price"],
    "market_value": ["Market Value", "Mkt Val"],
    "cost_basis": ["Cost Basis", "Average Cost"],
    "account_type": ["Account Type"],
}


def _clean_number(val: str) -> float:
    """Strip $, commas, %, quotes from a value and convert to float."""
    if not val:
        return 0.0
    cleaned = re.sub(r"[$,%\"\s]", "", val.strip())
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _find_header_row(rows: List[List[str]]) -> int:
    """Find the row index where the actual column headers live."""
    for i, row in enumerate(rows):
        row_joined = ",".join(row).lower()
        if "symbol" in row_joined and "quantity" in row_joined:
            return i
    return -1


def parse_schwab_positions(content: str, account_type: str = "Brokerage") -> Tuple[List[Dict], List[str]]:
    """
    Parse a Schwab positions CSV export.
    Returns (list_of_holdings, list_of_errors).

    Each holding dict: {broker, account_type, ticker, name, shares, cost_basis_total,
                        cost_basis_per_share, cost_basis_method}
    """
    holdings = []
    errors = []

    # Schwab wraps data in quotes sometimes — use csv reader
    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    header_idx = _find_header_row(rows)
    if header_idx == -1:
        errors.append("Could not find header row. Make sure this is a Schwab positions export.")
        return holdings, errors

    headers = [h.strip().strip('"') for h in rows[header_idx]]
    col = {name.lower(): idx for idx, name in enumerate(headers)}

    def get_col(row, *keys):
        for key in keys:
            for h, i in col.items():
                if key.lower() in h:
                    if i < len(row):
                        return row[i].strip().strip('"')
        return ""

    for row in rows[header_idx + 1:]:
        if not row or len(row) < 3:
            continue

        ticker = get_col(row, "symbol").upper()

        # Skip totals rows, blanks, cash rows
        if not ticker or ticker in ("", "--", "TOTAL", "CASH", "CREDIT INTEREST"):
            continue
        if ticker.startswith("Totals") or ticker.startswith("Account"):
            continue

        name = get_col(row, "description")
        qty_str = get_col(row, "quantity", "qty")
        cost_str = get_col(row, "cost basis", "average cost")

        try:
            shares = _clean_number(qty_str)
            if shares == 0:
                continue

            cost_total = _clean_number(cost_str)
            cost_per_share = (cost_total / shares) if shares > 0 and cost_total > 0 else None

            holdings.append({
                "broker": "Schwab",
                "account_type": account_type,
                "ticker": ticker,
                "name": name,
                "shares": shares,
                "cost_basis_total": cost_total if cost_total > 0 else None,
                "cost_basis_per_share": cost_per_share,
                "cost_basis_method": "exact",
            })
        except Exception as e:
            errors.append(f"Error parsing row for {ticker}: {str(e)}")
            continue

    return holdings, errors
