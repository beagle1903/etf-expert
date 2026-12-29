"""Prepare or validate explained decisions for one account, entirely offline."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from . import contribution, macro, regime, replacements, signals
from .build_portfolio import validate_fields
from .diagnostic_evidence import listing_quote, look_through, price_check
from .investment_policy import HISTORY, bounds, policy_as_of, read_json, unique_fields
from .portfolio_diagnostics import compare, position, snapshot, text
from .portfolio_import import diagnostic_input
from .review_markdown import markdown
from .screen_etfs import observation_date


UNKNOWN = "Insufficient Evidence"
NOTES = ("reason", "conviction_reason", "counterargument", "reassess_when")


def read_account(path, section, as_of):
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), parse_float=str, object_pairs_hook=unique_fields)
    reference = dict(path=str(path), sha256=sha256(raw).hexdigest(), section=section)
    if section is not None:
        if (not isinstance(data, dict) or data.get("schema_version") != 1
                or not isinstance(data.get("sections"), list) or not 1 <= section <= len(data["sections"])):
            raise ValueError("Select a one-based section of an imported snapshot.json")
        item = data["sections"][section - 1]
        reference.update(source=data["source"], collected_at_utc=data["collected_at_utc"],
                         input_sha256=data["input_sha256"], reconciliation=item["reconciliation"])
        normalized = item["normalized"]
        reference["unit_prices"] = [row["unit_price"] for row in normalized["positions"]]
        data = diagnostic_input(normalized)
        if item["corrections"]:
            # Keep even unreadable rows by index. Never invent a ticker or account total.
            return reference, dict(data, gaps=item["corrections"]), False
        if item["diagnostic_input"] != f"account-{section}.json":
            raise ValueError("Missing validated account section")
    account = snapshot(data, as_of)
    if section is not None:
        for row, unit in zip(account["positions"], reference["unit_prices"], strict=True):
            quantity = row["quantity"]
            if unit is not None and quantity is not None and row["value"] is not None:
                # Even displayed units rounded to cents may differ on large quantities.
                tolerance = Decimal("0.005") * (quantity + 1)
                if abs(Decimal(unit) * quantity - row["value"]) > tolerance:
                    account["gaps"].append(f"{row['symbol']}: unit price and quantity conflict with value")
    return reference, account, True


def account_gaps(account, policy, prices, check):
    gaps = list(account["gaps"])
    if account["as_of"] != policy["as_of"]:
        gaps.append("stale or undated valuation: supply a snapshot for the review date")
    rules = policy["rules"]
    if policy["version"] == "none":
        gaps.append("no effective personal policy")
    elif policy["missing_for"]["rebalancing"]:
        gaps.append("missing policy rules: " + ", ".join(policy["missing_for"]["rebalancing"]))
    if rules["base_currency"]["value"] not in (None, account["currency"]):
        gaps.append("policy and account currencies differ")
    if prices and check:
        if check.get("reason"):
            gaps.append(check["reason"])
        for row, quote in zip(account["positions"], check.get("positions", [])):
            if quote["errors"]:
                gaps.append(f"{row['symbol']}: " + ", ".join(quote["errors"]))
            elif row["value"] is not None and abs(quote["value"] - row["value"]) > Decimal("0.01"):
                check["reason"] = "reported value conflicts with saved prices"
                gaps.append(f"{row['symbol']}: market close times quantity conflicts with reported value")
    return gaps


def choices(row, candidate, comparison, rules, *, new_cash=False):
    """Limit directions by dated facts. Codex can always decline to draw a conclusion."""
    kind = row["asset_class"]
    if not row["market"] or row["class_reason"]:
        return None, row["class_reason"] or "missing listing market"
    if not candidate and (not row["value"] or row["quantity"] == 0):
        return None, "missing or zero holding value or zero quantity"
    sleeve = comparison["classes"][kind]
    drift = sleeve["deviation_pp"]
    if sleeve["review_threshold_reached"] is None:
        return None, sleeve["reason"]
    _, high = bounds(kind, rules["targets_bps"][kind])
    weight = 0 if candidate else row["policy_weight_pct"] * 100
    cap = rules["max_fund_weight_bps"]
    if not candidate and high == 0:
        return "Sell", "policy excludes this entire asset class"
    if cap and weight > cap:
        if drift < 0:
            return None, "fund cap breach conflicts with an underweight asset class"
        return "Reduce", "fund exceeds its weight limit"
    if kind == "equity" and comparison["equity_limit_bps"]["status"] == "breach":
        return (None if candidate else "Reduce"), "equity exceeds its preference limit"
    if comparison["position_limit"]["status"] == "breach":
        return None, "position count exceeds policy and does not identify which fund to exit"
    if not sleeve["review_threshold_reached"]:
        if candidate:
            return None, "no policy trigger for a new holding"
        return "Hold", "class drift is below the review threshold"
    if drift > 0:
        return (None if candidate else "Reduce"), "asset class exceeds its upper target by the threshold or more"
    if candidate and rules["max_positions"] == comparison["position_count"]:
        return None, "no free position under the policy"
    if cap and weight >= cap:
        return None, "fund already at its weight limit"
    if kind == "bond" and comparison["bond_limits"]:
        return None, "bond preference checks require additional evidence"
    cash = comparison["classes"]["cash"]["deviation_pp"]
    if new_cash and rules["cash_treatment"] == "exclude":
        return ("Buy" if candidate else "Add"), "underweight invested class with external funding"
    if cash is None or cash <= 0:
        return None, "no verified cash above the policy range to fund an increase"
    return ("Buy" if candidate else "Add"), "underweight class with cash above its policy range"


def prepare(path, as_of, history=HISTORY, version=None, section=None, prices=None, holdings_run=None,
            candidate=None, *, replacement_targets=None, macro_run=None):
    policy = policy_as_of(history, as_of, version)
    reference, account, valid = read_account(path, section, as_of)
    comparison = compare(account, policy) if valid else None
    alternatives = replacement_targets.values() if replacement_targets else ()
    holdings = look_through(account, holdings_run, alternatives) if valid else None
    check, daily = price_check(account, as_of, prices, same_session=True) if valid else ({}, None)
    gaps = account_gaps(account, policy, prices, check)
    rows = list(account["positions"])
    if candidate:
        proposed = read_json(candidate)
        validate_fields(proposed, "symbol market venue classification", "candidate")
        new = position(proposed, observation_date(account["as_of"]))
        if new["symbol"] in {row["symbol"] for row in rows}:
            raise ValueError("Candidate already held. Review the existing position instead")
        rows.append(new)
        if daily:
            check["candidate"] = listing_quote(daily, new, account["currency"])
    rules = {key: rule["value"] for key, rule in policy["rules"].items()}
    checks = []
    for index, row in enumerate(rows, 1):
        is_new = index > len(account["positions"])
        action, basis = (None, "resolve account gaps first") if gaps else choices(row, is_new, comparison, rules)
        checks.append(dict(row=index, symbol=row["symbol"], candidate=is_new, basis=basis,
                           allowed=[action, UNKNOWN] if action else [UNKNOWN]))
    evidence = dict(schema_version=1, as_of=as_of, source=reference, snapshot=account, policy=policy,
                    comparison=comparison, holdings=holdings, prices=check, gaps=gaps, checks=checks,
                    candidate=rows[-1] if candidate else None,
                    paths=dict(holdings=holdings_run, prices=prices, candidate=candidate))
    if daily and daily["as_of"] == as_of == account["as_of"] == check["session"]:
        targets = [dict(symbol=row["symbol"], venue=row["venue"], market=row["market"],
                        currency=account["currency"]) for row in rows]
        evidence["signals"] = signals.build(daily, targets)
    if macro_run:
        exposures = [(row["symbol"], row["asset_class"] if valid and account["as_of"] == as_of
                      else "unknown") for row in rows]
        evidence["paths"]["macro"] = macro_run
        evidence["regime"] = regime.build(macro.verified_replay(macro_run), as_of,
                                          evidence.get("signals"), exposures)
    if replacement_targets:
        evidence["replacement_windows"] = {
            key: replacements.window(daily, target, as_of) for key, target in replacement_targets.items()
        }
    return evidence


def encode(data):
    return json.dumps(data, indent=2, default=str, allow_nan=False, sort_keys=True) + "\n"


def worksheet(evidence):
    decisions = []
    for check in evidence["checks"]:
        decisions.append(dict(row=check["row"], symbol=check["symbol"], action=None, conviction=None,
                              **dict.fromkeys(NOTES)))
    return dict(evidence_sha256=sha256(encode(evidence).encode()).hexdigest(), priorities=None,
                decisions=decisions)


def validate(evidence, notes):
    expected = worksheet(evidence)
    validate_fields(notes, " ".join(expected), "worksheet")
    if notes.get("evidence_sha256") != expected["evidence_sha256"]:
        raise ValueError("Evidence changed. Prepare a new review")
    entries = notes.get("decisions")
    if not text(notes.get("priorities")) or not isinstance(entries, list) or len(entries) != len(expected["decisions"]):
        raise ValueError("Explain portfolio priorities and supply one decision per row")
    for entry, template, check in zip(entries, expected["decisions"], evidence["checks"], strict=True):
        validate_fields(entry, " ".join(template), "decision")
        if (set(entry) != set(template) or type(entry["row"]) is not int
                or entry["row"] != template["row"] or entry["symbol"] != template["symbol"]):
            raise ValueError(f"Expected complete decision for row {template['row']}")
        if entry["action"] not in check["allowed"]:
            raise ValueError(f"Unsupported action for row {entry['row']}: {check['basis']}")
        levels = ("low",) if entry["action"] == UNKNOWN else ("low", "medium", "high")
        if entry["conviction"] not in levels or not all(text(entry[k]) for k in NOTES):
            raise ValueError(f"Missing explanation or invalid conviction for row {entry['row']}")
    for value in [notes["priorities"], *(entry[k] for entry in entries for k in NOTES)]:
        if re.search(r"[$₺€£]|\b(?:USD|TRY|EUR|GBP|dollars?)\s*\d|\d\s*(?:USD|TRY|EUR|GBP|dollars?)\b", value, re.I):
            raise ValueError("Keep decisions directional. No monetary sizing")


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert review-portfolio account.json --as-of 2026-12-11 --output data/runs/prep
Output: evidence.json and worksheet.json, review.json and review.md with --decisions,
contribution.json and contribution.md with --contribution 500 --currency USD --prices FOLDER,
or replacements.json and replacements.md with --replacements SCOPE.json --issuer-snapshot FILE.""")
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--section", type=int, help="One-based section of an import record")
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--history", type=Path, default=HISTORY)
    parser.add_argument("--version")
    parser.add_argument("--prices", type=Path, help="Optional daily-prices close cross-check and trends vs IVV:P")
    parser.add_argument("--macro", type=Path, help="Optional saved macro snapshot for dated context")
    parser.add_argument("--holdings-run", type=Path)
    parser.add_argument("--candidate", type=Path, help="One proposed new listing")
    parser.add_argument("--replacements", type=Path, help="Offline keep-or-switch scope and dated evidence")
    parser.add_argument("--issuer-snapshot", type=Path, help="Reviewed ETF snapshot for --replacements")
    parser.add_argument("--contribution", help="Model this much new cash separately from the account")
    parser.add_argument("--currency", help="Explicit contribution currency (USD for US ETF closes)")
    parser.add_argument("--fee-per-buy", help="Flat fee per proposed purchase (default 0)")
    parser.add_argument("--decisions", type=Path, help="Completed worksheet for validation")
    parser.add_argument("--ledger", type=Path, help="Also archive this finalized review for forward tracking")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    scenario = args.contribution is not None
    if args.macro and (scenario or args.replacements):
        parser.error("Use --macro with a directional review, separately from scenarios")
    if bool(args.replacements) != bool(args.issuer_snapshot):
        parser.error("Use --replacements and --issuer-snapshot together")
    if args.replacements and (args.candidate or scenario or args.decisions or args.ledger):
        parser.error("Run --replacements separately from candidates, contributions and decisions")
    if scenario != (args.currency is not None) or (not scenario and args.fee_per_buy is not None):
        parser.error("Use --contribution and --currency together, optionally with --fee-per-buy")
    if scenario and args.decisions:
        parser.error("Keep contribution scenarios separate from --decisions and --ledger")
    if args.ledger and not args.decisions:
        parser.error("--ledger requires --decisions")
    try:
        scope = read_json(args.replacements) if args.replacements else None
        targets = replacements.listings(scope) if args.replacements else None
        evidence = prepare(args.snapshot, args.as_of, args.history, args.version, args.section,
                           args.prices, args.holdings_run, args.candidate, replacement_targets=targets,
                           macro_run=args.macro)
        if args.replacements:
            result = replacements.compare(evidence, scope, targets, args.issuer_snapshot)
            files = {"replacements.json": encode(result), "replacements.md": replacements.markdown(result)}
        elif scenario:
            result = contribution.plan(evidence, args.contribution, args.currency, args.fee_per_buy, choices)
            files = {"contribution.json": encode(result), "contribution.md": contribution.markdown(result)}
        elif args.decisions:
            notes = read_json(args.decisions)
            validate(evidence, notes)
            record = dict(evidence=evidence, recorded_at_utc=datetime.now(UTC).isoformat(), **notes)
            if args.ledger:
                record["tracking"] = dict(schema_version=1, method="forward-v1",
                                          price_basis="snapshot position values in account currency")
            files = {"review.json": encode(record), "review.md": markdown(record)}
        else:
            files = {"evidence.json": encode(evidence), "worksheet.json": encode(worksheet(evidence))}
        args.output.mkdir(parents=True, exist_ok=False)
        for name, content in files.items():
            (args.output / name).write_text(content, encoding="utf-8", newline="\n")
        if args.ledger:
            raw = files["review.json"].encode()
            archive = args.ledger / "reviews" / (sha256(raw).hexdigest() + ".json")
            archive.parent.mkdir(parents=True, exist_ok=True)
            with archive.open("xb") as output:
                output.write(raw)
            print(archive)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    report = next((name for name in files if name.endswith(".md")), "worksheet.json")
    print(args.output / report)
