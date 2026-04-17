"""
Fidelity CSV parser — handles two export formats:

Format A: Standard Fidelity brokerage positions export
  Columns: Account Number, Account Name, Symbol, Description, Quantity, ...

Format B: Fidelity NetBenefits (401k plan) export
  Columns: Name, Ticker, Quantity, Last price, ..., Cost basis per share, Cost basis total
  Quirks:
    - Header is at row 4 (rows 1-3 are plan metadata)
    - "Ticker" instead of "Symbol"
    - Fund names have "opens in new window" appended
    - Negative numbers use ($xx.xx) format
"""
import csv
import io
import re
from typing import List, Dict, Tuple


def _clean_number(val: str) -> float:
    """Handle $1,234.56, ($123.45), +$123, N/A, etc."""
    if not val:
        return 0.0
    s = val.strip().strip('"')
    if s in ("N/A", "--", "n/a", ""):
        return 0.0
    # Parentheses = negative: ($123.45) → -123.45
    is_neg = s.startswith("(") and s.endswith(")")
    if is_neg:
        s = s[1:-1]
    s = re.sub(r"[$,%\+\s]", "", s)
    try:
        result = float(s)
        return -result if is_neg else result
    except ValueError:
        return 0.0


def _find_header_row(rows: List[List[str]]) -> Tuple[int, str]:
    """
    Returns (row_index, format_type) where format_type is 'standard' or 'netbenefits'.
    """
    for i, row in enumerate(rows):
        joined = ",".join(row).lower()
        # NetBenefits format: has "ticker" and "quantity" but NOT "account"
        if "ticker" in joined and "quantity" in joined:
            return i, "netbenefits"
        # Standard Fidelity export
        if "symbol" in joined and ("quantity" in joined or "qty" in joined):
            return i, "standard"
    return -1, "unknown"


def _clean_name(raw: str) -> str:
    """Strip 'opens in new window' and similar Fidelity UI artifacts."""
    # Fidelity NetBenefits appends 'opens in new window' to fund names
    name = re.sub(r"\s*opens in new window\s*", "", raw, flags=re.IGNORECASE)
    return name.strip().strip('"')


def parse_fidelity_positions(content: str) -> Tuple[List[Dict], List[str]]:
    """
    Parse either Fidelity format. Returns (list_of_holdings, list_of_errors).
    """
    # Strip UTF-8 BOM if present
    content = content.lstrip("\ufeff")

    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    header_idx, fmt = _find_header_row(rows)
    if header_idx == -1:
        return [], ["Could not find header row. Supported formats: standard Fidelity positions export, Fidelity NetBenefits 401k export."]

    if fmt == "netbenefits":
        return _parse_netbenefits(rows, header_idx)
    else:
        return _parse_standard(rows, header_idx)


