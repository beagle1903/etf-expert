"""Diagnose a single account snapshot offline, independently of portfolio construction."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from .build_portfolio import validate_fields
from .diagnostic_evidence import look_through, revalue
from .diagnostic_markdown import markdown
from .investment_policy import HISTORY, bounds, policy_as_of, unique_fields
from .screen_etfs import observation_date


def amount(value, name, *, signed=False):
    if value is None:
        return None
    if not re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,10})?", str(value)):
        raise ValueError(f"Invalid decimal for {name}")
    number = Decimal(value)
    if not signed and number < 0:
        raise ValueError(f"Negative {name} is unsupported")
    return number


def text(value):
    return isinstance(value, str) and bool(value.strip())


def position(row, day):
    validate_fields(row, "symbol market venue value reported_gain_loss reported_gain_pct quantity "
                    "quantity_basis_date classification", "position")
    if not text(row.get("symbol")):
        raise ValueError("Each position needs a symbol")
    for key in ("market", "venue"):
        if row.get(key) is not None and not text(row[key]):
            raise ValueError(f"Invalid {key}")
    basis = row.get("quantity_basis_date")
    if basis is not None and not observation_date(basis):
        raise ValueError("Invalid quantity_basis_date")
    evidence = row.get("classification")
    kind, reason = "unknown", "no documented classification"
    if evidence is not None:
        validate_fields(evidence, "asset_class mandate source as_of", "classification")
        if evidence.get("mandate") is not None and not text(evidence["mandate"]):
            raise ValueError("Expected a mandate label")
        observed = observation_date(evidence.get("as_of"))
        if not text(evidence.get("source")) or not observed or not day or observed > day:
            reason = "needs a source and observation date on or before the snapshot"
        elif evidence.get("asset_class") not in ("equity", "bond"):
            reason = "unsupported or missing asset class"
        else:
            kind, reason = evidence["asset_class"], None
    return dict(symbol=row["symbol"].strip().upper(), market=row.get("market"), venue=row.get("venue"),
                value=amount(row.get("value"), "value"), quantity=amount(row.get("quantity"), "quantity"),
                quantity_basis_date=basis, classification=evidence, asset_class=kind, class_reason=reason,
                reported_gain_loss=amount(row.get("reported_gain_loss"), "reported_gain_loss", signed=True),
                reported_gain_pct=amount(row.get("reported_gain_pct"), "reported_gain_pct", signed=True))


def snapshot(data, as_of):
    """Read one normalized account section. No inference from rounded prices or residuals."""
    validate_fields(data, "schema_version account currency as_of account_total invested_total cash positions",
                    "account")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Expected account schema_version 1")
    day = observation_date(data.get("as_of"))
    if data.get("as_of") is not None and (not day or day > observation_date(as_of)):
        raise ValueError("Invalid or future snapshot date")
    if not text(data.get("account")) or not re.fullmatch("[A-Z]{3}", str(data.get("currency"))):
        raise ValueError("Expected account name and three-letter currency")
    total = amount(data.get("account_total"), "account_total")
    if not total or not isinstance(data.get("positions"), list):
        raise ValueError("Expected positive account_total and a positions array")
    cash = amount(data.get("cash"), "cash")
    invested = amount(data.get("invested_total"), "invested_total")
    invested_source = "reported" if invested is not None else None
    if invested is None and cash is not None:
        invested = total - cash
        invested_source = "account total less cash"
    rows = [position(row, day) for row in data["positions"]]
    counts = Counter(row["symbol"] for row in rows)
    known = sum((r["value"] for r in rows if r["value"] is not None), Decimal(0))
    residual = total - known - (cash if cash is not None else 0)
    gaps = []
    if not day:
        gaps.append("unknown snapshot date")
    duplicates = [symbol for symbol, n in counts.items() if n > 1]
    if duplicates:
        gaps.append("duplicate symbols")
    if any(row["value"] is None for row in rows):
        gaps.append("missing position values")
    if invested is None:
        gaps.append("unknown invested total and cash")
    elif invested != known:
        gaps.append("positions do not reconcile to invested value")
    if (cash is not None and residual != 0) or (invested is not None and invested > total) or residual < 0:
        gaps.append("account total does not reconcile")
    for row in rows:
        row["weight_pct"] = percent(row["value"], total)
    return dict(account=data["account"], currency=data["currency"], as_of=data.get("as_of"),
                account_total=total, cash=cash, invested_total=invested, known_positions_value=known,
                invested_source=invested_source, unreconciled=residual, gaps=gaps,
                duplicate_symbols=duplicates, positions=rows)


def percent(value, denominator):
    return value * 100 / denominator if value is not None and denominator and denominator > 0 else None


def limit(value, cap, reason=None):
    if cap is None:
        return dict(status="unknown", reason="no limit specified")
    if reason or value is None:
        return dict(status="unknown", cap=cap, reason=reason or "missing value")
    return dict(status="breach" if value > cap else "within", cap=cap)


def allocation(account, rules, denominator, reason):
    rows = account["positions"]
    targets = rules["targets_bps"] or {}
    threshold = rules["rebalance_threshold_bps"]
    unknown = any(r["asset_class"] == "unknown" and r["value"] for r in rows)
    classes = {}
    for kind in ("equity", "bond", "unknown", "cash"):
        values = [r["value"] for r in rows if r["asset_class"] == kind]
        value = sum((v for v in values if v is not None), Decimal(0))
        if kind == "cash":
            value = account["cash"]
        excluded = kind == "cash" and rules["cash_treatment"] == "exclude"
        weight = None if excluded else percent(value, denominator)
        entry = classes[kind] = dict(value=value, weight_pct=percent(value, account["account_total"]),
                                     policy_weight_pct=weight, deviation_pp=None, review_threshold_reached=None)
        if kind not in targets:
            entry["reason"] = "no target"
        elif reason:
            entry["reason"] = reason
        elif kind != "cash" and unknown:
            entry["reason"] = "unclassified exposure prevents exact drift"
        else:
            low, high = bounds(kind, targets[kind])
            actual = weight * 100
            drift = actual - min(max(actual, low), high)
            entry["deviation_pp"] = drift / 100
            if threshold is not None:
                entry["review_threshold_reached"] = abs(drift) >= threshold
            else:
                entry["reason"] = "no rebalancing threshold"
    return classes


def compare(account, policy):
    rows = account["positions"]
    rules = {k: entry["value"] for k, entry in policy["rules"].items()}
    treatment = rules["cash_treatment"]
    denominator = {"include": account["account_total"], "exclude": account["invested_total"]}.get(treatment)
    gaps = list(account["gaps"])
    # A partial list can demonstrate a breach, but cannot establish compliance.
    count_cap = rules["max_positions"]
    over = count_cap and len({row["symbol"] for row in rows}) > count_cap
    count = limit(len(rows), count_cap, None if over else ", ".join(gaps))
    if not treatment:
        gaps.append("no cash treatment")
    elif not denominator or denominator < 0:
        gaps.append("no positive policy denominator")
    # A per-fund weight only needs that position and a trustworthy denominator.
    for row in rows:
        weight = row["policy_weight_pct"] = percent(row["value"], denominator)
        reason = None
        if row["symbol"] in account["duplicate_symbols"]:
            reason = "duplicate symbol"
        elif not treatment or not denominator or denominator < 0:
            reason = "missing policy denominator"
        elif (denominator > account["account_total"] or account["known_positions_value"] > denominator
              or account["unreconciled"] < 0):
            reason = "inconsistent denominator"
        elif (treatment == "exclude" and account["cash"] is not None
              and denominator + account["cash"] != account["account_total"]):
            reason = "inconsistent invested total"
        row["fund_limit_bps"] = limit(weight * 100 if weight is not None else None,
                                      rules["max_fund_weight_bps"], reason)
    if treatment == "include" and account["cash"] is None:
        gaps.append("cash unknown")
    reason = ", ".join(gaps)
    classes = allocation(account, rules, denominator, reason)
    limits = policy["preference_limits"] or {}
    equity = classes["equity"]["policy_weight_pct"]
    cap = limits.get("max_equity_weight_bps")
    if not reason and classes["unknown"]["value"] and cap is not None and equity * 100 <= cap:
        reason = "unclassified exposure prevents confirming compliance"
    equity_check = limit(equity * 100 if equity is not None else None, cap, reason)
    bonds = {key: limit(None, limits[key], "requires separate bond risk evidence")
             for key in ("max_duration_years", "max_below_ig_pct") if limits.get(key) is not None}
    ranked = sorted((r for r in rows if r["value"] is not None), key=lambda r: -r["value"])
    return dict(cash_treatment=treatment, denominator=denominator, position_count=len(rows),
                position_limit=count, equity_limit_bps=equity_check, bond_limits=bonds, classes=classes,
                largest_positions=[r["symbol"] for r in ranked[:3]])


def diagnose(path, as_of, history=HISTORY, version=None, prices=None, holdings_run=None):
    policy = policy_as_of(history, as_of, version)
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), parse_float=str, object_pairs_hook=unique_fields)
    account = snapshot(data, as_of)
    return dict(schema_version=1, as_of=as_of, source=str(path), snapshot_sha256=sha256(raw).hexdigest(),
                snapshot=account, policy=policy, comparison=compare(account, policy),
                holdings=look_through(account, holdings_run), revaluation=revalue(account, as_of, prices))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert diagnose account.json --as-of 2026-12-11 --output data/runs/review-1
Output: diagnostics.json and diagnostics.md in a new directory.""")
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--as-of", required=True, help="Policy and review date YYYY-MM-DD")
    parser.add_argument("--history", type=Path, default=HISTORY)
    parser.add_argument("--version", help="Replay a saved policy version, including none")
    parser.add_argument("--prices", type=Path, help="Saved daily-prices run")
    parser.add_argument("--holdings-run", type=Path, help="Saved issuer holdings cohort")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = diagnose(args.snapshot, args.as_of, args.history, args.version, args.prices, args.holdings_run)
        encoded = json.dumps(report, indent=2, default=str, allow_nan=False)
        summary = markdown(report)
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "diagnostics.json").write_text(encoded + "\n", encoding="utf-8")
        (args.output / "diagnostics.md").write_text(summary, encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(args.output / "diagnostics.md")
