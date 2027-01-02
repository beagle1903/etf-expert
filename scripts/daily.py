"""Brief the last completed US session from a self-contained daily price snapshot."""

import argparse
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from . import daily_prices, fund_news, macro, regime, signals
from .daily_prices import encode, watchlist
from .us_sessions import CLOSED, NEW_YORK, sessions


BENCHMARKS = {"IVV": "US large cap", "VB": "US small cap", "VEA": "Developed ex-US"}
MOVE_PCT = 2


def resolve_watchlist(symbols, path):
    if path is not None:
        symbols = path.read_text(encoding="utf-8-sig").split()
    if symbols is None:
        return [], list(BENCHMARKS)
    # A benchmark on the watchlist gets one request, respecting any venue pin.
    selected = watchlist(symbols)
    tokens = dict(zip(selected, symbols, strict=True))
    return list(selected), [tokens.get(s, s) for s in dict.fromkeys([*BENCHMARKS, *selected])]


def calendar_notes(session, as_of):
    day = date.fromisoformat(session)
    notes = []
    while day < date.fromisoformat(as_of):
        day += timedelta(days=1)
        if day.strftime("%m%d") in CLOSED[day.year]:
            notes.append(f"{day} holiday/closure")
        elif day.weekday() >= 5:
            notes.append(f"{day} weekend")
        else:
            notes.append(f"{day} session not yet complete")
    return notes


def change_pct(pair):
    # Avoid losing an exact threshold crossing to binary subtraction.
    before, after = (Decimal(str(value)) for value in pair)
    return float(100 * (after - before) / before)


def observation(fund, days):
    before, after = [fund["observations"].get(d, {}) for d in days]
    closes = [row.get("market_close") for row in (before, after)]
    adjusted = [row.get("adjusted_close") for row in (before, after)]
    change = price_change = None
    alerts = []
    complete = fund["status"] != "failed" and None not in closes + adjusted
    if complete:
        price_change = change_pct(closes)
        change = change_pct(adjusted)
        if abs(change) >= MOVE_PCT:
            alerts.append("rise" if change > 0 else "drop")
    else:
        alerts.append("data gap")
    return dict(listing=fund["listing"], source=fund["source"], status="complete" if complete else fund["status"],
                errors=[] if complete else fund["errors"], market_closes=closes, adjusted_closes=adjusted,
                price_change_pct=price_change, adjusted_change_pct=change, alerts=alerts)


def transitions(rows, prior):
    changes = dict(new=[], continuing=[], resolved=[], unassessed=[])
    old = prior["symbols"] if prior else {}
    for symbol in dict.fromkeys([*rows, *old]):
        previous = old.get(symbol, {})
        row = rows.get(symbol, {})
        venue = previous.get("venue")
        switched = venue and row and row["listing"]["venue"] not in (None, venue)
        for alert in previous.get("alerts", []):
            if not row or switched or (alert != "data gap" and row["status"] != "complete"):
                changes["unassessed"].append(f"{symbol} {alert}")
            elif alert not in row["alerts"]:
                changes["resolved"].append(f"{symbol} {alert}")
        for alert in row.get("alerts", []):
            same = not switched and alert in previous.get("alerts", [])
            changes["continuing" if same else "new"].append(f"{symbol} {alert}")
    return changes


