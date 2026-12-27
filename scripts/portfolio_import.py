"""Validate a brokerage transcription offline and save a new private portfolio snapshot."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from .build_portfolio import validate_fields
from .investment_policy import unique_fields
from .portfolio_diagnostics import amount, snapshot, text
from .screen_etfs import observation_date


HISTORY = Path("data/runs/portfolios")
GAINS = ("reported_gain_loss", "reported_gain_pct")
TOTALS = ("account_total", "invested_total", "cash")
ROW_AMOUNTS = ("value", "unit_price", "quantity", *GAINS)
SECTION_FIELDS = "account currency as_of number_format position_count positions " + " ".join(TOTALS + GAINS)
ROW_FIELDS = "symbol market venue currency quantity_basis_date classification " + " ".join(ROW_AMOUNTS)


def displayed_amount(value, field, locale, currency):
    """Parse only the declared convention. JSON numeric literals are always ungrouped."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return amount(format(value, "f"), field, signed=field in GAINS)
    if not isinstance(value, str) or locale == "plain":
        return amount(value, field, signed=field in GAINS)

    token = value.strip().replace("−", "-")
    if token.startswith("(") and token.endswith(")"):
        token = "-" + token[1:-1].strip()
    match = re.fullmatch(r"([+-]?)\s*([$₺%]?)\s*([+-]?)\s*([0-9][0-9.,]*)\s*([$₺%]?)", token)
    if not match:
        raise ValueError("invalid number")
    first, prefix, second, digits, suffix = match.groups()
    if (first and second) or (prefix and suffix):
        raise ValueError("repeated sign or unit")
    unit = prefix or suffix
    if field == "reported_gain_pct":
        expected = "%"
    elif field == "quantity":
        expected = None
    else:
        expected = {"USD": "$", "TRY": "₺"}.get(currency)
    if unit and unit != expected:
        raise ValueError("unit does not match field or currency")
    group, point = (".", ",") if locale == "tr-TR" else (",", ".")
    whole, _, fraction = digits.partition(point)
    if group in whole and not re.fullmatch(rf"[0-9]{{1,3}}(?:{re.escape(group)}[0-9]{{3}})+", whole):
        raise ValueError("invalid grouping")
    sign = "-" if (first or second) == "-" else ""
    normalized = sign + whole.replace(group, "") + ("." + fraction if point in digits else "")
    return amount(normalized, field, signed=field in GAINS)


def checked_fields(raw, allowed, label, corrections):
    validate_fields(raw, allowed + " cropped ambiguous_fields", label)
    if type(raw.get("cropped", False)) is not bool:
        raise ValueError(f"{label}: cropped must be boolean")
    if raw.get("cropped"):
        corrections.append(f"{label}: cropped")
    ambiguous = raw.get("ambiguous_fields", [])
    if not isinstance(ambiguous, list) or any(key not in allowed.split() for key in ambiguous):
        raise ValueError(f"{label}: expected a list of known ambiguous_fields")
    for key in ambiguous:
        corrections.append(f"{label}: ambiguous {key}")
    return {key: value for key, value in raw.items() if key not in ambiguous or key == "positions"}


def amounts(data, fields, locale, currency, label, corrections):
    values = {}
    for field in fields:
        try:
            values[field] = displayed_amount(data.get(field), field, locale, currency)
        except ValueError as exc:
            corrections.append(f"{label}: {field} ({exc})")
            values[field] = None
    return values


def read_row(raw, index, locale, currency, corrections):
    label = f"row {index}"
    data = checked_fields(raw, ROW_FIELDS, label, corrections)
    row_currency = data.get("currency", currency)
    if "currency" in raw.get("ambiguous_fields", []) or not text(row_currency):
        row_currency = None
    if row_currency != currency:
        corrections.append(f"{label}: currency mismatch or unknown")
    row = amounts(data, ROW_AMOUNTS, locale, row_currency, label, corrections)
    symbol = data.get("symbol")
    if not text(symbol) or not re.fullmatch(r"[a-zA-Z0-9]+(?:[._-][a-zA-Z0-9]+)*", symbol.strip()):
        corrections.append(f"{label}: missing or ambiguous symbol")
        symbol = None
    if row["value"] is None:
        corrections.append(f"{label}: missing position value")
    for key in ("market", "venue"):
        code = data.get(key)
        if code is not None and (not text(code) or not re.fullmatch("[a-zA-Z0-9]+", code)):
            corrections.append(f"{label}: ambiguous {key}")
            code = None
        row[key] = code.upper() if code else None
    if not row["market"]:
        corrections.append(f"{label}: missing listing market")
    return dict(row, symbol=symbol.strip().upper() if symbol else None, currency=row_currency,
                quantity_basis_date=data.get("quantity_basis_date"), classification=data.get("classification"))


