"""Offline, like-for-like screening of explicit US ETF alternatives for one holding."""

from hashlib import sha256
import json

from . import signals
from .build_portfolio import validate_fields
from .daily_prices import watchlist
from .diagnostic_evidence import mandate
from .diagnostic_markdown import show
from .investment_policy import unique_fields
from .portfolio_diagnostics import amount, text
from .screen_etfs import FEE_METRICS, Filters, assess, date_problem, fee_evidence, observation_date


def label(value):
    return " ".join(value.casefold().split()) if text(value) else None


def listings(scope):
    validate_fields(scope, "held role fee_metric alternatives facts", "replacement scope")
    others = scope.get("alternatives")
    if not text(scope.get("role")) or scope.get("fee_metric") not in FEE_METRICS:
        raise ValueError("Supply an intended role and a supported fee_metric")
    if not isinstance(others, list) or not others:
        raise ValueError("List the requested alternatives")
    keys = [scope.get("held"), *others]
    if not all(text(k) and ":" in k and k == k.upper() for k in keys):
        raise ValueError("Use uppercase SYMBOL:VENUE for each US listing")
    targets = watchlist(keys)
    facts = scope.get("facts", {})
    if not isinstance(facts, dict) or facts.keys() - set(keys):
        raise ValueError("Supply facts only for requested listings")
    for key, item in facts.items():
        validate_fields(item, "mandate benchmark source as_of collected_at_utc spread switch", "fund facts")
        if "switch" in item:
            if key == keys[0]:
                raise ValueError("Only alternatives can incur switching costs")
            validate_fields(item["switch"], "trading_usd taxes_usd source as_of collected_at_utc", "switch")
        if "spread" in item:
            validate_fields(item["spread"], "bps source as_of collected_at_utc", "spread")
    return dict(zip(keys, targets.values(), strict=True))


def issuer_records(path, targets):
    raw = path.read_bytes()
    snapshot = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    selected = {}
    for record in snapshot["records"]:
        listing = record["listing"]
        key = f"{listing['symbol']}:{listing.get('venue')}"
        if listing["market"] == "US" and key in targets:
            if key in selected:
                raise ValueError(f"Ambiguous issuer snapshot for {key}")
            selected[key] = record
    return selected, dict(path=path, sha256=sha256(raw).hexdigest())


def window(daily, target, day):
    result = dict(return_pct=None, drawdown_pct=None, source=None)
    if not daily or daily["as_of"] != day or daily["expected_sessions"][-1] != day:
        return dict(result, gap="no matching completed price session")
    return trailing_window(daily, target, day)


def trailing_window(daily, target, day):
    result = dict(return_pct=None, drawdown_pct=None, source=None)
    days = [session for session in daily["expected_sessions"] if session <= day][-21:]
    if not days or days[-1] != day:
        return dict(result, gap="no matching completed price session")
    fund = daily["funds"].get(target["symbol"], {})
    result.update(source=fund.get("source"), errors=fund.get("errors"), sessions=days)
    values, gap = signals.series(daily, days, target)
    if len(values) != 21:
        return dict(result, gap=gap or "need 21 consecutive adjusted closes")
    peak = values[0]
    drawdown = 0
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, 100 * (value - peak) / peak)
    return dict(result, gap=None, return_pct=signals.metrics(values)["return20_pct"], drawdown_pct=drawdown)


def inspect(key, record, scope, filters, prices):
    facts = scope.get("facts", {}).get(key, {})
    gaps = []
    if prices["gap"]:
        gaps.append(prices["gap"])
    if problem := date_problem(facts.get("as_of"), filters):
        gaps.append(f"mandate and benchmark: {problem}")
    if not all(text(facts.get(k)) for k in ("source", "mandate", "benchmark")):
        gaps.append("need sourced mandate and benchmark")
    reviewed = bool(record and record.get("review_status") != "missing")
    identity = fee = exposure = strategy = None
    if not reviewed:
        gaps.append("no reviewed issuer record for this listing")
    else:
        screen = assess(record, filters)
        identity = screen["identity"]
        exposure = record.get("exposure")
        strategy = record["listing"].get("strategy")
        if screen["status"] != "passed":
            gaps.extend(screen["reasons"])
        fee, problem = fee_evidence(record, scope["fee_metric"], filters)
        if problem:
            gaps.append(f"{scope['fee_metric']}: {problem}")
        if label(exposure) != label(facts.get("benchmark")):
            gaps.append("issuer exposure does not confirm the supplied benchmark")
    spread = facts.get("spread", {})
    spread_bps = None
    if text(spread.get("source")) and spread.get("as_of") == filters.as_of.isoformat():
        spread_bps = amount(spread.get("bps"), "spread bps")
    return dict(listing=key, researched=reviewed, record=record, identity=identity, strategy=strategy,
                mandate=facts.get("mandate"), benchmark=facts.get("benchmark"), exposure=exposure,
                fee_bps=fee, spread_bps=spread_bps, prices=prices, gaps=gaps)