def build(prices, inputs):
    days = prices["expected_sessions"][-2:]
    rows = {s: observation(fund, days) for s, fund in prices["funds"].items()}
    ranked = sorted((s for s in rows if rows[s]["status"] == "complete"),
                    key=lambda s: -abs(rows[s]["adjusted_change_pct"]))
    gaps = [s for s in rows if rows[s]["status"] != "complete"]
    prior = inputs["prior"]
    movers = [s for s in ranked if rows[s]["adjusted_change_pct"]][:3]
    research = []
    risks = ["One session cannot establish a trend."]
    if len(ranked) >= 2:
        ordered = sorted(ranked, key=lambda s: rows[s]["adjusted_change_pct"])
        low, high = ordered[0], ordered[-1]
        spread = rows[high]["adjusted_change_pct"] - rows[low]["adjusted_change_pct"]
        if spread >= 0.01:
            research.append(f"{high} outpaced {low} by {spread:.2f} percentage points. "
                            "Did their underlying markets show a similar gap?")
    if movers and not research:
        research.append(f"Did {movers[0]}'s underlying market move by a similar amount?")
    if gaps:
        research.append(f"Verify both closes for {', '.join(gaps)} before comparing returns.")
        risks.append("Incomplete quotes can change the ranking.")
    declines = [s for s in ranked if rows[s]["adjusted_change_pct"] < 0]
    if declines:
        s = declines[0]
        risks.append(f"{s} had the largest observed decline ({rows[s]['adjusted_change_pct']:+.2f}%).")
    report = dict(policy="daily-briefing-v1", prices_sha256=sha256(encode(prices)).hexdigest(),
                inputs_sha256=sha256(encode(inputs)).hexdigest(), cutoff_utc=prices["cutoff_utc"],
                as_of=prices["as_of"], session=days[1], previous_session=days[0],
                calendar_notes=calendar_notes(days[1], prices["as_of"]),
                benchmarks=BENCHMARKS, watchlist=inputs["watchlist"], symbols=rows,
                status="partial" if gaps else "complete", missing_benchmarks=[s for s in gaps if s in BENCHMARKS],
                movers=movers, research=research, risks=risks, move_threshold_pct=MOVE_PCT,
                prior_session=prior["session"] if prior else None, alert_changes=transitions(rows, prior))
    # Old two-session briefings must still replay byte for byte.
    if "benchmark" in inputs:
        report.update(policy="daily-briefing-v2", signals=signals.build(prices, benchmark=inputs["benchmark"]))
    if "macro" in inputs:
        exposures = [(s, BENCHMARKS.get(s, "unknown") if row["listing"]["venue"] == "P"
                      and prices["funds"][s]["status"] != "failed" else "unknown") for s, row in rows.items()]
        report["regime"] = regime.build(inputs["macro"], report["as_of"], report["signals"],
                                        exposures, cutoff_utc=report["cutoff_utc"])
    if "news" in inputs:
        listings = [dict(row["listing"], venue=None) if row["status"] == "failed" else row["listing"]
                    for row in rows.values()]
        report["news"] = fund_news.context(inputs["news"], report["as_of"], listings,
                                           report["previous_session"], report["cutoff_utc"])
    return report


def percent(value):
    return "n/a" if value is None else f"{value:+.2f}%"