def reconcile(section, corrections):
    currency = section["currency"]
    tolerance = Decimal("0.01") if currency in ("USD", "TRY") else Decimal(0)
    total, subtotal, cash = (section[key] for key in TOTALS)
    rows = section["positions"]
    known = sum((r["value"] for r in rows if r["value"] is not None
                 and r["currency"] and r["currency"] == currency), Decimal(0))
    source = "invested_total" if subtotal is not None else None
    if total is None or total <= 0:
        corrections.append("missing or nonpositive account_total")
    if subtotal is None and total is not None and cash is not None:
        subtotal, source = total - cash, "account_total less cash"
    difference = subtotal - known if subtotal is not None else None
    if difference is None:
        corrections.append("missing invested_total or account_total with known cash")
    elif abs(difference) > tolerance:
        corrections.append("positions differ from subtotal beyond tolerance")
    residual = total - known - cash if total is not None and cash is not None else None
    if residual is not None and abs(residual) > tolerance:
        corrections.append("positions and cash differ from account_total beyond tolerance")
    if cash is None and total is not None and known > total + tolerance:
        corrections.append("positions exceed account_total beyond tolerance")
    if total is not None and subtotal is not None:
        if subtotal < 0 or subtotal > total + tolerance or (
            cash is not None and abs(total - subtotal - cash) > tolerance
        ):
            corrections.append("inconsistent reported totals")
    if not rows and subtotal:
        corrections.append("no visible positions for nonzero subtotal")
    return dict(tolerance=tolerance, known_positions_value=known, subtotal=subtotal, subtotal_source=source,
                subtotal_difference=difference, account_difference=residual)


def diagnostic_input(section):
    """Project onto the existing single-section schema without rounding or adding evidence."""
    rows = [{k: v for k, v in row.items() if k not in ("unit_price", "currency")}
            for row in section["positions"]]
    return dict(schema_version=1, positions=rows,
                **{k: section[k] for k in ("account", "currency", "as_of", *TOTALS)})


def validate_section(raw, today, *, plain=False):
    corrections = []
    data = checked_fields(raw, SECTION_FIELDS, "section", corrections)
    if plain and "number_format" in raw:
        raise ValueError("Use sections for localized input")
    locale = "plain" if plain else data.get("number_format")
    if not plain and locale not in ("en-US", "tr-TR"):
        raise ValueError("Each section requires number_format en-US or tr-TR")
    currency = data.get("currency")
    if not text(currency) or not re.fullmatch("[A-Z]{3}", currency):
        corrections.append("missing or invalid currency")
        currency = None
    day = data.get("as_of")
    if day is not None and (not observation_date(day) or day > today):
        corrections.append("invalid or future as_of")
        day = None
    rows = data.get("positions")
    if not isinstance(rows, list):
        raise ValueError("Expected a positions array")
    count = data.get("position_count")
    if count is not None and (type(count) is not int or count != len(rows)):
        corrections.append("position_count differs from visible rows")
    positions = [read_row(row, i, locale, currency, corrections) for i, row in enumerate(rows, 1)]
    for symbol, n in Counter(r["symbol"] for r in positions).items():
        if symbol and n > 1:
            corrections.append(f"duplicate symbol {symbol}")
    section = dict(account=data.get("account"), currency=currency, as_of=day, positions=positions,
                   **amounts(data, TOTALS + GAINS, locale, currency, "section", corrections))
    check = reconcile(section, corrections)
    return dict(transcription=raw, normalized=section, reconciliation=check, corrections=corrections)


def encode(doc):
    return json.dumps(doc, default=lambda value: format(value, "f"), indent=2, allow_nan=False) + "\n"


def import_portfolio(path, output=None):
    now = datetime.now(UTC)
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields,
                      parse_float=lambda token: amount(token, "JSON number", signed=True))
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Expected schema_version 1")
    plain = "sections" not in data
    if plain:
        data.pop("schema_version")
        source, sections = "manual", [data]
    else:
        validate_fields(data, "schema_version source sections", "transcription")
        source, sections = data.get("source"), data["sections"]
        if source not in ("manual", "screenshot") or not isinstance(sections, list) or not sections:
            raise ValueError("Expected source manual or screenshot and nonempty sections")
    today = now.astimezone().date().isoformat()
    results = [validate_section(item, today, plain=plain) for item in sections]
    report = dict(schema_version=1, source=source, collected_at_utc=now.isoformat(),
                  input_sha256=sha256(raw).hexdigest(), sections=results)
    output = output or HISTORY / now.strftime("%Y%m%dT%H%M%S%fZ")
    files = {}
    for i, result in enumerate(results, 1):
        result["diagnostic_input"] = None
        if result["corrections"]:
            continue
        name = f"account-{i}.json"
        content = encode(diagnostic_input(result["normalized"]))
        try:
            snapshot(json.loads(content), today)
        except ValueError as exc:
            result["corrections"].append(str(exc))
            continue
        result["diagnostic_input"] = name
        files[name] = content
    files["snapshot.json"] = encode(report)
    output.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        with (output / name).open("x", encoding="utf-8") as stream:
            stream.write(content)
    return output, report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert import-portfolio data/runs/transcription.json
Output: snapshot.json and one account-N.json per validated section for diagnose.""")
    parser.add_argument("input", type=Path, help="Transcription or manual account JSON")
    parser.add_argument("--output", type=Path, help=f"New directory (default {HISTORY}/<UTC timestamp>)")
    args = parser.parse_args(argv)
    try:
        folder, report = import_portfolio(args.input, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(folder / "snapshot.json")
    for i, section in enumerate(report["sections"], 1):
        print(f"Section {i}:", section["diagnostic_input"] or "correction required")
        account = section["normalized"]
        difference = section["reconciliation"]["subtotal_difference"]
        delta = format(difference, "f") if difference is not None else "unknown"
        print(f"  {len(account['positions'])} rows, subtotal difference {delta} {account['currency'] or ''}")
        for issue in section["corrections"]:
            print(f"  {issue}")
    return int(any(section["corrections"] for section in report["sections"]))
