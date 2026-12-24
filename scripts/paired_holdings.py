"""September issuer vs filing diagnostics. Never supply classifications or weights to selection."""

import argparse
import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from . import aligned_holdings, nport_overlap
from .aligned_holdings import PERIOD, check_table
from .expand import digest, read, require
from .holdings_evidence import replay_request, valid_isin

MANIFEST = "153a5f5393d608aa4e8378fa1b76904aa02239f49fdd5f2af529e94945105f98"


def compare_rows(filing, rows, codes):
    """Match unique direct equities only. Keep unpaired and conflicting rows for review."""
    by_id = defaultdict(list)
    other = []
    for row, code in zip(rows, codes, strict=True):
        if row["kind"] == "EQUITY" and valid_isin(code or "") and code == code.upper():
            by_id[code].append(row)
        else:
            other.append(row["row"])

    matches = {}
    unmatched = []
    for item in filing["rows"]:
        if item["kind"] != "equity":
            continue
        code = item["identity"]
        if len(by_id.get(code, [])) != 1:
            unmatched.append(item["row"])
            continue
        require(code not in matches and item["reconciled"] and not item["errors"],
                "duplicate or unreconciled filing equity")
        row, = by_id[code]
        raw = row["raw"]
        require(raw["Currency"] == "USD" and raw["Asset Class"] == "Equity", "unexpected issuer units")
        value = raw["Market Value"].replace(",", "")
        sector = raw["Sector"].strip()
        matches[code] = dict(
            filing_row=item["row"], issuer_row=row["row"],
            usd_difference=None if value in ("", "-") else Decimal(value) - Decimal(item["raw"]["valUSD"]),
            printed_weight=row["weight_pct"], filed_weight=item["weight_pct"],
            label=sector if sector not in ("", "-", "Unknown", "Unclassified") else None,
        )
    unused = {code: [r["row"] for r in group] for code, group in by_id.items() if code not in matches}
    return dict(matches=matches, unmatched_filing=unmatched, unmatched_issuer=unused,
                other_issuer_rows=other, duplicates=sorted(k for k, v in by_id.items() if len(v) > 1))


def inspect_export(root, fund, filing, csv):
    """Require the companion export to agree before using its ISIN column."""
    require(csv["metadata"]["observation_date"] == PERIOD and not csv["date_errors"]
            and csv["request"]["fund"] == fund["symbol"], "incompatible observation")
    table = check_table(root, fund, csv)
    require(table["common_columns"] == 16 and not table["differences"], "disagreeing exports")
    data = read(root / "live" / (fund["symbol"].lower() + "-all.raw"))
    fields = data["componentsByNameMap"]["holdings"]["containersByNameMap"]["all"]["dataPointsByNameMap"]
    result = compare_rows(filing, csv["rows"], fields["isin"]["value"])
    return dict(**result, table=table, taxonomy=csv["sectors"]["taxonomy"],
                version=csv["sectors"]["version"], nav_basis=csv["metadata"]["weight_basis"],
                errors=csv["errors"], invalid_weights=csv["invalid_weight_rows"],
                printed_total=csv["disclosed_weight_pct"], residual=csv["unexplained_residual_pct"])


def compare_labels(left, right):
    """Measure agreement only. No taxonomy, release or permission inferred."""
    common = sorted(left.keys() & right.keys())
    missing = [k for k in common if not left[k]["label"] or not right[k]["label"]]
    conflicts = [k for k in common if k not in missing and left[k]["label"] != right[k]["label"]]
    return dict(shared=len(common), missing=missing, conflicts=conflicts)


def check_quantities(xml, rows, matches):
    """Recover units from the pinned XML. A close printed percentage cannot verify the balance."""
    nodes = ET.fromstring(xml).findall(".//{*}invstOrSec")
    for code, match in matches.items():
        node = nodes[match["filing_row"] - 1]
        require(node.findtext("{*}units") == "NS"
                and node.find("{*}identifiers/{*}isin").get("value") == code, "filing row mismatch")
        raw = rows[match["issuer_row"] - 1]["raw"]
        quantity = raw["Quantity"].replace(",", "")
        match["share_difference"] = (None if quantity in ("", "-") else
                                     Decimal(quantity) - Decimal(node.findtext("{*}balance")))


def replay(root):
    """Only the reviewed pair. Keep #84 filing history separate from cross-source conflicts."""
    manifest = nport_overlap.pinned(root / "manifest.json", MANIFEST)
    for name, expected in manifest.items():
        require(digest((root / name).read_bytes()) == expected, "changed input " + name)
    plan = read(root / "plan.json")
    pilot = root.parent / "aligned-78-20261224"
    previous = aligned_holdings.replay(pilot)
    direct = read(root.parent / "nport-76-direct-equity-20261223/report.json")
    results = {}
    for symbol, fund in plan["funds"].items():
        evidence = previous["funds"][symbol]
        require(evidence["listing"] == fund and evidence["filing"]["research_usable"],
                "unverified class or original")
        for request in plan["requests"]:
            if request["fund"] != symbol:
                continue
            record = read(root / "live" / (request["id"] + ".json"))
            require(record["request"] == request and record["final_url"] == request["url"]
                    and request["requested_date"] == PERIOD, "issuer request mismatch")
        request, = [r for r in plan["requests"] if r["fund"] == symbol and r["adapter"] == "ishares-csv"]
        csv = replay_request(root / "live", request, plan)
        require("metadata" in csv and csv["status"] != "unsupported", "issuer replay failed")
        filing = direct["funds"][symbol]
        result = inspect_export(root, fund, filing, csv)
        xml = (pilot / "cache" / (symbol.lower() + ".raw")).read_bytes()
        check_quantities(xml, csv["rows"], result["matches"])
        matched = list(result["matches"].values())
        differences = [r["usd_difference"] for r in matched if r["usd_difference"] is not None]
        summary = dict(
            issuer_rows=len(csv["rows"]), matched=len(matched),
            different_shares=sum(r["share_difference"] not in (None, 0) for r in matched),
            missing_shares=sum(r["share_difference"] is None for r in matched),
            different_values=sum(v != 0 for v in differences), missing_values=len(matched) - len(differences),
            net_usd_difference=sum(differences) if differences else None,
            labelled=sum(bool(r["label"]) for r in matched),
            readable_weights=sum(r["printed_weight"] is not None for r in matched),
            outside_half_unit=sum(r["printed_weight"] is not None and
                                  abs(r["printed_weight"] - Decimal(r["filed_weight"])) > Decimal("0.005")
                                  for r in matched),
        )
        require(not csv["bounds_usable"] and not filing["bounds_usable"]
                and not result["version"] and summary["different_shares"], "review changed evidence")
        results[symbol] = dict(**result, summary=summary, csv=csv["collection"], original=evidence,
                               unresolved_quantity_conflict=True, verified_classifications=0,
                               nav_supported=False, sector_compatible=False)
    labels = compare_labels(results["IVV"]["matches"], results["IVE"]["matches"])
    return dict(scope=plan["scope"], comparison_date=plan["comparison_date"], observation_date=PERIOD,
                historical_version_verified=None, strict_backtest_usable=False, strict_handoff=False,
                funds=results, label_check=labels, comparable_pairs=0, filing_only=direct["overlap"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = replay(args.run)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    for symbol, result in report["funds"].items():
        print(symbol, result["summary"])


if __name__ == "__main__":
    main()
