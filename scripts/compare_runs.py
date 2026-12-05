"""Compare saved snapshots and allocation decisions without rerunning research."""
import argparse
import json
from itertools import zip_longest
from pathlib import Path

MISSING = object()


def show(value):
    if value is MISSING:
        return "<missing>"
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def changes(left, right, path):
    # Expand added/removed objects so individual fields remain readable.
    if left is MISSING and isinstance(right, dict) and right:
        left = {}
    if right is MISSING and isinstance(left, dict) and left:
        right = {}
    if left is MISSING and isinstance(right, list) and right:
        left = []
    if right is MISSING and isinstance(left, list) and left:
        right = []
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            yield from changes(left.get(key, MISSING), right.get(key, MISSING), f"{path}.{key}")
    elif isinstance(left, list) and isinstance(right, list):
        for i, (a, b) in enumerate(zip_longest(left, right, fillvalue=MISSING)):
            yield from changes(a, b, f"{path}[{i}]")
    elif show(left) != show(right):
        yield f"    {path}: {show(left)} -> {show(right)}"


def index(rows, snapshot=False):
    result = {}
    for row in rows:
        listing = row["listing"] if snapshot else row
        key = listing["market"], listing.get("venue") or "", listing["symbol"]
        if key in result:
            raise ValueError(f"Duplicate market/venue/symbol key {key}")
        result[key] = row
    return result


def load_run(snapshot, report, profile):
    if not profile.get("as_of"):
        raise ValueError("Missing profile comparison date")
    if show(report["profile"]) != show(profile):
        raise ValueError("Supplied profile differs from saved allocation profile")
    records = index(snapshot["records"], snapshot=True)
    decisions = index(report["candidates"])
    positions = index(report["positions"])
    if decisions.keys() != records.keys():
        raise ValueError("Snapshot and candidate listing keys differ")
    if positions.keys() != {k for k, row in decisions.items() if row["selected"]}:
        raise ValueError("Selected candidates and positions disagree")
    listings = {}
    for key, row in decisions.items():
        listings[key] = {"snapshot": records[key], "decision": row}
        if key in positions:
            listings[key]["position"] = positions[key]
    summary = {k: v for k, v in report.items() if k not in ("profile", "positions", "candidates")}
    metadata = {k: v for k, v in snapshot.items() if k != "records"}
    return profile, listings, summary, metadata


def compare(before, after):
    old, left, first, meta1 = before
    new, right, last, meta2 = after
    lines = ["# Saved run comparison", "", "## Context (before -> after)", ""]
    for name, default in (("as_of", None), ("max_age_days", 180)):
        a, b = old.get(name, default), new.get(name, default)
        lines.append(f"- {name}{' CHANGED' if a != b else ''} = {a} -> {b}")
    rules = list(changes(old, new, "profile"))
    cohort = left.keys() != right.keys()
    lines.extend(["- Profile " + ("CHANGED" if rules else "unchanged"),
                  "- Cohort " + ("CHANGED" if cohort else "unchanged"), ""])
    if rules or cohort:
        lines.extend(["Profile or cohort changed. Do not attribute outcomes solely to refreshed evidence.", "", *rules, ""])
    lines.extend(["Saved decisions only. No causal attribution. Eligibility means screen_status passed.",
                  "Identity links and exposure labels are separate. Cash is in cents and weights in basis points.", ""])
    totals = list(changes(first, last, "allocation"))
    if totals:
        lines.extend(["## Allocation", "", *totals, ""])
    count = 0
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key, {}), right.get(key, {})
        delta = list(changes(a, b, "listing"))
        if not delta:
            continue
        if not count:
            lines.extend(["## Listings", ""])
        count += 1
        label = "Added" if not a else "Removed" if not b else "Changed"
        lines.extend([f"### {label} {' / '.join(part or '(unknown)' for part in key)}", ""])
        for side, item in (("Before", a), ("After", b)):
            if item:
                row = item["decision"]
                lines.append(f"    {side} | {row['screen_status']} | {row['selection']} | reasons {show(row['reasons'])}")
        lines.extend([*delta, ""])
    metadata = list(changes(meta1, meta2, "snapshot"))
    if metadata:
        lines.extend(["## Run metadata and collection attempts", "", *metadata, ""])
    if not (count or totals or rules or metadata):
        lines.append("No changes.")
    return "\n".join(lines) + "\n"


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__,
        epilog="Output is a new Markdown file. Example: etf-expert compare --before a.json ar.json ap.json "
               "--after b.json br.json bp.json --output changes.md")
    for side in ("before", "after"):
        parser.add_argument("--" + side, required=True, nargs=3, type=Path,
                            metavar=("SNAPSHOT", "REPORT", "PROFILE"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        runs = [load_run(*(json.loads(p.read_text(encoding="utf-8-sig")) for p in paths))
                for paths in (args.before, args.after)]
        report = compare(*runs)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(report)
    except (AttributeError, KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(f"Cannot compare runs: {exc}")
