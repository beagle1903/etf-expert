"""Screen a verified US ETF watchlist for rebounds after a pullback, offline."""

import argparse
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import stdev

from . import daily, daily_prices, signals
from .daily_prices import encode, watchlist
from .diagnostic_markdown import show
from .signals import display


# Ordered, venue-pinned market proxies. See docs/radar.md for scope and sources.
GROUPS = {
    "IVV": ("IVV:P", "SPY:P", "VOO:P"),
    "VB": ("VB:P", "IWM:P", "IJR:P"),
    "VEA": ("VEA:P", "SCHF:P", "IEFA:Z"),
}
PULLBACK_PCT = 3
MIN_MOVE_SD = 1


def proxy(target, override):
    token = f"{target['symbol']}:{target['venue']}"
    for anchor, peers in GROUPS.items():
        if token not in peers:
            continue
        exposure = daily.BENCHMARKS[anchor]
        # A requested anchor has a specific alternate. Never shop for a
        # different comparison based on availability or observed returns.
        reference = override or next(p for p in peers if p != token)
        if reference == token:
            return exposure, reference, "cannot compare a listing with itself"
        if reference not in peers:
            return exposure, reference, "benchmark exposure or venue mismatch"
        return exposure, reference, None
    return None, override, "no verified benchmark group for this listing"


def measures(values):
    now = signals.metrics(values)
    prior = signals.metrics(values[:-5])
    moves = [100 * (b - a) / a for a, b in pairwise(values)]
    # Estimate volatility before the latest move, never including that move.
    volatility = stdev(moves[:-1]) if len(values) == signals.HISTORY else None
    high = max(values[-21:]) if len(values) >= 21 else None
    return dict(drawdown20_pct=100 * (values[-1] - high) / high if high else None,
                prior5_pct=prior["return5_pct"], return5_pct=now["return5_pct"],
                return20_pct=now["return20_pct"], return1_pct=moves[-1] if moves else None,
                volatility20_pct=volatility, move_sd=moves[-1] / volatility if volatility else None)


def explain(m):
    """Keep every failed condition visible. Decisions precede display rounding."""
    support, against = [], []
    pullback = m["drawdown20_pct"] <= -PULLBACK_PCT
    reversal = m["prior5_pct"] < 0 < m["return5_pct"]
    rebound = m["move_sd"] >= MIN_MOVE_SD
    keeping_pace = m["excess5_pp"] >= 0
    if pullback:
        support.append("Pullback meets the depth threshold.")
        against.append("The loss from the recent high persists.")
    else:
        against.append("Pullback below the depth threshold.")
    if reversal:
        support.append("Five-session momentum turned positive.")
    else:
        against.append("No negative-to-positive five-session reversal.")
    if rebound:
        support.append("Latest gain reached the volatility threshold.")
    else:
        against.append("Latest move lacks a volatility-adjusted rebound.")
    if keeping_pace:
        support.append("Kept pace with or beat the proxy over five sessions.")
    else:
        against.append("Trailed the proxy over five sessions.")
    flagged = pullback and reversal and rebound and keeping_pace
    if m["return5_pct"] < 0 and m["benchmark5_pct"] < 0:
        against.append("Both fund and proxy fell over five sessions.")
    elif m["return5_pct"] > 0 and m["benchmark5_pct"] > 0:
        against.append("The proxy also rose, so the bounce may be market-wide.")
    if m["return20_pct"] < 0:
        against.append("Twenty-session return remains negative.")
    if m["excess20_pp"] < 0:
        against.append("Still trails the proxy over twenty sessions.")
    return flagged, support, against


def assess(prices, days, target, override):
    values, gap = signals.series(prices, days, target)
    m = measures(values)
    reasons = []
    if gap:
        reasons.append(f"fund history {len(values)}/{signals.HISTORY} closes, {gap}")
    elif m["volatility20_pct"] == 0:
        reasons.append("zero prior volatility, scaled move undefined")

    exposure, reference, problem = proxy(target, override)
    base = []
    if problem:
        reasons.append(problem)
    else:
        listing, = watchlist([reference]).values()
        base, gap = signals.series(prices, days, listing)
        if len(base) < 21:
            reasons.append(f"{reference} history {len(base)}/21 closes, {gap}")
    benchmark = signals.metrics(base)
    for n in (5, 20):
        key = f"return{n}_pct"
        a, b = m[key], benchmark[key]
        m[f"benchmark{n}_pct"] = b
        m[f"excess{n}_pp"] = a - b if a is not None and b is not None else None

    status, support, against = "unresolved", [], []
    if not reasons:
        flagged, support, against = explain(m)
        status = "flagged" if flagged else "unflagged"
    return dict(listing=target, exposure=exposure, benchmark=reference, status=status,
                consecutive=len(values), benchmark_consecutive=len(base), metrics=signals.numbers(m),
                supporting=support, conflicting=against, unresolved=reasons)


