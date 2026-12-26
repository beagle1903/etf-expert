"""Save and resolve dated personal review policies independently of research runs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from .build_portfolio import BPS, preference_limits, validate_fields
from .diversification import validate_caps
from .screen_etfs import observation_date


HISTORY = Path("data/runs/policies")
FIELDS = ("base_currency", "investment_horizon_months", "risk_tolerance", "objective",
          "cash_treatment", "targets_bps", "max_positions", "max_fund_weight_bps",
          "rebalance_threshold_bps")
# Policy prerequisites only. No portfolio evidence or recommendations are inferred here.
REQUIRES = {
    "account_values": (),
    "base_currency_valuation": ("base_currency",),
    "objective_fit": ("objective",),
    "target_drift": ("targets_bps",),
    "rebalancing": ("targets_bps", "rebalance_threshold_bps"),
    "position_count": ("max_positions",),
    "fund_weight_limit": ("cash_treatment", "max_fund_weight_bps"),
}


def bounds(name, value):
    if isinstance(value, dict):
        validate_fields(value, "min max", name)
        low, high = value.get("min"), value.get("max")
    else:
        low = high = value
    if type(low) is not int or type(high) is not int or not 0 <= low <= high <= BPS:
        raise ValueError(f"{name} needs integer basis points or a range with 0 <= min <= max <= 10000")
    return low, high


def validate_targets(rules, limits):
    cash = rules.get("cash_treatment")
    if "cash_treatment" in rules and cash not in ("include", "exclude"):
        raise ValueError("cash_treatment must be include or exclude")
    count = rules.get("max_positions")
    cap = rules.get("max_fund_weight_bps", BPS)
    if "targets_bps" not in rules:
        if cash == "exclude" and count and count * cap < BPS:
            raise ValueError("max_positions times max_fund_weight_bps cannot cover 10000 bp excluding cash")
        return
    if cash is None:
        raise ValueError("targets_bps requires explicit cash_treatment (include or exclude)")
    targets = rules["targets_bps"]
    classes = "equity bond cash" if cash == "include" else "equity bond"
    validate_fields(targets, classes, "targets_bps")
    if set(targets) != set(classes.split()):
        raise ValueError(f"cash_treatment={cash} requires targets_bps for {classes} (use explicit zeros)")
    ranges = {name: bounds(name, value) for name, value in targets.items()}
    if not sum(lo for lo, _ in ranges.values()) <= BPS <= sum(hi for _, hi in ranges.values()):
        raise ValueError("targets_bps must permit a total of 10000 bp (check weights or range endpoints)")
    if limits and ranges["equity"][1] > limits["max_equity_weight_bps"]:
        raise ValueError(f"equity target maximum {ranges['equity'][1]} bp exceeds risk/horizon cap "
                         f"{limits['max_equity_weight_bps']} bp; revise targets or preferences")
    if count is None:
        return
    # Each position belongs to one sleeve. Even when count * cap suffices,
    # rounding each sleeve up to a whole number of funds can require more slots.
    (emin, emax), (bmin, bmax) = ranges["equity"], ranges["bond"]
    cash_max = ranges.get("cash", (0, 0))[1]
    first = (emin + cap - 1) // cap
    last = min(count - (bmin + cap - 1) // cap, (emax + cap - 1) // cap)
    for equity_slots in range(first, last + 1):
        capacity = min(emax, equity_slots * cap) + min(bmax, (count - equity_slots) * cap)
        if capacity + cash_max >= BPS:
            return
    raise ValueError(f"targets_bps cannot fit max_positions={count} with a per-fund limit of {cap} bp")


def resolve(policy):
    """Validate a complete version. Omitted fields never inherit earlier values."""
    fields = " ".join(FIELDS)
    validate_fields(policy, "schema_version effective_from defaults " + fields, "policy")
    if type(policy.get("schema_version")) is not int or policy["schema_version"] != 1:
        raise ValueError("policy requires schema_version 1")
    if not observation_date(policy.get("effective_from")):
        raise ValueError("effective_from must be YYYY-MM-DD")
    defaults = policy.get("defaults", {})
    validate_fields(defaults, fields, "defaults")
    overlap = defaults.keys() & policy.keys()
    if overlap:
        raise ValueError(f"Specify each rule once, as user choice or default: {', '.join(sorted(overlap))}")
    rules = {key: policy[key] for key in FIELDS if key in policy} | defaults
    currency = rules.get("base_currency")
    if "base_currency" in rules and not (isinstance(currency, str) and re.fullmatch("[A-Z]{3}", currency)):
        raise ValueError("base_currency must be a three-letter uppercase currency code")
    if "objective" in rules and rules["objective"] not in ("growth", "income", "growth_and_income"):
        raise ValueError("objective must be growth, income or growth_and_income")
    count = rules.get("max_positions")
    if "max_positions" in rules and (type(count) is not int or count < 1):
        raise ValueError("max_positions must be a positive integer")
    threshold = rules.get("rebalance_threshold_bps")
    if "rebalance_threshold_bps" in rules and (type(threshold) is not int or not 1 <= threshold <= BPS):
        raise ValueError("rebalance_threshold_bps must be an integer from 1 to 10000")
    validate_caps(rules)
    limits = preference_limits(rules)
    validate_targets(rules, limits)
    return describe(rules, defaults, limits, policy["schema_version"])


def describe(rules, defaults, limits, schema):
    return {
        "schema_version": schema,
        "rules": {key: {"value": rules.get(key),
                        "source": "default" if key in defaults else "user" if key in rules else "unknown"}
                  for key in FIELDS},
        "preference_limits": limits,
        "missing_for": {check: [key for key in keys if key not in rules] for check, keys in REQUIRES.items()},
    }


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)


def version_id(policy):
    digest = sha256(json.dumps(policy, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return f"{policy['effective_from']}-{digest}"


def history_dates(folder):
    if not folder.exists():
        return []
    dates = []
    for path in folder.iterdir():
        if path.suffix != ".json" or not observation_date(path.stem):
            raise ValueError(f"Use a dedicated policy history directory. Unexpected entry: {path.name}")
        dates.append(path.stem)
    return dates


def save_policy(folder, policy):
    effective = resolve(policy)
    date = policy["effective_from"]
    version = version_id(policy)
    path = folder / f"{date}.json"
    history_dates(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as output:
            json.dump({"version": version, "policy": policy}, output, indent=2, sort_keys=True)
    except FileExistsError:
        raise ValueError(f"Policy already exists for {date}. Choose a new effective_from date") from None
    return dict(as_of=date, effective_from=date, version=version, source=str(path), **effective)


def policy_as_of(folder, as_of, version=None):
    """Select by effective date, or explicitly replay the version recorded by a review."""
    if not observation_date(as_of):
        raise ValueError("as_of must be YYYY-MM-DD")
    if version == "none":
        date = None
    elif version is not None:
        date = version[:10]
        if not observation_date(date) or date > as_of:
            raise ValueError("Expected a saved policy version effective on or before as_of")
    else:
        date = max((day for day in history_dates(folder) if day <= as_of), default=None)
    if date is None:
        return dict(as_of=as_of, effective_from=None, version="none", source=None,
                    **describe({}, {}, None, None))
    path = folder / f"{date}.json"
    saved = read_json(path)
    validate_fields(saved, "version policy", "saved policy")
    policy = saved.get("policy")
    effective = resolve(policy)
    actual = version_id(policy)
    if policy["effective_from"] != date or actual != saved.get("version") or version not in (None, actual):
        raise ValueError(f"Policy date or version mismatch in {path}")
    return dict(as_of=as_of, effective_from=date, version=actual, source=str(path), **effective)


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  etf-expert policy save data/runs/my-policy.json
  etf-expert policy show --as-of 2026-03-31
Output: JSON with the effective date, version, sources and missing preferences.""",
    )
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("save", help="Validate and save a new dated JSON policy")
    save.add_argument("input", type=Path)
    show = commands.add_parser("show", help="Print the effective rules, sources and missing preferences")
    show.add_argument("--as-of", required=True, help="Review date YYYY-MM-DD")
    show.add_argument("--version", help="Replay a recorded version ID, including 'none'")
    for command in (save, show):
        command.add_argument("--history", type=Path, default=HISTORY, help=f"Policy directory (default {HISTORY})")
    args = parser.parse_args(argv)
    try:
        if args.action == "save":
            report = save_policy(args.history, read_json(args.input))
        else:
            report = policy_as_of(args.history, args.as_of, args.version)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
