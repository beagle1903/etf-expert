"""Compare holding, contributing and rebalancing a dated USD account offline."""

import argparse
from bisect import insort
from decimal import Decimal, ROUND_FLOOR, localcontext
from operator import itemgetter
from pathlib import Path

from .build_portfolio import BPS
from .contribution import CENT, ZERO, money
from .diagnostic_markdown import show
from .investment_policy import HISTORY, bounds
from .portfolio_diagnostics import amount, compare, percent
from .portfolio_review import encode, prepare
from .review_markdown import context


WIDTH = 12
MAX_TRIALS = 6000
OBJECTIVE = (
    "Clear position, fund and equity caps and move class drift strictly below the review threshold. "
    "Among passing plans prefer less gross traded value, then lower cost. "
    "Otherwise minimize excess positions, summed cap excess and summed triggered drift, in that order. "
    "Exact target gaps can remain below threshold."
)
SEARCH = (
    "Existing holdings only, one net trade per fund. Try small lot counts and sizes near policy "
    f"and funding boundaries. Keep up to {WIDTH} plans per trade count, at most {MAX_TRIALS} trials "
    "per scenario. No guarantee of minimum turnover or proof of global infeasibility."
)
ASSUMPTIONS = (
    "Simulation only. No orders. Mark quantities at the saved close. Prices stay fixed while waiting. "
    "Apply the one-way spread on each trade, round buy outlays up and sale proceeds down to cents, "
    "then charge a flat fee. Taxes and tax lots unavailable and excluded. No FX or settlement delay."
)


def trade(lots, price, terms):
    quantity = lots * terms["share_step"]
    gross = abs(quantity) * price
    spread = gross * terms["spread_bps"] / BPS
    selling = lots < 0
    # A floor on signed cash rounds proceeds down and purchase outlays up.
    raw = (gross if selling else -gross) - spread
    flow = raw.quantize(CENT, rounding=ROUND_FLOOR)
    fee = terms["fee_per_trade"]
    return dict(side="sell" if selling else "buy", quantity=abs(quantity), gross=gross,
                spread=spread, rounding=raw - flow,
                fee=fee, net_cash=flow - fee)


def assess(positions, cash, policy, trades, deposit):
    """Run the existing diagnostics on a fresh balance sheet, dropping fully sold rows only here."""
    active = [row.copy() for row in positions if row["quantity"]]
    invested = sum((row["value"] for row in active), ZERO)
    total = invested + cash
    account = dict(account_total=total, cash=cash, positions=active, invested_total=invested,
                   known_positions_value=invested, gaps=[], duplicate_symbols=[], unreconciled=ZERO)
    checks = compare(account, policy)
    if not total or not checks["denominator"]:
        return None
    breaches = []
    unknown = []
    count = checks["position_limit"]
    excess_count = 0
    if count["status"] == "breach":
        excess_count = len(active) - count["cap"]
        breaches.append(f"position count above {count['cap']}")
    elif count["status"] == "unknown":
        unknown.append(f"Position count — {count['reason']}")
    excess = drift = ZERO
    for row in active:
        cap = row["fund_limit_bps"]
        if cap["status"] == "breach":
            excess += row["policy_weight_pct"] * 100 - cap["cap"]
            breaches.append(f"{row['symbol']} above fund cap {cap['cap']} bp")
        elif cap["status"] == "unknown":
            unknown.append(f"{row['symbol']} fund weight — {cap['reason']}")
    equity = checks["equity_limit_bps"]
    if equity["status"] == "breach":
        excess += checks["classes"]["equity"]["policy_weight_pct"] * 100 - equity["cap"]
        breaches.append(f"equity above preference cap {equity['cap']} bp")
    elif equity["status"] == "unknown":
        unknown.append(f"Equity preference — {equity['reason']}")
    for kind, item in checks["classes"].items():
        if item["review_threshold_reached"]:
            breaches.append(f"{kind} at or beyond review threshold")
            drift += abs(item["deviation_pp"]) * 100
    if checks["bond_limits"] and checks["classes"]["bond"]["value"]:
        unknown.append("Bond risk evidence unavailable for " + ", ".join(checks["bond_limits"]))
    orders = list(trades.values())
    buys = -sum((t["net_cash"] + t["fee"] for t in orders if t["side"] == "buy"), ZERO)
    sales = sum((t["net_cash"] + t["fee"] for t in orders if t["side"] == "sell"), ZERO)
    fees = sum((t["fee"] for t in orders), ZERO)
    gross = sum((t["gross"] for t in orders), ZERO)
    costs = fees + sum((t["spread"] + t["rounding"] for t in orders), ZERO)
    return dict(positions=positions, cash=cash, invested=invested, total=total, deposit=deposit,
                purchases=buys, proceeds=sales, fees=fees, costs=costs, traded=gross,
                turnover_pct=percent(gross, total + costs), trades=trades, comparison=checks,
                breaches=breaches, unknown=unknown, score=(excess_count, excess, drift, gross, costs))


