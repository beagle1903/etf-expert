"""Offline September IVV/IVE sector diagnostic. No licensed mapping is installed."""

import json
from collections import defaultdict
from decimal import Decimal, ROUND_DOWN

if __package__:
    from . import nport_overlap as overlap
    from .diversification import sector_input, sector_report
else:
    import nport_overlap as overlap
    from diversification import sector_input, sector_report


# Pins the reviewed #76 identities, weights, dates and #84 decisions together.
REPORT_SHA256 = "64e9c22a71b8515c00786d74cf7e43593a345963d1e532e7d45512c97fe0502d"
PERIOD = overlap.pilot.PERIOD
CAP_BPS = 4000
BLOCKER = "no verified licensed historical sector snapshot"


def match_snapshot(isins, records):
    """Join once across both funds. Only synthetic tests supply dated records.

    Records represent exact-date snapshots, never changes to carry forward.
    Retain source rows, including conflicts, in the caller's original order.
    """
    candidates = defaultdict(list)
    bases = set()
    excluded = []
    for index, row in enumerate(records):
        if row["isin"] not in isins:
            excluded.append(dict(index=index, reason="outside verified holdings"))
        elif row["as_of"] != PERIOD:
            excluded.append(dict(index=index, reason="observation date mismatch"))
        else:
            candidates[row["isin"]].append(index)
            bases.add((row["source"], row["taxonomy"], row["version"]))

    basis = None
    if not records:
        reason = BLOCKER
    elif not bases:
        reason = "no matching dated evidence"
    elif len(bases) != 1 or not all(isinstance(v, str) and v.strip() for v in next(iter(bases))):
        reason = "missing or incompatible source, taxonomy or version"
    else:
        source, taxonomy, version = next(iter(bases))
        basis = dict(source=source, taxonomy=taxonomy, version=version, as_of=PERIOD)
        reason = None

    matches = {}
    for isin in sorted(isins):
        indices = candidates[isin]
        label = None
        error = reason
        if len(indices) > 1:
            error = "ambiguous or conflicting classifications"
        elif not error and not indices:
            error = "unmatched ISIN"
        elif not error:
            value = (records[indices[0]]["sector"] or "").strip()
            if value.casefold() in ("", "-", "unknown", "unclassified"):
                error = "missing sector"
            else:
                label = value
        matches[isin] = dict(sector=label, reason=error, record_indices=indices)
    return dict(basis=basis, reason=reason, records=records, excluded=excluded, matches=matches)


def fund_result(symbol, fund, mapping):
    """Use one full equity sleeve per diagnostic, without assuming a fund mix."""
    basis = mapping["basis"] or {}
    balance = fund["balance_usd"]
    cash = Decimal(balance["cshNotRptdInCorD"])
    # Keep any fraction beyond the filing precision in unknown NAV.
    cash_pct = (100 * cash / Decimal(balance["netAssets"])).quantize(
        Decimal("0.000000000001"), rounding=ROUND_DOWN)
    rows = [dict(kind="CASH", weight_pct=cash_pct)]
    unmatched = []
    for isin, weight in fund["positions"].items():
        label = mapping["matches"][isin]["sector"]
        if label is None:
            unmatched.append(isin)
        rows.append(dict(kind="EQUITY", weight_pct=Decimal(weight), raw={"Sector": label}))

    evidence = dict(metadata=fund["metadata"], rows=rows,
                    sectors=dict(taxonomy=basis.get("taxonomy"), version=basis.get("version")))
    reason = None if fund["bounds_usable"] else "no safe NAV upper bound"
    inputs = sector_input(evidence, reason)
    sleeve = sector_report([dict(symbol=symbol, strategy="equity", weight_bps=10000)],
                           lambda _: inputs, CAP_BPS)
    classified = sum(inputs[1].values(), Decimal(0))
    direct = Decimal(fund["resolved_weight_pct"])
    return dict(research=fund["research"], metadata=fund["metadata"], errors=fund["errors"],
                equity_isins=len(fund["positions"]), unmatched_isins=unmatched,
                direct_equity_nav_pct=direct, unclassified_direct_nav_pct=direct - classified,
                classified_nav_pct=classified, cash_usd=cash, cash_nav_pct=cash_pct,
                unknown_nav_pct=100 - cash_pct - classified, bounds_usable=inputs[3] is None,
                excluded_rows=[dict(row=r["row"], kind=r["kind"], errors=r["errors"])
                               for r in fund["rows"] if r["kind"] != "equity" or not r["identity"]],
                sector_report=sleeve)


def replay(path):
    report = overlap.pinned(path, REPORT_SHA256)
    funds = report["funds"]
    for fund in funds.values():
        overlap.require(fund["research"]["research_usable"] is True
                        and not fund["lower_bound_errors"]
                        and fund["metadata"]["observation_date"] == PERIOD,
                        "verified September direct equities required")
    isins = set(funds["IVV"]["positions"]) | set(funds["IVE"]["positions"])
    mapping = match_snapshot(isins, [])
    return dict(scope=report["scope"], strict_handoff=report["strict_handoff"],
                strict_backtest_usable=report["strict_backtest_usable"],
                comparison_date=report["comparison_date"], report_sha256=REPORT_SHA256,
                source_review="docs/nport-sectors-2026-12-23.md", mapping=mapping,
                distinct_equity_isins=len(isins), comparison="unknown",
                funds={s: fund_result(s, f, mapping) for s, f in funds.items()})


def write_report(path, output):
    result = replay(path)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    print(json.dumps(dict(comparison=result["comparison"], reason=result["mapping"]["reason"],
                          distinct_equity_isins=result["distinct_equity_isins"])))
