"""Reconcile documented activity between two end-of-day account snapshots."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json

from . import recommendations
from .investment_policy import unique_fields
from .portfolio_diagnostics import amount, text
from .screen_etfs import observation_date
from .us_sessions import NEW_YORK


def change(before, after):
    return after - before if before is not None and after is not None else None


def activity(before, after, path, ledger, review_id, listings, gaps):
    start, end = before["as_of"], after["as_of"]
    events, excluded = [], []
    source = None
    if path:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"), parse_float=str, object_pairs_hook=unique_fields)
        fields = {"account", "currency", "source", "collected_at_utc", "events"}
        if (set(data) != fields or data["account"] != before["account"] or data["currency"] != before["currency"]
                or not text(data["source"]) or not isinstance(data["events"], list)):
            raise ValueError("Expected sourced activity for the same account and currency")
        collected = datetime.fromisoformat(data["collected_at_utc"])
        if collected.utcoffset() is None or collected.utcoffset().total_seconds() != 0:
            raise ValueError("Expected UTC activity collection time")
        events = data.pop("events")
        source = dict(data, sha256=sha256(raw).hexdigest(), path=str(path))
        for event in events:
            if not observation_date(event["date"]) or observation_date(event["date"]) > collected.date():
                raise ValueError("Invalid activity date or collection time")
            if ledger and event["type"] in ("buy", "sell"):
                raise ValueError("Use one trade source, either activity or ledger")
    if ledger:
        reviews = recommendations.load_reviews(ledger)
        if review_id not in reviews:
            raise ValueError("Ledger does not contain this review")
        rows = recommendations.timeline(reviews)
        fills = recommendations.transactions(ledger, rows)
        for key, record in sorted(fills.items()):
            fill = record["fill"]
            day = str(datetime.fromisoformat(fill["executed_at"]).astimezone(NEW_YORK).date())
            if not start < day <= end:
                excluded.append(dict(id=key, reason="outside valuation interval"))
                continue
            if fill["review"] != review_id:
                other = reviews[fill["review"]]["evidence"]["snapshot"]
                if (other["account"], other["currency"]) == (before["account"], before["currency"]):
                    gaps.append(f"Fill {key} linked to another review of this account. Supply complete events")
                excluded.append(dict(id=key, reason="different review"))
                continue
            events.append(dict(id=key, date=day, type=fill["side"], symbol=fill["symbol"],
                               quantity=fill["quantity"], unit_price=fill["unit_price"], fees=fill["fees"],
                               executed_at=fill["executed_at"], recorded_at_utc=record["recorded_at_utc"]))

    totals, trades = summarize(events, start, end, listings, ledger)
    return dict(source=source, ledger=ledger, events=events, excluded=excluded, totals=totals), trades


def summarize(events, start, end, listings, ledger, *, standalone_fees=False):
    ids = set()
    totals = dict.fromkeys(("deposit", "withdrawal", "distribution", "trade_cost", "fees"), Decimal(0))
    trades = defaultdict(lambda: dict(quantity=Decimal(0), cost=Decimal(0)))
    for event in events:
        kind = event["type"]
        if not text(event["id"]) or event["id"] in ids or not start < event["date"] <= end:
            raise ValueError("Expected unique activity ID and date after review through update")
        ids.add(event["id"])
        fields = {"id", "date", "type"}
        if kind in ("deposit", "withdrawal", "distribution"):
            if set(event) != fields | {"amount"} or not (value := amount(event["amount"], kind)):
                raise ValueError("Expected a positive cash amount")
            totals[kind] += value
        elif standalone_fees and kind == "fee":
            if set(event) != fields | {"amount"} or not (value := amount(event["amount"], kind)):
                raise ValueError("Expected a positive standalone fee")
            if totals["fees"] is not None:
                totals["fees"] += value
        elif kind in ("buy", "sell"):
            if ledger:
                fields.update(("executed_at", "recorded_at_utc"))
            if (set(event) != fields | {"symbol", "quantity", "unit_price", "fees"}
                    or event["symbol"] not in listings):
                raise ValueError("Trade needs an unambiguous listing in this comparison")
            quantity = amount(event["quantity"], "quantity")
            price = amount(event["unit_price"], "unit price")
            fee = amount(event["fees"], "fees")
            if not quantity or not price:
                raise ValueError("Expected positive quantity and unit price")
            if kind == "sell":
                quantity = -quantity
            trade = trades[event["symbol"]]
            trade["quantity"] += quantity
            trade["cost"] += quantity * price
            totals["trade_cost"] += quantity * price
            if fee is None or totals["fees"] is None:
                totals["fees"] = None
            else:
                totals["fees"] += fee
        else:
            raise ValueError("Unsupported activity type")
    return totals, trades


def reconcile(before, after, positions, documented, gaps):
    totals = documented["totals"]
    net_cash = totals["deposit"] - totals["withdrawal"] + totals["distribution"]
    expected = None if totals["fees"] is None else net_cash - totals["trade_cost"] - totals["fees"]
    cash_difference = change(expected, change(before["cash"], after["cash"]))
    if expected is None:
        gaps.append("Missing trade fees prevent cash reconciliation")
    elif cash_difference:
        gaps.append("Unexplained cash change")
    # Never offset unexplained changes in different listings against each other.
    for row in positions:
        symbol = row["symbol"]
        quantity = row["quantity_change"]
        trade = row["documented_trade"]
        unmatched = change(trade["quantity"], quantity)
        row["unexplained_quantity"] = unmatched
        residual = change(trade["cost"], row["value_change"])
        if unmatched != 0 or residual is None:
            gaps.append(f"{symbol}: unknown or unmatched shares or value, price effect unresolved")
            row.update(price_effect=None, unexplained_value=residual)
        else:
            # End value less start value and net documented purchase principal,
            # including movement on quantities traded during the interval.
            row.update(price_effect=residual, unexplained_value=Decimal(0))
    known = sum((r["price_effect"] for r in positions if r["price_effect"] is not None), Decimal(0))
    total_change = change(before["account_total"], after["account_total"])
    explained = None if expected is None else known + expected + totals["trade_cost"]
    residual = change(explained, total_change)
    if residual:
        gaps.append("Unexplained change in account value")
    return dict(account_change=total_change, cash_change=change(before["cash"], after["cash"]),
                documented_cash_change=expected, unexplained_cash=cash_difference,
                supported_price_effect=known if any(r["price_effect"] is not None for r in positions) else None,
                unexplained_total=residual)
