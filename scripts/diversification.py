"""Verify holdings-based portfolios and preserve explicit legacy cap replay."""

from collections import Counter, defaultdict
from decimal import Decimal
from functools import cache
from itertools import chain, combinations

if __package__:
    from .holdings_evidence import load_cohort, pair, replay_request
    from .screen_etfs import observation_date
else:  # Direct Python script entry point.
    from holdings_evidence import load_cohort, pair, replay_request
    from screen_etfs import observation_date


CAP_FIELDS = ("max_fund_weight_bps", "max_sector_weight_bps", "max_pairwise_overlap_bps")
MAX_ALTERNATIVES = 1000
MAX_EVIDENCE_POSITIONS = 20


def validate_caps(profile):
    caps = {key: profile[key] for key in CAP_FIELDS if key in profile}
    for key, cap in caps.items():
        minimum = 1 if key == "max_fund_weight_bps" else 0
        if type(cap) is not int or not minimum <= cap <= 10000:
            raise ValueError(f"{key} must be an integer from {minimum} to 10000")
    return caps


def holdings_inputs(root, filters):
    """Replay raw issuer inputs without reading or writing the derived report."""
    if root is None:
        return {}, None
    cohort = load_cohort(root / "cohort.json")
    requests = [replay_request(root, request, cohort) for request in cohort["requests"]]
    summaries, usable = {}, {}
    for fund in cohort["funds"]:
        sources = [r for r in requests if r["request"]["fund"] == fund]
        parsed = [r for r in sources if "metadata" in r and r["status"] != "unsupported"]
        summaries[fund] = {"requests": []}
        for source in sources:
            metadata = source.get("metadata", {})
            observed = observation_date(metadata.get("observation_date"))
            errors = source["errors"] + source.get("date_errors", [])
            if metadata and observed is None:
                errors.append("observation date must use YYYY-MM-DD")
            elif observed and not 0 <= (filters.as_of - observed).days <= filters.max_age_days:
                errors.append("future or stale relative to allocation profile")
            entry = {
                "request": source["request"], "collection": source.get("collection"),
                "metadata": metadata, "status": source["status"], "errors": errors,
                "bounds_usable": bool(source.get("bounds_usable") and not errors),
            }
            for name in ("disclosed_weight_pct", "resolved_weight_pct", "unexplained_residual_pct"):
                value = source.get(name)
                entry[name] = str(value) if value is not None else None
            summaries[fund]["requests"].append(entry)
        if len(parsed) > 1:
            summaries[fund]["reason"] = "multiple parsed sources require explicit review"
        elif len(parsed) == 1 and any(r["bounds_usable"] for r in summaries[fund]["requests"]):
            usable[fund] = parsed[0]
        else:
            summaries[fund]["reason"] = "no usable dated NAV evidence"
    return usable, {"cohort": cohort, "funds": summaries}


def disposition(lower, upper, cap):
    if lower is not None and lower > cap:
        return "fail"
    if upper is not None and upper <= cap:
        return "pass"
    return "unknown"


def sector_input(evidence, reason):
    """Summarize each fund once, counting each disclosed row at most once."""
    if not evidence:
        return None, {}, Decimal(0), reason
    sectors = evidence["sectors"]
    basis = None
    if sectors["taxonomy"] and sectors["version"]:
        basis = (evidence["metadata"]["observation_date"], sectors["taxonomy"], sectors["version"])
    else:
        reason = "sector taxonomy and version required"
    weights = defaultdict(Decimal)
    cash = Decimal(0)
    for holding in evidence["rows"]:
        if holding["kind"] == "CASH":
            cash += holding["weight_pct"]
        elif holding["kind"] == "EQUITY" and basis:
            label = " ".join((holding["raw"].get("Sector") or "").casefold().split())
            if label not in ("", "-", "unknown", "unclassified"):
                weights[label] += holding["weight_pct"]
    return basis, weights, cash, reason