def build(prices, targets, *, session=None, benchmark=None):
    days = signals.session_window(prices, session)
    if benchmark is not None:
        listing, = watchlist([benchmark]).values()
        if listing["venue"] is None:
            raise ValueError("pin the benchmark venue with SYMBOL:VENUE")
        benchmark = benchmark.upper()
    rows = [assess(prices, days, t, benchmark) for t in targets]
    unresolved = sum(r["status"] == "unresolved" for r in rows)
    sources = {s: dict(listing=f["listing"], source=f["source"], errors=f["errors"])
               for s, f in prices["funds"].items()}
    return dict(policy="watchlist-rebound-v1", status="partial" if unresolved else "complete",
                prices_sha256=sha256(encode(prices)).hexdigest(), as_of=prices["as_of"],
                cutoff_utc=prices["cutoff_utc"], session=days[-1], sessions=days,
                requested=len(rows), assessed=len(rows) - unresolved,
                flagged=sum(r["status"] == "flagged" for r in rows), unresolved=unresolved,
                valuation="unavailable from prices", portfolio_fit="not assessed",
                benchmark_override=benchmark,
                rows=rows, sources=sources)


def replay(folder, *, session=None, benchmark=None, symbols=None):
    if (folder / "prices").is_dir():
        if symbols is not None:
            raise ValueError("the briefing freezes its watchlist, use --symbols only on a price folder")
        briefing, prices = daily.verified_briefing_and_prices(folder)
        symbols = briefing["watchlist"]
    else:
        prices = daily_prices.verified_replay(folder)
    funds = prices["funds"]
    if symbols is None:
        targets = [f["listing"] for f in funds.values()]
    else:
        targets = list(watchlist(symbols).values()) if symbols else []
        for t in targets:
            if t["venue"] is None and t["symbol"] in funds:
                t["venue"] = funds[t["symbol"]]["listing"]["venue"]
    return build(prices, targets, session=session, benchmark=benchmark)


def markdown(report):
    lines = [
        f"# Watchlist radar for {report['session']}", "",
        f"Requested {report['requested']} | Assessed {report['assessed']} | "
        f"Flagged {report['flagged']} | Unresolved {report['unresolved']}", "",
        "Research only. Prices cannot establish valuation or portfolio fit.",
        f"USD adjusted closes from {report['sessions'][0]} through {report['session']}. "
        f"Snapshot cutoff {report['cutoff_utc']}.",
        f"Flags require a drawdown of at least {PULLBACK_PCT}% from the 20-session high, a negative "
        f"five-session return followed by a positive one, a daily gain of at least {MIN_MOVE_SD} SD "
        "and nonnegative five-session excess. SD uses the previous 20 daily returns. "
        "Excess is fund return minus proxy return in percentage points. Tests use unrounded values.", "",
    ]
    flags = [r["listing"]["symbol"] for r in report["rows"] if r["status"] == "flagged"]
    if not report["requested"]:
        lines.append("This briefing has no watchlist entries.")
    elif flags:
        lines.append("**Closer look** " + ", ".join(flags))
    else:
        lines.append("No supported flags." + (" Unresolved rows remain open." if report["unresolved"] else ""))
    lines.extend(["", "| ETF | Proxy | Result | Drawdown | Prior 5 | Last 5 | Last 20 | Day | "
                  "Prior SD | Day / SD | Excess 5 | Excess 20 |",
                  "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for row in report["rows"]:
        m = row["metrics"]
        cells = [row["listing"]["symbol"], row["benchmark"] or "unknown", row["status"]]
        cells.extend(display(m[k], "%", True) for k in
                     ("drawdown20_pct", "prior5_pct", "return5_pct", "return20_pct", "return1_pct"))
        cells.extend([display(m["volatility20_pct"], "%"), display(m["move_sd"], signed=True),
                      display(m["excess5_pp"], " pp", True), display(m["excess20_pp"], " pp", True)])
        lines.append("| " + " | ".join(cells) + " |")
    for row in report["rows"]:
        lines.extend(["", f"**{row['listing']['symbol']}** ({row['status']})", ""])
        if row["benchmark_consecutive"]:
            m = row["metrics"]
            lines.append(f"- {row['exposure']} proxy {row['benchmark']} returned "
                         f"{display(m['benchmark5_pct'], '%', True)} over five sessions and "
                         f"{display(m['benchmark20_pct'], '%', True)} over twenty.")
        for label, key in (("Support", "supporting"), ("Cautions", "conflicting"), ("Gaps", "unresolved")):
            if row[key]:
                lines.append(f"- **{label}** " + show(" ".join(row[key])))
    lines.extend(["", "## Yahoo chart requests for the full snapshot", ""])
    for symbol, item in report["sources"].items():
        source = item["source"]
        line = f"- [{symbol}]({source['url']}) {source.get('collected_at_utc', 'skipped')}"
        if item["errors"]:
            line += " " + show(", ".join(item["errors"]))
        lines.append(line)
    return "\n".join(lines)


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("folder", type=Path, help="Saved daily briefing or daily-prices folder")
    parser.add_argument("--session", help="Completed YYYY-MM-DD in snapshot, default last")
    parser.add_argument("--symbols", nargs="+", help="Requested listings for a daily-prices folder only")
    parser.add_argument("--benchmark", help="Require a specific compatible proxy, SYMBOL:VENUE")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown")
    args = parser.parse_args(argv)
    try:
        report = replay(args.folder, session=args.session, benchmark=args.benchmark, symbols=args.symbols)
        print(encode(report).decode() if args.json else markdown(report))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, OSError) as exc:
        parser.error(str(exc))
    return int(report["status"] != "complete")
