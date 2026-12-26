"""Collect and replay Yahoo daily closes for an explicit US ETF watchlist."""

import argparse
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

from .collect_risk_prices import chart_url, fetch_chart
from .risk_prices import VENUES, cached_response, chart_result, validate_listing
from .us_sessions import NEW_YORK, close_time, sessions


def watchlist(symbols):
    listings = {}
    for token in symbols:
        symbol, sep, venue = token.upper().partition(":")
        if not re.fullmatch(r"[A-Z0-9]+(?:[.-][A-Z0-9]+)*", symbol) or (sep and venue not in VENUES.values()):
            raise ValueError(f"expected US symbol or SYMBOL:VENUE, got {token}")
        if symbol in listings:
            raise ValueError(f"duplicate symbol {symbol}")
        listings[symbol] = dict(symbol=symbol, market="US", currency="USD", venue=venue or None)
    if not listings:
        raise ValueError("empty watchlist")
    return listings


def values(result, group, key, size):
    groups = result["indicators"].get(group)
    if not groups:
        return [None] * size
    series, = groups
    prices = series.get(key)
    if prices is None:
        return [None] * size
    if not isinstance(prices, list) or len(prices) != size:
        raise ValueError(f"partial or misaligned {key} series")
    return prices


def observations(result, expected, collected):
    stamps = result.get("timestamp", [])
    if not isinstance(stamps, list) or any(type(t) is not int for t in stamps):
        raise ValueError("invalid daily timestamps")
    if not stamps:
        return {}, ["empty price history"]
    closes = values(result, "quote", "close", len(stamps))
    adjusted = values(result, "adjclose", "adjclose", len(stamps))
    sessions_in_window = set(expected)
    rows = {}
    errors = []
    previous = None
    for stamp, price, adj in zip(stamps, closes, adjusted, strict=True):
        instant = datetime.fromtimestamp(stamp, NEW_YORK)
        day = str(instant.date())
        if previous and day <= previous:
            raise ValueError(f"duplicate or unordered session {day}")
        previous = day
        if day not in sessions_in_window or instant > collected:
            raise ValueError(f"unexpected or incomplete session {day}")
        row = rows[day] = {}
        for key, value in (("market_close", price), ("adjusted_close", adj)):
            if type(value) not in (float, int) or not isfinite(value) or value <= 0:
                errors.append(f"unusable {key} on {day}")
                value = None
            row[key] = value
    return rows, errors


def check_last_trade(meta, final_session, collected):
    # Daily timestamps normally label the open. Check the provider's last
    # regular trade separately so a delayed intraday quote cannot pass.
    last = close_time(date.fromisoformat(final_session))
    trade = meta.get("regularMarketTime")
    if trade is None:
        if last.date() == collected.astimezone(NEW_YORK).date():
            raise ValueError("unconfirmed same-day close")
    elif type(trade) is not int or not last.timestamp() <= trade <= collected.timestamp():
        raise ValueError("stale or invalid regular market time")


def compare_prices(rows, prior):
    common = sorted(rows.keys() & prior.keys())
    revisions = []
    for day in common:
        for key, value in rows[day].items():
            old = prior[day][key]
            if value is not None and old is not None and old != value:
                revisions.append(dict(session=day, field=key, before=old, after=value))
    return len(common), revisions


def inspect_response(folder, request, listing, expected, cutoff, prior):
    outcome = dict(listing=listing, source=request, status="failed", observations={},
                   errors=[], revisions=[], compared_sessions=0)
    try:
        raw = cached_response(folder, request["sha256"]) if "sha256" in request else None
        if "error" in request:
            outcome["errors"].append(request["error"])
            return outcome
        collected = datetime.fromisoformat(request["collected_at_utc"])
        if collected.utcoffset() is None or collected < cutoff or request["http_status"] != 200:
            raise ValueError("invalid collection time or HTTP status")
        result = chart_result(raw)
        meta = result["meta"]
        venue = VENUES.get(meta["exchangeName"])
        resolved = dict(listing, venue=listing["venue"] or venue)
        validate_listing(meta, resolved, "USD")
        outcome["exchange"] = meta["exchangeName"]
        outcome["listing"] = resolved
        if prior and prior["listing"] != resolved:
            raise ValueError("listing differs from previous snapshot")
        check_last_trade(meta, expected[-1], collected)
        rows, errors = observations(result, expected, collected)
        missing = [day for day in expected if day not in rows]
        if missing:
            errors.append("missing sessions")
        if expected[-1] not in rows or rows[expected[-1]]["market_close"] is None:
            errors.append("stale or missing final close")
        outcome.update(observations=rows, missing_sessions=missing, errors=errors,
                       status="partial" if errors else "complete")
        if prior:
            outcome["compared_sessions"], outcome["revisions"] = compare_prices(rows, prior["observations"])
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError, OSError) as exc:
        outcome["errors"].append(str(exc) or type(exc).__name__)
    return outcome


