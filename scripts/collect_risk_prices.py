"""Cache daily Yahoo chart responses for the selected US listings of a saved portfolio."""

import argparse
from datetime import datetime, time, UTC, date
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .risk_prices import month_ends


def collect(portfolio, output):
    if portfolio["status"] != "allocated" or not portfolio["positions"]:
        raise ValueError("requires an allocated portfolio")
    as_of = date.fromisoformat(portfolio["profile"]["as_of"])
    first = month_ends(as_of)[0].replace(day=1)
    def epoch(day):
        return int(datetime.combine(day, time.min, UTC).timestamp())

    query = urlencode(dict(period1=epoch(first), period2=epoch(as_of.replace(day=1)), interval="1d",
                           events="div,splits", includeAdjustedClose="true"))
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
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}?{query}"
            entry.update(url=url, collected_at_utc=datetime.now(UTC).isoformat())
            try:
                request = Request(url, headers={"User-Agent": "ETF-Expert/0.1"})
                with urlopen(request, timeout=20) as response:
                    data = response.read()
                    entry["http_status"] = response.status
            except HTTPError as exc:
                entry.update(http_status=exc.code, error=str(exc))
                data = exc.read()
                if exc.code in (403, 429):
                    stop = f"skipped after HTTP {exc.code}"
            except OSError as exc:
                entry["error"] = str(exc)
                data = None
            if data is not None:
                digest = sha256(data).hexdigest()
                (output / (digest + ".raw")).write_bytes(data)
                entry["sha256"] = digest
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
