"""Offline diagnostic for IVE on September 30, 2026. No allocation inputs."""

import argparse
import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction
from math import gcd
from pathlib import Path

from . import holdings_evidence, nport_overlap, paired_holdings
from .expand import digest, read, require

MANIFEST = "dd2c31f11d2c727df1a1c54de0445ac2d66a87b3ea0636498caa340c217ac488"


def quantity_test(pairs, outstanding, trial):
    """After-the-fact fit. Retain all exceptions, including unchanged balances."""
    require(pairs and outstanding > 0 and trial > 0, "empty test or invalid share basis")
    changes = []
    for filed, exported in pairs.values():
        require(filed > 0 and exported > 0 and filed == int(filed) and exported == int(exported),
                "positive whole share counts required")
        if exported != filed:
            changes.append(int(exported - filed))
    step = gcd(*changes)
    require(step > 0, "no quantity changes")
    low, high = [], []
    checks = {}
    for code, (filed, exported) in pairs.items():
        delta = int(exported - filed)
        # Nearest observed step, ties to even. The envelope below ignores endpoint ties.
        expected = step * round(Fraction(int(filed) * trial, outstanding * step))
        checks[code] = dict(filed=filed, exported=exported, delta=delta, expected=expected,
                            exception=expected != delta)
        if delta:
            low.append(Fraction((2 * delta - step) * outstanding, 2 * int(filed)))
            high.append(Fraction((2 * delta + step) * outstanding, 2 * int(filed)))
    return dict(outstanding=outstanding, trial=trial, step=step, changed=len(changes),
                positive=sum(d > 0 for d in changes), changed_lower=max(low), changed_upper=min(high),
                exceptions=[k for k, row in checks.items() if row["exception"]], rows=checks)


def russell_test(contracts, notional, unrealized, quantity, price, exported):
    """Use the CME $50 multiplier as a diagnostic. Never add a future's notional to NAV."""
    require(contracts > 0 and quantity > 0 and contracts == int(contracts) and quantity == int(quantity)
            and price > 0 and exported == quantity * price * 50,
            "inconsistent contract units")
    marked = contracts * price * 50
    return dict(filed_contracts=contracts, issuer_contracts=quantity, filed_notional=notional,
                unrealized=unrealized, marked=marked, difference=notional + unrealized - marked,
                issuer_notional=exported, additional_contracts=quantity - contracts,
                exposure_difference=exported - marked)


def sector_check(values, denominator, printed):
    """Compare named buckets at display precision only. No mapping for Other."""
    require(denominator > 0 and "Other" not in printed, "invalid comparison basis")
    return {key: dict(printed=pct, calculated=round(values[key] * 100 / denominator, 2)
                      if key in values else None) for key, pct in printed.items()}


def check_shares(raw, outstanding):
    for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
        if row and row[0] == "Ticker":
            break
        if row and row[0] == "Shares Outstanding":
            require(len(row) == 2 and D(row[1].replace(",", "")) == outstanding,
                    "issuer share count mismatch")
            return
    raise ValueError("missing issuer share count")


