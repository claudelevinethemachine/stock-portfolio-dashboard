"""
Robinhood parser — handles two export formats:

Format A: Positions export (Name, Symbol, Shares, Price, Average cost, Total return, Equity)
  - Available from Robinhood app: Account → Statements → Export
  - Has average cost directly — no FIFO reconstruction needed
  - Quirks: BOM byte, each row wrapped in outer quotes, fields joined with commas

Format B: Transaction history CSV
  - Columns: Activity Date, Process Date, Settle Date, Instrument, Description, Trans Code, Quantity, Price, Amount
  - Requires FIFO reconstruction to get current positions + cost basis
"""
import csv
import io
import re
from datetime import datetime
from collections import defaultdict
from typing import List, Dict, Tuple


def _clean_number(val: str) -> float:
    if not val:
        return 0.0
    s = re.sub(r"[$,%\+\"\s]", "", val.strip())
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def _detect_format(content: str) -> str:
    """
    Returns 'positions' or 'transactions' based on header content.
    """
    # Strip BOM + whitespace, grab first non-empty line
    cleaned = content.lstrip("\ufeff").strip()
    first_line = cleaned.split("\n")[0].lower()
    # Strip outer quotes if present (Robinhood positions export wraps rows)
    first_line = first_line.strip('"').strip("'")

    if "average cost" in first_line or "equity" in first_line:
        return "positions"
    if "trans code" in first_line or "activity date" in first_line or "instrument" in first_line:
        return "transactions"
    # Fall back: if "symbol" + "shares" present → positions
    if "symbol" in first_line and "shares" in first_line:
        return "positions"
    return "transactions"


def _preprocess_positions_csv(content: str) -> str:
    """
    Robinhood positions CSV quirks:
    - UTF-8 BOM at start
    - Each row is a single quoted field: '"Name,Symbol,Shares,..."\n"val1,val2,..."'
    - Strip the outer quotes from each row to get a normal CSV
    """
    content = content.lstrip("\ufeff")
    lines = []
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        # If the whole line is wrapped in quotes, strip the outer pair
        if line.startswith('"') and line.endswith('"') and line.count('"') == 2:
            line = line[1:-1]
        elif line.startswith('"'):
            # Could be a normally quoted CSV — leave it
            pass
        lines.append(line)
    return "\n".join(lines)


def parse_robinhood_positions(content: str) -> Tuple[List[Dict], List[str]]:
    """
    Parse Robinhood positions export (the format that has Average cost column).
    """
    holdings = []
    errors = []

    cleaned = _preprocess_positions_csv(content)
    reader = csv.reader(io.StringIO(cleaned))
    rows = list(reader)

    if not rows:
        return [], ["Empty file."]

    # Find header row
    header_idx = -1
    for i, row in enumerate(rows):
        joined = ",".join(row).lower()
        if "symbol" in joined and ("shares" in joined or "quantity" in joined):
            header_idx = i
            break

    if header_idx == -1:
        # Last resort: assume row 0 is header
        header_idx = 0

    headers = [h.strip().strip('"').lower() for h in rows[header_idx]]

    def col_idx(*keys):
        for key in keys:
            for i, h in enumerate(headers):
                if key.lower() in h:
                    return i
        return None

    sym_col = col_idx("symbol", "ticker")
    name_col = col_idx("name", "description")
    shares_col = col_idx("shares", "quantity", "qty")
    avg_cost_col = col_idx("average cost", "avg cost", "cost per share")
    equity_col = col_idx("equity", "market value", "current value")

    if sym_col is None or shares_col is None:
        return [], ["Robinhood positions: missing required columns (Symbol, Shares)."]

    for row in rows[header_idx + 1:]:
        if not row or len(row) < 2:
            continue

        ticker = row[sym_col].strip().strip('"').upper() if sym_col < len(row) else ""
        if not ticker or ticker in ("--", ""):
            continue

        name = row[name_col].strip().strip('"') if (name_col is not None and name_col < len(row)) else ticker

        try:
            shares = _clean_number(row[shares_col]) if shares_col < len(row) else 0.0
            if shares == 0:
                continue

            cost_per_share = None
            cost_total = None

            if avg_cost_col is not None and avg_cost_col < len(row):
                cost_per_share = _clean_number(row[avg_cost_col])
                if cost_per_share == 0:
                    cost_per_share = None

            if cost_per_share and shares > 0:
                cost_total = round(cost_per_share * shares, 2)

            holdings.append({
                "broker": "Robinhood",
                "account_type": "Brokerage",
                "ticker": ticker,
                "name": name,
                "shares": abs(shares),
                "cost_basis_total": cost_total,
                "cost_basis_per_share": cost_per_share,
                "cost_basis_method": "exact" if cost_per_share else "unknown",
            })
        except Exception as e:
            errors.append(f"Error parsing Robinhood position for {ticker}: {str(e)}")

    return holdings, errors


# ── Transaction history format (FIFO) ─────────────────────────────────────────