def sizes(state, row, rules, terms, floor, allow_sales):
    """Generate signed lot counts. Estimates only seed the search. Recheck every post-cost state."""
    unit = row["price"] * terms["share_step"]
    budget = state["cash"] - floor - terms["fee_per_trade"]
    rate = Decimal(terms["spread_bps"]) / BPS
    maximum = max(0, int(budget / (unit * (1 + rate))))
    minimum = -int(row["quantity"] / terms["share_step"]) if allow_sales else 0
    checks = state["comparison"]
    kind = row["asset_class"]
    if kind == "bond" and checks["bond_limits"]:
        maximum = 0
    if maximum - minimum <= 32:
        return [n for n in range(minimum, maximum + 1) if n]
    basis = checks["denominator"]
    exclude = rules["cash_treatment"] == "exclude"
    threshold = rules["rebalance_threshold_bps"]
    estimates = {ZERO}

    def boundary(value, bp, *, cash=False):
        # Solve value + x = weight * (basis - fee - spread * abs(x)).
        # For cash use the complementary invested weight and value instead.
        if cash:
            bp, value = BPS - bp, basis - value
        weight = Decimal(bp) / BPS
        gap = weight * basis - value
        estimates.add(gap)
        if exclude:
            if bp < BPS:
                estimates.add(gap / (1 - weight))
        else:
            # Also bracket cent rounding for steps worth less than one cent.
            for fee in (terms["fee_per_trade"], terms["fee_per_trade"] + CENT):
                net = gap - weight * fee
                estimates.add(net / (1 + weight * rate if net >= 0 else 1 - weight * rate))

    for name, target in rules["targets_bps"].items():
        low, high = bounds(name, target)
        value = checks["classes"][name]["value"]
        for bp in (low, high, low - threshold, high + threshold):
            if not 0 <= bp <= BPS:
                continue
            if name in ("cash", kind):
                boundary(value, bp, cash=name == "cash")
            elif exclude and bp:
                estimates.add(value * BPS / bp - basis)
    cap = rules["max_fund_weight_bps"]
    if cap:
        boundary(row["value"], cap)
    options = {minimum, maximum}
    for delta in estimates:
        near = int(delta / unit)
        options.update((near - 1, near, near + 1))
    return sorted((n for n in options if n and minimum <= n <= maximum), key=lambda n: (abs(n), n))


def search(start, rules, policy, terms, *, allow_sales):
    floor = ZERO if allow_sales else start["cash"] - start["deposit"]
    best = start
    frontier = [start]
    trials = 0
    seen = set()
    while frontier and trials < MAX_TRIALS:
        candidates = []
        for state in frontier:
            if not state["breaches"] or (not best["breaches"] and state["traded"] >= best["traded"]):
                continue
            for index, row in enumerate(state["positions"]):
                symbol = row["symbol"]
                if symbol in state["trades"] or not row["quantity"]:
                    continue
                for lots in sizes(state, row, rules, terms, floor, allow_sales):
                    order = trade(lots, row["price"], terms)
                    cash = state["cash"] + order["net_cash"]
                    quantity = row["quantity"] + lots * terms["share_step"]
                    if cash < floor or quantity < 0 or (lots < 0 and order["net_cash"] <= 0):
                        continue
                    trades = state["trades"] | {symbol: order}
                    key = tuple(sorted((s, t["side"], t["quantity"]) for s, t in trades.items()))
                    if key in seen:
                        continue
                    seen.add(key)
                    positions = state["positions"].copy()
                    positions[index] = dict(row, quantity=quantity, value=quantity * row["price"])
                    result = assess(positions, cash, policy, trades, start["deposit"])
                    trials += 1
                    if result:
                        if result["score"] < best["score"]:
                            best = result
                        if result["breaches"]:
                            insort(candidates, result, key=itemgetter("score"))
                            if len(candidates) > WIDTH:
                                candidates.pop()
                    if trials == MAX_TRIALS:
                        return dict(best, trials=trials)
        frontier = candidates
    return dict(best, trials=trials)


