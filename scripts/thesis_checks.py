"""Validate investor-defined conditions and compare sourced observations offline."""

from datetime import datetime, timedelta
import operator

from .build_portfolio import validate_fields
from .portfolio_diagnostics import amount, text
from .screen_etfs import observation_date


OPERATORS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}


def dated(row, through):
    observed = observation_date(row.get("as_of"))
    try:
        stamp = datetime.fromisoformat(row.get("collected_at_utc"))
    except (TypeError, ValueError):
        return False
    return (stamp.utcoffset() == timedelta(0) and observed is not None
            and observed <= stamp.date() <= through)


def validate_notes(notes, day):
    if not isinstance(notes, list):
        raise ValueError("Supply an array of evidence notes")
    for note in notes:
        validate_fields(note, "stance source as_of collected_at_utc note", "evidence")
        if (not text(note.get("source")) or not text(note.get("note"))
                or note.get("stance") not in ("for", "against") or not dated(note, day)):
            raise ValueError("Expected dated evidence for or against, collected in UTC by the effective date")


def validate_rules(rules, day):
    if not isinstance(rules, dict) or not rules:
        raise ValueError("Define at least one measurable or manual trigger")
    for name, rule in rules.items():
        manual = rule.get("kind") == "manual"
        fields = "check" if manual else "metric source operator threshold window_days max_age_days"
        validate_fields(rule, "kind review_on " + fields, "trigger")
        if not text(name) or ("review_on" in rule and
                              (not observation_date(rule["review_on"]) or rule["review_on"] < day.isoformat())):
            raise ValueError("Expected a trigger ID and optional review date from the effective date onward")
        if manual:
            if not text(rule.get("check")):
                raise ValueError("Describe the manual check")
            continue
        window, age = rule.get("window_days"), rule.get("max_age_days", 0)
        if (rule.get("kind") != "numeric" or not text(rule.get("metric")) or not text(rule.get("source"))
                or rule.get("operator") not in OPERATORS or amount(rule.get("threshold"), name, signed=True) is None
                or type(window) is not int or window < 1 or type(age) is not int or age < 0):
            raise ValueError(f"{name} needs a metric, source, comparison, threshold and valid observation window")


def measure(rule, samples, day):
    """A breach must persist for the entire consecutive calendar-day window."""
    if samples is None or samples == []:
        return None, "missing observations"
    if not isinstance(samples, list):
        raise ValueError("Expected an array of observations per trigger")
    for sample in samples:
        validate_fields(sample, "source metric as_of collected_at_utc value error", "observation")
    values = {}
    for sample in samples:
        if sample.get("error") is not None:
            return None, f"source error: {sample['error']}"
        if (sample.get("source"), sample.get("metric")) != (rule["source"], rule["metric"]):
            return None, "wrong source or metric"
        if not dated(sample, day):
            return None, "missing, invalid or future observation or collection date"
        observed = observation_date(sample["as_of"])
        if observed in values:
            return None, "ambiguous duplicate observation date"
        try:
            value = amount(sample.get("value"), rule["metric"], signed=True)
        except ValueError:
            value = None
        if value is None:
            return None, "missing or invalid measurement"
        values[observed] = value
    if (day - max(values)).days > rule.get("max_age_days", 0):
        return None, "stale observations"
    if len(values) != rule["window_days"] or (max(values) - min(values)).days != len(values) - 1:
        return None, "expected exactly one observation per consecutive day in the window"
    threshold = amount(rule["threshold"], "threshold", signed=True)
    breached = all(OPERATORS[rule["operator"]](value, threshold) for value in values.values())
    return breached, None


def review_due(rule, as_of):
    return rule["review_on"] <= as_of if "review_on" in rule else rule["kind"] == "manual"


def assess(thesis, data, previous):
    day = observation_date(data["as_of"])
    validate_notes(data.get("evidence", []), day)
    rules, observations = thesis["triggers"], data["observations"]
    numeric = {name for name, rule in rules.items() if rule["kind"] == "numeric"}
    if not isinstance(observations, dict) or observations.keys() - numeric:
        raise ValueError("Only supply observations for defined numeric trigger IDs")
    prior = previous["result"]["checks"] if previous else {}
    checks = {}
    for name, rule in rules.items():
        last = prior.get(name)
        comparable = last is not None and last["rule"] == rule
        breached = gap = None
        if rule["kind"] == "manual":
            status = "manual"
        else:
            breached, gap = measure(rule, observations.get(name), day)
            if gap:
                status = "unassessed"
            elif breached:
                status = "still fired" if comparable and last["breached"] else "fired"
            else:
                status = "cleared" if comparable and last["breached"] else "not met"
        checks[name] = dict(rule=rule, status=status, breached=breached, gap=gap,
                            review_due=review_due(rule, data["as_of"]),
                            previous_status=last["status"] if last else None,
                            previous_rule=last["rule"] if last and not comparable else None,
                            definition="unchanged" if comparable else "revised" if last else "new")
    return dict(checks=checks, removed=sorted(prior.keys() - checks.keys()),
                previous_as_of=previous["input"]["as_of"] if previous else None,
                previous_version=previous["input"]["version"] if previous else None,
                previous_observations=previous["input"]["observations"] if previous else None,
                previous_evidence=previous["input"].get("evidence", []) if previous else None,
                review_required=any(c["breached"] or c["review_due"] for c in checks.values()),
                incomplete=any(c["gap"] for c in checks.values()))
