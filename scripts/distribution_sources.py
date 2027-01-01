"""Bounded YieldMax US distribution tables. Parse the saved response again on replay."""

from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
import re
from urllib.request import urlopen
from xml.etree import ElementTree

from .portfolio_diagnostics import amount
from .us_sessions import NEW_YORK


CUSIPS = {"YMAX": "88636J659", "YMAG": "88636J642"}
HEADINGS = ["DISTRIBUTION PER SHARE", "DECLARED DATE", "EX DATE", "RECORD DATE", "PAYABLE DATE", "ROC"]


def fetch(url):
    with urlopen(url, timeout=20) as response:
        if response.url != url:
            raise ValueError(f"Unexpected redirect to {response.url}")
        return response.read()


def collect(listings):
    attempts, pages = {}, {}
    for symbol, listing in listings.items():
        entry = attempts[symbol] = dict(listing=listing, error=None, url=None)
        if symbol not in CUSIPS or listing["venue"] not in (None, "P"):
            entry["error"] = "Outside pilot or conflicting venue"
            continue
        entry["url"] = f"https://yieldmaxetfs.com/our-etfs/{symbol.lower()}/"
        try:
            page = fetch(entry["url"])
            entry["sha256"] = sha256(page).hexdigest()
            pages[symbol] = page
        except (OSError, HTTPException, ValueError) as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["collected_at_utc"] = datetime.now(UTC).isoformat()
    return attempts, pages


def table(page, symbol):
    html = page.decode("utf-8")
    fields = re.findall(r'<div class="fund-label">([^<]+)</div><div class="fund-value">([^<]+)</div>', html)
    for name, value in (("Ticker:", symbol), ("Primary Exchange:", "NYSE Arca"), ("CUSIP:", CUSIPS[symbol])):
        if [v for k, v in fields if k == name] != [value]:
            raise ValueError(f"Missing or conflicting {name} expected {value}")
    tables = re.findall(r'<table class="distributions-table">.*?</table>', html, re.S)
    if len(tables) != 1:
        raise ValueError("Expected a single distributions table")
    root = ElementTree.fromstring(tables[0])
    if [cell.text for cell in root.findall("./thead/tr/th")] != HEADINGS:
        raise ValueError("Unexpected distribution columns")
    rows = root.findall("./tbody/tr")
    if not rows:
        raise ValueError("No distribution records")
    return rows


def announcement(cells, collected):
    if len(cells) != 6 or not all(cells[:5]):
        raise ValueError("Missing amount or date, or unexpected columns")
    dollars, *dates, roc = cells
    if not dollars.startswith("$"):
        raise ValueError("Missing dollar amount")
    amount(dollars[1:], "distribution per share")
    declared, ex, record, payable = [datetime.strptime(d, "%m/%d/%Y").date() for d in dates]
    if not declared <= ex <= record <= payable or declared > collected:
        raise ValueError("Inconsistent dates or future declaration")
    return dict(announcement_date=str(declared), ex_date=str(ex), record_date=str(record),
                payment_date=str(payable), amount_per_share=dollars[1:], currency="USD",
                estimated_roc=roc if roc and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?%", roc) else None)


def read_source(symbol, attempt, pages):
    source = dict(attempt, excluded=[], announcements={})
    if attempt["error"]:
        source["status"] = "failed" if attempt["url"] else "unsupported"
        return source
    page = pages[symbol]
    if sha256(page).hexdigest() != attempt["sha256"]:
        raise ValueError(f"{symbol} issuer response changed")
    try:
        rows = table(page, symbol)
    except (ValueError, ElementTree.ParseError) as exc:
        return dict(source, status="invalid", error=str(exc))
    collected = datetime.fromisoformat(attempt["collected_at_utc"]).astimezone(NEW_YORK).date()
    source.update(venue="P", cusip=CUSIPS[symbol], rows=len(rows))
    # An ex-date identifies a single total in this table. Do not let an
    # ambiguous second row (even a malformed one) silently replace it.
    counts = Counter()
    for index, row in enumerate(rows, 1):
        cells = [cell.text for cell in row.findall("td")]
        try:
            if len(cells) > 2 and cells[2]:
                counts[str(datetime.strptime(cells[2], "%m/%d/%Y").date())] += 1
            item = announcement(cells, collected)
            source["announcements"][item["ex_date"]] = item
        except ValueError as exc:
            source["excluded"].append(dict(row=index, error=str(exc), cells=cells))
    for day, count in counts.items():
        if count > 1:
            source["announcements"].pop(day, None)
            source["excluded"].append(dict(ex_date=day, error=f"{count} conflicting rows"))
    source["status"] = "partial" if source["excluded"] else "covered"
    if not source["announcements"]:
        source.update(status="invalid", error="No usable announcements")
    else:
        source["latest_declaration"] = max(e["announcement_date"] for e in source["announcements"].values())
    return source


def revisions(source, previous):
    if previous is None or not source["announcements"]:
        return []
    changes = []
    for day, old in sorted(previous["announcements"].items()):
        current = source["announcements"].get(day)
        if current != old:
            changes.append(dict(ex_date=day, prior=old, current=current,
                                prior_collected_at_utc=previous["collected_at_utc"],
                                prior_sha256=previous["sha256"],
                                status="changed" if current else "missing from current observations"))
    return changes
