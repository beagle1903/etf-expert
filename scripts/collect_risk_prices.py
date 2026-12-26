"""Cache daily Yahoo chart responses for the selected US listings of a saved portfolio."""

import argparse
from datetime import datetime, time, UTC, date
from hashlib import sha256
from http.client import HTTPException, IncompleteRead
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .risk_prices import month_ends


def chart_url(symbol, first, exclusive_end):
    def epoch(day):
        return int(datetime.combine(day, time.min, UTC).timestamp())

    query = urlencode(dict(period1=epoch(first), period2=epoch(exclusive_end), interval="1d",
                           events="div,splits", includeAdjustedClose="true"))
    return f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}?{query}"


def fetch_chart(url, output):
    entry = dict(url=url, collected_at_utc=datetime.now(UTC).isoformat())
    data = None
    try:
        try:
            response = urlopen(Request(url, headers={"User-Agent": "ETF-Expert/0.1"}), timeout=20)
        except HTTPError as exc:
            entry["error"] = str(exc)
            response = exc
        with response:
            entry["http_status"] = response.status
            data = response.read()
    except IncompleteRead as exc:
        entry["error"] = str(exc)
        data = exc.partial
    except (OSError, HTTPException) as exc:
        entry["error"] = str(exc) or type(exc).__name__
    if data is not None:
        digest = sha256(data).hexdigest()
        (output / (digest + ".raw")).write_bytes(data)
        entry["sha256"] = digest
    return entry


def collect(portfolio, output):
    if portfolio["status"] != "allocated" or not portfolio["positions"]:
        raise ValueError("requires an allocated portfolio")
    as_of = date.fromisoformat(portfolio["profile"]["as_of"])
    first = month_ends(as_of)[0].replace(day=1)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {}
    stop = None
    for position in portfolio["positions"]:
        symbol = position["symbol"]
        if symbol in manifest:
            continue
        entry = manifest[symbol] = {}
        if stop or position["market"] != "US":
            entry["error"] = stop or "unsupported listing market"
        else:
            entry.update(fetch_chart(chart_url(symbol, first, as_of.replace(day=1)), output))
            if entry.get("http_status") in (403, 429):
                stop = f"skipped after HTTP {entry['http_status']}"
        (output / "prices.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("portfolio", type=Path)
    parser.add_argument("output", type=Path, help="New cache directory")
    args = parser.parse_args(argv)
    try:
        entries = collect(json.loads(args.portfolio.read_bytes()), args.output)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    return int(any("error" in row for row in entries.values()))