def _parse_date(val: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(val.strip(), fmt)
        except ValueError:
            continue
    return datetime.utcnow()


def _fifo_cost_basis(transactions: List[dict]) -> Tuple[float, float, str]:
    lots = []
    for txn in sorted(transactions, key=lambda x: x["date"]):
        code = txn["trans_code"].upper()
        shares = abs(txn["shares"])
        price = txn["price"]

        if any(kw in code for kw in ("BUY", "MKT BUY", "MERGER", "RHF")):
            lots.append({"shares": shares, "price": price or 0.0})
        elif any(kw in code for kw in ("SELL", "STC")):
            shares_to_sell = shares
            while shares_to_sell > 0 and lots:
                lot = lots[0]
                if lot["shares"] <= shares_to_sell:
                    shares_to_sell -= lot["shares"]
                    lots.pop(0)
                else:
                    lot["shares"] -= shares_to_sell
                    shares_to_sell = 0

    total_shares = sum(l["shares"] for l in lots)
    total_cost = sum(l["shares"] * l["price"] for l in lots)
    return total_shares, total_cost, "fifo"


def parse_robinhood_transactions(content: str) -> Tuple[List[Dict], List[str]]:
    """
    Parse Robinhood transaction history CSV.
    Uses FIFO to reconstruct positions + cost basis.
    """
    holdings_out = []
    errors = []

    content = content.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    # Find header row
    header_idx = -1
    for i, row in enumerate(rows):
        joined = ",".join(row).lower()
        if ("instrument" in joined or "symbol" in joined) and (
            "trans code" in joined or "type" in joined
        ):
            header_idx = i
            break

    if header_idx == -1:
        return [], ["Could not find transaction history header. Make sure this is a Robinhood transaction history export (not a positions export)."]

    headers = [h.strip().strip('"').lower() for h in rows[header_idx]]

    def col_idx(*keys):
        for key in keys:
            for i, h in enumerate(headers):
                if key.lower() in h:
                    return i
        return None

    sym_col = col_idx("instrument", "symbol", "ticker")
    desc_col = col_idx("description")
    code_col = col_idx("trans code", "type", "transaction type")
    qty_col = col_idx("quantity", "qty")
    price_col = col_idx("price")
    date_col = col_idx("activity date", "date", "process date")

    if sym_col is None or code_col is None or qty_col is None:
        return [], ["Missing required columns (Instrument/Symbol, Trans Code, Quantity)."]

    txns_by_ticker: Dict[str, List[dict]] = defaultdict(list)
    names_by_ticker: Dict[str, str] = {}

    for row in rows[header_idx + 1:]:
        if not row or len(row) < 4:
            continue

        ticker = row[sym_col].strip().strip('"').upper() if sym_col < len(row) else ""
        if not ticker or ticker in ("", "--"):
            continue

        code = row[code_col].strip().strip('"') if code_col < len(row) else ""
        if not code:
            continue

        code_upper = code.upper()
        if not any(kw in code_upper for kw in ("BUY", "SELL", "MERGER", "MKT", "LIMIT", "STC", "RHF")):
            continue

        qty_str = row[qty_col].strip().strip('"') if qty_col < len(row) else "0"
        price_str = row[price_col].strip().strip('"') if (price_col is not None and price_col < len(row)) else "0"
        date_str = row[date_col].strip().strip('"') if (date_col is not None and date_col < len(row)) else ""

        try:
            shares = abs(_clean_number(qty_str))
            price = _clean_number(price_str)
            txn_date = _parse_date(date_str) if date_str else datetime.utcnow()
        except Exception as e:
            errors.append(f"Parse error for {ticker}: {e}")
            continue

        if desc_col is not None and desc_col < len(row):
            names_by_ticker[ticker] = row[desc_col].strip().strip('"')

        txns_by_ticker[ticker].append({
            "ticker": ticker,
            "trans_code": code,
            "shares": shares,
            "price": price,
            "date": txn_date,
        })

    for ticker, txns in txns_by_ticker.items():
        try:
            shares, cost_basis, method = _fifo_cost_basis(txns)
            if shares <= 0.001:
                continue

            cost_per_share = (cost_basis / shares) if shares > 0 else None

            holdings_out.append({
                "broker": "Robinhood",
                "account_type": "Brokerage",
                "ticker": ticker,
                "name": names_by_ticker.get(ticker, ticker),
                "shares": round(shares, 6),
                "cost_basis_total": round(cost_basis, 2) if cost_basis > 0 else None,
                "cost_basis_per_share": round(cost_per_share, 4) if cost_per_share else None,
                "cost_basis_method": method,
            })
        except Exception as e:
            errors.append(f"FIFO error for {ticker}: {str(e)}")

    return holdings_out, errors


def parse_robinhood_auto(content: str) -> Tuple[List[Dict], List[str]]:
    """
    Auto-detect Robinhood format and call the right parser.
    This is what the upload endpoint should call.
    """
    fmt = _detect_format(content)
    if fmt == "positions":
        return parse_robinhood_positions(content)
    else:
        return parse_robinhood_transactions(content)
