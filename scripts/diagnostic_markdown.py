"""Render the same account, policy and evidence checks as diagnostics.json."""

from decimal import Decimal
from html import escape


def show(value, unit=""):
    if value is None:
        return "unknown"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Decimal) and unit:
        return f"{value:.4f}".rstrip("0").rstrip(".") + unit
    return escape(" ".join(str(value).splitlines())).replace("|", "&#124;") + unit


def check(item, unit=""):
    if item["status"] == "unknown":
        cap = f"limit {item['cap']}{unit}, " if "cap" in item else ""
        return f"unknown ({cap}{show(item['reason'])})"
    return f"{item['status']} (limit {item['cap']}{unit})"


def markdown(report):
    account, policy, result = report["snapshot"], report["policy"], report["comparison"]
    rules = policy["rules"]
    lines = [
        f"# {show(account['account'])} · {account['currency']} · review {report['as_of']}",
        "", f"Snapshot {show(account['as_of'])} compared with policy `{policy['version']}`.",
        "", f"Account total **{account['account_total']}**, cash **{show(account['cash'])}**, "
        f"visible positions **{account['known_positions_value']}**, unreconciled **{account['unreconciled']}**.",
    ]
    if account["cash"] is None:
        lines.append("The residual includes any undisclosed cash. It is not a cash estimate.")
    lines.extend(f"- {reason}" for reason in account["gaps"])
    lines.extend([
        "", "## Snapshot positions", "",
        f"Largest by reported value (up to three) — {', '.join(map(show, result['largest_positions'])) or 'none'}.",
        "", f"Policy cash treatment **{show(result['cash_treatment'])}**, denominator **{show(result['denominator'])}**.",
        "", "| Fund | Value | Account | Reported gain/loss | Reported % | Class | Policy weight | Fund limit |",
        "|---|---:|---:|---:|---:|---|---:|---|",
    ])
    for r in account["positions"]:
        lines.append(f"| {show(r['symbol'])} | {show(r['value'])} | {show(r['weight_pct'], '%')} | "
                     f"{show(r['reported_gain_loss'])} | {show(r['reported_gain_pct'], '%')} | {r['asset_class']} | "
                     f"{show(r['policy_weight_pct'], '%')} | {check(r['fund_limit_bps'], ' bp')} |")
    lines.extend(["", f"- Fund count {result['position_count']} — {check(result['position_limit'])}",
                  f"- Equity — {check(result['equity_limit_bps'], ' bp')}"])
    for name, item in result["bond_limits"].items():
        if name == "max_duration_years":
            lines.append(f"- Bond duration — {check(item, ' years')}")
        else:
            lines.append(f"- Below investment grade — {check(item, '%')}")
    threshold = rules["rebalance_threshold_bps"]["value"]
    lines.extend(["", "## Allocation", "",
                  f"Review threshold {show(threshold, ' bp')}. Drift uses the nearest target boundary.",
                  "", "| Class | Known value | Account | Policy weight | Target (bp) | Drift (pp) | Threshold reached | Notes |",
                  "|---|---:|---:|---:|---:|---:|---|---|"])
    targets = rules["targets_bps"]["value"] or {}
    for name, item in result["classes"].items():
        target = targets.get(name)
        if isinstance(target, dict):
            target = f"{target['min']}–{target['max']}"
        lines.append(f"| {name} | {show(item['value'])} | {show(item['weight_pct'], '%')} | "
                     f"{show(item['policy_weight_pct'], '%')} | {show(target)} | {show(item['deviation_pp'], ' pp')} | "
                     f"{show(item['review_threshold_reached'])} | {item.get('reason', '')} |")
    lines.extend(["", "### Classification sources", ""])
    for r in account["positions"]:
        evidence = r["classification"] or {}
        source = r["class_reason"] or f"{show(evidence['source'])} ({evidence['as_of']})"
        lines.append(f"- {show(r['symbol'])} — {source}")
    lines.extend(holdings_lines(report["holdings"], len(account["positions"])))
    lines.extend(price_lines(report["revaluation"]))
    return "\n".join(lines) + "\n"


def holdings_lines(data, count):
    lines = ["", "## Constituent evidence", "",
             f"{data['verified_funds']}/{count} funds with verified constituent weight. "
             f"{data['pairs_with_bounds']}/{len(data['pairs'])} pairs with security overlap bounds.",
             "", "A shared mandate suggests possible exposure. Only issuer holdings support measured overlap.", ""]
    for symbol, reason in data["missing"].items():
        lines.append(f"- {show(symbol)} — {show(reason)}")
    for item in data["pairs"]:
        possible = item["possible_shared_mandate"]
        label = f"possible shared mandate {show(possible)}. " if possible else ""
        measured = f"unknown ({show(item['reason'])})"
        if item["exact_pct"] is not None:
            measured = f"{item['exact_pct']}% on {item['observation_date']}"
        elif item["upper_pct"] is not None:
            measured = f"{item['lower_pct']}–{item['upper_pct']}% on {item['observation_date']}"
        lines.append(f"- {' / '.join(map(show, item['symbols']))} — {label}Security overlap {measured}")
    sectors = data["sectors"]
    lines.extend(["", "### Equity sectors", "", sectors["reason"]])
    if sectors.get("sectors"):
        date, taxonomy, version = sectors["basis"][0]
        lines.append(f"\n{date}, {show(taxonomy)} {show(version)}. Bounds as a share of documented equity.\n")
        for name, weights in sectors["sectors"].items():
            low, high = (Decimal(weights[k + "_bps_of_equity"]) / 100 for k in ("lower", "upper"))
            span = show(low, "%") if low == high else f"{show(low, '%')} to {show(high, '%')}"
            lines.append(f"- {show(name)} — {span}")
        lines.append(f"- Unclassified — {show(Decimal(sectors['unknown_bps_of_equity']) / 100, '%')}")
    return lines


def price_lines(data):
    lines = ["", "## Later valuation", ""]
    if "session" in data:
        total = data["invested_value"]
        amount = f"{total:.2f}" if total is not None else "unknown"
        lines.extend([f"Market closes for {data['session']} using confirmed share units. "
                      f"Invested value {amount}. Cash excluded. Values rounded to cents.", ""])
        for row in data["positions"]:
            notes = ", ".join(map(show, row["errors"] + row["price_errors"]))
            value = f"{row['value']:.2f}" if row["value"] is not None else "unknown"
            lines.append(f"- {show(row['symbol'])} — {value} {notes}".rstrip())
    if data["reason"]:
        lines.append(show(data["reason"]))
    return lines
