"""Render a private, read-only account comparison."""

from .diagnostic_markdown import show


def markdown(report):
    before, after = report["before"], report["after"]
    basis = "Estimate assuming unchanged shares and cash" if report["estimate"] else "Reported account update"
    lines = [
        f"# {show(report['account'])} · {report['currency']} · {report['status'].upper()}",
        "", f"**{before['as_of']} → {after['as_of']}** · {basis} · requested {report['as_of']}",
        "", f"Saved policy `{report['policy']['version']}` · cash treatment {show(report['checks']['cash_treatment'])}",
        f"Review recorded {show(report['recorded_at_utc'])}. Prior priorities — {show(report['priorities'])}",
        "", "## What needs attention", "",
    ]
    if report["gaps"]:
        lines.append("Coverage is incomplete. Resolve these gaps before interpreting the comparison.")
        lines.extend(f"- {show(gap)}" for gap in report["gaps"])
        lines.append("")
    for i, alert in enumerate(report["attention"], 1):
        lines.append(f"{i}. **{show(alert['subject'])}** — {show(alert['reason'])}")
    if report["status"] == "quiet":
        lines.append("No material changes under the saved policy on the available account evidence.")
    lines.extend([
        "", "## Account and concentration", "",
        "| Measure | Review | Later | Change |", "| --- | ---: | ---: | ---: |",
    ])
    for label, key, delta in (("Account value", "account_total", "account_change"), ("Cash", "cash", "cash_change")):
        lines.append(f"| {label} | {show(before[key])} | {show(after[key])} | {show(report['reconciliation'][delta])} |")
    for key, label in (("largest_pct", "Largest fund"), ("top_three_pct", "Top three"), ("equity_pct", "Equity")):
        metric = report["risk"][key]
        lines.append(f"| {label} | {show(metric['before'], '%')} | {show(metric['after'], '%')} | "
                     f"{show(metric['change_pp'], ' pp')} |")
    lines.extend(["", "## Positions", "",
                  "| Symbol | Review value | Later value | Review weight | Later weight | Δ weight | Δ shares | "
                  "Δ drawdown | Prior decision | Reassess when |", "| --- | ---: | ---: | ---: | ---: | ---: | "
                  "---: | ---: | --- | --- |"])
    for row in report["positions"]:
        cells = [show(row["symbol"])]
        for key, unit in (("value", ""), ("weight_pct", "%")):
            cells.extend(show(row[side][key], unit) if row[side] else "absent" for side in ("before", "after"))
        previous = row["prior_decision"] or {}
        cells.extend([show(row["weight_change_pp"], " pp"), show(row["quantity_change"]),
                      show(row["drawdown20"]["change_pp"], " pp"), show(previous.get("action")),
                      show(previous.get("reassess_when"))])
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend(["", "Weights include cash. Drawdown compares two 20-session windows of adjusted closes. "
                  "Missing history leaves this optional measure unknown. No trade is inferred or placed.",
                  "", "## Reconciliation", "",
                  "| Symbol | Value change | Net buys less sales | Price effect | Unexplained value | Unmatched shares |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for row in report["positions"]:
        cells = [row["symbol"], row["value_change"], row["documented_trade"]["cost"], row["price_effect"],
                 row["unexplained_value"], row["unexplained_quantity"]]
        lines.append("| " + " | ".join(map(show, cells)) + " |")
    totals, bridge = report["activity"]["totals"], report["reconciliation"]
    lines.extend(["", f"Documented deposits {show(totals['deposit'])}, withdrawals {show(totals['withdrawal'])}, "
                  f"distributions {show(totals['distribution'])}, fees {show(totals['fees'])}.",
                  f"Supported price effect {show(bridge['supported_price_effect'])}. "
                  f"Unexplained cash {show(bridge['unexplained_cash'])}. "
                  f"Unexplained account change {show(bridge['unexplained_total'])}.",
                  "", "Price effects assume the supplied activity is complete and quantities use comparable units. "
                  "Zero documented activity does not prove no activity occurred.",
                  "See monitor.json for sources, exclusions, policy checks and evidence gaps.", ""])
    return "\n".join(lines)
