"""Offline #99 identity audit of the frozen September IVV and IVE sample."""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from . import aligned_holdings, ive_statements, nport_overlap
from .expand import digest, require

SOURCES = "708ca44bc12212402d1c59f76786b215c437a88f38a5e9aeab6a2e3ae84a33d0"
PAIRED = "127bcdf09eb1e67cfd31b9707dd5aecd221e5587cc3f52a29e7154196233f264"
STATEMENTS = "b22ae5079720c06274d95f3c9e8f4f6c901777684667e76fa803495301845b59"


def lei_status(value):
    """Check syntax and MOD 97 only. This cannot establish registration or identity."""
    if value in (None, "", "N/A"):
        return "missing"
    if re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", value):
        if int("".join(str(int(c, 36)) for c in value)) % 97 == 1:
            return "checksum_ok"
    return "invalid"


def audit_fund(xml, matches, excluded):
    nodes = ET.fromstring(xml).findall(".//{*}invstOrSec")
    rows = {}
    for index, node in enumerate(nodes, 1):
        if node.findtext("{*}assetCat") != "EC":
            continue
        identifier = node.find("{*}identifiers/{*}isin")
        code = identifier.get("value") if identifier is not None else None
        require(code in matches and code not in rows and matches[code]["filing_row"] == index,
                "unmatched or duplicate EC row")
        weight = Decimal(node.findtext("{*}pctVal"))
        require(weight == Decimal(matches[code]["filed_weight"]), "different filing weight")
        lei = node.findtext("{*}lei")
        rows[code] = dict(row=index, nav_pct=weight, lei=lei, status=lei_status(lei),
                          issuer_category=node.findtext("{*}issuerCat"),
                          other_ids=[x.get("otherDesc") for x in node.findall("{*}identifiers/{*}other")])
    require(rows.keys() == matches.keys() and {r["row"] for r in excluded} ==
            set(range(1, len(nodes) + 1)) - {r["row"] for r in rows.values()}, "population drift")

    counts = {}
    for status in ("missing", "invalid", "checksum_ok"):
        group = [r for r in rows.values() if r["status"] == status]
        counts[status] = dict(rows=len(group), nav_pct=sum(r["nav_pct"] for r in group))
    return dict(rows=rows, excluded=excluded, by_status=counts,
                issuer_categories=dict(Counter(r["issuer_category"] for r in rows.values())),
                other_id_types=dict(Counter(k for r in rows.values() for k in r["other_ids"])),
                distinct_valid_strings=len({r["lei"] for r in rows.values() if r["status"] == "checksum_ok"}),
                verified_sector_rows=0, unresolved=len(rows), classified_nav_pct=0,
                unclassified_direct_nav_pct=sum(r["nav_pct"] for r in rows.values()),
                nav_supported=False, sector_lower=None, sector_upper=None, sector_test="unknown")


def compare(funds, right):
    """Keep every fund observation. Never fill another row from a matching ISIN or LEI."""
    observations = defaultdict(dict)
    by_lei = defaultdict(set)
    for symbol, fund in funds.items():
        for isin, row in fund["rows"].items():
            observations[isin][symbol] = row["status"]
            if row["status"] == "checksum_ok":
                by_lei[row["lei"]].add(isin)
    groups = defaultdict(list)
    for isin, statuses in sorted(observations.items()):
        keys = {funds[s]["rows"][isin]["lei"] for s, status in statuses.items() if status == "checksum_ok"}
        if isin == right:
            reason = "disputed_right"
        elif len(keys) > 1:
            reason = "conflict"
        elif "invalid" in statuses.values():
            reason = "invalid"
        elif not keys:
            reason = "missing_all"
        elif "missing" in statuses.values():
            reason = "partial"
        else:
            reason = "shared_agreement" if len(statuses) > 1 else "single_fund"
        groups[reason].append(isin)
    return dict(distinct_isins=len(observations), unresolved=len(observations), groups=dict(groups),
                distinct_valid_strings=len(by_lei),
                multiple_isins={k: sorted(v) for k, v in by_lei.items() if len(v) > 1})


def replay(runs, sources):
    for name, expected in nport_overlap.pinned(sources / "manifest.json", SOURCES).items():
        require(digest((sources / name).read_bytes()) == expected, "changed source " + name)
    files = re.findall(r">isin-lei-(\d{8})T\d{6}\.zip<", (sources / "1.html").read_text(encoding="utf-8"))

    # #97 recursively verifies #95, #93, #78 and the original #77/#76 reports.
    prior = runs / "ive-97-20261224"
    statement = ive_statements.replay(prior)
    raw = (json.dumps(statement, indent=2, sort_keys=True, default=str) + "\n").encode()
    require(digest(raw) == STATEMENTS and raw == (prior / "diagnostic.json").read_bytes(),
            "statement diagnostic drift")
    pair = nport_overlap.pinned(runs / "feasibility-93-20261224/report.json", PAIRED)
    sectors = nport_overlap.pinned(runs / "nport-77-sectors-20261223/report.json", aligned_holdings.SECTORS)
    funds = {}
    for symbol, fund in pair["funds"].items():
        xml = (runs / "aligned-78-20261224/cache" / (symbol.lower() + ".raw")).read_bytes()
        baseline = sectors["funds"][symbol]
        result = audit_fund(xml, fund["matches"], baseline["excluded_rows"])
        require(result["unclassified_direct_nav_pct"] == Decimal(baseline["unclassified_direct_nav_pct"]),
                "direct weight drift")
        funds[symbol] = dict(**result, history=fund["original"]["filing"],
                             unmatched_export=fund["unmatched_issuer"], other_export=fund["other_issuer_rows"])
    conflict = statement["identifiers"]
    union = compare(funds, conflict["conflict_isin"])
    require(union["distinct_isins"] == sectors["distinct_equity_isins"], "distinct population drift")
    return dict(scope=pair["scope"], observation_date=pair["observation_date"],
                comparison_date=pair["comparison_date"], historical_version_verified=None,
                strict_backtest_usable=False, strict_handoff=False, sources_sha256=SOURCES,
                source_review="docs/sector-feasibility-2026-12-25.md", listed_file_dates=files,
                funds=funds, union=union, instrument_conflict=conflict, filing_only=pair["filing_only"],
                taxonomy=None, version=None, effective_date=None, verified_sector_links=0,
                sector_cap_bps=4000, sector_compatible=False, decision="stop")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = replay(args.runs, args.sources)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")


if __name__ == "__main__":
    main()
