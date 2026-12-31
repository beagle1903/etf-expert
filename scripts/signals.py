"""Measure adjusted-close trends on completed sessions in one verified daily snapshot."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from .daily_prices import encode, verified_replay, watchlist
from .diagnostic_markdown import show


DEFAULT_BENCHMARK = "IVV:P"
HISTORY = 22  # Two adjacent 20-session returns.


def rsi(values):
    """Simple (Cutler) RSI. A flat window is neutral."""
    changes = [b - a for a, b in pairwise(values)]
    gains = sum(max(x, 0) for x in changes)
    total = sum(abs(x) for x in changes)
    return 100 * gains / total if total else Decimal(50)


def metrics(values):
    result = dict(close=values[-1] if values else None)
    for n in (5, 20):
        result[f"sma{n}"] = sum(values[-n:]) / n if len(values) >= n else None
        result[f"return{n}_pct"] = (100 * (values[-1] - values[-n-1]) / values[-n-1]
                                    if len(values) > n else None)
    result["rsi14"] = rsi(values[-15:]) if len(values) >= 15 else None
    return result


def series(prices, days, target, problem=None):
    """Use only the consecutive suffix ending on the requested session."""
    fund = prices["funds"].get(target["symbol"])
    if not fund:
        return [], problem or "missing listing in price run"
    if fund["status"] == "failed":
        return [], "; ".join(fund["errors"]) or "unverified prices"
    listing = fund["listing"]
    if listing != target:
        problem = "symbol, venue, market or currency mismatch"
    if problem:
        return [], problem
    values = []
    for day in reversed(days):
        value = fund["observations"].get(day, {}).get("adjusted_close")
        if value is None:
            problem = ("missing adjusted close" if values else "stale or missing adjusted close") + f" on {day}"
            break
        values.append(Decimal(str(value)))
    if not problem and len(values) < HISTORY:
        problem = "short history"
    return values[::-1], problem


def windows(prices, days, target, problem=None):
    values, gap = series(prices, days, target, problem)
    # A missing last close must not erase a valid observation one session earlier.
    prior = values[:-1] if values else series(prices, days[:-1], target, problem)[0]
    return [metrics(prior), metrics(values)], len(values), gap


def crossings(before, now):
    events = []
    for key, threshold in (("rsi14", 30), ("rsi14", 70), ("excess20_pp", 0)):
        a, b = before[key], now[key]
        if a is None or b is None:
            continue
        label = "RSI" if key == "rsi14" else "20-session excess"
        if a < threshold <= b:
            events.append(f"{label} reached or crossed {threshold} upward")
        elif a > threshold >= b:
            events.append(f"{label} reached or crossed {threshold} downward")
    if before["sma20"] is not None and now["sma20"] is not None:
        a = before["close"] - before["sma20"]
        b = now["close"] - now["sma20"]
        if a <= 0 < b:
            events.append("close moved above SMA20")
        elif a >= 0 > b:
            events.append("close moved below SMA20")
    return events


def measure(prices, days, target, reference, benchmark, problem=None):
    symbol = target["symbol"]
    points, count, gap = windows(prices, days, target, problem)
    for point, base in zip(points, reference, strict=True):
        ret = point["return20_pct"]
        point["excess20_pp"] = (ret - base if symbol != benchmark and ret is not None
                                and base is not None else None)
    previous, current = points
    reason = None
    if symbol == benchmark:
        reason = "reference symbol"
    elif current["return20_pct"] is None:
        reason = gap
    elif current["excess20_pp"] is None:
        reason = f"{benchmark} return unavailable"
    changes = {k: current[k] - previous[k] if current[k] is not None and previous[k] is not None else None
               for k in ("rsi14", "excess20_pp")}
    return dict(symbol=symbol, requested_listing=target, consecutive=count, gap=gap,
                previous=previous, current=current, changes=changes, crossings=crossings(previous, current),
                excluded=reason, rank=None, tied=False)


def rank(rows):
    # Match ties at the published precision. Competition ranks skip tied places.
    scores = [row["current"]["excess20_pp"] for row in rows if not row["excluded"]]
    counts = Counter(scores)
    places = {}
    for i, score in enumerate(sorted(scores, reverse=True), 1):
        places.setdefault(score, i)
    for row in rows:
        if not row["excluded"]:
            score = row["current"]["excess20_pp"]
            row.update(rank=places[score], tied=counts[score] > 1)
    return len(scores)


def numbers(point):
    return {k: round(float(v), 6) if v is not None else None for k, v in point.items()}


def session_window(prices, session):
    sessions = prices["expected_sessions"]
    if session is not None and session not in sessions:
        raise ValueError(f"{session} is not a completed session in this snapshot")
    end = len(sessions) if session is None else sessions.index(session) + 1
    return sessions[max(0, end - HISTORY):end]


def build(prices, targets=None, *, benchmark=DEFAULT_BENCHMARK, session=None):
    """Targets are explicit account listings or every symbol in request order."""
    days = session_window(prices, session)
    (symbol, listing), = watchlist([benchmark]).items()
    if listing["venue"] is None and symbol in prices["funds"]:
        listing["venue"] = prices["funds"][symbol]["listing"]["venue"]
    points, _, gap = windows(prices, days, listing)
    reference = [point["return20_pct"] for point in points]
    if targets is None:
        targets = [fund["listing"] for fund in prices["funds"].values()]
    counts = Counter(t["symbol"] for t in targets)
    rows = []
    for target in targets:
        problem = "duplicate symbol" if counts[target["symbol"]] > 1 else None
        row = measure(prices, days, target, reference, symbol, problem)
        for key in ("previous", "current", "changes"):
            row[key] = numbers(row[key])
        rows.append(row)
    ranked = rank(rows)
    sources = {s: dict(listing=f["listing"], source=f["source"], errors=f["errors"])
               for s, f in prices["funds"].items() if s in counts or s == symbol}
    partial = bool(gap or any(row["gap"] for row in rows))
    return dict(policy="adjusted-trends-v1", prices_sha256=sha256(encode(prices)).hexdigest(),
                status="partial" if partial else "complete",
                as_of=prices["as_of"], cutoff_utc=prices["cutoff_utc"], session=days[-1],
                previous_session=days[-2] if len(days) > 1 else None, sessions=days,
                benchmark=listing, benchmark_gap=gap,
                benchmark_returns=numbers(dict(previous=reference[0], current=reference[1])),
                requested=len(rows), ranked=ranked, rows=rows, sources=sources)


def display(value, suffix="", signed=False):
    if value is None:
        return "n/a"
    return (f"{value:+.2f}" if signed else f"{value:.2f}") + suffix


def markdown(report):
    ref = report["benchmark"]
    benchmark = ref["symbol"] + (f":{ref['venue']}" if ref["venue"] else "")
    lines = [
        "", f"## Adjusted trends and momentum ({report['status']})", "",
        f"{report['session']} vs {report['previous_session'] or 'no prior session'}. "
        f"USD adjusted closes. {benchmark} returned "
        f"{display(report['benchmark_returns']['current'], '%', True)} over 20 sessions. "
        f"Ranked {report['ranked']}/{report['requested']} requested by excess return over {benchmark}.",
        "RSI measures each fund's own gains and losses. Excess is the 20-session return difference "
        "in percentage points. Changes compare consecutive sessions. These observations do not select trades.",
        "",
        "| ETF | Adjusted close | SMA5 | SMA20 | 5-session | 20-session | RSI14 (change) | "
        "Excess (change) | Rank | Coverage and crossings |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in report["rows"]:
        now, delta = row["current"], row["changes"]
        notes = [row["gap"], row["excluded"], *row["crossings"]]
        status = ", ".join(dict.fromkeys(filter(None, notes)))
        if row["gap"]:
            status = f"{row['consecutive']}/{HISTORY} closes, " + status
        place = str(row["rank"] or "n/a") + (" tied" if row["tied"] else "")
        cells = [show(row["symbol"]), display(now["close"]), display(now["sma5"]), display(now["sma20"]),
                 display(now["return5_pct"], "%", True), display(now["return20_pct"], "%", True),
                 f"{display(now['rsi14'])} ({display(delta['rsi14'], signed=True)})",
                 f"{display(now['excess20_pp'], ' pp', True)} ({display(delta['excess20_pp'], signed=True)})",
                 place, show(status) or "complete"]
        lines.append("| " + " | ".join(cells) + " |")
    if report["benchmark_gap"]:
        lines.extend(["", f"Benchmark limitation for {benchmark} - {show(report['benchmark_gap'])}"])
    return lines


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("folder", type=Path, help="Saved daily-prices directory")
    parser.add_argument("--benchmark", default=DEFAULT_BENCHMARK, help="SYMBOL[:VENUE], default IVV:P")
    parser.add_argument("--session", help="Completed YYYY-MM-DD in the snapshot, default last")
    args = parser.parse_args(argv)
    try:
        report = build(verified_replay(args.folder), benchmark=args.benchmark, session=args.session)
        print(encode(report).decode())
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, OSError) as exc:
        parser.error(str(exc))
    return int(report["status"] != "complete")
