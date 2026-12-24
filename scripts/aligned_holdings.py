"""Offline #78 diagnostic for the frozen September cohort. No allocation writes."""

import argparse
import gzip
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from . import holdings_evidence as holdings, nport_overlap as overlap, nport_sectors as sectors
from .build_portfolio import build
from .diversification import disposition, sector_input, sector_report
from .expand import digest, load, read, require

MANIFEST = "c508d0eb54fb33afd8e133a7c617a5082903f51743c4eb3fd769f577381a43a9"
SECTORS = "36df0c61febd67abd714bea4859c0e2938cb182b0ffa0327ea031b3072f6f398"
PERIOD = sectors.PERIOD


def verify_inputs(root):
    # Only this reviewed acquisition. Never execute private collection scripts.
    for name, expected in overlap.pinned(root / "manifest.json", MANIFEST).items():
        require(digest((root / name).read_bytes()) == expected, f"changed input {name}")
    plan = read(root / "plan.json")
    inputs = root / "inputs"
    pointer = inputs / "current.json"
    active = load(pointer)["active"]
    require(active == plan["active"] and digest(pointer.read_bytes()) == plan["pointer_sha256"],
            "changed active reference")
    for name in ("snapshot.json", "profile.json", "simulation.json"):
        require(digest((inputs / name).read_bytes()) == active["hashes"][name], "changed " + name)
    return plan


def identities(rows, funds):
    """Count every US row, including failed and unreviewed listings."""
    us = [r for r in rows if r["market"] == "US"]
    symbols = Counter(r["symbol"] for r in us)
    classes = Counter(r["identity"] for r in us if r["identity"])
    links = Counter(f["share_class"] for f in funds.values())
    results = {}
    for symbol, fund in funds.items():
        matches = [r for r in us if r["symbol"] == symbol]
        identity = fund["identity"]
        ok = (symbol == fund["symbol"] and bool(fund["share_class"])
              and symbols[symbol] == classes[identity] == links[fund["share_class"]] == 1
              and matches[0]["screen_status"] == "passed"
              and all(matches[0][k] == fund[k] for k in
                      ("market", "venue", "symbol", "currency", "identity", "strategy", "exposure")))
        results[symbol] = dict(us_symbol_matches=symbols[symbol], known_class_matches=classes[identity],
                               unique_eligible_link=ok)
    return dict(us_listings=len(us), without_identity=len(us) - classes.total(), funds=results)


def filing_checks(runs, plan, leads):
    # Replay #76's acquisition and history gates. Reproduce both pinned reports
    # before taking any research-only lower bound or classification diagnostic.
    source = runs / "nport-76-direct-equity-20261223/report.json"
    mapped = runs / "nport-77-sectors-20261223/report.json"
    direct = overlap.replay(runs)
    classified = sectors.replay(source)
    for data, path, expected in ((direct, source, sectors.REPORT_SHA256), (classified, mapped, SECTORS)):
        raw = (json.dumps(data, indent=2, sort_keys=True, default=str) + "\n").encode()
        require(digest(raw) == expected and raw == path.read_bytes(), "changed prerequisite report")

    history = read(runs / overlap.HISTORY / "comparison.json")
    day = "2026-11-27"
    records = json.loads(gzip.decompress((runs / overlap.HISTORY / (day + ".body")).read_bytes()))["data"]
    decisions = {}
    for t, fund in plan["funds"].items():
        ids = [fund["series"], fund["share_class"], t]
        if t in leads:
            lead = leads[t]
            require([lead["series"], lead["share_class"], lead["ticker"]] == ids
                    and lead["period"] == PERIOD and lead["cik"] == fund["cik"], "index link mismatch")
            entry, = [r for r in records if r["accessionNo"] == lead["accession"]]
            accepted = entry["filedAt"][:19].replace("T", " ")
            require(entry["formType"] == lead["form"] == "NPORT-P" and entry["filedAt"][:10] == day
                    and lead["accepted"] in (None, accepted), "log mismatch")
            evidence = dict(index_excerpt=lead, log=entry, indexed=day, log_times=history["logs"][day])
            search = "SEC index search excerpts only; no reconciled Vanguard amendment search"
            observed = None
        else:
            hit, = [h for h in history["September_matches"]
                    if any(i == j for i, j in zip(h["ids"], ids))]
            require(hit["ids"] == ids and hit == fund["index_record"] and hit["form"] == "NPORT-P"
                    and fund["cik"] == overlap.pilot.CIK, "ambiguous or inconsistent filing link")
            evidence = dict(**hit, log_times=history["logs"][hit["indexed"]])
            search = direct["search"]
            observed = history["amendments_in_window"]
        if t in direct["funds"]:
            decisions[t] = dict(**direct["funds"][t]["research"], amendment_search=search)
        else:
            decisions[t] = dict(original_verified=False, research_usable=False, strict_backtest_usable=False,
                                evidence=evidence, indexed_before_cutoff=evidence["indexed"] <= plan["comparison_date"],
                                amendment_search=search, amendments_observed=observed,
                                first_SEC_dissemination=None, historical_version_verified=None,
                                correction_history_complete=None, latest_confirmed=None,
                                reason="no verified original; metadata only")
    return direct, classified, decisions


