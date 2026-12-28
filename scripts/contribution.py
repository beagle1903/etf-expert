"""Offline, whole-share, buy-only scenarios for the personal account review."""

from decimal import Decimal, ROUND_CEILING, ROUND_DOWN
import re

from .build_portfolio import BPS
from .diagnostic_markdown import show
from .investment_policy import bounds
from .portfolio_diagnostics import amount, compare, percent
from .review_markdown import context


CENT = Decimal("0.01")
ZERO = Decimal("0.00")
PRIORITY = ("Largest initial shortfall to the lower target first, then existing holdings "
            "before a new listing, then smaller positions and symbol. One pass, no sales.")
ASSUMPTIONS = ("Whole shares at the verified session market close. Round each purchase up to cents. "
               "No spreads, taxes, FX or other costs. Only new cash funds purchases and fees.")


def money(value, label):
    number = amount(value, label)
    if number is None or number != number.quantize(CENT):
        raise ValueError(f"{label} must be a cent amount")
    return number.quantize(CENT)


def class_view(values, total, targets):
    result = {}
    account_total = sum(values.values())
    for kind, value in values.items():
        gap = None
        if kind in targets:
            low, high = bounds(kind, targets[kind])
            gap = min(max(value, total * low / BPS), total * high / BPS) - value
        result[kind] = dict(value=value, weight_pct=percent(value, account_total),
                            gap=gap, policy_weight_pct=percent(value, total) if kind in targets else None)
    return result


def headroom(limit, denominator, value, exclude):
    # Excluding cash, x invested also grows the policy denominator by x.
    # Solve (value + x) * BPS <= (denominator + x) * limit.
    if exclude and limit == BPS:
        return Decimal("Infinity")
    return (denominator * limit - value * BPS) / (BPS - limit if exclude else BPS)


def purchase_limits(row, rows, classes, rules, remaining, fee):
    targets = rules["targets_bps"]
    exclude = rules["cash_treatment"] == "exclude"
    cash = classes["cash"]
    total = sum(classes.values()) - (cash if exclude else fee)
    kind = row["asset_class"]
    low, _ = bounds(kind, targets[kind])
    limits = {"remaining contribution after fee": remaining - fee,
              f"{kind} target": headroom(low, total, classes[kind], exclude)}
    cap = rules["max_fund_weight_bps"]
    if cap:
        limits["fund limit"] = headroom(cap, total, row["value_before"], exclude)
    if not exclude:
        _, reserve = bounds("cash", targets["cash"])
        limits["cash reserve"] = cash - fee - total * reserve / BPS
        # A later fee can undo a limit respected by a previous purchase.
        if fee:
            if cap and any(r["value_after"] * BPS > total * cap for r in rows):
                limits["fee would exceed a fund limit"] = ZERO
            for other in ("equity", "bond"):
                _, high = bounds(other, targets[other])
                if classes[other] * BPS > total * high:
                    limits[f"fee would exceed or worsen the {other} upper bound"] = ZERO
    return limits


def project(result, rules, choose):
    evidence = result["evidence"]
    account = evidence["snapshot"]
    budget = result["budget"]
    rows = result["rows"]
    projected = dict(account, account_total=result["post_deposit_total"], cash=budget["cash_after"],
                     positions=[row.copy() for row in account["positions"]])
    comparison = compare(projected, evidence["policy"])
    classes = {k: comparison["classes"][k]["value"] for k in ("equity", "bond", "cash")}
    targets = rules["targets_bps"]
    before = result["before"] = class_view(classes, comparison["denominator"], targets)
    if result["blockers"]:
        result["after"] = before
        return
    positions = projected["positions"]
    if evidence["candidate"]:
        positions.append(evidence["candidate"])
    eligible = []
    for item, position in zip(rows, positions, strict=True):
        action, reason = choose(position, item["candidate"], comparison, rules, new_cash=True)
        item.update(reason=reason, eligible=False)
        if action not in ("Buy", "Add"):
            continue
        if item["quote"]["errors"]:
            item["reason"] = ", ".join(item["quote"]["errors"])
            continue
        item["eligible"] = True
        eligible.append(item)

    def priority(item):
        return (-before[item["asset_class"]]["gap"], item["candidate"], item["value_before"], item["symbol"])

    fee = budget["fee_per_buy"]
    for rank, item in enumerate(sorted(eligible, key=priority), 1):
        kind = item["asset_class"]
        limits = purchase_limits(item, rows, classes, rules, budget["remaining"], fee)
        binding = min(limits, key=limits.get)
        room = max(ZERO, limits[binding]).quantize(CENT, rounding=ROUND_DOWN)
        price = Decimal(str(item["quote"]["market_close"]))
        # Use the exact ratio even for sub-cent quotes and large budgets.
        numerator, denominator = price.as_integer_ratio()
        shares = int(room * 100) * denominator // (100 * numerator)
        item.update(priority=rank, binding=binding, room=room)
        if not shares:
            item["reason"] = f"No whole share fits ({binding})"
            continue
        cost = (price * shares).quantize(CENT, rounding=ROUND_CEILING)
        item.update(shares=shares, purchase=cost, fee=fee, value_after=item["value_before"] + cost,
                    reason=f"Reduce {kind} shortfall, limited by {binding}")
        classes[kind] += cost
        classes["cash"] -= cost + fee
        budget["remaining"] -= cost + fee
        budget["purchases"] += cost
        budget["fees"] += fee
    budget["cash_after"] = classes["cash"]
    total = result["account_after"] = sum(classes.values())
    basis = total if rules["cash_treatment"] == "include" else total - classes["cash"]
    result["after"] = class_view(classes, basis, targets)
    for item in rows:
        item["weight_after_pct"] = percent(item["value_after"], total)