def plan(evidence, contribution, *, fee="0", spread_bps=0, step="1"):
    new = money(contribution, "contribution")
    increment = amount(step, "share step")
    if not new or not increment or increment > 1 or type(spread_bps) is not int or not 0 <= spread_bps < BPS:
        raise ValueError("Use a positive USD contribution, share step in (0, 1] and spread of 0–9999 bp")
    terms = dict(currency="USD", contribution=new, share_step=increment,
                 fee_per_trade=money(fee, "fee per trade"), spread_bps=spread_bps)
    gaps = list(evidence["gaps"])
    account = evidence["snapshot"]
    prices = evidence["prices"]
    policy = evidence["policy"]
    rules = {key: item["value"] for key, item in policy["rules"].items()}
    if account["currency"] != "USD":
        gaps.append("USD required for contribution and verified US closes")
    if account["cash"] is None:
        gaps.append("existing cash unknown")
    if not prices.get("session"):
        gaps.append("need verified same-session closes")
    if evidence["comparison"]:
        for row in account["positions"]:
            if row["class_reason"]:
                gaps.append(f"{row['symbol']}: {row['class_reason']}")
        if rules["cash_treatment"] == "exclude" and not prices.get("invested_value"):
            gaps.append("no verified positive invested base")
    output = dict(schema_version=1, evidence=evidence, terms=terms, assumptions=ASSUMPTIONS,
                  objective=OBJECTIVE, search=SEARCH, blockers=gaps, scenarios={})
    if gaps:
        return output
    with localcontext() as ctx:
        ctx.prec = 60
        rows = []
        for row, quote in zip(account["positions"], prices["positions"], strict=True):
            price = Decimal(str(quote["market_close"]))
            rows.append(dict(symbol=row["symbol"], asset_class=row["asset_class"], quantity=row["quantity"],
                             price=price, value=price * row["quantity"]))
        hold = assess(rows, account["cash"], policy, {}, ZERO)
        wait = assess(rows, account["cash"] + new, policy, {}, new)
        if not hold or not wait:
            gaps.append("no positive valuation at verified closes")
            return output
        output["mark_adjustment"] = hold["total"] - account["account_total"]
        output["scenarios"] = dict(
            hold=dict(hold, trials=0),
            wait=search(wait, rules, policy, terms, allow_sales=False),
            rebalance=search(hold, rules, policy, terms, allow_sales=True),
        )
        for name, case in output["scenarios"].items():
            case.pop("score")
            if case["breaches"]:
                case["status"] = "breaches remain" if name == "hold" else "infeasible in search"
            elif case["unknown"]:
                case["status"] = "unverified"
            else:
                case["status"] = "within review limits"
            basis = case["comparison"]["denominator"]
            case["positions"] = [dict(row, policy_weight_pct=percent(row["value"], basis),
                                      weight_pct=percent(row["value"], case["total"]))
                                 for row in case["positions"]]
    return output


