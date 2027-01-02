"""Compare a finalized review with a dated account or an unchanged-holdings estimate."""

import argparse
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from . import fund_news
from .diagnostic_evidence import CACHE_ERRORS, price_check
from .investment_policy import read_json
from .monitor_activity import activity, change, reconcile
from .monitor_markdown import markdown
from .portfolio_diagnostics import compare, percent, snapshot
from .portfolio_review import UNKNOWN, choices, encode, read_account, validate
from .replacements import trailing_window
from .screen_etfs import observation_date
from .thesis import replay as replay_theses
from .thesis_checks import review_due


def baseline(record):
    proof = record["evidence"]
    validate(proof, {key: record[key] for key in ("evidence_sha256", "priorities", "decisions")})
    if datetime.fromisoformat(record["recorded_at_utc"]).utcoffset() is None:
        raise ValueError("Missing review timezone")
    saved = proof["snapshot"]
    if (proof["schema_version"] != 1 or proof["comparison"] is None
            or saved["as_of"] != proof["as_of"] or not observation_date(proof["as_of"])
            or proof["policy"]["as_of"] != proof["as_of"]):
        raise ValueError("Need a finalized review of a dated, same-day normalized account")
    # Restore exact decimals from the saved evidence without reopening mutable source files.
    raw = {k: saved[k] for k in ("account", "currency", "as_of", "account_total", "cash")}
    if saved["invested_source"] == "reported":
        raw["invested_total"] = saved["invested_total"]
    fields = ("symbol", "market", "venue", "quantity", "quantity_basis_date", "value", "classification",
              "reported_gain_loss", "reported_gain_pct")
    rows = [{k: row[k] for k in fields} for row in saved["positions"]]
    return snapshot(dict(raw, schema_version=1, positions=rows), saved["as_of"])


def estimate(before, as_of, prices, basis):
    rows = [dict(row) for row in before["positions"]]
    if basis is not None:
        for row in rows:
            row["quantity_basis_date"] = basis
    check, daily = price_check(dict(before, positions=rows), as_of, prices, same_session=False)
    if daily is None:
        raise ValueError(check["reason"])
    day = check["session"]
    if daily["as_of"] != as_of or day <= before["as_of"] or (basis is not None and basis != day):
        raise ValueError("Need a later completed session, matching price run date and confirmed basis date")
    invested = check["invested_value"]
    total = invested + before["cash"] if invested is not None and before["cash"] is not None else None
    for row, quote in zip(rows, check["positions"], strict=True):
        row.update(value=quote["value"], weight_pct=percent(quote["value"], total),
                   reported_gain_loss=None, reported_gain_pct=None)
    after = dict(before, positions=rows, as_of=day, account_total=total, invested_total=invested if total else None,
                 invested_source="verified closes", unreconciled=None if total is None else Decimal(0),
                 known_positions_value=sum((r["value"] or Decimal(0) for r in rows), Decimal(0)),
                 gaps=[] if total else ["incomplete estimate"])
    return after, check, daily


def concentration(account, comparison):
    weights = sorted((r["weight_pct"] for r in account["positions"] if r["weight_pct"] is not None),
                     reverse=True)
    complete = not account["gaps"] and account["account_total"] is not None
    classes = comparison["classes"]
    equity = classes["equity"]["weight_pct"] if complete and not classes["unknown"]["value"] else None
    return dict(largest_pct=max(weights, default=0) if complete else None,
                top_three_pct=sum(weights[:3]) if complete else None, equity_pct=equity)


def risk(before, after, old, new):
    left, right = concentration(before, old), concentration(after, new)
    return {k: dict(before=v, after=right[k], change_pp=change(v, right[k])) for k, v in left.items()}


def drawdown(daily, row, currency, start, end):
    if not daily:
        return dict(before=None, after=None, change_pp=None, gap="no verified history supplied")
    target = dict(symbol=row["symbol"], market=row["market"], venue=row["venue"], currency=currency)
    a, b = (trailing_window(daily, target, day) for day in (start, end))
    return dict(before=a["drawdown_pct"], after=b["drawdown_pct"], source=b["source"],
                change_pp=change(a["drawdown_pct"], b["drawdown_pct"]), gap=a["gap"] or b["gap"])


