"""Diagnose saved evidence and prepare an explicitly reviewed, targeted refresh."""

import argparse
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path

if __package__:
    from .prepare_snapshot import listing_key, prepare_snapshot
    from .screen_etfs import (
        FEE_METRICS, Filters, assess, bond_evidence, conflict, date_problem,
        fee_evidence, observation_date, share_class,
    )
else:
    from prepare_snapshot import listing_key, prepare_snapshot
    from screen_etfs import (
        FEE_METRICS, Filters, assess, bond_evidence, conflict, date_problem,
        fee_evidence, observation_date, share_class,
    )


def fingerprint(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def dated(value, filters):
    observed = observation_date(value)
    problem = date_problem(value, filters)
    state = ("undated" if observed is None else "future" if observed > filters.as_of
             else "stale" if problem else "fresh")
    return {"as_of": value, "state": state, "problem": problem}


def field_result(problem=None, observations=(), *, missing=False, conflicting=False):
    issues = []
    if missing:
        issues.append("missing")
    if conflicting or (problem and "conflict" in problem):
        issues.append("conflicting")
    states = {item["state"] for item in observations}
    if problem:
        if "undated" in states:
            issues.append("undated")
        if "stale" in states:
            issues.append("stale")
        if "future" in states and not states & {"fresh", "stale"}:
            issues.append("future_only")
        if not issues:
            issues.append("invalid_or_unsourced")
    return {
        "usable": problem is None, "issues": issues, "problem": problem,
        "future_alongside_usable_history": problem is None and "future" in states,
        "observations": list(observations),
    }


def diagnose(record, filters):
    """Use comparison decisions; observation annotations never change their policy."""
    result = assess(record, filters)
    fields = {}
    basics = {
        "identifier": (share_class(record) is not None, record.get("identifier")),
        "trading_currency": (not any(r.startswith("trading currency") for r in result["reasons"]),
                             record.get("trading_currency")),
        "exposure": (not any(r.startswith("issuer exposure") for r in result["reasons"]),
                     record.get("exposure")),
        "strategy": (record["listing"].get("strategy") in ("equity", "bond"), record["listing"].get("strategy")),
        "venue": (bool(record["listing"].get("venue")), record["listing"].get("venue")),
    }
    for name, (usable, value) in basics.items():
        fields[name] = field_result(None if usable else "missing, invalid or unsourced evidence",
                                    missing=not value, conflicting=conflict(record, name))
        # These fields have no observation-age gate in the comparison rules.
        fields[name]["date_policy"] = "not age-gated by comparison rules"
    fees = record.get("annual_fees") or []
    metrics = list(dict.fromkeys(claim.get("metric") for claim in fees))
    if not metrics:
        fields["annual_fees"] = field_result("no annual fee claims", missing=True)
    for metric in metrics:
        claims = [claim for claim in fees if claim.get("metric") == metric]
        _, problem = fee_evidence(record, metric, filters) if metric in FEE_METRICS else (None, "unsupported fee metric")
        fields[f"annual_fees.{metric}"] = field_result(
            problem, [dated(claim.get("as_of"), filters) for claim in claims],
            conflicting=conflict(record, "fee") or conflict(record, metric),
        )
    if record["listing"].get("strategy") == "bond":
        risk = record.get("bond_risk") or {}
        _, _, duration, credit = bond_evidence(record, filters)
        for name, problem, value in (
            ("duration", duration, risk.get("duration_years")),
            ("credit", credit, risk.get("credit_weights_percent")),
        ):
            fields[name] = field_result(problem, [dated(risk.get(f"{name}_as_of"), filters)],
                                        missing=value is None or value == {}, conflicting=conflict(record, name))
    if hedge := record.get("currency_hedge"):
        # Reuse assess's optional hedge rule rather than introducing a new requirement.
        target = hedge.get("target")
        hedge_check = assess(record, Filters(filters.as_of, filters.max_age_days, hedged_to=target or "unhedged"))
        problems = [r for r in hedge_check["reasons"] if r.startswith("bond hedge target")]
        if record["listing"].get("strategy") == "bond":
            fields["currency_hedge"] = field_result(
                problems[0] if problems else None, [dated(hedge.get("as_of"), filters)],
                missing=not target, conflicting=conflict(record, "currency_hedge"),
            )
    for name in record.get("conflicts") or []:
        if name not in fields and f"annual_fees.{name}" not in fields:
            fields[name] = field_result("reviewer flagged conflict", conflicting=True)
    return {"listing": deepcopy(record["listing"]), "comparison_ready": result["comparison_ready"],
            "comparison_reasons": result["reasons"], "fields": fields,
            "disposition": "review_required" if any(f["issues"] for f in fields.values()) else "no_refresh_required"}


def make_refresh(snapshot, filters):
    records = snapshot["records"]
    keys = [listing_key(r["listing"]) for r in records]
    if len(set(keys)) != len(keys):
        raise ValueError("Snapshot contains duplicate listing keys")
    rows = [diagnose(record, filters) for record in records]
    affected = [record for record, row in zip(records, rows, strict=True) if row["disposition"] == "review_required"]
    context = {"snapshot_sha256": fingerprint(snapshot), "as_of": filters.as_of.isoformat(),
               "max_age_days": filters.max_age_days, "full_cohort_count": len(records)}
    report = {**context, "scope": "full_cohort", "affected_listing_count": len(affected), "listings": rows,
              "prior_snapshot": deepcopy(snapshot)}
    worksheet = {**context, "scope": "affected_listings_subset", "listings": [deepcopy(r["listing"]) for r in affected],
                 "rows": [{**dict(zip(("market", "venue", "symbol"), listing_key(r["listing"]), strict=True)),
                           "prior_record": deepcopy(r), "review": None, "review_note": None} for r in affected],
                 "prior_attempts": deepcopy(snapshot.get("attempts", [])), "attempts": []}
    return report, worksheet


def apply_refresh(snapshot, worksheet):
    if worksheet["scope"] != "affected_listings_subset" or worksheet["snapshot_sha256"] != fingerprint(snapshot):
        raise ValueError("Worksheet does not match this original snapshot")
    filters = Filters(date.fromisoformat(worksheet["as_of"]), worksheet["max_age_days"])
    _, expected = make_refresh(snapshot, filters)
    if worksheet["listings"] != expected["listings"]:
        raise ValueError("Worksheet subset differs from the original affected listings")
    rows = worksheet["rows"]
    if [listing_key(r) for r in rows] != [listing_key(r) for r in expected["rows"]]:
        raise ValueError("Keep every worksheet row and its original key")
    result = deepcopy(snapshot)
    updates = {}
    history = []
    for row, original in zip(rows, expected["rows"], strict=True):
        if row["prior_record"] != original["prior_record"]:
            raise ValueError("Preserve prior_record as review context")
        facts = row["review"]
        if facts is None:
            continue
        if (not isinstance(facts, dict) or not facts or "listing" in facts or "review_status" in facts
                or not isinstance(row.get("review_note"), str) or not row["review_note"].strip()):
            raise ValueError("Use a nonempty review object without listing/review_status and an explicit review_note")
        prior = row["prior_record"]
        for name in ("conflicts", "annual_fees", "conflicting_claims"):
            if any(value not in (facts.get(name) or []) for value in (prior.get(name) or [])):
                raise ValueError(f"Preserve prior {name}; refresh cannot silently resolve or delete claims")
        candidate = {"listing": prior["listing"], **facts}
        # Previously assembled records can already carry a reviewed strategy.
        if candidate.get("reviewed_strategy") == prior["listing"].get("strategy"):
            candidate.pop("reviewed_strategy", None)
        normalized = prepare_snapshot({"listings": [prior["listing"]]}, {"records": [candidate]})
        updates[listing_key(row)] = deepcopy(normalized["records"][0])
        if "reviewed_strategy" in facts:
            updates[listing_key(row)]["reviewed_strategy"] = facts["reviewed_strategy"]
        history.append({"listing": prior["listing"], "prior_record": prior, "review_note": row["review_note"]})
    result["records"] = [updates.get(listing_key(r["listing"]), r) for r in result["records"]]
    result["attempts"] = result.get("attempts", []) + deepcopy(worksheet["attempts"])
    result.setdefault("refresh_history", []).append({"snapshot_sha256": fingerprint(snapshot), "reviews": deepcopy(history)})
    result["requested_listing_count"] = len(result["records"])
    result["reviewed_listing_count"] = sum(r.get("review_status") != "missing" for r in result["records"])
    return result


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Outputs: report writes full-cohort JSON and an affected-listings subset worksheet.
Apply writes a NEW full-cohort snapshot, retaining untouched records and review history.
Examples:
  {prog} report snapshot.json --as-of 2026-12-05 --max-age-days 180 --output refresh.json --worksheet worksheet.json
  # Manually fill review and review_note; preserve prior claims and conflicts.
  {prog} apply snapshot.json worksheet.json --output refreshed-snapshot.json""".format(prog=prog or "python scripts/refresh_evidence.py"))
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="Diagnose full cohort and create a blank targeted worksheet")
    report.add_argument("snapshot", type=Path)
    report.add_argument("--as-of", required=True, type=date.fromisoformat)
    report.add_argument("--max-age-days", type=int, default=180)
    report.add_argument("--output", type=Path, required=True, help="New full-cohort report JSON")
    report.add_argument("--worksheet", type=Path, required=True, help="New affected-listings subset JSON")
    apply = commands.add_parser("apply", help="Assemble explicitly reviewed updates into the complete original cohort")
    apply.add_argument("snapshot", type=Path)
    apply.add_argument("worksheet", type=Path)
    apply.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        outputs = [args.output, args.worksheet] if args.command == "report" else [args.output]
        inputs = [args.snapshot] if args.command == "report" else [args.snapshot, args.worksheet]
        resolved = [p.resolve() for p in outputs]
        if len(set(resolved)) != len(resolved) or set(resolved) & {p.resolve() for p in inputs} or any(p.exists() for p in outputs):
            raise ValueError("Choose distinct NEW output paths, separate from inputs and existing reviews")
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
        if args.command == "report":
            if args.max_age_days < 0:
                raise ValueError("Maximum age must be nonnegative")
            documents = make_refresh(snapshot, Filters(args.as_of, args.max_age_days))
        else:
            documents = [apply_refresh(snapshot, json.loads(args.worksheet.read_text(encoding="utf-8-sig")))]
        for path, document in zip(outputs, documents, strict=True):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                json.dump(document, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            print(path)
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
