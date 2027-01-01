"""Collect a US ETF distribution calendar or add private evidence offline."""

import argparse
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path

from . import distribution_sources as issuer
from . import performance
from .account_returns import collection_date
from .build_portfolio import validate_fields
from .daily_prices import watchlist
from .investment_policy import unique_fields
from .portfolio_diagnostics import amount, text
from .portfolio_review import encode
from .screen_etfs import observation_date
from .us_sessions import NEW_YORK


def load(path):
    data = json.loads(path.read_bytes().decode("utf-8-sig"), object_pairs_hook=unique_fields, parse_float=str)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def receipts(folder):
    """Take only actual credits from one verified performance run, never its buys or modeled returns."""
    evidence = json.loads((folder / "evidence.json").read_bytes(), object_pairs_hook=unique_fields)
    files = performance.build(evidence)
    for name, content in files.items():
        if (folder / name).read_bytes() != content:
            raise ValueError(f"Performance input {name} does not replay")
    result = json.loads(files["performance.json"])
    summary = {k: result[k] for k in ("account", "currency", "start", "end", "source", "collected_at_utc",
                                      "evidence_sha256", "gaps")}
    credits = [e for e in evidence["history"]["events"] if e["type"] == "distribution"]
    return dict(summary, reported_credits=sorted(credits, key=lambda e: e["date"]),
                confirmed_total=None if result["gaps"] else result["totals"]["distribution"])


def indexed(data, kind, as_of, events):
    if data is None:
        return {}
    eligibility = kind == "eligibility"
    validate_fields(data, "source collected_at_utc as_of rows" + (" account currency" if eligibility else ""), kind)
    if eligibility and (not text(data["account"]) or data["currency"] != "USD"):
        raise ValueError("Expected eligible shares for one USD account")
    day = data["as_of"]
    collection_date(data)  # Require provenance and a UTC timestamp.
    collected = str(datetime.fromisoformat(data["collected_at_utc"]).astimezone(NEW_YORK).date())
    if (not observation_date(day) or day > min(as_of, collected)
            or not isinstance(data["rows"], list)):
        raise ValueError(f"Invalid {kind} date or rows")
    index = {}
    for row in data["rows"]:
        fields = "quantity verified" if eligibility else "amount_per_share type"
        validate_fields(row, "symbol venue ex_date " + fields, kind)
        key = row["symbol"], row["ex_date"]
        if row["venue"] != "P" or key not in events or key in index:
            raise ValueError(f"Unmatched or duplicate {kind} for {key}")
        if eligibility:
            if type(row["verified"]) is not bool or row["ex_date"] > day:
                raise ValueError("Expected explicit verification and an observed ex-date")
            quantity = amount(row.get("quantity"), "eligible shares")
            index[key] = (quantity if row["verified"] else None, row["verified"])
        else:
            event = events[key]
            if (row["type"] not in ("regular", "special", "other") or day < event["announcement_date"]
                    or amount(row["amount_per_share"], "review amount") != Decimal(event["amount_per_share"])):
                raise ValueError(f"Invalid or stale classification for {key}")
            index[key] = row["type"]
    return index


def model(history, as_of, source):
    """Per-share scenario only. Unclassified recent payments block extrapolation."""
    cutoff = str(observation_date(as_of) - timedelta(days=45))
    recent = [e for e in history if e["payment_date"] >= cutoff and e["type"] != "special"][-2:]
    result = dict(per_share=None, basis_ex_dates=[e["ex_date"] for e in recent], gap=None)
    if source["status"] != "covered" or any(not r["current"] for r in source["revisions"]):
        result["gap"] = "Incomplete source or missing earlier observation"
    elif len(recent) != 2 or any(e["type"] != "regular" for e in recent):
        result["gap"] = "Need two recent payments confirmed as regular"
    else:
        result["per_share"] = sum(Decimal(e["amount_per_share"]) for e in recent) / 2
    return result


