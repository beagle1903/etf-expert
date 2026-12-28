"""Render validated account decisions and the underlying diagnostic observations."""

from . import regime, signals
from .diagnostic_markdown import check, holdings_lines, show


def context(evidence):
    account, policy = evidence["snapshot"], evidence["policy"]
    prices, holdings = evidence["prices"], evidence["holdings"]
    source = evidence["source"]
    dates = sorted(row["classification"]["as_of"] for row in account["positions"]
                   if row.get("asset_class") in ("bond", "equity"))
    coverage = "unknown"
    if dates:
        coverage = dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
    price_note = "Broker values as reported."
    if prices.get("session"):
        price_note += f" Daily close session {prices['session']}, cutoff {show(prices['cutoff_utc'])}."
    if not prices:
        price_note += " Price check unavailable pending import corrections."
    elif prices.get("reason"):
        price_note += f" Price check - {show(prices['reason'])}."
    else:
        price_note += " Verified against saved closes."
    section = f" (section {source['section']})" if source["section"] is not None else ""
    lines = [
        f"# Portfolio review · {evidence['as_of']}", "",
        f"**{show(account['account'])}** · {show(account['currency'])} · "
        f"{len(account['positions'])} visible positions · valuation **{show(account['as_of'])}**",
        "", f"Source {show(source['path'])}{section}. "
        f"Import time {show(source.get('collected_at_utc'))}.",
        "", f"Policy `{policy['version']}` effective {show(policy['effective_from'])}. "
        f"Cash treatment {show(policy['rules']['cash_treatment']['value'])}. "
        f"Review threshold {show(policy['rules']['rebalance_threshold_bps']['value'], ' bp')}.",
        "", f"Dated classifications for {len(dates)}/{len(account['positions'])} holdings, {coverage}.",
        "", price_note,
    ]
    if holdings:
        dates = sorted({pair["observation_date"] for pair in holdings["pairs"] if pair["upper_pct"] is not None})
        lines.append(f"Verified constituent weight for {holdings['verified_funds']} funds. "
                     f"Overlap dates {', '.join(dates) or 'unknown'}.")
    else:
        lines.append("Constituents and overlap unknown pending import corrections.")
    lines.extend(f"- {show(gap)}" for gap in evidence["gaps"])
    result = evidence["comparison"]
    if result:
        lines.extend(["", f"Position count {check(result['position_limit'])}. "
                      f"Equity preference {check(result['equity_limit_bps'], ' bp')}."])
        for name, item in result["bond_limits"].items():
            lines.append(f"- {name} — {check(item)}")
        targets = policy["rules"]["targets_bps"]["value"] or {}
        for name in ("equity", "bond", "cash"):
            item = result["classes"][name]
            target = targets.get(name)
            if isinstance(target, dict):
                target = f"{target['min']}–{target['max']}"
            lines.append(f"- {name.title()} {show(item['policy_weight_pct'], '%')} on the policy basis, "
                         f"target {show(target, ' bp')}, drift {show(item['deviation_pp'], ' pp')}.")
    return lines


def observation(evidence, check_row):
    account = evidence["snapshot"]
    if not evidence["comparison"]:
        return f"Import on {show(evidence['source']['collected_at_utc'])} needs correction."
    if check_row["candidate"]:
        row = evidence["candidate"]
        fact = "Proposed listing outside the reported account."
    else:
        row = account["positions"][check_row["row"] - 1]
        fact = (f"{show(account['as_of'])} account weight {show(row['weight_pct'], '%')}, "
                f"policy weight {show(row['policy_weight_pct'], '%')}, "
                f"fund limit {check(row['fund_limit_bps'], ' bp')}.")
    classification = row["classification"] or {}
    drift = evidence["comparison"]["classes"][row["asset_class"]]["deviation_pp"]
    return (f"{fact} {row['asset_class'].title()} drift {show(drift, ' pp')}. "
            f"Classification from {show(classification.get('source'))} "
            f"({show(classification.get('as_of'))}).")


def markdown(record):
    evidence = record["evidence"]
    lines = context(evidence)
    if "signals" in evidence:
        lines.extend(signals.markdown(evidence["signals"]))
    else:
        lines.extend(["", "Trends unavailable without verified prices aligned to the review and snapshot dates."])
    if "regime" in evidence:
        lines.extend(regime.markdown(evidence["regime"]))
    lines.extend(["", "## Portfolio priorities", "", show(record["priorities"]), "",
                  "Directional review only. Reduce means a partial trim and Sell means a full exit. "
                  "No trade sizes or orders.", ""])
    for item, note in zip(evidence["checks"], record["decisions"], strict=True):
        lines.extend([
            f"### {note['row']}. {show(note['symbol'])} — {note['action']}", "",
            show(note["reason"]), "",
            f"- Evidence — {observation(evidence, item)}",
            f"- Policy check — {show(item['basis'])}.",
            f"- Conviction — {note['conviction']}. {show(note['conviction_reason'])}",
            f"- Strongest counterargument — {show(note['counterargument'])}",
            f"- Reassess when — {show(note['reassess_when'])}", "",
        ])
    if evidence["holdings"]:
        lines.extend(holdings_lines(evidence["holdings"], len(evidence["snapshot"]["positions"])))
    lines.extend(["", f"Recorded {record['recorded_at_utc']}. Full evidence and policy in [review.json](review.json)."])
    return "\n".join(lines) + "\n"