def position_changes(before, after, record, daily, gaps):
    left, right = ({r["symbol"]: r for r in item["positions"]} for item in (before, after))
    decisions = {d["symbol"]: d for d in record["decisions"]}
    candidate = record["evidence"]["candidate"]
    positions = []
    for symbol in dict.fromkeys([*left, *right]):
        a, b = left.get(symbol), right.get(symbol)
        reviewed = a or (candidate if candidate and candidate["symbol"] == symbol else None)
        identities = {(r["market"], r["venue"]) for r in (reviewed, b) if r}
        linked = len(identities) == 1 and all(next(iter(identities)))
        if not linked:
            gaps.append(f"{symbol}: missing or conflicting market or venue")
        comparable = linked and (a is not None or not before["gaps"]) and (b is not None or not after["gaps"])
        for row, day in ((a, before["as_of"]), (b, after["as_of"])):
            if row and row["class_reason"]:
                gaps.append(f"{symbol} on {day}: {row['class_reason']}")
            if row and (row["quantity"] == 0 or row["value"] == 0):
                gaps.append(f"{symbol} on {day}: zero quantity or value")
                comparable = False

        def delta(key):
            return change(a[key] if a else 0, b[key] if b else 0) if comparable else None

        positions.append(dict(symbol=symbol, before=a, after=b, linked=linked,
                              prior_decision=decisions.get(symbol) if linked else None,
                              value_change=delta("value"), weight_change_pp=delta("weight_pct"),
                              quantity_change=delta("quantity"),
                              drawdown20=drawdown(daily if comparable else None, b or a, before["currency"],
                                                  before["as_of"], after["as_of"])))
    return positions


def attention(positions, old, new, rules, events, gaps):
    alerts = []

    def add(priority, subject, reason):
        alerts.append(dict(priority=priority, subject=subject, reason=reason))

    for key, label in (("position_limit", "position count"), ("equity_limit_bps", "equity exposure")):
        check = new[key]
        if check["status"] == "breach":
            crossed = old[key]["status"] == "within"
            add(1 if crossed else 2, label,
                f"{'Crossed' if crossed else 'Above'} limit of {check['cap']}{' bp' if key.endswith('bps') else ''}")
        elif check["status"] == "within" and old[key]["status"] == "breach":
            add(3, label, "Back within limit")
    for kind, current in new["classes"].items():
        if kind not in (rules["targets_bps"] or {}):
            continue
        previous = old["classes"][kind]["review_threshold_reached"]
        if current["review_threshold_reached"] is None:
            gaps.append(f"{kind}: {current['reason']}")
        elif current["review_threshold_reached"]:
            add(1 if previous is False else 2, kind,
                f"{'Crossed' if previous is False else 'At or beyond'} {rules['rebalance_threshold_bps']} bp "
                f"review threshold ({current['deviation_pp']:+.2f} pp drift)")
        elif previous:
            add(3, kind, "Back below the review threshold")
    for item in positions:
        symbol, a, b = item["symbol"], item["before"], item["after"]
        prior = item["prior_decision"]
        if a is None or b is None:
            add(2, symbol, "Newly visible position" if b else "Position no longer visible")
        elif item["quantity_change"]:
            add(2, symbol, "Reported quantity changed")
        if not b:
            continue
        if a and item["linked"] and a["asset_class"] != b["asset_class"]:
            add(2, symbol, "Classification changed")
        cap = b["fund_limit_bps"]
        if cap["status"] == "breach":
            crossed = a and item["linked"] and a["fund_limit_bps"]["status"] == "within"
            add(1 if crossed else 2, symbol, f"{'Crossed' if crossed else 'Above'} {cap['cap']} bp fund limit")
        elif a and item["linked"] and a["fund_limit_bps"]["status"] == "breach" and cap["status"] == "within":
            add(3, symbol, "Back within fund limit")
        if prior and prior["action"] == UNKNOWN:
            add(3, symbol, "Prior review left this position unresolved")
        if not gaps:
            direction, basis = choices(b, False, new, rules)
            if direction != "Hold" or (prior and prior["action"] != direction):
                add(2, symbol, f"Reassess prior {prior['action'] if prior else 'coverage'} — {basis}")
    for kind in sorted({event["type"] for event in events}):
        add(3, "activity", f"Documented {kind}")
    return sorted(alerts, key=lambda alert: (alert["priority"], alert["subject"]))