def economics(held, alternative, value, costs, day, months):
    trading = taxes = saving = payback = net = None
    if text(costs.get("source")) and costs.get("as_of") == day:
        trading = amount(costs.get("trading_usd"), "all-in trading costs")
        taxes = amount(costs.get("taxes_usd"), "taxes")
    if held["fee_bps"] is not None and alternative["fee_bps"] is not None:
        saving = value * (held["fee_bps"] - alternative["fee_bps"]) / 10000
        if trading is not None and taxes is not None:
            if saving > 0:
                payback = 12 * (trading + taxes) / saving
            if months:
                net = saving * months / 12 - trading - taxes
    return dict(annual_saving_usd=saving, trading_usd=trading, taxes_usd=taxes,
                payback_months=payback, horizon_net_usd=net)


def evaluate(held, row, role, blockers):
    reasons = blockers.copy()
    comparable = not held["gaps"] and not row["gaps"]
    if held["gaps"]:
        reasons.append("incumbent evidence incomplete")
    reasons.extend(row["gaps"])
    identity = "unknown"
    if (held["identity"] and row["identity"]
            and held["identity"].split(":")[0] == row["identity"].split(":")[0]):
        identity = "same" if held["identity"] == row["identity"] else "different"
    if identity != "different":
        reasons.append(f"share-class identity: {identity}")
    if label(row["mandate"]) != label(role):
        reasons.append("mandate does not establish intended role")
    changes = [k for k in ("strategy", "mandate", "benchmark")
               if label(row[k]) and label(held[k]) and label(row[k]) != label(held[k])]
    if changes:
        reasons.append("exposure changes: " + ", ".join(changes))
    row.update(comparable=comparable, eligible=not reasons, reasons=reasons,
               share_class=identity, exposure_changes=changes)


def compare(evidence, scope, targets, issuer_path):
    account = evidence["snapshot"]
    if evidence["comparison"] is None:
        raise ValueError("Resolve import corrections before selecting a holding")
    first = targets[scope["held"]]
    matches = [r for r in account["positions"] if r["symbol"] == first["symbol"]]
    if (len(matches) != 1 or not matches[0]["value"] or matches[0]["quantity"] == 0
            or account["currency"] != "USD" or matches[0]["market"] != "US"
            or matches[0]["venue"] != first["venue"]):
        raise ValueError("Select one positive held US listing in a USD account with matching venue")
    position = matches[0]
    policy = evidence["policy"]
    limits = policy["preference_limits"] or {}
    day = evidence["as_of"]
    filters = Filters(observation_date(day), market="US", currency="USD",
                      max_duration=limits.get("max_duration_years"), max_below_ig=limits.get("max_below_ig_pct"))
    records, snapshot = issuer_records(issuer_path, targets)
    windows = evidence["replacement_windows"]
    held, *others = [inspect(key, records.get(key), scope, filters, windows[key]) for key in targets]
    blockers = evidence["gaps"].copy()
    check = evidence["checks"][account["positions"].index(position)]
    if "Hold" not in check["allowed"]:
        blockers.append("equal-weight retention unsupported: " + check["basis"])
    if position["asset_class"] != held["strategy"]:
        blockers.append("incumbent classification differs from issuer evidence")
    account_role = label(mandate(position))
    if label(held["mandate"]) != label(scope["role"]) or account_role not in (None, label(scope["role"])):
        blockers.append("intended role unconfirmed for incumbent")

    months = policy["rules"]["investment_horizon_months"]["value"]
    held_symbols = {r["symbol"] for r in account["positions"]}
    overlap = evidence["holdings"].get("alternatives", {})
    for row in others:
        key = row["listing"]
        symbol = targets[key]["symbol"]
        issues = blockers.copy()
        if symbol in held_symbols:
            issues.append("already held: consolidation would change fund concentration")
        evaluate(held, row, scope["role"], issues)
        costs = scope.get("facts", {}).get(key, {}).get("switch", {})
        row["economics"] = economics(held, row, position["value"], costs, day, months)
        row["overlap"] = overlap.get(symbol, {})
    counts = {k: sum(row[k] for row in others) for k in ("researched", "comparable", "eligible")}
    counts.update(requested=len(others), excluded=len(others) - counts["eligible"])
    cases = [r["listing"] for r in others if r["eligible"] and
             r["economics"]["horizon_net_usd"] is not None and r["economics"]["horizon_net_usd"] > 0]
    return dict(schema_version=1, as_of=day, scope=scope, issuer_snapshot=snapshot, evidence=evidence,
                counts=counts, keep=held, position=position, policy_check=check, blockers=blockers,
                alternatives=others, horizon_months=months, positive_fee_cases=cases)


