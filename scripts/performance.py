"""Measure and replay account performance offline or collect dated USD/TRY rates."""

import argparse
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from . import recommendations, usd_try
from .account_returns import collection_date, compare_benchmark, period_returns
from .build_portfolio import validate_fields
from .investment_policy import unique_fields
from .monitor_activity import change, reconcile, summarize
from .portfolio_diagnostics import amount, snapshot, text
from .portfolio_review import encode
from .screen_etfs import observation_date
from .us_sessions import NEW_YORK


def ledger_activity(folder, history):
    rows = recommendations.timeline(recommendations.load_reviews(folder))
    fills = recommendations.transactions(folder, rows)
    links = {(r["review"], r["decision"]["row"]): r for r in rows}
    included, excluded = [], []
    for key, record in sorted(fills.items()):
        fill = record["fill"]
        row = links[fill["review"], fill["row"]]
        listing = row["listing"]
        day = datetime.fromisoformat(fill["executed_at"]).astimezone(NEW_YORK).date().isoformat()
        if row["account"] != history["account"] or listing["currency"] != history["currency"]:
            excluded.append(dict(id=key, date=day, reason="different account or currency"))
        elif not history["start"] < day <= history["end"]:
            excluded.append(dict(id=key, date=day, reason="outside interval"))
        else:
            included.append(dict(record=record, listing=listing, date=day,
                                 sha256=sha256(encode(record).encode()).hexdigest()))
    return dict(included=included, excluded=excluded)


def capture(start, end, history, ledger, fx=None, broker_fx=None):
    evidence = dict(schema_version=1, hashes={})
    for name, path in (("opening", start), ("closing", end), ("history", history),
                       ("fx", fx), ("broker_fx", broker_fx)):
        if path is None:
            continue
        raw = path.read_bytes()
        evidence["hashes"][name] = sha256(raw).hexdigest()
        evidence[name] = json.loads(raw.decode("utf-8-sig"), parse_float=str, object_pairs_hook=unique_fields)
    evidence["ledger"] = ledger_activity(ledger, evidence["history"]) if ledger else None
    return evidence


def activity(history, ledger):
    if not isinstance(history["events"], list):
        raise ValueError("Expected an explicit events array")
    events = [dict(event) for event in history["events"]]
    if ledger is not None:
        if any(e["type"] in ("buy", "sell") for e in events):
            raise ValueError("Use one trade source, either history or ledger")
        for item in sorted(ledger["included"], key=lambda i: datetime.fromisoformat(i["record"]["fill"]["executed_at"])):
            record = item["record"]
            fill = record["fill"]
            listing = item["listing"]
            events.append(dict(id=fill["id"], date=item["date"], type=fill["side"], symbol=fill["symbol"],
                               market=listing["market"], venue=listing["venue"], quantity=str(fill["quantity"]),
                               unit_price=str(fill["unit_price"]), fees=None if fill["fees"] is None else str(fill["fees"])))
    if any(not observation_date(e["date"]) for e in events):
        raise ValueError("Invalid event date")
    return sorted(events, key=lambda e: e["date"])


def position_changes(before, after, events, gaps):
    left, right = ({r["symbol"]: r for r in account["positions"]} for account in (before, after))
    listings = defaultdict(set)
    for account in (before, after):
        day = account["as_of"]
        gaps.extend(f"{day} {gap}" for gap in account["gaps"])
        if account["cash"] is None:
            gaps.append(f"{day} missing cash")
        for row in account["positions"]:
            symbol = row["symbol"]
            listings[symbol].add((row["market"], row["venue"]))
            if row["quantity"] == 0 and row["value"]:
                gaps.append(f"{day} {symbol} positive value with zero shares")
            if row["quantity_basis_date"] not in (None, day):
                gaps.append(f"{day} {symbol} inconsistent share basis")
    # A round trip can leave no position at either endpoint. In that case
    # the trade record itself must establish the listing.
    for event in events:
        if event["type"] in ("buy", "sell") and ("market" in event or "venue" in event):
            listings[event["symbol"]].add((event.pop("market", None), event.pop("venue", None)))

    positions = {}
    for symbol, identities in listings.items():
        linked = len(identities) == 1 and all(text(field) for field in next(iter(identities)))
        if not linked:
            gaps.append(f"{symbol} missing or conflicting market or venue")
        row = positions[symbol] = dict(symbol=symbol, listing=sorted(identities, key=str))
        for key in ("quantity", "value"):
            a = left[symbol][key] if symbol in left else Decimal(0)
            b = right[symbol][key] if symbol in right else Decimal(0)
            row[key + "_change"] = change(a, b) if linked else None
    return positions


