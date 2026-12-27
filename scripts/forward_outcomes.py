"""Directional, hypothetical outcomes from tracked reviews and verified daily prices."""

from collections import Counter
from datetime import date, datetime, timedelta
from itertools import islice

from .diagnostic_markdown import show
from .portfolio_review import UNKNOWN
from .risk_prices import VENUES
from .us_sessions import NEW_YORK, scheduled_sessions


HORIZONS = (5, 20, 60)
STATUSES = ("measured", "pending", "missing", "revised", "unevaluable")
METHOD = dict(
    version="forward-v1",
    entry="First scheduled US close after both the review date and the New York recording date.",
    exit="Scheduled close N sessions after entry. No substitutions for missing endpoints.",
    returns="USD adjusted close ratio, including provider dividend and split adjustments once.",
    comparison="One unit of exposure vs zero-interest USD cash. Reduce/Sell move that unit to cash vs holding.",
    costs="No taxes, trading costs, spreads or slippage. No portfolio sizing or execution assumed.",
    limitations="Hypothetical only. Repeated reviews can overlap. Counts do not establish predictive accuracy.",
)


def schedule(record):
    recorded = datetime.fromisoformat(record["recorded_at_utc"]).astimezone(NEW_YORK)
    anchor = max(recorded.date(), date.fromisoformat(record["evidence"]["as_of"]))
    days = []
    try:
        future = scheduled_sessions(anchor + timedelta(days=1), date.max)
        for session in islice(future, max(HORIZONS) + 1):
            days.append(str(session))
    except (ValueError, OverflowError):
        # Short horizons can still be supported near the edge of the calendar.
        pass
    return days


def measure(action, listing, days, horizon, daily):
    entry = days[0] if days else None
    exit_day = days[horizon] if horizon < len(days) else None
    result = dict(entry=entry, exit=exit_day, hypothetical_pct=None, alternative_pct=None, difference_pp=None)
    if action == UNKNOWN:
        return dict(result, status="unevaluable", reason="no directional decision")
    if not exit_day:
        return dict(result, status="unevaluable", reason="outside US session calendar")
    if listing["market"] != "US" or listing["currency"] != "USD" or listing["venue"] not in VENUES.values():
        return dict(result, status="unevaluable", reason="requires a pinned US venue and USD")
    fund = daily["funds"].get(listing["symbol"])
    if fund and fund["status"] != "failed" and fund["listing"] != listing:
        return dict(result, status="unevaluable", reason="daily listing differs from review")

    last = daily["expected_sessions"][-1]
    prices = {}
    for day in (entry, exit_day):
        if day > last:
            return dict(result, status="pending", reason=f"awaiting scheduled close {day}")
        quote = fund["observations"].get(day, {}) if fund else {}
        price = quote.get("adjusted_close")
        if price is None:
            return dict(result, status="missing", reason=f"missing adjusted close {day}")
        prices[day] = price

    changes = [change for change in fund["revisions"]
               if change["session"] in prices and change["field"] == "adjusted_close"]
    move = (prices[exit_day] / prices[entry] - 1) * 100
    decision, alternative = (0, move) if action in ("Reduce", "Sell") else (move, 0)
    return dict(result, status="revised" if changes else "measured", adjusted_close=prices,
                revisions=changes, hypothetical_pct=round(decision, 6), alternative_pct=round(alternative, 6),
                difference_pp=round(decision - alternative, 6))


def outcomes(reviews, decisions, daily):
    schedules = {key: schedule(record) for key, record in reviews.items()}
    counts = {str(n): Counter(dict.fromkeys(STATUSES, 0)) for n in HORIZONS}
    results = []
    for row in decisions:
        action, listing = row["decision"]["action"], row["listing"]
        fund = daily["funds"].get(listing["symbol"])
        exposure = ("cash", "hold original") if action in ("Reduce", "Sell") else ("ETF", "cash")
        if action == UNKNOWN:
            exposure = (None, None)
        horizons = {}
        for n in counts:
            item = measure(action, listing, schedules[row["review"]], int(n), daily)
            counts[n][item["status"]] += 1
            horizons[n] = item
        results.append(dict(row, hypothetical=exposure[0], alternative=exposure[1], horizons=horizons,
                            price_status=fund["status"] if fund else "absent",
                            price_errors=fund["errors"] if fund else ["symbol not requested"],
                            price_source=fund["source"] if fund else None,
                            compared_sessions=fund["compared_sessions"] if fund else 0))
    prices = {k: daily[k] for k in ("start", "as_of", "cutoff_utc", "requests_sha256", "previous_sha256")}
    prices["last_completed_session"] = daily["expected_sessions"][-1]
    return dict(method=METHOD, prices=prices,
                review_count=len(reviews), decision_count=len(results), counts_by_sessions=counts,
                hypothetical_outcomes=results, realized_investor_results=None)


def markdown(report):
    lines = ["# Hypothetical outcomes", "",
             f"{report['review_count']} reviews, {report['decision_count']} decisions. "
             f"Prices through {report['prices']['last_completed_session']}.",
             "", " ".join(value for key, value in report["method"].items() if key != "version"), "",
             "| Sessions | Measured | Pending | Missing | Revised | Unevaluable |",
             "| --- | --- | --- | --- | --- | --- |"]
    for horizon, counts in report["counts_by_sessions"].items():
        lines.append(f"| {horizon} | " + " | ".join(str(counts[key]) for key in STATUSES) + " |")
    lines.extend(["", "Differences are percentage points versus the alternative. "
                  "Follow the recording time to the original evidence and rationale.", "",
                  "| Recorded UTC | Row | Symbol | Action | Alternative | 5 sessions | 20 sessions | 60 sessions |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"])
    for row in report["hypothetical_outcomes"]:
        decision = row["decision"]
        cells = [f"[{row['recorded_at_utc'][:19]}](reviews/{row['review']}.json)", str(decision["row"]),
                 show(decision["symbol"]), decision["action"], row["alternative"] or "—"]
        for item in row["horizons"].values():
            difference = item["difference_pp"]
            cells.append(item["status"] if difference is None else f"{difference:+.2f} ({item['status']})")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
