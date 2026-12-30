"""Save and reassess investment theses for confirmed holdings in a private review ledger."""

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

from .build_portfolio import validate_fields
from .diagnostic_evidence import CACHE_ERRORS
from .investment_policy import read_json, unique_fields
from .portfolio_diagnostics import amount, text
from .portfolio_review import encode
from .recommendations import load_reviews
from .screen_etfs import observation_date
from .thesis_checks import assess, validate_notes, validate_rules


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def confirm_position(reviews, data):
    """Match a single held row, never a proposed buy or a ticker alone."""
    review = reviews.get(data["review"])
    if not review:
        raise ValueError("Unknown tracked review ID")
    proof, identity = review["evidence"], data["position"]
    snapshot = proof["snapshot"]
    rows = snapshot["positions"]
    matches = [i for i, row in enumerate(rows) if row["symbol"] == identity["symbol"]]
    if (proof["comparison"] is None or snapshot["as_of"] != proof["as_of"]
            or proof["as_of"] > data["effective_from"] or snapshot["gaps"] or len(matches) != 1):
        raise ValueError("Need a single confirmed holding in a reconciled review by the effective date")
    index = matches[0]
    row, decision = rows[index], review["decisions"][index]
    expected = dict(account=snapshot["account"], currency=snapshot["currency"], symbol=row["symbol"],
                    market=row["market"], venue=row["venue"])
    if (identity != expected or not all(map(text, expected.values())) or decision["symbol"] != row["symbol"]
            or not amount(row["value"], "value") or amount(row["quantity"], "quantity") == 0):
        raise ValueError("Expected the exact account, currency and listing of a positive holding")
    return dict(review_as_of=proof["as_of"], recorded_at_utc=review["recorded_at_utc"],
                row=decision["row"], reassess_when=decision["reassess_when"],
                counterargument=decision["counterargument"], gaps=proof["gaps"])


def version(reviews, data, previous):
    validate_fields(data, "position review effective_from role horizon rationale evidence invalidation triggers",
                    "thesis")
    day = observation_date(data["effective_from"])
    if not all(text(data.get(k)) for k in ("role", "horizon", "rationale", "invalidation")):
        raise ValueError("Supply role, horizon, rationale and invalidation conditions")
    validate_notes(data["evidence"], day)
    if not any(note["stance"] == "for" for note in data["evidence"]):
        raise ValueError("Supply supporting evidence for the thesis")
    validate_rules(data["triggers"], day)
    return dict(version=digest(data), review=confirm_position(reviews, data),
                supersedes=previous["result"]["version"] if previous else None)


def entry(reviews, state, kind, data, recorded):
    prior = state.get("assessment")
    current = state.get("version")
    if kind == "version":
        result = version(reviews, data, current)
    else:
        validate_fields(data, "position version as_of observations evidence", "assessment")
        if not current or current["result"]["version"] != data["version"]:
            raise ValueError("Supply the thesis version effective on the assessment date for this position")
        result = assess(current["input"], data, prior)
        result["previous_digest"] = digest(prior) if prior else None
        old = state.get("assessed_thesis")
        result["thesis_changes"] = {
            key: dict(before=old[key], after=current["input"][key])
            for key in ("role", "horizon", "rationale", "invalidation", "review", "evidence")
            if old and old[key] != current["input"][key]
        }
    return dict(schema_version=1, recorded_at_utc=recorded, input=data, result=result)


def filename(kind, data):
    day = data["effective_from" if kind == "version" else "as_of"]
    if not observation_date(day):
        raise ValueError("Expected a YYYY-MM-DD date")
    return day + ("-1-version.json" if kind == "version" else "-2-assessment.json")


def history(ledger, through=None):
    """Rebuild in effective order. Each position has at most one version and assessment per day."""
    if through is not None and not observation_date(through):
        raise ValueError("Invalid replay date")
    reviews = load_reviews(ledger)
    states = {}
    for path in sorted((ledger / "theses").glob("*/*.json")):
        if through and path.name[:10] > through:
            continue
        saved = read_json(path)
        data = saved["record"]["input"]
        key = digest(data["position"])
        kind = "version" if "effective_from" in data else "assessment"
        if path.parent.name != key or path.name != filename(kind, data):
            raise ValueError("Thesis history path mismatch")
        state = states.setdefault(key, {})
        record = entry(reviews, state, kind, data, saved["record"]["recorded_at_utc"])
        if path.read_bytes() != archive(record):
            raise ValueError(f"Thesis history does not replay: {path.name}")
        state[kind] = record
        if kind == "assessment":
            state["assessed_thesis"] = state["version"]["input"]
        state["last"] = path.name
    return reviews, states


def archive(record):
    return encode(dict(sha256=digest(record), record=record)).encode()


def append(ledger, kind, path):
    data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=str, object_pairs_hook=unique_fields)
    reviews, states = history(ledger)
    key = digest(data["position"])
    state = states.get(key, {})
    name = filename(kind, data)
    if name <= state.get("last", ""):
        raise ValueError("Append in date order without replacing versions or recorded assessments")
    record = entry(reviews, state, kind, data, datetime.now(UTC).isoformat())
    raw = archive(record)
    target = ledger / "theses" / key / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)
    return record


def replay(ledger, as_of):
    _, states = history(ledger, as_of)
    reports = []
    for state in states.values():
        assessment = state.get("assessment")
        last = assessment["input"]["as_of"] if assessment else None
        reports.append(dict(thesis=state["version"], last_assessed=last,
                            assessment=assessment if last == as_of else None))
    if not reports:
        raise ValueError("No effective theses for this date")
    return reports


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert thesis save data/runs/ledger data/runs/thesis.json
  etf-expert thesis assess data/runs/ledger data/runs/observations.json
  etf-expert thesis replay data/runs/ledger --as-of 2026-12-14
Output: saved record or verified effective theses and assessments for the requested date as JSON.""")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("save", "Append a complete dated version"),
                            ("assess", "Record sourced evidence and evaluate review triggers"),
                            ("replay", "Verify history through a date and show that day's assessments")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("ledger", type=Path)
        if name == "replay":
            command.add_argument("--as-of", required=True)
        else:
            command.add_argument("input", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "replay":
            result = replay(args.ledger, args.as_of)
        else:
            result = append(args.ledger, "version" if args.command == "save" else "assessment", args.input)
    except CACHE_ERRORS as exc:
        parser.error(str(exc))
    print(encode(result), end="")