def check_events(events, before, gaps):
    flows = defaultdict(Decimal)
    shares = {r["symbol"]: r["quantity"] for r in before["positions"]}
    seen = {}
    for event in events:
        kind, day = event["type"], event["date"]
        if kind in ("buy", "sell"):
            symbol = event["symbol"]
            quantity = Decimal(event["quantity"])
            signature = (day, kind, symbol, quantity, Decimal(event["unit_price"]), amount(event["fees"], "fees"))
            if shares.get(symbol, 0) is not None:
                shares[symbol] = shares.get(symbol, 0) + (quantity if kind == "buy" else -quantity)
                if shares[symbol] < 0:
                    gaps.append(f"{event['id']} sale exceeds documented shares")
        else:
            value = Decimal(event["amount"])
            signature = (day, kind, value)
            if kind in ("deposit", "withdrawal"):
                flows[day] += value if kind == "deposit" else -value
        if signature in seen:
            gaps.append(f"Possible duplicate events {seen[signature]} and {event['id']}")
        seen[signature] = event["id"]
    return {day: net for day, net in flows.items() if net}


def check_cash(events, before, after, positions, values, gaps):
    cash = before["cash"]
    if cash is None:
        return
    for day, group in groupby(events, key=lambda e: e["date"]):
        totals, _ = summarize(group, before["as_of"], after["as_of"], positions, False, standalone_fees=True)
        if totals["fees"] is None:
            return
        cash += (totals["deposit"] - totals["withdrawal"] + totals["distribution"]
                 - totals["trade_cost"] - totals["fees"])
        if cash < 0:
            gaps.append(f"{day} negative end-of-day cash")
        if values.get(day) is not None and values[day] < cash:
            gaps.append(f"{day} valuation below documented cash")


def measure(evidence):
    history = evidence["history"]
    validate_fields(history, "account currency source collected_at_utc start end complete flow_timing "
                    "events valuations benchmark", "history")
    collected = collection_date(history)
    start, end = history["start"], history["end"]
    if not observation_date(start) or not observation_date(end) or not start < end <= collected:
        raise ValueError("Expected increasing start and end dates through collection")
    before, after = (snapshot(evidence[key], collected) for key in ("opening", "closing"))
    for account, day in ((before, start), (after, end)):
        if (account["as_of"] != day or account["account"] != history["account"]
                or account["currency"] != history["currency"]):
            raise ValueError("Need dated snapshots matching history dates, account and currency")

    gaps = []
    if history.get("complete") is not True:
        gaps.append("Complete activity for this interval has not been confirmed")
    ledger = evidence["ledger"]
    events = activity(history, ledger)
    positions = position_changes(before, after, events, gaps)
    totals, trades = summarize(events, start, end, positions, False, standalone_fees=True)
    flows = check_events(events, before, gaps)
    for symbol, row in positions.items():
        row["documented_trade"] = trades[symbol]
    reconciliation = reconcile(before, after, positions.values(), dict(totals=totals), gaps)

    valuations = history.get("valuations", {})
    if not isinstance(valuations, dict) or any(not observation_date(d) or not start < d < end for d in valuations):
        raise ValueError("Supply intermediate account valuations strictly inside the interval")
    values = {day: amount(v, "post-flow valuation") for day, v in valuations.items()}
    check_cash(events, before, after, positions, values, gaps)
    opening, closing = before["account_total"], after["account_total"]
    for day, flow in flows.items():
        value = closing if day == end else values.get(day)
        if value is not None and value < flow:
            gaps.append(f"{day} negative pre-flow valuation")
    net = totals["deposit"] - totals["withdrawal"]
    gain = closing - opening - net if not gaps else None
    returns, reason = None, None
    if gaps:
        reason = "Incomplete or unreconciled account history"
    elif flows and history.get("flow_timing") != "end_of_day":
        reason = "External flow timing must be confirmed as end_of_day"
    else:
        returns = period_returns(start, end, opening, closing, flows, values)
    benchmark = compare_benchmark(history.get("benchmark"), history["currency"], start, end, opening, flows, returns)
    report = dict(schema_version=1, evidence_sha256=sha256(encode(evidence).encode()).hexdigest(),
                  account=history["account"], currency=history["currency"], source=history["source"],
                  collected_at_utc=history["collected_at_utc"], start=start, end=end, opening=opening, closing=closing,
                  totals=totals, external_flows=flows, net_contributions=net if not gaps else None,
                  investment_gain=gain, positions=list(positions.values()), reconciliation=reconciliation, gaps=gaps,
                  unused_valuations=sorted(set(values) - set(flows)), returns=returns, returns_gap=reason,
                  excluded_fills=ledger["excluded"] if ledger else [], hypothetical_benchmark=benchmark)
    if "fx" in evidence:
        report["nominal_try"] = usd_try.translate(report, events, values, evidence)
    return report