def replay(root):
    runs = root.parent
    for name, expected in nport_overlap.pinned(root / "manifest.json", MANIFEST).items():
        require(digest((runs / name).read_bytes()) == expected, f"changed input {name}")
    prior = runs / "feasibility-93-20261224"
    audit = paired_holdings.replay(prior)
    encoded = (json.dumps(audit, indent=2, sort_keys=True, default=str) + "\n").encode()
    require(encoded == (prior / "report.json").read_bytes(), "paired audit drift")
    fund = audit["funds"]["IVE"]
    xml = (prior / "combined/cache/ive.raw").read_bytes()
    nodes = ET.fromstring(xml).findall(".//{*}invstOrSec")
    filing = read(runs / "nport-76-direct-equity-20261223/report.json")["funds"]["IVE"]
    raw = (prior / "live/ive-csv.raw").read_bytes()
    export = holdings_evidence.parse(raw, fund["csv"]["request"])
    rows = [row["raw"] for row in export["rows"]]
    require(not fund["unmatched_filing"] and not fund["unmatched_issuer"]
            and not filing["bounds_usable"] and not export["bounds_usable"], "unexpected evidence")
    facts = read_facts(runs)
    check_shares(raw, facts["outstanding"])
    nav = D(filing["balance_usd"]["netAssets"])
    require(round(nav / 1_000_000, 2) == facts["millions"], "fact sheet NAV mismatch")
    pairs, filed, issuer = {}, Counter(), Counter()
    for code, match in fund["matches"].items():
        node = nodes[match["filing_row"] - 1]
        row = rows[match["issuer_row"] - 1]
        shares, exported = D(node.findtext("{*}balance")), number(row, "Quantity")
        value, market = D(node.findtext("{*}valUSD")), number(row, "Market Value")
        require(exported - shares == match["share_difference"]
                and Fraction(market) * Fraction(shares) == Fraction(value) * Fraction(exported),
                "unexplained quantity or per-share value")
        pairs[code] = shares, exported
        filed[match["label"]] += value
        issuer[match["label"]] += market

    other = {r["kind"]: D(r["raw"]["valUSD"]) for r in filing["rows"] if r["kind"] != "equity"}
    require(len(other) == len(nodes) - len(pairs) == 3, "unreviewed non-equity positions")
    future, = [node for node in nodes if node.find(".//{*}futrDeriv") is not None]
    contract = future.find(".//{*}futrDeriv")
    russell, = [row for row in rows if row["Ticker"] == "RVYZ6"]
    nasdaq, = [row for row in rows if row["Ticker"] == "NQZ6"]
    require(future.findtext("{*}units") == "NC" and contract.findtext("{*}expDate") == "2026-12-18"
            and D(contract.findtext("{*}unrealizedAppr")) == other["derivative"], "contract drift")
    comparison = russell_test(D(future.findtext("{*}balance")), D(contract.findtext("{*}notionalAmt")),
                              other["derivative"], number(russell, "Quantity"), number(russell, "Price"),
                              number(russell, "Notional Value"))
    cash = D(filing["balance_usd"]["cshNotRptdInCorD"])
    residual = nav - filed.total() - sum(other.values()) - cash
    require(residual == D(filing["residual_after_cash_usd"]), "cash reconciliation mismatch")
    loans = [D(x.get("loanVal")) for node in nodes for x in node.findall(".//{*}loanByFundCondition")]
    # A search excerpt only, never a replacement for the pinned denominator.
    note = read(root / "search.json")[0]["note"]
    require("48,260,260,039" in note, "missing shareholder report lead")
    lead = D("48260260039")
    total = sum(number(row, "Market Value") for row in rows)
    sectors = {key: sector_check(values, base, facts["named"]) for key, values, base in [
        ("filing", filed, nav), ("export_against_filed_nav", issuer, nav),
        ("export_against_indexed_lead", issuer, lead), ("export_against_own_sum", issuer, total)]}
    return dict(scope=audit["scope"], historical_version_verified=None, strict_backtest_usable=False,
                strict_handoff=False, filing_history=fund["original"]["filing"],
                quantities=quantity_test(pairs, facts["outstanding"], 250_000),
                russell=comparison, unmatched_future=nasdaq, balance=filing["balance_usd"],
                filed_equities=filed.total(), issuer_equities=issuer.total(), other_positions=other,
                cash_residual=residual, on_loan_rows=len(loans), on_loan_value=sum(loans),
                issuer_non_equity=[row for row in rows if row["Type"] != "EQUITY"],
                issuer_total=total, issuer_minus_nav=total - nav, indexed_lead=lead, lead_minus_nav=lead - nav,
                sector_diagnostics=sectors, facts=facts, verified_sector_links=0, sector_upper=None,
                nav_supported=False, sector_compatible=False, blockers=fund["original"]["errors"] +
                ["quantity and futures differences unresolved", "issuer sector version and rights unknown"])


def number(row, key):
    return D(row[key].replace(",", ""))


def read_facts(runs):
    text = (runs / "pool/equity25-20261213-070757/IVE-14a281644b114ab9bb63b00911848b99.txt").read_text(
        encoding="utf-8")
    require("September 30, 2026" in text and "464287408" in text, "wrong fact sheet")
    table = text.split("TOP SECTORS (%)")[1].split("Allocations are subject")[0]
    named = {k: D(v) for k, v in re.findall(r"^([A-Za-z ]+) (\d+\.\d+)$", table, re.M)}
    require(len(named) == 11, "unexpected sectors")
    other = named.pop("Other")
    outstanding = re.search(r"Shares Outstanding : ([\d,]+)", text)[1]
    millions = re.search(r"Net Assets of Fund \(M\) : \$([\d,.]+)", text)[1]
    return dict(named=named, other=other, outstanding=int(outstanding.replace(",", "")),
                millions=D(millions.replace(",", "")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = replay(args.run)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, default=str)
        stream.write("\n")


if __name__ == "__main__":
    main()