def calendar(evidence, pages):
    as_of = evidence["as_of"]
    sources, events = {}, {}
    for symbol, attempt in sorted(evidence["attempts"].items()):
        source = sources[symbol] = issuer.read_source(symbol, attempt, pages)
        source["revisions"] = issuer.revisions(source, evidence["previous"].get(symbol))
        for day, event in source.pop("announcements").items():
            events[symbol, day] = dict(event, symbol=symbol)

    account, broker = evidence["eligibility"], evidence["brokerage"]
    if broker and (broker["end"] > as_of or broker["currency"] != "USD"
                   or (account and account["account"] != broker["account"])):
        raise ValueError("Expected one matching USD account through the report date")
    for data in (account, broker, evidence["review"]):
        if data and datetime.fromisoformat(data["collected_at_utc"]) > datetime.fromisoformat(evidence["built_at_utc"]):
            raise ValueError("Future evidence collection time")
    quantities = indexed(account, "eligibility", as_of, events)
    types = indexed(evidence["review"], "review", as_of, events)
    for key, event in events.items():
        shares, verified = quantities.get(key, (None, None))
        gap = "unverified" if verified is False else "missing" if shares is None else None
        event.update(type=types.get(key, "unknown"), eligible_shares=shares, quantity_gap=gap,
                     estimated_gross=None if shares is None else shares * Decimal(event["amount_per_share"]))

    history, upcoming = [], []
    for event in sorted(events.values(), key=lambda e: (e["payment_date"], e["symbol"], e["ex_date"])):
        (history if event["payment_date"] < as_of else upcoming).append(event)
    summaries = {}
    for symbol, source in sources.items():
        past = [e for e in history if e["symbol"] == symbol]
        known = [e["estimated_gross"] for e in past if e["estimated_gross"] is not None]
        summaries[symbol] = dict(past_payments=len(past), verified_past_quantities=len(known),
                                 historical_per_share=sum(Decimal(e["amount_per_share"]) for e in past) if past else None,
                                 estimated_gross_subtotal=sum(known) if known else None,
                                 modeled_next=model(past, as_of, source))
    coverage = dict(requested=len(sources), attempted=sum(bool(s["url"]) for s in sources.values()),
                    announcements=len(events))
    for status in ("covered", "partial", "failed", "invalid", "unsupported"):
        coverage[status] = sum(s["status"] == status for s in sources.values())
    return dict(schema_version=1, evidence_sha256=sha256(encode(evidence).encode()).hexdigest(),
                as_of=as_of, currency="USD", coverage=coverage, sources=sources, historical=history,
                upcoming=upcoming, summaries=summaries, brokerage=broker,
                eligibility=account, review=evidence["review"])


def show(value):
    return "unknown" if value is None else str(value)


def markdown(report):
    lines = ["# ETF distributions", "", f"New York date {report['as_of']} · USD", "",
             "Issuer amounts are per share and may include return of capital. "
             "Personal estimates use only verified ex-date shares, before withholding. "
             "No FX conversion or automatic reinvestment is assumed.", "",
             "## Announced payments due today or later", ""]
    if not report["upcoming"]:
        lines.append("No upcoming payments observed in the available tables.")
    for e in report["upcoming"]:
        lines.append(f"- {e['payment_date']} · {e['symbol']} · {e['amount_per_share']} per share "
                     f"({e['type']}) · declared {e['announcement_date']} · ex {e['ex_date']} · "
                     f"record {e['record_date']} · eligible shares {e['quantity_gap'] or show(e['eligible_shares'])} · "
                     f"estimated gross {show(e['estimated_gross'])}")

    lines.extend(["", "## Historical announcements", "",
                  "Observed past payment dates only. Subtotals cover verified quantities only.", ""])
    for symbol, row in report["summaries"].items():
        lines.append(f"- {symbol} · {row['past_payments']} payments · {show(row['historical_per_share'])} "
                     f"per share · estimated gross {show(row['estimated_gross_subtotal'])} "
                     f"across {row['verified_past_quantities']} verified quantities")
    lines.extend(["", "## Confirmed brokerage receipts", "",
                  "Account-wide credits already included in performance. No ticker attribution. "
                  "Withholding and reinvestment details are unknown. Reinvestment buys add no income.", ""])
    broker = report["brokerage"]
    if broker is None:
        lines.append("Unknown. No account performance supplied.")
    else:
        lines.append(f"{broker['account']} · after {broker['start']} through {broker['end']} · "
                     f"total {show(broker['confirmed_total'])} · {broker['source']} collected {broker['collected_at_utc']}")
        lines.extend(f"- Unconfirmed — {gap}" for gap in broker["gaps"])
        if not broker["gaps"]:
            lines.extend(f"- {e['date']} · {e['amount']} · {e['id']}" for e in broker["reported_credits"])
    lines.extend(["", "## Modeled next unannounced distribution", "",
                  "Per-share scenario using the mean of the last two non-special past payments within "
                  "45 days, both verified regular. No payment date or personal amount is projected.", ""])
    for symbol, row in report["summaries"].items():
        forecast = row["modeled_next"]
        lines.append(f"- {symbol} · {forecast['gap'] or show(forecast['per_share'])}")
    lines.extend(["", "## Coverage and revisions", "",
                  " · ".join(f"{key} {value}" for key, value in report["coverage"].items()), "",
                  "Coverage describes the returned tables. Newer announcements may be missing.", ""])
    for symbol, source in report["sources"].items():
        lines.append(f"- {symbol} · {source['status']} · {source['error'] or source['url']} "
                     f"· {source.get('collected_at_utc', '')} · latest declaration "
                     f"{show(source.get('latest_declaration'))} · exclusions {len(source['excluded'])}")
        for change in source["revisions"]:
            detail = change["status"]
            if change["current"]:
                detail = ", ".join(f"{k.replace('_', ' ')} from {show(v)} to {show(change['current'][k])}"
                                   for k, v in sorted(change["prior"].items()) if v != change["current"][k])
            lines.append(f"  - Ex {change['ex_date']} · {detail} since {change['prior_collected_at_utc']}")
    for key in ("eligibility", "review"):
        data = report[key]
        if data:
            lines.append(f"- {key.title()} · {data['source']} as of {data['as_of']} collected {data['collected_at_utc']}")
    lines.extend(["", "## Past payment detail", "",
                  "| Pay | Symbol | Declared | Ex | Record | Per share | Type | Est. ROC | Eligible shares | Est. gross |",
                  "|---|---|---|---|---|---|---|---|---|---|"])
    for e in reversed(report["historical"]):
        values = dict(e, eligible_shares=e["quantity_gap"] or e["eligible_shares"])
        lines.append("| " + " | ".join(show(values[k]) for k in (
            "payment_date", "symbol", "announcement_date", "ex_date", "record_date", "amount_per_share",
            "type", "estimated_roc", "eligible_shares", "estimated_gross")) + " |")
    return "\n".join(lines) + "\n"