def url_for(symbol, expected):
    return chart_url(symbol, date.fromisoformat(expected[0]),
                     date.fromisoformat(expected[-1]) + timedelta(days=1))


def encode(data):
    return json.dumps(data, indent=2, allow_nan=False).encode()


def replay(folder):
    raw = (folder / "requests.json").read_bytes()
    manifest = json.loads(raw)
    cutoff = datetime.fromisoformat(manifest["cutoff_utc"])
    expected = sessions(date.fromisoformat(manifest["start"]), date.fromisoformat(manifest["as_of"]), cutoff)
    listings = watchlist(manifest["symbols"])
    if list(listings) != list(manifest["requests"]):
        raise ValueError("incomplete or mismatched request manifest")
    funds = {}
    for symbol, listing in listings.items():
        request = manifest["requests"][symbol]
        if request["url"] != url_for(symbol, expected):
            raise ValueError(f"mismatched chart request for {symbol}")
        prior = manifest["baseline"].get(symbol)
        funds[symbol] = inspect_response(folder, request, listing, expected, cutoff, prior)
    return dict(policy="us-etf-daily-v1", requests_sha256=sha256(raw).hexdigest(),
                previous_sha256=manifest["previous_sha256"], as_of=manifest["as_of"],
                start=manifest["start"], cutoff_utc=manifest["cutoff_utc"],
                timezone=NEW_YORK.key, expected_sessions=expected, funds=funds)


def verified_replay(folder):
    report = replay(folder)
    if encode(report) != (folder / "daily.json").read_bytes():
        raise ValueError("daily snapshot does not replay from saved evidence")
    return report


def collect(folder, symbols, start, as_of, previous=None, *, cutoff=None):
    listings = watchlist(symbols)
    cutoff = cutoff or datetime.now(UTC)
    expected = sessions(start, as_of, cutoff)
    manifest = dict(symbols=symbols, start=str(start), as_of=str(as_of), cutoff_utc=cutoff.isoformat(),
                    previous_sha256=None, baseline={}, requests={})
    if previous:
        # Freeze only the comparison inputs. Replay needs no other run or live data.
        prior = verified_replay(previous)
        manifest["previous_sha256"] = sha256(encode(prior)).hexdigest()
        for symbol, fund in prior["funds"].items():
            if symbol in listings and fund["status"] == "complete":
                manifest["baseline"][symbol] = dict(listing=fund["listing"], observations=fund["observations"])
    folder.mkdir(parents=True, exist_ok=False)
    stop = None
    for symbol in listings:
        url = url_for(symbol, expected)
        entry = dict(url=url, error=stop) if stop else fetch_chart(url, folder)
        manifest["requests"][symbol] = entry
        if entry.get("http_status") in (403, 429):
            stop = f"skipped after HTTP {entry['http_status']}"
        (folder / "requests.json").write_bytes(encode(manifest))
    report = replay(folder)
    (folder / "daily.json").write_bytes(encode(report))
    return report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    live = commands.add_parser("collect", help="Request a new snapshot")
    live.add_argument("folder", type=Path, help="New output directory")
    live.add_argument("--symbols", nargs="+", required=True, help="US ETFs, optionally SYMBOL:VENUE")
    live.add_argument("--as-of", type=date.fromisoformat, required=True)
    live.add_argument("--start", type=date.fromisoformat, help="Inclusive, defaults to 30 calendar days including as-of")
    live.add_argument("--previous", type=Path, help="Prior run to check for price revisions")
    offline = commands.add_parser("replay", help="Verify frozen evidence and print the rebuilt report offline")
    offline.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "collect":
            start = args.start or args.as_of - timedelta(days=29)
            report = collect(args.folder, args.symbols, start, args.as_of, args.previous)
        else:
            report = verified_replay(args.folder)
    except (KeyError, TypeError, ValueError, OSError, OverflowError, AttributeError) as exc:
        parser.error(str(exc))
    print(encode(report).decode())
    return int(any(f["status"] != "complete" for f in report["funds"].values()))