def markdown(report):
    lines = context(report["evidence"])
    lines[0] = f"# Rebalancing simulation · {report['evidence']['as_of']}"
    terms = report["terms"]
    step = terms["share_step"]
    cap = report["evidence"]["policy"]["rules"]["max_fund_weight_bps"]["value"]
    lines.extend(["", "## Trading assumptions · USD", "", report["assumptions"], "",
                  f"{'Whole' if step == 1 else 'Fractional'} shares in increments of {step}. "
                  f"Fee per trade {terms['fee_per_trade']}. One-way spread {terms['spread_bps']} bp. "
                  f"Contribution {terms['contribution']}. Fund cap {show(cap, ' bp')}.", "",
                  report["objective"], "", report["search"]])
    if report["blockers"]:
        lines.extend(["", "## Blocked by insufficient evidence", ""])
        lines.extend(f"- {show(gap)}" for gap in report["blockers"] if gap not in report["evidence"]["gaps"])
        lines.append("Resolve the evidence gaps above before simulation.")
        return "\n".join(lines) + "\n"
    cases = report["scenarios"]
    hold = cases["hold"]
    lines.extend(["", "## Comparison", "",
                  f"Close valuation less reported total {report['mark_adjustment']}. "
                  "Wait uses only the deposit for buys and fees. Rebalance uses current cash and sale proceeds "
                  "without a deposit. Turnover is gross sales plus purchases at close divided by starting "
                  "account value including any deposit. Proceeds and purchases include spread and rounding, "
                  "before fees. Costs include all three.", "",
                  "| Scenario | Deposit | Proceeds | Purchases | Fees | Costs | Cash | Invested | Total | Turnover | Result |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"])
    for name, case in cases.items():
        lines.append(f"| {name.title()} | {case['deposit']} | {case['proceeds']} | {case['purchases']} "
                     f"| {case['fees']} | {case['costs']} | {case['cash']} | {case['invested']} | {case['total']} "
                     f"| {show(case['turnover_pct'], '%')} | {case['status']} |")
    lines.extend(["", "Weights use the policy denominator. Before means holding today. "
                  "A positive drift is above target. Unverified bond limits prevent bond purchases."])
    for name, case in cases.items():
        lines.extend(["", f"### {name.title()} · {case['status']}", "",
                      f"Plans tried {case['trials']}. Remaining breaches — "
                      + (", ".join(map(show, case["breaches"])) or "none measured") + "."])
        lines.extend(f"- {show(note)}" for note in case["unknown"])
        lines.extend(["", "| Class | Before | After | Drift after |", "|---|---:|---:|---:|"])
        for kind in ("equity", "bond", "cash"):
            before = hold["comparison"]["classes"][kind]["policy_weight_pct"]
            item = case["comparison"]["classes"][kind]
            if before is not None:
                lines.append(f"| {kind} | {show(before, '%')} | {show(item['policy_weight_pct'], '%')} "
                             f"| {show(item['deviation_pp'], ' pp')} |")
        lines.extend(["", "| ETF | Close | Held | Trade | Net cash | Final shares | Before | After |",
                      "|---|---:|---:|---|---:|---:|---:|---:|"])
        for old, row in zip(hold["positions"], case["positions"], strict=True):
            order = case["trades"].get(row["symbol"])
            action = f"{order['side']} {order['quantity']}" if order else "hold"
            lines.append(f"| {show(row['symbol'])} | {row['price']} | {old['quantity']} | {action} "
                         f"| {order['net_cash'] if order else ZERO} | {row['quantity']} "
                         f"| {show(old['policy_weight_pct'], '%')} | {show(row['policy_weight_pct'], '%')} |")
    return "\n".join(lines) + "\n"


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert rebalance account.json --as-of 2026-12-11 --prices prices --contribution 500 --output scenarios
Output: rebalance.json and rebalance.md in a new directory.""")
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--section", type=int, help="One-based section of an import record")
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--history", type=Path, default=HISTORY)
    parser.add_argument("--version")
    parser.add_argument("--prices", type=Path, required=True, help="Saved daily-prices run")
    parser.add_argument("--contribution", required=True, help="New USD for the wait scenario only")
    parser.add_argument("--fee-per-trade", default="0", help="Flat USD fee on each buy or sale (default 0)")
    parser.add_argument("--spread-bps", type=int, default=0, help="One-way spread in basis points (default 0)")
    parser.add_argument("--share-step", default="1", help="Trading increment in shares (default 1)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        evidence = prepare(args.snapshot, args.as_of, args.history, args.version, args.section, args.prices)
        report = plan(evidence, args.contribution, fee=args.fee_per_trade, spread_bps=args.spread_bps,
                      step=args.share_step)
        files = {"rebalance.json": encode(report), "rebalance.md": markdown(report)}
        args.output.mkdir(parents=True, exist_ok=False)
        for name, body in files.items():
            (args.output / name).write_text(body, encoding="utf-8", newline="\n")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(args.output / "rebalance.md")