def markdown(report):
    prior = report["prior_session"]
    rows = report["symbols"]
    scope = "close pair " if "signals" in report else ""
    lines = [
        f"# US ETF briefing for {report['as_of']} ({scope}{report['status']})",
        "",
        f"Last completed US session **{report['session']}** vs **{report['previous_session']}**. "
        f"Cutoff {report['cutoff_utc']}.",
        "Market observations only. No personal trade decisions.",
        "",
        *(f"- {note}" for note in report["calendar_notes"]),
        "",
        f"**Missing benchmarks** {', '.join(report['missing_benchmarks']) or 'none'}.",
        "",
        "| ETF | Scope | Prior USD | Last USD | Price | Adjusted | Evidence |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for symbol, row in rows.items():
        scope = BENCHMARKS.get(symbol, "")
        if symbol in report["watchlist"]:
            scope = (scope + " watchlist").strip()
        before, after = ["n/a" if v is None else f"{v:.2f}" for v in row["market_closes"]]
        reason = ", ".join(row["errors"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {symbol} | {scope} | {before} | {after} | {percent(row['price_change_pct'])} "
                     f"| {percent(row['adjusted_change_pct'])} | {reason or row['status']} |")
    movers = [f"{s} {percent(rows[s]['adjusted_change_pct'])}" for s in report["movers"]]
    lines.extend([
        "",
        f"**Largest adjusted moves** {', '.join(movers) or 'none observed'}.",
        "",
        "**Research** " + (" ".join(report["research"]) or "No observed moves to investigate."),
        "",
        "**Risk** " + " ".join(report["risks"]),
        "",
        "## Alerts",
        "",
        f"Compared with briefing for {prior}." if prior else "First run. No prior briefing.",
        f"Rise/drop requires an adjusted move of at least {MOVE_PCT}% in magnitude. "
        "A data gap means the close pair is incomplete or unverified.",
        "",
    ])
    for state, alerts in report["alert_changes"].items():
        lines.append(f"- **{state.title()}** {', '.join(alerts) or 'none'}")
    if "signals" in report:
        lines.extend(signals.markdown(report["signals"]))
    if "regime" in report:
        lines.extend(regime.markdown(report["regime"]))
    if "news" in report:
        lines.extend(fund_news.markdown(report["news"]))
    lines.extend(["", "## Yahoo Finance chart requests", ""])
    for symbol, row in rows.items():
        source = row["source"]
        lines.append(f"- [{symbol}]({source['url']}) {source.get('collected_at_utc', 'skipped')}")
    return ("\n".join(lines) + "\n").encode()


def verified_briefing_and_prices(folder):
    prices = daily_prices.verified_replay(folder / "prices")
    inputs = json.loads((folder / "inputs.json").read_bytes())
    report = build(prices, inputs)
    if (encode(report) != (folder / "briefing.json").read_bytes()
            or markdown(report) != (folder / "briefing.md").read_bytes()):
        raise ValueError("briefing does not replay from saved evidence")
    return report, prices


def verified_replay(folder):
    return verified_briefing_and_prices(folder)[0]


def baseline(history, as_of):
    # Only completed writes in this history, ordered by as-of and then collection time.
    latest = max((p.parent for p in history.glob("????-??-??_*Z/briefing.json")
                  if p.parent.name[:10] <= str(as_of)), default=None)
    if latest is None:
        return None
    report = verified_replay(latest)
    return dict(session=report["session"], cutoff_utc=report["cutoff_utc"],
                briefing_sha256=sha256(encode(report)).hexdigest(),
                symbols={s: dict(venue=row["listing"]["venue"], alerts=row["alerts"])
                         for s, row in report["symbols"].items()})


def collect(history, as_of=None, symbols=None, path=None, macro_run=None, news=None):
    cutoff = datetime.now(UTC)
    as_of = as_of or cutoff.astimezone(NEW_YORK).date()
    start = max(date(min(CLOSED), 1, 1), as_of - timedelta(days=45))
    days = sessions(start, as_of, cutoff)
    if len(days) < 2:
        raise ValueError("need two completed US sessions in calendar")
    saved = history / "watchlist.txt"
    if symbols is None and path is None and saved.exists():
        path = saved
    selected, tokens = resolve_watchlist(symbols, path)
    inputs = dict(watchlist=selected, prior=baseline(history, as_of), benchmark=signals.DEFAULT_BENCHMARK)
    if macro_run:
        inputs["macro"] = macro.verified_replay(macro_run)
    if news:
        inputs["news"] = fund_news.verified_replay(news)
        if inputs["news"]["as_of"] != str(as_of):
            raise ValueError("Fund news must use the same as-of date")
    folder = history / f"{as_of}_{cutoff:%Y%m%dT%H%M%S%fZ}"
    first = date.fromisoformat(days[-signals.HISTORY:][0])
    prices = daily_prices.collect(folder / "prices", tokens, first, as_of, cutoff=cutoff)
    report = build(prices, inputs)
    (folder / "inputs.json").write_bytes(encode(inputs))
    (folder / "briefing.md").write_bytes(markdown(report))
    (folder / "briefing.json").write_bytes(encode(report))
    return folder, report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    live = commands.add_parser("collect", help="Request the benchmarks and optional watchlist")
    live.add_argument("--history", type=Path, default=Path("data/runs/daily"), help="Briefing history directory")
    live.add_argument("--as-of", type=date.fromisoformat, help="Defaults to today in New York")
    live.add_argument("--macro", type=Path, help="Optional saved macro snapshot for dated context")
    live.add_argument("--news", type=Path, help="Optional reviewed fund notices for the same as-of date")
    group = live.add_mutually_exclusive_group()
    group.add_argument("--symbols", nargs="+", help="Explicit US ETF symbols, optionally SYMBOL:VENUE")
    group.add_argument("--watchlist", type=Path, help="Text file, defaults to watchlist.txt in history if present")
    offline = commands.add_parser("replay", help="Verify and reproduce a saved briefing offline")
    offline.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "collect":
            folder, report = collect(args.history, args.as_of, args.symbols, args.watchlist, args.macro, args.news)
        else:
            folder = args.folder
            report = verified_replay(folder)
    except (KeyError, TypeError, ValueError, OSError, OverflowError, AttributeError, IndexError) as exc:
        parser.error(str(exc))
    print(markdown(report).decode())
    print(f"Saved briefing: {folder}")
    return int(report["status"] != "complete")