def plan(evidence, contribution, currency, fee_per_buy, choose):
    new = money(contribution, "contribution")
    fee = money("0" if fee_per_buy is None else fee_per_buy, "fee per buy")
    if not new or not re.fullmatch("[A-Z]{3}", currency):
        raise ValueError("Supply a positive contribution and a three-letter uppercase currency")
    account = evidence["snapshot"]
    rules = {key: rule["value"] for key, rule in evidence["policy"]["rules"].items()}
    gaps = list(evidence["gaps"])
    valid = evidence["comparison"] is not None
    existing = account["cash"] if valid else None
    if existing is None:
        gaps.append("existing cash unknown or unverified")
    if currency != account["currency"]:
        gaps.append("contribution and account currencies differ, no FX conversion")
    if currency != "USD":
        gaps.append("verified US ETF closes require USD")
    prices = evidence["prices"]
    if not prices.get("session"):
        gaps.append("need verified same-session market prices")
    classified = valid and all(not p["class_reason"] for p in account["positions"])
    if valid and not classified:
        gaps.append("unclassified holding prevents reliable target gaps")
    if valid and rules["cash_treatment"] == "exclude" and not account["invested_total"]:
        gaps.append("no invested base for cash-excluded policy")
    combined = valid and currency == account["currency"] and not account["gaps"]
    total = account["account_total"] + new if combined else None
    cash = existing + new if combined and existing is not None else None
    budget = dict(currency=currency, contribution=new, existing_cash=existing, cash_after=cash,
                  purchases=ZERO, fee_per_buy=fee, fees=ZERO, remaining=new)
    rows = []
    result = dict(schema_version=1, evidence=evidence, priority=PRIORITY, assumptions=ASSUMPTIONS,
                  post_deposit_total=total, account_after=total, budget=budget, blockers=gaps, rows=rows)
    positions = account["positions"]
    listings = positions + [evidence["candidate"]] if evidence["candidate"] else positions
    for i, position in enumerate(listings):
        candidate = i == len(positions)
        value = ZERO if candidate else position["value"] if valid else None
        quote = None
        if prices.get("session"):
            quote = prices["candidate"] if candidate else prices["positions"][i]
        weight = percent(value, total)
        rows.append(dict(symbol=position["symbol"], candidate=candidate, asset_class=position.get("asset_class"),
                         quote=quote, shares=0, purchase=ZERO, fee=ZERO, value_before=value, value_after=value,
                         weight_before_pct=weight, weight_after_pct=weight, reason="Resolve scenario blockers first"))
    # Even without a price run, show the impact on reconciled broker weights.
    basis = total if rules["cash_treatment"] == "include" else account.get("invested_total")
    if (cash is not None and classified and basis and rules["targets_bps"]
            and account["as_of"] == evidence["as_of"] and rules["base_currency"] in (None, currency)):
        project(result, rules, choose)
    if not budget["purchases"] and not gaps:
        gaps.append("No supported purchase fits the policy, evidence and whole-share budget")
    return result


def markdown(result):
    evidence, budget = result["evidence"], result["budget"]
    lines = context(evidence)
    lines[0] = f"# Buy-only contribution scenario · {evidence['as_of']}"
    lines.insert(2, "## Reported account before deposit\n")
    cap = evidence["policy"]["rules"]["max_fund_weight_bps"]["value"]
    lines.extend(["", f"Per-fund limit {show(cap, ' bp')}. {result['assumptions']} "
                  f"Flat fee per purchase {budget['fee_per_buy']}. No orders.", "",
                  f"## New cash · {budget['currency']}", "",
                  f"**{budget['contribution']}** = {budget['purchases']} purchases + "
                  f"{budget['fees']} fees + **{budget['remaining']} unspent**.", "",
                  f"Existing cash {show(budget['existing_cash'])} in account currency. "
                  f"Cash after purchases {show(budget['cash_after'])}. "
                  f"Account after deposit {show(result['post_deposit_total'])}, "
                  f"after fees {show(result['account_after'])}.", ""])
    lines.extend(f"- {show(reason)}" for reason in result["blockers"] if reason not in evidence["gaps"])
    if "before" in result:
        lines.extend(["", "## Policy gaps", "",
                      "Before means after the deposit. Positive gaps are shortfalls to the nearest target boundary. "
                      "Negative gaps are excesses. Weights below use the policy denominator.", "",
                      "| Class | Before | Gap before | After | Gap after |", "|---|---:|---:|---:|---:|"])
        for name, first in result["before"].items():
            last = result["after"][name]
            lines.append(f"| {name} | {show(first['policy_weight_pct'], '%')} | {show(first['gap'])} "
                         f"| {show(last['policy_weight_pct'], '%')} | {show(last['gap'])} |")
    lines.extend(["", "## Purchases and exclusions", "", result["priority"], "",
                  "Fund weights use total account value after deposit and after purchases.", "",
                  "| Rank | ETF | Before | Close | Shares to buy | Purchase | Fee | After | Reason |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|---|"])
    for row in sorted(result["rows"], key=lambda r: r.get("priority", float("inf"))):
        name = show(row["symbol"]) + (" (new)" if row["candidate"] else "")
        quote = row["quote"]
        close = quote["market_close"] if quote and not quote["errors"] else None
        lines.append(f"| {row.get('priority', '–')} | {name} | {show(row['weight_before_pct'], '%')} "
                     f"| {show(close)} | {row['shares']} | {row['purchase']} | {row['fee']} "
                     f"| {show(row['weight_after_pct'], '%')} | {show(row['reason'])} |")
    return "\n".join(lines) + "\n"