def build(evidence, pages):
    with localcontext() as context:
        context.prec = 64
        report = calendar(evidence, pages)
    return report, {"distributions.json": encode(report).encode(), "distributions.md": markdown(report).encode()}


def replay(folder):
    evidence = load(folder / "evidence.json")
    pages = {s: (folder / f"{s}.html").read_bytes() for s in issuer.CUSIPS
             if "sha256" in evidence["attempts"].get(s, {})}
    report, files = build(evidence, pages)
    for name, content in files.items():
        if (folder / name).read_bytes() != content:
            raise ValueError(f"{name} does not replay")
    return evidence, pages, report


def prior(folder, listings):
    if not folder:
        return {}
    evidence, pages, _ = replay(folder)
    previous = {}
    for symbol in listings.keys() & evidence["attempts"].keys():
        source = issuer.read_source(symbol, evidence["attempts"][symbol], pages)
        if source["status"] in ("covered", "partial"):
            previous[symbol] = {k: source[k] for k in ("collected_at_utc", "sha256", "announcements")}
    return previous


def run(args):
    if args.command == "replay":
        return replay(args.output)[2]
    if args.output.exists():
        raise ValueError("Expected a new output directory")
    if args.command == "collect":
        tokens = args.symbols or args.watchlist.read_text(encoding="utf-8-sig").split()
        listings = watchlist(tokens)
        previous = prior(args.previous, listings)
        attempts, pages = issuer.collect(listings)
        evidence = dict(schema_version=1, attempts=attempts, previous=previous,
                        review=None, eligibility=None, brokerage=None)
    else:
        evidence, pages, _ = replay(args.run)
        if any(evidence[k] is not None for k in ("review", "eligibility", "brokerage")):
            raise ValueError("Supply the original collection and all desired evidence together")
        evidence.update(review=load(args.review) if args.review else None,
                        eligibility=load(args.eligibility) if args.eligibility else None,
                        brokerage=receipts(args.performance) if args.performance else None)
    now = datetime.now(UTC)
    evidence.update(as_of=str(now.astimezone(NEW_YORK).date()), built_at_utc=now.isoformat())
    report, files = build(evidence, pages)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "evidence.json").write_bytes(encode(evidence).encode())
    for symbol, page in pages.items():
        (args.output / f"{symbol}.html").write_bytes(page)
    for name, content in files.items():
        (args.output / name).write_bytes(content)
    return report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__,
                                     epilog="Example: etf-expert distributions collect --symbols YMAX YMAG "
                                            "--output data/runs/calendar-1. Output includes distributions.md and JSON.")
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("collect", help="Fetch YMAX and/or YMAG from the daily watchlist or explicit symbols")
    group = live.add_mutually_exclusive_group()
    group.add_argument("--symbols", nargs="+")
    group.add_argument("--watchlist", type=Path, default=Path("data/runs/daily/watchlist.txt"))
    live.add_argument("--previous", type=Path, help="Prior calendar for revision comparison")
    offline = commands.add_parser("report", help="Add optional evidence to a saved collection offline")
    offline.add_argument("run", type=Path)
    offline.add_argument("--review", type=Path, help="Dated distribution type review")
    offline.add_argument("--eligibility", type=Path, help="Verified eligible shares by ex-date")
    offline.add_argument("--performance", type=Path, help="One saved performance run for actual account credits")
    for command in (live, offline):
        command.add_argument("--output", type=Path, required=True, help="New local run directory")
    commands.add_parser("replay", help="Verify a run offline").add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = run(args)
        print(encode(dict(coverage=result["coverage"], report=str(args.output / "distributions.md"))), end="")
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, AttributeError) as exc:
        parser.error(str(exc))