def thesis_changes(folder, as_of, after, positions, gaps, alerts):
    held = {item["symbol"]: item for item in positions if item["after"]}
    tracked = {}
    for report in replay_theses(folder, as_of):
        thesis = report["thesis"]["input"]
        identity = thesis["position"]
        if identity["account"] != after["account"]:
            continue
        symbol = identity["symbol"]
        item = held.get(symbol)
        if (identity["currency"] != after["currency"] or not item or not item["linked"]
                or any(identity[key] != item["after"][key] for key in ("market", "venue"))
                or not item["after"]["value"] or item["after"]["quantity"] == 0):
            gaps.append(f"{symbol} ({identity['market']}/{identity['venue']} {identity['currency']}): "
                        "thesis excluded, no matching confirmed position")
            continue
        tracked[symbol] = report
        assessment = report["assessment"]
        if not assessment:
            gaps.append(f"{symbol}: no thesis assessment on {as_of} (last: {report['last_assessed'] or 'none'})")
            for name, rule in thesis["triggers"].items():
                if review_due(rule, as_of):
                    alerts.append(dict(priority=2, subject=symbol, reason=f"Thesis trigger {name}: review due"))
            continue
        result = assessment["result"]
        if result["previous_version"] and result["previous_version"] != assessment["input"]["version"]:
            alerts.append(dict(priority=2, subject=symbol, reason="Thesis revised since previous assessment"))
        for name, check in result["checks"].items():
            if check["gap"]:
                gaps.append(f"{symbol}: thesis trigger {name} unassessed, {check['gap']}")
            status = check["status"]
            if check["breached"] or check["review_due"] or status == "cleared":
                priority = 1 if status == "fired" else 3 if status == "cleared" else 2
                due = ", review due" if check["review_due"] else ""
                alerts.append(dict(priority=priority, subject=symbol, reason=f"Thesis trigger {name}: {status}{due}"))
    if not tracked:
        gaps.append("No matching effective thesis for this account")
    alerts.sort(key=lambda alert: (alert["priority"], alert["subject"]))
    return dict(tracked=tracked, without_thesis=sorted(held.keys() - tracked.keys()))


