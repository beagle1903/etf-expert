"""Construct an illustrative portfolio from saved screened ETF evidence."""

import argparse
from collections import defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal
import json
from pathlib import Path
import re

if __package__:
    from .diversification import CAP_FIELDS, controlled_selection, fee_order, validate_caps
    from .screen_etfs import FEE_METRICS, Filters, assess, compare, conflict, decimal, fee_evidence, observation_date, source_url
else:  # Keep direct Python script callers working.
    from diversification import CAP_FIELDS, controlled_selection, fee_order, validate_caps
    from screen_etfs import FEE_METRICS, Filters, assess, compare, conflict, decimal, fee_evidence, observation_date, source_url


BPS = 10_000


@dataclass(frozen=True)
class Allocation:
    strategy: str
    positions: int
    weight_bps: int
    fee_metric: str
    fee_cap_bps: Decimal | None
    max_duration_years: Decimal | None
    max_below_ig_pct: Decimal | None
    hedged_to: str | None
    allow_gross_fallback: bool = False
    exposure_groups: dict | None = None


def validate_fields(value, allowed, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    unknown = set(value) - set(allowed.split())
    if unknown:
        raise ValueError(f"Unknown {name} fields: {', '.join(sorted(unknown))}")


def amount(value, name, maximum=None):
    if value is None:
        return None
    parsed = decimal(value)
    if parsed is None or parsed < 0 or (maximum is not None and parsed > maximum):
        raise ValueError(f"Invalid {name}")
    return parsed


def cash_cents(value):
    match = re.fullmatch(r"(\d+)(?:\.(\d{1,2}))?", str(value), re.ASCII)
    if not match:
        raise ValueError("Cash must be nonnegative with at most two decimal places")
    return int(match[1]) * 100 + int((match[2] or "").ljust(2, "0"))


def validate_profile(profile):
    validate_fields(profile, "as_of market currency initial_cash recurring_cash excluded_symbols max_age_days "
                    "allocations risk_tolerance investment_horizon_months selection_mode " + " ".join(CAP_FIELDS),
                    "profile")
    validate_caps(profile)
    if profile.get("selection_mode", "holdings") not in ("holdings", "legacy_fee"):
        raise ValueError("selection_mode must be holdings or legacy_fee")
    date = observation_date(profile.get("as_of"))
    age = profile.get("max_age_days", 180)
    market, currency = profile.get("market"), profile.get("currency")
    if not date or type(age) is not int or age < 0:
        raise ValueError("Use a YYYY-MM-DD comparison date and nonnegative integer evidence age")
    if market not in ("US", "EU") or currency not in ("USD", "EUR"):
        raise ValueError("Use a US or EU market and USD or EUR trading currency")
    exclusions = profile.get("excluded_symbols", [])
    if not isinstance(exclusions, list) or any(not isinstance(s, str) or not s.strip() for s in exclusions):
        raise ValueError("Excluded symbols must be a list of nonempty strings")
    allocations = {}
    raw_allocations = profile.get("allocations")
    if not isinstance(raw_allocations, list) or not raw_allocations:
        raise ValueError("Specify at least one allocation")
    for allocation in raw_allocations:
        validate_fields(allocation,
                        "strategy positions weight_bps fee_metric fee_cap_bps max_duration_years max_below_ig_pct hedged_to allow_gross_fallback exposure_groups",
                        "allocation")
        strategy, metric = allocation.get("strategy"), allocation.get("fee_metric")
        positions, weight = allocation.get("positions"), allocation.get("weight_bps")
        if strategy not in ("equity", "bond") or strategy in allocations:
            raise ValueError("Specify each asset class at most once, using equity or bond")
        if metric not in FEE_METRICS:
            raise ValueError(f"Invalid {strategy} fee metric. Use one of {', '.join(FEE_METRICS)}")
        if type(positions) is not int or type(weight) is not int or not 1 <= positions <= weight <= BPS:
            raise ValueError(f"{strategy} needs integer positions and weight_bps, with 1 <= positions <= weight_bps")
        duration = amount(allocation.get("max_duration_years"), "duration cap")
        credit = amount(allocation.get("max_below_ig_pct"), "credit cap", maximum=100)
        hedge = allocation.get("hedged_to")
        if hedge is not None and (not isinstance(hedge, str)
                                  or not (hedge == "unhedged" or re.fullmatch(r"[A-Z]{3}", hedge))):
            raise ValueError("Hedge target must be a three-letter currency code or unhedged")
        if strategy == "equity" and any(value is not None for value in (duration, credit, hedge)):
            raise ValueError("Duration, credit and hedge limits apply to the bond allocation")
        fallback = allocation.get("allow_gross_fallback", False)
        if type(fallback) is not bool or (fallback and metric != "expense_ratio"):
            raise ValueError("Gross fallback requires a boolean and expense_ratio as primary metric")
        groups = allocation.get("exposure_groups", {})
        if not isinstance(groups, dict) or ("exposure_groups" in allocation and not groups):
            raise ValueError("Specify a nonempty exposure_groups object")
        by_label = {}
        for group, labels in groups.items():
            if not group.strip() or not isinstance(labels, list) or not labels:
                raise ValueError("Each exposure group needs a name and benchmark labels")
            for label in labels:
                key = " ".join(label.casefold().split()) if isinstance(label, str) else ""
                if not key or key in by_label:
                    raise ValueError("Exposure labels must be nonempty and unique across groups")
                by_label[key] = group
        allocations[strategy] = Allocation(
            strategy, positions, weight, metric, amount(allocation.get("fee_cap_bps"), "fee cap"), duration, credit, hedge,
            fallback, by_label or None,
        )
    if sum(a.weight_bps for a in allocations.values()) != BPS:
        raise ValueError("Allocation weights must sum to 10,000 basis points")
    preference_policy(profile, allocations)  # Validate optional controls for every caller.
    filters = Filters(date, age, market=market, currency=currency,
                      excluded_symbols=tuple(s.strip().upper() for s in exclusions))
    return filters, allocations, cash_cents(profile.get("initial_cash")), cash_cents(profile.get("recurring_cash"))


def preference_limits(profile):
    """Shared illustrative caps for explicitly supplied preferences only."""
    if not {"risk_tolerance", "investment_horizon_months"} & profile.keys():
        return None
    risk = profile.get("risk_tolerance")
    horizon = profile.get("investment_horizon_months")
    if "risk_tolerance" in profile and (not isinstance(risk, str) or risk not in ("low", "medium", "high")):
        raise ValueError("risk_tolerance must be low, medium or high; omit it when unspecified")
    if "investment_horizon_months" in profile and (type(horizon) is not int or not 1 <= horizon <= 1200):
        raise ValueError("investment_horizon_months must be an integer from 1 to 1200; omit it when unspecified")
    # (maximum equity bps, maximum bond effective duration, maximum below-IG %).
    risk_limits = {"low": (3000, 3, 0), "medium": (6000, 7, 10), "high": (10000, None, None)}
    limits, explanations = [], []
    if risk is not None:
        limits.append(risk_limits[risk])
        explanations.append(f"risk_tolerance={risk}: equity cap {limits[-1][0]} bp; "
                            f"bond duration cap {limits[-1][1]} years; below-IG cap {limits[-1][2]}% (None means no added cap)")
    if horizon is not None:
        limits.append((0, 1, 0) if horizon < 36 else (6000, 3, 10) if horizon < 84 else (10000, None, None))
        explanations.append(f"investment_horizon_months={horizon}: equity cap {limits[-1][0]} bp; "
                            f"bond duration cap {limits[-1][1]} years; below-IG cap {limits[-1][2]}% (None means no added cap)")

    def strictest(index):
        return min((limit[index] for limit in limits if limit[index] is not None), default=None)

    return {
        "version": "illustrative-preferences-v1",
        "max_equity_weight_bps": strictest(0),
        "max_duration_years": strictest(1),
        "max_below_ig_pct": strictest(2),
        "explanations": explanations,
    }


def preference_policy(profile, allocations):
    """Apply illustrative suitability limits without inferring or replacing weights."""
    limits = preference_limits(profile)
    if limits is None:
        return allocations, None
    equity_cap = limits["max_equity_weight_bps"]
    explanations = limits["explanations"]

    def tighter(explicit, cap):
        if cap is None:
            return explicit
        return Decimal(cap) if explicit is None else min(Decimal(cap), explicit)

    effective = dict(allocations)
    if bond := allocations.get("bond"):
        effective["bond"] = replace(
            bond, max_duration_years=tighter(bond.max_duration_years, limits["max_duration_years"]),
            max_below_ig_pct=tighter(bond.max_below_ig_pct, limits["max_below_ig_pct"]),
        )
    equity_weight = allocations["equity"].weight_bps if "equity" in allocations else 0
    blockers = []
    if equity_weight > equity_cap:
        blockers.append(f"Requested equity weight {equity_weight} bp exceeds preference-policy cap {equity_cap} bp; "
                        "edit allocations to reduce equity and increase bonds, or revise the requested preferences")
    explanations.append("Explicit weights and position counts are retained. The strictest enabled cap applies; "
                        "a looser explicit bond cap cannot override a preference cap.")
    return effective, {
        "version": limits["version"],
        "requested": {"risk_tolerance": profile.get("risk_tolerance"),
                      "investment_horizon_months": profile.get("investment_horizon_months")},
        "effective_constraints": {
            "max_equity_weight_bps": equity_cap,
            "allocations": [
                {"strategy": a.strategy, "positions": a.positions, "weight_bps": a.weight_bps,
                 "fee_metric": a.fee_metric, "fee_cap_bps": str(a.fee_cap_bps) if a.fee_cap_bps is not None else None,
                 "max_duration_years": str(a.max_duration_years) if a.max_duration_years is not None else None,
                 "max_below_ig_pct": str(a.max_below_ig_pct) if a.max_below_ig_pct is not None else None,
                 "hedged_to": a.hedged_to}
                for a in effective.values()
            ],
        },
        "weight_check": "failed" if blockers else "passed",
        "blockers": blockers, "explanations": explanations,
        "limitations": ["Illustrative policy limits, not measured portfolio risk or a personal suitability assessment.",
                        "Passing caps does not guarantee capital preservation or recovery over any horizon.",
                        "No volatility, drawdown, sector concentration or holdings-overlap constraint is enforced."],
    }


def candidate_key(candidate):
    return candidate["market"], candidate["venue"], candidate["symbol"]


def evidence_sources(record):
    risk = record.get("bond_risk") or {}
    hedge = record.get("currency_hedge") or {}
    sources = [
        record.get("listing_source"), record.get("fee_and_exposure_source"),
        risk.get("source"), hedge.get("source"),
    ]
    sources.extend(fee.get("source") for fee in record.get("annual_fees") or ())
    return list(dict.fromkeys(url for source in sources if (url := source_url(source))))


def ranking_metric(record, allocation):
    metric = allocation.fee_metric
    if allocation.allow_gross_fallback and not conflict(record, metric):
        metrics = [claim.get("metric") for claim in record.get("annual_fees") or ()]
        if metric not in metrics and "gross_expense_ratio" in metrics:
            return "gross_expense_ratio"
    return metric


def candidates(records, filters, allocations):
    rows = []
    identity_labels = defaultdict(set)
    rules = {
        strategy: replace(
            filters, strategy=strategy,
            fee_caps={a.fee_metric: a.fee_cap_bps} if a.fee_cap_bps is not None else {},
            max_duration=a.max_duration_years, max_below_ig=a.max_below_ig_pct, hedged_to=a.hedged_to,
        )
        for strategy, a in allocations.items()
    }
    for base in compare(records, Filters(filters.as_of, filters.max_age_days)):
        record = base["record"]
        listing = record["listing"]
        strategy = listing.get("strategy")
        allocation = allocations.get(strategy)
        rule = rules.get(strategy, filters)
        metric = ranking_metric(record, allocation) if allocation else None
        if allocation and metric != allocation.fee_metric and allocation.fee_cap_bps is not None:
            rule = replace(rule, fee_caps={metric: allocation.fee_cap_bps})
        result = assess(record, rule)
        status, reasons = result["status"], result["reasons"].copy()
        if allocation is None and strategy in ("equity", "bond"):
            status, reasons = "failed", ["asset class has no profile allocation", *reasons]
        elif allocation is None:
            status = "unknown" if status != "failed" else status
            reasons.append("asset class is unresolved")
        fee = None
        if status == "passed":
            fee, problem = fee_evidence(record, metric, rule)
            if problem:
                status = "unknown"
                reasons.append(f"{allocation.fee_metric} · {problem}")
        exposure = record.get("exposure") or ""
        label = " ".join(exposure.casefold().split()) if isinstance(exposure, str) else ""
        identity = result["identity"]
        if status == "passed":
            identity_labels[identity].add((strategy, label))
        risk = record.get("bond_risk") or {}
        credit_range = result["credit_range"]
        rows.append({
            "symbol": listing["symbol"], "market": listing["market"], "venue": listing.get("venue"),
            "strategy": strategy, "currency": record.get("trading_currency"),
            "identity": identity, "exposure": exposure, "exposure_key": label,
            "researched": bool(source_url(record.get("fee_and_exposure_source")) or source_url(risk.get("source"))),
            "comparison_ready": base["comparison_ready"], "screen_status": status, "reasons": reasons,
            "ranking_fee_bps": str(fee) if fee is not None else None,
            "ranking_fee_metric": metric,
            "fee_observations": record.get("annual_fees") or [],
            "duration_years": risk.get("duration_years"), "duration_as_of": risk.get("duration_as_of"),
            "below_ig_range_percent": [str(bound) for bound in credit_range] if credit_range else None,
            "credit_as_of": risk.get("credit_as_of"),
            "sources": evidence_sources(record),
            "evidence": record,
        })
    for row in rows:
        if row["screen_status"] == "passed" and len(identity_labels[row["identity"]]) > 1:
            row["screen_status"] = "unknown"
            row["reasons"].append("same class has inconsistent exposure labels or asset classes")
    return rows


def select(rows, allocations, *, use_exposure_labels=True):
    positions, blockers, capacity = [], [], {}
    for strategy, a in sorted(allocations.items()):
        pool = sorted(
            (row for row in rows if row["strategy"] == strategy and row["screen_status"] == "passed"),
            key=fee_order,
        )
        taken, identities, labels = [], set(), set()
        groups = set()
        for row in pool:
            identity, label = row["identity"], row["exposure_key"]
            group = (a.exposure_groups or {}).get(label)
            if a.exposure_groups:
                row["exposure_group"] = group
            if identity in identities:
                row["selection"] = "share class already selected"
            elif use_exposure_labels and label in labels:
                row["selection"] = "exposure label already selected in this asset class"
            elif a.exposure_groups and group is None:
                row["selection"] = "benchmark not mapped to a configured exposure group"
            elif group in groups:
                row["selection"] = f"exposure group already selected: {group}"
            elif len(taken) == a.positions:
                row["selection"] = "position limit reached with lower fees or an earlier tie-break"
            else:
                taken.append(row)
                identities.add(identity)
                labels.add(label)
                if group is not None:
                    groups.add(group)
                row["selection"] = "selected by ascending fee, then symbol and venue"
        capacity[strategy] = {
            "requested_positions": a.positions, "eligible_listings": len(pool),
            "distinct_exposure_labels": len({row["exposure_key"] for row in pool}),
            "fee_at_selection_cutoff_bps": taken[-1]["ranking_fee_bps"] if len(taken) == a.positions else None,
        }
        if len(taken) < a.positions:
            blockers.append(f"{strategy} needs {a.positions} distinct positions and only {len(taken)} fit the rules")
            continue
        weight, extra = divmod(a.weight_bps, a.positions)
        for index, row in enumerate(taken):
            positions.append({**row, "weight_bps": weight + (index < extra), "rank_within_asset_class": index + 1})
    if blockers:
        for row in rows:
            if row["screen_status"] == "passed":
                row["selection"] = "allocation withheld because portfolio is infeasible"
        return [], blockers, capacity
    return positions, [], capacity


def allocate_cents(positions, cents):
    amounts, remainders = [], []
    for position in positions:
        whole, remainder = divmod(cents * position["weight_bps"], BPS)
        amounts.append(whole)
        remainders.append(remainder)
    order = sorted(range(len(amounts)), key=lambda i: (-remainders[i], i))
    for index in order[:cents - sum(amounts)]:
        amounts[index] += 1
    return amounts


def build(records, profile, *, holdings_run=None, selection_mode=None):
    filters, allocations, initial, recurring = validate_profile(profile)
    allocations, policy = preference_policy(profile, allocations)
    mode = selection_mode or profile.get("selection_mode", "holdings")
    if mode not in ("holdings", "legacy_fee"):
        raise ValueError("selection_mode must be holdings or legacy_fee")
    caps = validate_caps(profile)
    if mode == "holdings":
        caps.setdefault("max_pairwise_overlap_bps", 5000)
        if "equity" in allocations:
            caps.setdefault("max_sector_weight_bps", 4000)
    if holdings_run is not None and not {"max_sector_weight_bps", "max_pairwise_overlap_bps"} & caps.keys():
        raise ValueError("A holdings run requires a sector or overlap cap")
    rows = candidates(records, filters, allocations)
    positions, blockers, capacity = select(rows, allocations, use_exposure_labels=mode == "legacy_fee")
    if policy and policy["blockers"]:
        blockers = policy["blockers"] + blockers
        positions = []
    diagnostics = None
    if caps:
        if policy:
            policy["limitations"][-1] = "No volatility or drawdown constraint is enforced."
        positions, blockers, diagnostics = controlled_selection(
            rows, allocations, caps, filters, Path(holdings_run) if holdings_run is not None else None,
            positions, blockers, capacity, prefer_diversification=mode == "holdings",
        )
    if (policy and policy["blockers"]) or (diagnostics and blockers):
        for row in rows:
            if row["screen_status"] == "passed":
                row["selection"] = ("allocation withheld because portfolio is infeasible" if not diagnostics else
                                    f"allocation withheld: {diagnostics['status']}")
        if diagnostics:
            for sleeve in capacity.values():
                sleeve["fee_at_selection_cutoff_bps"] = None
    if positions:
        initial_cash = allocate_cents(positions, initial)
        recurring_cash = allocate_cents(positions, recurring)
        for position, start, contribution in zip(positions, initial_cash, recurring_cash, strict=True):
            position.update(initial_cash_cents=start, recurring_cash_cents=contribution)
    selected = {candidate_key(row) for row in positions}
    for row in rows:
        row["selected"] = candidate_key(row) in selected
        row.setdefault("selection", f"screen {row['screen_status']}")
    result = {
        "status": (diagnostics["status"] if diagnostics else "infeasible") if blockers else "allocated",
        "profile": profile,
        "cash": {
            "currency": filters.currency,
            "initial_budget_cents": initial, "recurring_budget_cents": recurring,
            "initial_allocated_cents": sum(row["initial_cash_cents"] for row in positions),
            "recurring_allocated_cents": sum(row["recurring_cash_cents"] for row in positions),
            "initial_unallocated_cents": initial if blockers else 0,
            "recurring_unallocated_cents": recurring if blockers else 0,
        },
        "counts": {
            "requested": len(rows), "researched": sum(row["researched"] for row in rows),
            "comparison_ready": sum(row["comparison_ready"] for row in rows),
            "eligible": sum(row["screen_status"] == "passed" for row in rows),
            "shortlisted": None, "selected": len(positions),
        },
        "allocated_weight_bps": sum(row["weight_bps"] for row in positions),
        "allocation_capacity": capacity, "positions": positions, "blockers": blockers, "candidates": rows,
    }
    if policy is not None:
        result["preference_policy"] = policy
    if mode == "holdings":
        if diagnostics is not None:
            diagnostics["requested"] = {key: profile[key] for key in CAP_FIELDS if key in profile}
            diagnostics["effective_caps"] = caps
        result["counts"]["holdings_supported"] = sum(
            item["usable_holdings"] for item in (diagnostics or {}).get("candidate_evidence", []))
        result["selection_policy"] = {
            "mode": "holdings", "version": 1, "effective_caps": caps,
            "objective": ["lowest worst-pair overlap upper bound", "lowest largest-sector upper bound",
                          "lowest weighted annual fee per sleeve in asset-class order", "symbol and venue"],
            "scope": "eligible candidates with usable holdings in the supplied cache; full candidate universe retained",
            "limitations": ["Direct security overlap and sector concentration do not measure correlations, geography, style or future losses.",
                            "Missing evidence is not low overlap. No weights are normalized or caps relaxed."]}
    if diagnostics is not None:
        result["diversification"] = diagnostics
    return result


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Output: portfolio JSON, including every candidate decision and blocker.
Exit status: 0 allocated; 1 allocation withheld (report still saved); 2 invalid input.
Example: {prog} snapshot.json profile.json --output portfolio.json""".format(prog=prog or "python scripts/build_portfolio.py"),
    )
    parser.add_argument("snapshot", type=Path, help="Saved issuer-reviewed snapshot JSON (records array)")
    parser.add_argument("profile", type=Path, help="Illustrative portfolio profile JSON")
    parser.add_argument("--selection-mode", choices=["holdings", "legacy_fee"],
                        help="Default: holdings-based diversification; legacy_fee explicitly replays old fee-first runs")
    parser.add_argument("--holdings-run", type=Path, help="Frozen issue #40 raw-cache directory for sector or overlap caps")
    parser.add_argument("--output", type=Path, help="Save full JSON report, including all candidate reasons and allocation blockers; otherwise print JSON")
    args = parser.parse_args(argv)
    if args.output and args.output.resolve() in {args.snapshot.resolve(), args.profile.resolve()}:
        parser.error("Choose an output path apart from the inputs")
    if args.output and args.holdings_run and args.output.resolve().is_relative_to(args.holdings_run.resolve()):
        parser.error("Choose an output path outside the holdings input directory")
    try:
        records = json.loads(args.snapshot.read_text(encoding="utf-8"))["records"]
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        result = build(records, profile, holdings_run=args.holdings_run, selection_mode=args.selection_mode)
        output = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output + "\n", encoding="utf-8")
            print(json.dumps({key: result[key] for key in ("status", "counts", "cash", "blockers")}))
            print(args.output)
        else:
            print(output)
    except (AttributeError, OSError, KeyError, TypeError, ValueError) as error:
        parser.error(f"Could not construct portfolio: {error}")
    return 0 if result["status"] == "allocated" else 1


if __name__ == "__main__":
    raise SystemExit(main())