def _parse_netbenefits(rows: List[List[str]], header_idx: int) -> Tuple[List[Dict], List[str]]:
    """
    Fidelity NetBenefits format (401k / pension plans).
    Columns: Name, Ticker, Quantity, Last price, Last price change, Current value,
             $ Daily gain/loss, % Daily gain/loss, $ Total gain/loss, % Total gain/loss,
             Cost basis per share, Cost basis total
    """
    holdings = []
    errors = []

    headers = [h.strip().strip('"').lower() for h in rows[header_idx]]

    def col_idx(*keys):
        for key in keys:
            for i, h in enumerate(headers):
                if key.lower() in h:
                    return i
        return None

    sym_col = col_idx("ticker", "symbol")
    name_col = col_idx("name", "fund name")
    qty_col = col_idx("quantity", "qty")
    cb_per_share_col = col_idx("cost basis per share", "average cost")
    cb_total_col = col_idx("cost basis total", "total cost")

    if sym_col is None or qty_col is None:
        return [], ["NetBenefits: missing required columns (Ticker, Quantity)."]

    for row in rows[header_idx + 1:]:
        if not row or len(row) < 3:
            continue

        name_raw = row[name_col].strip().strip('"') if (name_col is not None and name_col < len(row)) else ""
        name = _clean_name(name_raw)

        ticker = row[sym_col].strip().strip('"').upper() if sym_col < len(row) else ""

        # Skip total row, blank rows
        if not ticker or ticker.lower() in ("n/a", "total", ""):
            continue
        if ticker == "N/A" or name.lower() in ("total", "grand total"):
            continue

        try:
            shares = _clean_number(row[qty_col]) if qty_col < len(row) else 0.0
            if shares == 0:
                continue

            # Use total cost basis if available, otherwise derive from per-share × qty
            cost_total = None
            cost_per_share = None

            if cb_total_col is not None and cb_total_col < len(row):
                cost_total = _clean_number(row[cb_total_col])
                if cost_total == 0:
                    cost_total = None

            if cb_per_share_col is not None and cb_per_share_col < len(row):
                cost_per_share = _clean_number(row[cb_per_share_col])
                if cost_per_share == 0:
                    cost_per_share = None

            # Derive one from the other if only one is available
            if cost_total is None and cost_per_share is not None:
                cost_total = round(cost_per_share * shares, 2)
            if cost_per_share is None and cost_total is not None and shares > 0:
                cost_per_share = round(cost_total / shares, 4)

            holdings.append({
                "broker": "Fidelity",
                "account_type": "401K",
                "ticker": ticker,
                "name": name,
                "shares": abs(shares),
                "cost_basis_total": cost_total,
                "cost_basis_per_share": cost_per_share,
                "cost_basis_method": "exact" if cost_total else "unknown",
            })
        except Exception as e:
            errors.append(f"Error parsing NetBenefits row for {ticker}: {str(e)}")

    return holdings, errors


def _parse_standard(rows: List[List[str]], header_idx: int) -> Tuple[List[Dict], List[str]]:
    """
    Standard Fidelity brokerage positions export.
    """
    holdings = []
    errors = []

    headers = [h.strip().strip('"').lower() for h in rows[header_idx]]

    def col_idx(*keys):
        for key in keys:
            for i, h in enumerate(headers):
                if key.lower() in h:
                    return i
        return None

    sym_col = col_idx("symbol")
    desc_col = col_idx("description")
    qty_col = col_idx("quantity")
    cb_col = col_idx("cost basis total", "cost basis", "average cost basis")
    acct_col = col_idx("account name", "account type")

    if sym_col is None or qty_col is None:
        return [], ["Standard Fidelity: missing required columns (Symbol, Quantity)."]

    for row in rows[header_idx + 1:]:
        if not row or len(row) < 3:
            continue

        ticker = row[sym_col].strip().strip('"').upper() if sym_col < len(row) else ""

        if not ticker or ticker in ("--", "", "TOTAL"):
            continue
        if ticker.lower().startswith("pending") or ticker.lower().startswith("total"):
            continue
        if len(ticker.split()) > 3:
            continue

        name = row[desc_col].strip().strip('"') if (desc_col is not None and desc_col < len(row)) else ticker

        raw_acct = row[acct_col].strip().strip('"') if (acct_col is not None and acct_col < len(row)) else ""
        account_type = "401K" if "401" in raw_acct.upper() else (
            "IRA" if "IRA" in raw_acct.upper() else "Brokerage"
        )

        try:
            shares = _clean_number(row[qty_col]) if qty_col < len(row) else 0.0
            if shares == 0:
                continue

            cost_total = _clean_number(row[cb_col]) if (cb_col is not None and cb_col < len(row)) else None
            if cost_total == 0:
                cost_total = None
            cost_per_share = (cost_total / shares) if (cost_total and shares > 0) else None

            holdings.append({
                "broker": "Fidelity",
                "account_type": account_type,
                "ticker": ticker,
                "name": name,
                "shares": abs(shares),
                "cost_basis_total": cost_total,
                "cost_basis_per_share": cost_per_share,
                "cost_basis_method": "exact" if cost_total else "unknown",
            })
        except Exception as e:
            errors.append(f"Error parsing row for {ticker}: {str(e)}")

    return holdings, errors