def sector_report(positions, sector_source, cap):
    """Aggregate classified equity exposure without redistributing residual NAV."""
    equity = [row for row in positions if row["strategy"] == "equity"]
    denominator = sum(row["weight_bps"] for row in equity)
    weights = defaultdict(Decimal)
    cash = Decimal(0)
    basis = set()
    by_fund = []
    for row in equity:
        fund_basis, fund_weights, fund_cash, reason = sector_source(row["symbol"])
        if fund_basis:
            basis.add(fund_basis)
        by_fund.append({"symbol": row["symbol"], "weight_bps": row["weight_bps"], "basis": fund_basis,
                        "classified_nav_pct": str(sum(fund_weights.values())) if fund_basis else None,
                        "cash_nav_pct": str(fund_cash) if fund_basis or fund_cash else None, "reason": reason})
        cash += fund_cash * row["weight_bps"] / 100
        for label, percent in fund_weights.items():
            weights[label] += percent * row["weight_bps"] / 100
    incompatible = len(basis) > 1
    if incompatible:
        weights.clear()
    unknown = denominator - cash - sum(weights.values())
    largest = max(weights.values(), default=Decimal(0))
    # Any one known or as-yet unseen sector could absorb all unclassified mass.
    complete_basis = not incompatible and all(row["reason"] is None for row in by_fund)
    status = None if cap is None else disposition(
        largest, largest + unknown if complete_basis else None, Decimal(cap) * denominator / 10000
    )

    def in_equity(bps):
        return str(10000 * bps / denominator) if denominator else None

    return {
        "status": status, "cap_bps_of_equity": cap, "equity_denominator_bps_of_portfolio": denominator,
        "basis": sorted(basis), "funds": by_fund,
        "reason": ("incompatible sector taxonomy, version or observation dates" if incompatible else
                   "each equity fund needs usable sector evidence" if not complete_basis else
                   "no equity sleeve" if not denominator else
                   "upper bounds assign all unclassified equity-sleeve NAV to one sector"),
        "largest_sector_lower_bps_of_portfolio": str(largest) if weights else None,
        "largest_sector_upper_bps_of_portfolio": str(largest + unknown) if complete_basis else None,
        "largest_sector_lower_bps_of_equity": in_equity(largest) if weights else None,
        "largest_sector_upper_bps_of_equity": in_equity(largest + unknown) if complete_basis else None,
        "unseen_sector_upper_bps_of_equity": in_equity(unknown) if complete_basis else None,
        "cash_bps_of_portfolio": str(cash), "cash_bps_of_equity": in_equity(cash),
        "unknown_bps_of_portfolio": str(unknown), "unknown_bps_of_equity": in_equity(unknown),
        "sectors": {
            label: {"lower_bps_of_portfolio": str(weight), "lower_bps_of_equity": in_equity(weight),
                    "upper_bps_of_portfolio": str(weight + unknown) if complete_basis else None,
                    "upper_bps_of_equity": in_equity(weight + unknown) if complete_basis else None}
            for label, weight in sorted(weights.items())
        },
    }


def ranked_combinations(pools, counts, sleeve=0):
    if sleeve == len(pools):
        yield ()
        return
    for chosen in combinations(pools[sleeve], counts[sleeve]):
        for tail in ranked_combinations(pools, counts, sleeve + 1):
            yield chosen + tail


def fee_order(row):
    return Decimal(row["ranking_fee_bps"]), row["symbol"], row["venue"]