def markdown(report):
    def show(value):
        return "unknown" if value is None else format(value, "f")

    def rates(data):
        for key, label in (("time_weighted", "Time-weighted"), ("money_weighted", "Money-weighted")):
            pct = data[key + "_pct"]
            shown = f"{pct:.4f}%" if pct is not None else data[key + "_gap"]
            yield f"- {label} return — {shown}"

    r = report
    lines = ["# Actual account performance", "",
             f"{r['account']} ({r['currency']}) · {r['start']} through {r['end']}",
             f"Source — {r['source']} collected {r['collected_at_utc']}", "",
             f"- Opening value — {show(r['opening'])}",
             f"- Closing value — {show(r['closing'])}",
             f"- Net contributions — {show(r['net_contributions'])}",
             f"- Investment gain after fees — {show(r['investment_gain'])}", "",
             "## Period returns", "", "External cash flows are applied at day end. Returns are cumulative.", ""]
    lines.extend(rates(r["returns"]) if r["returns"] else [r["returns_gap"]])
    lines.extend(["", "## Reconciliation", "", "Amounts below use documented events only.", ""])
    for section in ("totals", "reconciliation"):
        for key, value in r[section].items():
            lines.append(f"- {key.replace('_', ' ').capitalize()} — {show(value)}")
    lines.extend(f"- Check — {gap}" for gap in r["gaps"])
    lines.extend(f"- Excluded fill {e['id']} — {e['reason']}" for e in r["excluded_fills"])
    b = r["hypothetical_benchmark"]
    lines.extend(["", "## Hypothetical benchmark", "", str(b.get("name") or "Unspecified"), ""])
    if b["gap"]:
        lines.append(b["gap"])
    else:
        lines.extend([f"{b['source']} collected {b['collected_at_utc']}", "",
                      "Total return with the same external flows and no additional account fees.", "",
                      f"- Investment gain — {b['investment_gain']:.2f}", *rates(b["returns"])])
        for key, value in b["actual_minus_benchmark"].items():
            if value is not None:
                lines.append(f"- Actual less benchmark ({key[:-3].replace('_', '-')}) — {value:+.4f} pp")
    if "nominal_try" in r:
        lines.extend(usd_try.markdown(r["nominal_try"], show, rates))
    return "\n".join(lines) + "\n"


def build(evidence):
    with localcontext() as context:
        context.prec = 64
        report = measure(evidence)
    return {"performance.json": encode(report).encode(), "performance.md": markdown(report).encode()}


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect-fx", help="Fetch public TCMB USD/TRY quotes for explicit dates")
    collect.add_argument("dates", nargs="+", metavar="YYYY-MM-DD")
    collect.add_argument("--output", type=Path, required=True, help="New reference FX JSON file")
    run = commands.add_parser("measure", help="Measure a single account from normalized account files")
    run.add_argument("opening", type=Path)
    run.add_argument("closing", type=Path)
    run.add_argument("--history", required=True, type=Path, help="Sourced activity and optional benchmark JSON")
    run.add_argument("--ledger", type=Path, help="Use verified ledger fills as the only trade source")
    run.add_argument("--fx", type=Path, help="Add nominal TRY performance using saved collect-fx JSON")
    run.add_argument("--broker-fx", type=Path, help="Observed conversions for external flows (requires --fx)")
    run.add_argument("--output", type=Path, required=True, help="New private report directory")
    commands.add_parser("replay", help="Verify frozen evidence and reports").add_argument("output", type=Path)
    args = parser.parse_args(argv)
    folder = args.output
    frozen = folder / "evidence.json"
    try:
        if args.command == "collect-fx":
            if folder.exists():
                raise ValueError("Choose a new FX output file")
            data = usd_try.collect(args.dates)
            folder.parent.mkdir(parents=True, exist_ok=True)
            with folder.open("x", encoding="utf-8") as output:
                output.write(encode(data))
            print(encode(data), end="")
            return
        if args.command == "measure":
            if args.broker_fx and not args.fx:
                raise ValueError("--broker-fx requires --fx")
            evidence = capture(args.opening, args.closing, args.history, args.ledger, args.fx, args.broker_fx)
            files = build(evidence)
            folder.mkdir(parents=True, exist_ok=False)
            frozen.write_bytes(encode(evidence).encode())
            for name, data in files.items():
                (folder / name).write_bytes(data)
        else:
            evidence = json.loads(frozen.read_bytes(), object_pairs_hook=unique_fields)
            files = build(evidence)
            for name, data in files.items():
                if (folder / name).read_bytes() != data:
                    raise ValueError(f"{name} does not replay")
        print(files["performance.json"].decode(), end="")
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, AttributeError) as exc:
        parser.error(str(exc))