def monitor(review, as_of, *, account=None, section=None, prices=None, confirm_basis=None,
            events=None, ledger=None, theses=None, news=None):
    record = read_json(review)
    before = baseline(record)
    proof = record["evidence"]
    policy = proof["policy"]
    review_id = sha256(encode(record).encode()).hexdigest()
    if not observation_date(as_of) or as_of <= before["as_of"]:
        raise ValueError("Choose a date after the review")
    check = daily = None
    if account:
        if confirm_basis is not None:
            raise ValueError("Use --confirm-basis only with unchanged holdings")
        reference, after, valid = read_account(account, section, as_of)
        if not valid or after["as_of"] != as_of:
            raise ValueError("Resolve account corrections and supply an update dated as of the requested day")
        if (before["account"], before["currency"]) != (after["account"], after["currency"]):
            raise ValueError("Expected the same account and currency")
        if prices:
            check, daily = price_check(after, as_of, prices, same_session=True)
            if not daily or daily["as_of"] != as_of or check["session"] != as_of:
                raise ValueError(f"Need aligned verified prices: {check['reason']}")
    else:
        if not prices or section is not None or events or ledger:
            raise ValueError("Use --account for sections or activity, or --prices alone to estimate")
        after, check, daily = estimate(before, as_of, prices, confirm_basis)
        reference = dict(prices=prices, confirmed_basis=confirm_basis)
    if before["duplicate_symbols"] or after["duplicate_symbols"]:
        raise ValueError("Resolve duplicate symbols before comparing positions")
    old, new = (compare(item, policy) for item in (before, after))
    gaps = [f"Review: {reason}" for reason in proof["gaps"]]
    gaps.extend(after["gaps"])
    if before["cash"] is None or after["cash"] is None:
        gaps.append("Missing cash balance")
    if new["bond_limits"] and new["classes"]["bond"]["value"]:
        gaps.append("Bond risk limits require additional evidence")
    if check:
        for row, quote in zip(after["positions"], check["positions"], strict=True):
            if quote["errors"]:
                gaps.append(f"{row['symbol']}: " + ", ".join(quote["errors"]))
            elif row["value"] is not None and abs(row["value"] - quote["value"]) > Decimal("0.01"):
                gaps.append(f"{row['symbol']}: verified close conflicts with account")
    positions = position_changes(before, after, record, daily, gaps)
    linked = {row["symbol"] for row in positions if row["linked"]}
    documented, trades = activity(before, after, events, ledger, review_id, linked, gaps)
    for row in positions:
        row["documented_trade"] = trades[row["symbol"]]
    bridge = reconcile(before, after, positions, documented, gaps)
    rules = {key: rule["value"] for key, rule in policy["rules"].items()}
    alerts = attention(positions, old, new, rules, documented["events"], gaps)
    extra = {}
    if theses:
        extra["theses"] = thesis_changes(theses, as_of, after, positions, gaps, alerts)
    if news:
        listings = [dict(p["after"], currency=after["currency"],
                         venue=p["after"]["venue"] if p["linked"] else None)
                    for p in positions if p["after"]]
        extra["news"] = fund_news.context(fund_news.verified_replay(news), as_of, listings, before["as_of"])
        for token, row in extra["news"]["listings"].items():
            gaps.extend(f"{token} news - {gap}" for gap in row["gaps"])
            for event in row["events"]:
                alerts.append(dict(priority=2, subject=token, reason=f"Check {event['kind']} notice for "
                                   f"{row['fund']} and verify share class before reassessing"))
        alerts.sort(key=lambda alert: (alert["priority"], alert["subject"]))
    return dict(schema_version=1, as_of=as_of, account=before["account"], currency=before["currency"],
                review_id=review_id, recorded_at_utc=record["recorded_at_utc"], priorities=record["priorities"],
                review_source=proof["source"], update_source=reference, prices=check, policy=policy,
                estimate=not account, before=before, after=after, prior_checks=old, checks=new,
                risk=risk(before, after, old, new), positions=positions, activity=documented, reconciliation=bridge,
                status="incomplete" if gaps else "attention" if alerts else "quiet", gaps=gaps, attention=alerts,
                **extra)


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert monitor review.json --account account.json --as-of 2026-12-14 --output data/runs/check
Output: monitor.json and monitor.md in a new folder. Repeat with --verify FOLDER to check offline replay.""")
    parser.add_argument("review", type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--account", type=Path, help="Later normalized account or imported snapshot")
    parser.add_argument("--section", type=int, help="One-based imported account section")
    parser.add_argument("--prices", type=Path, help="Verified daily-prices folder")
    parser.add_argument("--confirm-basis", help="Confirm all unchanged quantities on this close date after checking splits")
    parser.add_argument("--events", type=Path, help="Dated cash and trade evidence")
    parser.add_argument("--ledger", type=Path, help="Use tracked fills for this review instead of trade events")
    parser.add_argument("--theses", type=Path, help="Read thesis assessments for the requested date from this ledger")
    parser.add_argument("--news", type=Path, help="Optional reviewed fund notices for the same as-of date")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--verify", type=Path)
    options = vars(parser.parse_args(argv))
    output, verify = options.pop("output"), options.pop("verify")
    try:
        result = monitor(**options)
        files = {"monitor.json": encode(result).encode(), "monitor.md": markdown(result).encode()}
        if verify:
            if any((verify / name).read_bytes() != content for name, content in files.items()):
                raise ValueError("Monitor does not replay from these inputs")
        else:
            output.mkdir(parents=True, exist_ok=False)
            for name, content in files.items():
                (output / name).write_bytes(content)
    except CACHE_ERRORS as exc:
        parser.error(str(exc))
    print((verify or output) / "monitor.md")