def check_table(root, fund, csv):
    """Compare the two exports in source order. No NAV or sector inference."""
    symbol = fund["symbol"]
    base = root / "live" / (symbol.lower() + "-all")
    record = read(base.with_suffix(".json"))
    raw = base.with_suffix(".raw").read_bytes()
    require(record["status"] == 200 and not record["error"] and record["bytes"] == len(raw)
            and record["sha256"] == digest(raw), "unverified table")
    table = json.loads(raw)
    scope = table["pageScopeData"]
    fields = table["componentsByNameMap"]["holdings"]["containersByNameMap"]["all"]["dataPointsByNameMap"]
    require(scope["ticker"] == symbol and scope["portfolioId"] == str(table["productId"]) == fund["product"]
            and table["fundName"] == scope["productName"] == csv["request"]["title"]
            and fields["asOfDate"]["value"] == 20260930, "product or date mismatch")
    rows = csv["rows"]
    columns = 0
    differences = []
    for key, field in fields.items():
        if key in ("dateList", "asOfDate"):
            continue
        label = field["label"]
        require(len(field["value"]) == len(field["formattedValue"]) == len(rows), "row count mismatch")
        if label in rows[0]["raw"]:
            columns += 1
            for row, value in zip(rows, field["formattedValue"]):
                text = row["raw"][label]
                if text != value:
                    differences.append(dict(row=row["row"], field=label,
                                            whitespace_only=text.split() == value.split()))
    codes = fields["isin"]["value"]
    return dict(collection=record, common_columns=columns, differences=differences,
                valid_isin_rows=sum(holdings.valid_isin(code or "") for code in codes))


def five_fund_checks(symbols, pairs, sector_source):
    """Test equal fifths separately, leaving the three-position profile intact."""
    groups = {}
    for group in combinations(symbols, 5):
        keys = [f"{a}/{b}" for a, b in combinations(group, 2)]
        failed = [key for key in keys if pairs[key]["cap_result"] == "fail"]
        unknown = [key for key in keys if pairs[key]["cap_result"] == "unknown"]
        positions = [dict(symbol=s, strategy="equity", weight_bps=2000) for s in group]
        sleeve = sector_report(positions, sector_source, sectors.CAP_BPS)
        complete = not unknown and sleeve["status"] != "unknown"
        rejected = failed or sleeve["status"] == "fail"
        groups["/".join(group)] = dict(failed_pairs=failed, unknown_pairs=unknown,
                                        sector_result=sleeve["status"], sector_reason=sleeve["reason"],
                                        fully_evaluable=complete,
                                        result="fail" if rejected else "pass" if complete else "unknown")
    return dict(total=len(groups), fully_evaluable=sum(g["fully_evaluable"] for g in groups.values()),
                results=Counter(g["result"] for g in groups.values()), combinations=groups)


