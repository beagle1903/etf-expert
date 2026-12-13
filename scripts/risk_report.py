"""Report control compliance, dated diversification and historical risk of a saved allocation."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from .build_portfolio import build, validate_profile, preference_policy
from .diversification import holdings_inputs, sector_input, sector_report, disposition
from .holdings_evidence import pair
from .risk_prices import history


def measured_holdings(positions, candidates, filters, root, profile):
    available, evidence = holdings_inputs(root, filters)
    counts = Counter(c["symbol"] for c in candidates if c["market"] == filters.market)

    def source(symbol):
        if filters.market != "US" or counts[symbol] != 1:
            return None, "requires a unique US listing"
        if symbol in available:
            return available[symbol], None
        fund = (evidence or {}).get("funds", {}).get(symbol, {})
        return None, fund.get("reason", "no holdings evidence for this listing")

    sectors = sector_report(positions, lambda s: sector_input(*source(s)), profile.get("max_sector_weight_bps"))
    pairs = []
    for a, b in combinations(positions, 2):
        left, right = a["symbol"], b["symbol"]
        x, reason_x = source(left)
        y, reason_y = source(right)
        result = pair(x, y)
        if "max_pairwise_overlap_bps" in profile:
            result["status"] = disposition(result["lower_pct"], result["upper_pct"],
                                           Decimal(profile["max_pairwise_overlap_bps"]) / 100)
        pairs.append(dict(symbols=[left, right], source_reasons=[reason_x, reason_y], **result))
    return dict(sectors=sectors, pairs=pairs, evidence=evidence,
                pairs_with_bounds=sum(p["upper_pct"] is not None for p in pairs), total_pairs=len(pairs))


def report(records, profile, saved, holdings_run=None, prices=None):
    filters, allocations, _, _ = validate_profile(profile)
    effective, policy = preference_policy(profile, allocations)
    mode = saved.get("selection_policy", {}).get("mode", "legacy_fee")
    construction_holdings = holdings_run if mode == "holdings" or {"max_sector_weight_bps", "max_pairwise_overlap_bps"} & profile.keys() else None
    replayed = build(records, profile, holdings_run=construction_holdings, selection_mode=mode)
    # Holdings diagnostics include tuples which become arrays in the saved JSON.
    if "diversification" in replayed:
        replayed["diversification"] = json.loads(json.dumps(replayed["diversification"]))
    if replayed != saved:
        raise ValueError("allocation does not replay from the supplied snapshot, profile and construction evidence")
    positions = saved["positions"]
    mix = {kind: sum(p["weight_bps"] for p in positions if p["strategy"] == kind) for kind in ("equity", "bond")}
    constraints = []
    def check(name, requested, status, **details):
        constraints.append(dict(control=name, requested=requested, status=status, **details))

    for requested in profile["allocations"]:
        kind = requested["strategy"]
        rule = effective[kind]
        selected = [p for p in positions if p["strategy"] == kind]
        status = "pass" if selected else "unknown"
        check(f"{kind}.weight_bps", rule.weight_bps, status, observed=mix[kind] if selected else None)
        check(f"{kind}.positions", rule.positions, status, observed=len(selected))
        # Successful replay has independently re-applied each enabled screen to every selected listing.
        for field in ("fee_cap_bps", "max_duration_years", "max_below_ig_pct", "hedged_to"):
            limit = getattr(rule, field)
            if limit is not None:
                check(f"{kind}.{field}", limit, status, evidence={p["symbol"]: p["reasons"] for p in selected})
        if rule.exposure_groups:
            check(f"{kind}.exposure_groups", requested["exposure_groups"],
                  status, selected_groups=[p["exposure_group"] for p in selected])
    for name in ("market", "currency", "max_age_days", "excluded_symbols"):
        if name in profile or name == "max_age_days":
            check(name, profile.get(name, filters.max_age_days), "pass" if positions else "unknown")
    if policy:
        check("max_equity_weight_bps", policy["effective_constraints"]["max_equity_weight_bps"],
              "fail" if policy["blockers"] else "pass" if positions else "unknown", requested_mix_check=policy["weight_check"])
    largest = max((p["weight_bps"] for p in positions), default=None)
    controls = {**profile, **saved.get("selection_policy", {}).get("effective_caps", {})}
    holdings = measured_holdings(positions, saved["candidates"], filters, holdings_run, controls)
    diagnostics = saved.get("diversification", {})
    if "max_fund_weight_bps" in profile:
        check("max_fund_weight_bps", profile["max_fund_weight_bps"], diagnostics["fund_weight"]["status"],
              maximum_required_bps=diagnostics["fund_weight"]["maximum_required_bps"])
    if "max_sector_weight_bps" in controls:
        check("max_sector_weight_bps", controls["max_sector_weight_bps"], holdings["sectors"]["status"] if positions else "unknown")
    if "max_pairwise_overlap_bps" in controls:
        statuses = {p["status"] for p in holdings["pairs"]}
        check("max_pairwise_overlap_bps", controls["max_pairwise_overlap_bps"],
              "fail" if "fail" in statuses else "unknown" if not positions or "unknown" in statuses else "pass")
    return dict(as_of=profile["as_of"], requested_profile=profile,
                requested_preferences={k: profile.get(k, "unspecified") for k in ("risk_tolerance", "investment_horizon_months")},
                preference_policy=policy, compliance=constraints, allocation_status=saved["status"], blockers=saved["blockers"],
                cohort=saved["counts"], asset_weights_bps=mix, largest_fund_weight_bps=largest,
                positions=[{k: p[k] for k in ("symbol", "market", "venue", "identity", "weight_bps")} for p in positions],
                diversification=holdings, historical_risk=history(positions, profile, prices),
                limitations=["Month-end drawdown can miss losses within a month. Historical losses do not bound future losses.",
                             "Allocation does not enforce volatility or drawdown targets."])


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    for name in ("snapshot", "profile", "portfolio"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--prices", type=Path, help="Frozen Yahoo chart manifest with adjacent SHA-256 named raw files")
    parser.add_argument("--holdings-run", type=Path, help="Frozen issuer holdings run")
    parser.add_argument("--output", type=Path, help="New JSON file (default stdout)")
    args = parser.parse_args(argv)
    try:
        inputs = {}
        hashes = {}
        for name in ("snapshot", "profile", "portfolio"):
            data = getattr(args, name).read_bytes()
            hashes[name] = sha256(data).hexdigest()
            inputs[name] = json.loads(data)
        result = report(inputs["snapshot"]["records"], inputs["profile"], inputs["portfolio"], args.holdings_run, args.prices)
        result["input_sha256"] = hashes
        output = json.dumps(result, indent=2, default=str, allow_nan=False)
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(output + "\n")
        else:
            print(output)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    return 0
