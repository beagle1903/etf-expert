"""Standalone research pilot. Never consumed by portfolio selection."""
import csv
import hashlib
import io
import json
import sys
from datetime import datetime, UTC
from decimal import Decimal, InvalidOperation
from itertools import combinations
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

DATE = "20261130"
FUNDS = {
    "IVV": (239726, "Core S&P 500", "ishares-core-sp-500-etf"),
    "IVE": (239728, "S&P 500 Value", "ishares-sp-500-value-etf"),
    "IVW": (239725, "S&P 500 Growth", "ishares-sp-500-growth-etf"),
}


def collect(root, diagnostic=False):
    root.mkdir(parents=True)
    for ticker, (product, _, slug) in FUNDS.items():
        url = (f"https://www.ishares.com/us/products/{product}/{slug}/1464253357814.ajax"
               f"?fileType=csv&fileName={ticker}_holdings&dataType=fund&asOfDate={DATE}")
        if diagnostic:
            url = url.split("/146425")[0].replace("-sp-", "-s-p-") + "/latest-holdings.csv"
        record = dict(ticker=ticker, requested="latest" if diagnostic else DATE, url=url,
                      started=datetime.now(UTC).isoformat(), error=None)
        try:
            try:
                response = urlopen(url, timeout=25)
            except HTTPError as exc:
                response = exc
                record["error"] = str(exc)
            with response:
                record.update(status=response.status, final_url=response.url,
                              content_type=response.headers.get("Content-Type"))
                raw = response.read()
            (root / f"{ticker}.raw").write_bytes(raw)
            record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        except Exception as exc:
            record["error"] = repr(exc)
        record["finished"] = datetime.now(UTC).isoformat()
        (root / f"{ticker}.json").write_text(json.dumps(record, indent=2))
        print(record)

def valid_isin(code):
    if not (len(code) == 12 and code.isascii() and code.isalnum()
            and code[:2].isalpha() and code[-1].isdigit()):
        return False
    digits = "".join(str(int(c, 36)) for c in code)
    return sum(sum(map(int, str(int(c) * (1 + i % 2))))
               for i, c in enumerate(reversed(digits))) % 10 == 0


def assess(rows, date, full, *, weight_bases=()):
    errors = set()
    if tuple(weight_bases) != ("% of NAV",):
        errors.add("unverified Market Weight NAV percentage basis")
    if date != DATE:
        errors.add("date mismatch")
    if not full:
        errors.add("partial or unverified scope")
    groups, positions = {}, {}
    unresolved = duplicates = 0
    for row in rows:
        kind = row["Type"], row["Asset Class"]
        group = groups.setdefault("/".join(kind), dict(rows=0, missing=0, disclosed=None))
        group["rows"] += 1
        equity = kind == ("EQUITY", "Equity")
        if equity:
            code = (row.get("ISIN") or "").strip().upper()
            if not valid_isin(code):
                unresolved += 1
                errors.add("unresolved equity")
        elif kind != ("CASH", "Cash"):
            errors.add("unsupported instrument")
        try:
            weight = Decimal(row["Market Weight"])
            if not weight.is_finite() or not 0 <= weight <= 100:
                raise InvalidOperation
        except (InvalidOperation, TypeError):
            group["missing"] += 1
            errors.add("missing or invalid weight")
            continue
        group["disclosed"] = (group["disclosed"] or 0) + weight
        if equity and valid_isin(code):
            duplicates += int(code in positions)
            positions[code] = positions.get(code, 0) + weight
    values = [g["disclosed"] for g in groups.values() if g["disclosed"] is not None]
    total = sum(values) if values else None
    resolved = sum(positions.values())
    if any(x is None or abs(x - 100) > Decimal("0.5") for x in (resolved, total)):
        errors.add("insufficient or inconsistent coverage")
    return dict(date=date, full_export=full, weight_bases=weight_bases,
                groups=groups, disclosed=total,
                unresolved=unresolved, duplicate_rows=duplicates, resolved=resolved,
                positions=positions, errors=sorted(errors))


def parse(raw, ticker, dated):
    content = raw.decode("utf-8-sig")
    if content.lstrip().startswith("<"):
        return {"errors": ["HTML instead of holdings"]}
    reader = csv.reader(io.StringIO(content), strict=True)
    if next(reader) != [f"iShares {FUNDS[ticker][1]} ETF"]:
        raise ValueError("unexpected title")
    label, stamp = next(reader)
    if label != "Fund Holdings as of":
        raise ValueError("missing holdings date")
    date = datetime.strptime(stamp, "%b %d, %Y").strftime("%Y%m%d")
    weight_bases = []
    for header in reader:
        if header and header[0] == "Market Weight Basis":
            weight_bases.append(header[1] if len(header) == 2 else None)
            continue
        if header and header[0] == "Ticker":
            break
        if header and header[0] not in {"Inception Date", "Shares Outstanding", "Stock", "Bond", "Cash", "Other", ""}:
            raise ValueError("unverified scope or unexpected metadata")
    else:
        raise ValueError("missing holdings header")
    if len(set(header)) != len(header):
        raise ValueError("duplicate columns")
    rows = []
    for row in reader:
        if not row or not any(v.strip() for v in row):
            break
        rows.append(dict(zip(header, row, strict=True)))
    footer = next(reader, [""])
    full = bool(footer and footer[0].startswith("The content contained herein"))
    result = assess(rows, date, full, weight_bases=weight_bases)
    if not dated:
        result["errors"].append("diagnostic only")
    return result


def replay(root, ticker, dated):
    record = {}
    try:
        record = json.loads((root / f"{ticker}.json").read_text())
        if record["ticker"] != ticker or record["requested"] != (DATE if dated else "latest"):
            raise ValueError("request mismatch")
        if record["error"]:
            raise ValueError(record["error"])
        raw = (root / f"{ticker}.raw").read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["sha256"]:
            raise ValueError("raw digest mismatch")
        result = parse(raw, ticker, dated)
    except (OSError, ValueError, KeyError, StopIteration, csv.Error) as exc:
        result = {"errors": [repr(exc)]}
    return dict(source=record, **result)


def overlap(a, b):
    if a["errors"] or b["errors"] or a["date"] != b["date"]:
        return None
    x, y = a["positions"], b["positions"]
    return sum(min(x[k], y[k]) for k in x.keys() & y.keys())


def report(root):
    funds = {t: replay(root, t, True) for t in FUNDS}
    latest = {t: replay(root / "latest", t, False) for t in FUNDS}
    pairs = {f"{a}/{b}": overlap(funds[a], funds[b]) for a, b in combinations(FUNDS, 2)}
    return dict(target=DATE, funds=funds, diagnostic=latest, overlap_pct=pairs)


if __name__ == "__main__":
    action, path = sys.argv[1:]
    root = Path(path)
    if action == "collect":
        collect(root)
        collect(root / "latest", diagnostic=True)
    elif action != "replay":
        sys.exit("Usage: python scripts/holdings.py collect|replay DIRECTORY")
    (root / "results.json").write_text(json.dumps(report(root), indent=2, default=str))