def replay(root):
    plan = verify_inputs(root)
    inputs = root / "inputs"
    profile = read(inputs / "profile.json")
    snapshot = read(inputs / "snapshot.json")
    previous = read(inputs / "simulation.json")
    cache = root / "cache"
    assessment = build(snapshot["records"], profile, holdings_run=cache)
    require(assessment["status"] == "unknown_evidence" and not assessment["counts"]["holdings_supported"]
            and assessment["selection_policy"]["effective_caps"] == {
                "max_pairwise_overlap_bps": 5000, "max_sector_weight_bps": 4000},
            "unexpected selection or caps; review this frozen pilot")
    links = identities(assessment["candidates"], plan["funds"])
    require(all(x["unique_eligible_link"] for x in links["funds"].values()), "ambiguous listing or class")
    for old, new in zip(previous["candidates"], assessment["candidates"], strict=True):
        require(all(old[k] == new[k] for k in ("market", "venue", "symbol", "identity", "screen_status",
                                              "reasons", "researched", "comparison_ready")), "screen changed")
    direct, classified, filings = filing_checks(root.parent, plan, read(root / "search.json")["funds"])
    report = holdings.report(cache)
    symbols = report["cohort"]["funds"]
    require(set(symbols) == set(plan["funds"]) and report["comparison_date"] == profile["as_of"]
            and plan["observation_date"] == PERIOD, "cohort mismatch")
    funds = {}
    for t in symbols:
        item, = [r for r in report["requests"] if r["request"]["fund"] == t]
        source = item.get("collection", {})
        observed = item.get("metadata", {}).get("observation_date")
        parsed = bool(item.get("rows")) and item["status"] != "unsupported"
        aligned = parsed and observed == PERIOD and not item["date_errors"]
        diagnostics = classified["funds"].get(t, {})
        if t in direct["funds"]:
            require(aligned and filings[t]["research_usable"]
                    and item["positions"] == direct["funds"][t]["positions"], "filing cache mismatch")
        table = None
        if parsed and item["request"]["adapter"] == "ishares-csv":
            table = check_table(root, plan["funds"][t], item)
        invalid = item.get("invalid_weight_rows")
        funds[t] = dict(listing=plan["funds"][t], filing=filings[t], collection=source,
                        retrieved=source.get("status") == 200 and not source.get("error"),
                        parsed=parsed, aligned=aligned, observation_date=observed,
                        rows=len(item.get("rows", [])),
                        invalid_weights=len(invalid) if isinstance(invalid, list) else invalid,
                        errors=item["errors"] + item.get("date_errors", []) + [sectors.BLOCKER],
                        nav_supported=bool(aligned and item["bounds_usable"]),
                        sector_compatible=bool(diagnostics.get("bounds_usable")),
                        disclosed_nav_pct=direct["funds"].get(t, {}).get("disclosed_weight_pct"),
                        resolved_nav_pct=diagnostics.get("direct_equity_nav_pct"),
                        classified_nav_pct=diagnostics.get("classified_nav_pct"),
                        unknown_nav_pct=diagnostics.get("unknown_nav_pct"),
                        cash_nav_pct=diagnostics.get("cash_nav_pct"), sector_result="unknown",
                        sector_lower_pct=None, sector_upper_pct=None, table=table)
    counts = {key: sum(f[key] for f in funds.values()) for key in
              ("retrieved", "parsed", "aligned", "nav_supported", "sector_compatible")}
    require(not counts["nav_supported"] and not counts["sector_compatible"], "unexpected usable evidence")
    pairs = {}
    for key, check in report["pairs"].items():
        a, b = key.split("/")
        if {a, b} == set(direct["funds"]):
            bounds = direct["overlap"]
        else:
            result = check["holdings"]
            status = disposition(result["lower_pct"], result["upper_pct"], overlap.CAP)
            bounds = dict(**result, cap_result=status, cap_pct=overlap.CAP,
                          blockers={s: funds[s]["errors"] for s in (a, b)})
        pairs[key] = dict(**bounds, sectors=check["sectors"])
    # No usable weights or common basis survived. Do not feed printed issuer
    # percentages or signed N-PORT residuals into the equity sleeve.
    unavailable = {s: sector_input(None, "; ".join(f["errors"])) for s, f in funds.items()}
    return dict(scope="research only", strict_backtest_usable=False, strict_handoff=direct["strict_handoff"],
                comparison_date=profile["as_of"], observation_date=PERIOD, active=plan["active"],
                selection=dict(status=assessment["status"], counts=assessment["counts"],
                               caps=assessment["selection_policy"]["effective_caps"]),
                identity_checks=links, counts=dict(requested=len(symbols), **counts),
                funds=funds, pairs=pairs, five_fund=five_fund_checks(symbols, pairs, unavailable.get))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = replay(args.run)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    print(json.dumps(result["counts"]))


if __name__ == "__main__":
    main()