def markdown(report):
    held, scope = report["keep"], report["scope"]
    position, evidence = report["position"], report["evidence"]
    check = report["policy_check"]
    lines = [
        f"# Keep {held['listing']} or switch? · {report['as_of']}", "",
        f"Intended role **{show(scope['role'])}**. Policy `{evidence['policy']['version']}`.",
        "Alternatives only — " + ", ".join(f"{key} {report['counts'][key]}" for key in
                                          ("requested", "researched", "comparable", "eligible", "excluded")) + ".",
        "",
    ]
    if report["positive_fee_cases"]:
        lines.append("Estimated fee savings exceed supplied costs and taxes over the policy horizon for "
                     + ", ".join(report["positive_fee_cases"]) + ". Check execution and exposure before switching.")
    elif not report["counts"]["eligible"]:
        lines.append("No supported replacement in this scope.")
    else:
        lines.append("No confirmed net saving over the policy horizon. Check missing inputs and payback below.")
    lines.extend([
        "", f"**Keep {held['listing']}** — keeping the holding avoids a sale and retains its exposure and fee. "
        f"The account review allows {', '.join(check['allowed'])} because {show(check['basis'])}.",
        f"Position {show(position['value'], ' USD')} · account {show(position['weight_pct'], '%')} · "
        f"policy weight {show(position['policy_weight_pct'], '%')} · fund limit {position['fund_limit_bps']['status']}. "
        "An equal-value swap into a new fund in the same asset class preserves these weights and position count "
        "before costs. It cannot repair a weight breach.",
    ])
    lines.extend(f"- {show(reason)}" for reason in report["blockers"])
    lines.extend([
        "", "## Same-session evidence", "",
        f"Annual fees use {scope['fee_metric']} only. Returns and maximum drawdowns use 20 sessions of "
        "adjusted closes ending on the review date. Spread is a dated liquidity indicator.", "",
        "| Listing | Mandate | Benchmark | Issuer exposure | Share class ID | Fee (bp) | Return | Drawdown | Spread (bp) |",
        "|---|---|---|---|---|---:|---:|---:|---:|",
    ])
    for row in [held, *report["alternatives"]]:
        prices = row["prices"]
        cells = [row["listing"], row["mandate"], row["benchmark"], row["exposure"], row["identity"], row["fee_bps"]]
        lines.append("| " + " | ".join(map(show, cells)) + f" | {show(prices['return_pct'], '%')} | "
                     f"{show(prices['drawdown_pct'], '%')} | {show(row['spread_bps'])} |")
    lines.append("")
    lines.extend(f"- Incumbent gap — {show(gap)}" for gap in held["gaps"])
    lines.extend([
        "", "## Switching trade-offs", "",
        f"Policy horizon {show(report['horizon_months'], ' months')}. Estimates hold position value and fees "
        "constant. A negative saving means higher expenses. Payback needs positive savings and both cost inputs. "
        "Unknown costs and taxes remain unknown. Only dated constituents support overlap measurements.",
    ])
    for row in report["alternatives"]:
        cost = row["economics"]
        status = "eligible alternative" if row["eligible"] else "excluded"
        lines.extend(["", f"### {row['listing']} · {status}", "",
                      f"Share class {row['share_class']}. " +
                      (show(', '.join(row["reasons"])) if row["reasons"] else "Role and benchmark match."),
                      "", f"Annual saving {show(cost['annual_saving_usd'], ' USD')}, "
                      f"trading {show(cost['trading_usd'], ' USD')}, taxes {show(cost['taxes_usd'], ' USD')}, "
                      f"payback {show(cost['payback_months'], ' months')}, "
                      f"horizon net {show(cost['horizon_net_usd'], ' USD')}."])
        measured = [f"{show(symbol)} {item['lower_pct']}–{item['upper_pct']}% on {item['observation_date']}"
                    for symbol, item in row["overlap"].items() if item["upper_pct"] is not None]
        lines.append("Overlap bounds with current holdings — " + (", ".join(measured) or "unknown") + ".")
    lines.extend(["", "See replacements.json for the supplied facts, source dates, price sessions and exclusions."])
    return "\n".join(lines) + "\n"