def controlled_selection(rows, allocations, caps, filters, root, baseline, blockers, capacity,
                         *, prefer_diversification=False):
    """Keep screens and weights; optimize verified holdings or replay legacy ordering."""
    fund_cap = caps.get("max_fund_weight_bps")
    fund_maxima = {
        strategy: (a.weight_bps + a.positions - 1) // a.positions for strategy, a in sorted(allocations.items())
    }
    diagnostics = {"version": "holdings-selection-v1" if prefer_diversification else "equal-weight-diversification-v1", "requested": caps, "alternatives": [],
                   "status": "infeasible"}
    if fund_cap is not None:
        largest = max(fund_maxima.values())
        diagnostics["fund_weight"] = {"cap_bps": fund_cap, "maximum_required_bps": largest,
                                      "maximum_required_by_sleeve_bps": fund_maxima,
                                      "status": disposition(largest, largest, fund_cap)}
        blockers += [
            f"{strategy} requires up to {weight} bp per fund with equal weights, above the {fund_cap} bp cap. "
            "Increase the requested count, reduce the sleeve weight, or revise the cap."
            for strategy, weight in fund_maxima.items() if weight > fund_cap
        ]
    if blockers:
        diagnostics["search_skipped_reason"] = "requested weights, preferences or screened capacity block construction"
        return [], blockers, diagnostics

    sector_cap = caps.get("max_sector_weight_bps")
    overlap_cap = caps.get("max_pairwise_overlap_bps")
    if sector_cap is None and overlap_cap is None:
        diagnostics["status"] = "feasible"
        return baseline, [], diagnostics

    diagnostics.update(max_alternatives=MAX_ALTERNATIVES, max_positions=MAX_EVIDENCE_POSITIONS,
                       max_profile_age_days=filters.max_age_days, pair_checks=[])
    if len(baseline) > MAX_EVIDENCE_POSITIONS:
        diagnostics["status"] = "search_limit"
        return [], [f"Holdings and sector search supports at most {MAX_EVIDENCE_POSITIONS} requested positions."], diagnostics

    available, diagnostics["evidence"] = holdings_inputs(root, filters)
    symbol_counts = Counter(row["symbol"] for row in rows if row["market"] == filters.market)

    @cache
    def source(symbol):
        if prefer_diversification and filters.market != "US":
            return None, "holdings selection currently requires unique US listings"
        if symbol_counts[symbol] != 1:
            return None, "ambiguous symbol in the requested market"
        if symbol in available:
            return available[symbol], None
        evidence = diagnostics["evidence"]
        entry = evidence["funds"].get(symbol) if evidence else None
        return None, entry["reason"] if entry else "symbol absent from holdings cache"

    @cache
    def sector_source(symbol):
        return sector_input(*source(symbol))

    @cache
    def pair_check(a, b):
        x, reason_a = source(a)
        y, reason_b = source(b)
        check = pair(x, y)
        status = disposition(check["lower_pct"], check["upper_pct"], Decimal(overlap_cap) / 100)
        entries = diagnostics["pair_checks"]
        entries.append({
            **{key: [str(item) for item in v] if isinstance(v, list) else str(v) if isinstance(v, Decimal) else v
               for key, v in check.items()},
            "symbols": [a, b], "status": status, "cap_bps": overlap_cap,
            "source_reasons": [reason_a, reason_b],
        })
        return len(entries) - 1

    strategies = sorted(allocations)
    pools = [
        sorted((row for row in rows if row["strategy"] == strategy and row["screen_status"] == "passed"
                and (not allocations[strategy].exposure_groups or row["exposure_group"] is not None)),
               key=fee_order)
        for strategy in strategies
    ]
    missing_evidence = False
    if prefer_diversification:
        coverage = []
        verified_pools = []
        for pool in pools:
            verified = []
            for row in pool:
                evidence, reason = source(row["symbol"])
                coverage.append({"market": row["market"], "venue": row["venue"], "symbol": row["symbol"],
                                 "usable_holdings": evidence is not None, "reason": reason})
                if evidence is not None:
                    verified.append(row)
            verified_pools.append(verified)
        pools = verified_pools
        diagnostics["candidate_evidence"] = coverage
        diagnostics["objective"] = "minimize worst overlap upper bound, largest sector upper bound, then annual fee by sleeve"
        missing_evidence = any(not item["usable_holdings"] for item in coverage)
        if any(len(pool) < allocations[strategy].positions for strategy, pool in zip(strategies, pools, strict=True)):
            diagnostics["status"] = "unknown_evidence"
            return [], ["Insufficient usable dated NAV holdings for the requested positions. "
                        "Supply --holdings-run evidence; candidate exclusions and missing sources are reported."], diagnostics
    counts = [allocations[strategy].positions for strategy in strategies]
    # The legacy selection is the first structurally valid combination. Check it
    # before spending the search budget on combinations with known duplicates.
    baseline_keys = {(row["market"], row["venue"], row["symbol"]) for row in baseline}
    first = tuple(row for pool in pools for row in pool if (row["market"], row["venue"], row["symbol"]) in baseline_keys)
    alternatives = diagnostics["alternatives"]
    unknown = missing_evidence
    best = None

    def score_report(score):
        return [str(score[0]), str(score[1]),
                {strategy: str(value) for strategy, value in zip(strategies, score[2], strict=True)}]

    def accept(chosen, positions, score=None):
        diagnostics["status"] = "feasible"
        if score is not None:
            diagnostics["selected_score"] = score_report(score)
        for strategy in strategies:
            capacity[strategy]["fee_at_selection_cutoff_bps"] = next(
                row["ranking_fee_bps"] for row in reversed(positions) if row["strategy"] == strategy)
        for row in rows:
            if row["screen_status"] == "passed" and row.get("selection") != "benchmark not mapped to a configured exposure group":
                row["selection"] = "outside verified holdings selection" if prefer_diversification else "outside first verified combination"
        for row, position in zip(chosen, positions, strict=True):
            row["selection"] = position["selection"] = (
                "selected by holdings diversification, then fee" if prefer_diversification else "selected in first verified combination")
        return positions, [], diagnostics

    combinations_to_check = ranked_combinations(pools, counts)
    if not prefer_diversification:
        combinations_to_check = chain((first,), combinations_to_check)
    for index, chosen in enumerate(combinations_to_check):
        if not prefer_diversification and index and chosen == first:
            continue
        if len(alternatives) == MAX_ALTERNATIVES:
            diagnostics["status"] = "search_limit"
            return [], [
                f"Selection search exceeded {MAX_ALTERNATIVES} combinations; no optimum established. "
                "Narrow the profile's candidate set or review evidence coverage before retrying."
            ], diagnostics

        identities = {row["identity"] for row in chosen}
        labels = {(row["strategy"], row["exposure_key"]) for row in chosen}
        groups = [(row["strategy"], row["exposure_group"]) for row in chosen if row.get("exposure_group")]
        alternative = {"listings": [[row["market"], row["venue"], row["symbol"]] for row in chosen]}
        alternatives.append(alternative)
        if (len(identities) < len(chosen) or (not prefer_diversification and len(labels) < len(chosen))
                or len(set(groups)) < len(groups)):
            alternative.update(status="fail", reason="duplicate share class, exposure label or exposure group")
            continue

        positions = []
        for strategy in strategies:
            a = allocations[strategy]
            weight, extra = divmod(a.weight_bps, a.positions)
            for i, row in enumerate(r for r in chosen if r["strategy"] == strategy):
                positions.append({**row, "weight_bps": weight + (i < extra), "rank_within_asset_class": i + 1})
        alternative["weights_bps"] = [row["weight_bps"] for row in positions]
        checks = []
        if sector_cap is not None:
            alternative["sectors"] = sector_report(positions, sector_source, sector_cap)
            checks.append(alternative["sectors"]["status"])
        if overlap_cap is not None:
            indexes = [pair_check(*sorted((a["symbol"], b["symbol"]))) for a, b in combinations(positions, 2)]
            alternative["pair_check_indexes"] = indexes
            pair_statuses = {diagnostics["pair_checks"][i]["status"] for i in indexes}
            overlap_status = "fail" if "fail" in pair_statuses else "unknown" if "unknown" in pair_statuses else "pass"
            alternative["overlap_status"] = overlap_status
            checks.append(overlap_status)
        status = "fail" if "fail" in checks else "unknown" if "unknown" in checks else "pass"
        alternative["status"] = status
        unknown |= status == "unknown"
        if status == "pass":
            if not prefer_diversification:
                return accept(chosen, positions)
            worst_overlap = max((Decimal(diagnostics["pair_checks"][i]["upper_pct"]) for i in indexes), default=Decimal(0))
            sector_upper = Decimal(alternative["sectors"]["largest_sector_upper_bps_of_equity"]) if sector_cap is not None else Decimal(0)
            # Fee metrics can differ between sleeves; never add unlike bases.
            sleeve_fees = tuple(
                sum(Decimal(row["ranking_fee_bps"]) * row["weight_bps"] for row in positions
                    if row["strategy"] == strategy) / allocations[strategy].weight_bps
                for strategy in strategies)
            score = (worst_overlap, sector_upper, sleeve_fees,
                     tuple((row["symbol"], row["venue"]) for row in positions))
            alternative["score"] = score_report(score)
            if best is None or score < best[0]:
                best = score, chosen, positions

    if best is not None:
        return accept(best[1], best[2], best[0])

    if unknown:
        diagnostics["status"] = "unknown_evidence"
        return [], ["No combination can be verified under all enabled caps. Supply compatible dated NAV evidence "
                    "or review the reported bounds and requested caps."], diagnostics
    return [], ["Every supported equal-weight combination breaches a cap or duplicates a share class, exposure "
                "label or group. Review the rejected combinations, caps and requested counts."], diagnostics
