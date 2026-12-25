"""Offline IVE statement cross-check for September 30, 2026. Research only."""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

from . import holdings_evidence, ive_reconciliation as prior, nport_overlap
from .expand import digest, read, require

MANIFEST = "274757bdbe770abfaa1e7da305032c092342ec188e1626a98a9bd3bf64b08e2b"


def schedule_check(schedule, exported, exceptions):
    """Compare sorted numeric observations. Never assign identifiers to PDF rows."""
    quantities = [q for q, _ in schedule]
    require(quantities and len(set(quantities)) == len(quantities)
            and sorted(quantities) == sorted(q for q, _ in exported), "ambiguous or different quantities")
    gaps, rounded = [], Counter()
    for (_, printed), (_, market) in zip(sorted(schedule), sorted(exported), strict=True):
        gaps.append(abs(printed - market))
        rounded[printed - int(market.quantize(D(1), rounding=ROUND_HALF_UP))] += 1
    return dict(count=len(schedule), total=sum(v for _, v in schedule),
                unchanged_quantities_present=sorted(set(exceptions).intersection(quantities)),
                printed_minus_rounded=dict(rounded), max_absolute_gap=max(gaps))


def balance_column(text):
    """Read only the reviewed four-fund layout on printed page 77."""
    require("S&P 500 Growth\nETF\niShares\nS&P 500 Value ETF\niShares\nS&P Small-Cap" in text,
            "wrong fund order")

    def amount(label):
        # NAV appears twice, before and after the capital breakdown.
        line, = {line for line in text.splitlines() if line.startswith(label) and ".." in line}
        cells = line.rsplit("..", 1)[-1].replace("$", "").replace(",", "").split()
        require(len(cells) == 4, "unexpected balance sheet columns")
        return D(0) if cells[2] == "—" else D(cells[2])

    assets = {label: amount(label) for label in (
        "Investments, at value — unaffiliated", "Investments, at value — affiliated", "Cash",
        "Collateral — OTC", "Futures contracts", "Securities lending income", "Capital shares sold",
        "Dividends — unaffiliated", "Dividends — affiliated")}
    liabilities = {label: amount(label) for label in (
        "Collateral on securities loaned", "Swaps", "Capital shares redeemed", "Investment advisory fees",
        "Variation margin", "Unrealized depreciation")}
    nav = amount("NET ASSETS .")
    shares = amount("Shares outstanding")
    require(shares > 0 and sum(assets.values()) == amount("Total assets")
            and sum(liabilities.values()) == amount("Total liabilities")
            and sum(assets.values()) - sum(liabilities.values()) == nav
            and round(nav / shares, 2) == amount("Net asset value"), "balance sheet mismatch")
    return dict(assets=assets, liabilities=liabilities, nav=nav, shares=shares,
                securities_on_loan=amount("(b) Securities loaned"))


def bridge(filed_nav, outstanding, statement_nav, shares, matched_change, receivable):
    """Price the difference at the first implied NAV. Do not infer a transaction."""
    require(outstanding > 0 and shares > 0, "missing share basis")
    price = filed_nav / outstanding
    delta = statement_nav - filed_nav
    implied = price * (shares - outstanding)
    return dict(nav_change=delta, share_change=shares - outstanding, filed_implied=price,
                statement_implied=statement_nav / shares, at_filed_price=implied,
                beyond_share_change=delta - implied, after_matched_change=implied - matched_change,
                after_matched_and_receivable=delta - matched_change - receivable)


def filing_check(cache, matches):
    def positions(symbol):
        return ET.fromstring((cache / (symbol + ".raw")).read_bytes()).findall(".//{*}invstOrSec")

    def isin(node):
        return node.find("{*}identifiers/{*}isin").get("value")

    rows = [x for x in positions("ive") if x.findtext("{*}assetCat") == "EC"]
    require(len(rows) == len(matches) and {isin(x) for x in rows} == matches.keys(), "EC population drift")
    leis = [x.findtext("{*}lei") for x in rows]
    shaped = [x for x in leis if re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", x or "")]
    code = "US436CVR0216"
    ive, = [x for x in rows if isin(x) == code]
    ivv, = [x for x in positions("ivv") if x.find("{*}identifiers/{*}isin") is not None and isin(x) == code]
    return dict(ec_rows=len(rows), lei_shaped=len(shaped), distinct_shaped=len(set(shaped)),
                unavailable=leis.count("N/A"), conflict_isin=code, ive_title=ive.findtext("{*}title"),
                ive_category=ive.findtext("{*}assetCat"), ivv_title=ivv.findtext("{*}title"),
                ivv_category=ivv.find("{*}assetConditional").attrib, export_label=matches[code]["label"])


def replay(root):
    for name, expected in nport_overlap.pinned(root / "manifest.json", MANIFEST).items():
        require(digest((root / name).read_bytes()) == expected, "changed input " + name)
    runs = root.parent
    old = prior.replay(runs / "ive-95-20261224")
    encoded = (json.dumps(old, indent=2, sort_keys=True, default=str) + "\n").encode()
    require(encoded == (root / "prior.json").read_bytes(), "prior diagnostic drift")
    pages = read(root / "pages.json")
    require(len(pages) == 116 and "S&P 500 Value ETF | IVE | NYSE Arca" in pages[0]
            and all("September 30, 2026" in pages[n-1] and "S&P 500 Value ETF" in pages[n-1]
                    for n in (60, 61, 62, 63, 64, 65, 66, 77)), "wrong fund or date")
    # The manifest pins the PDF and its zero-based extraction. Split at the printed headings.
    stocks, rights = "\n".join(pages[59:64]).replace(",", "").split("\nRights\n")
    pattern = r"\.{2,} +(\d+) (?:\$ )?(\d+)$"
    common = [(int(q), int(v)) for q, v in re.findall(pattern, stocks, re.M)]
    right, = [(int(q), int(v)) for q, v in re.findall(pattern, rights, re.M)]
    require(len(common) == 435 and sum(v for _, v in common) == 48_165_421_959
            and right == (381_105, 3811) and "TPG Inc. CVR(a)(d)" in rights, "schedule changed")

    paired = runs / "feasibility-93-20261224"
    fund = read(paired / "report.json")["funds"]["IVE"]
    export = holdings_evidence.parse((paired / "live/ive-csv.raw").read_bytes(), fund["csv"]["request"])
    rows = [item["raw"] for item in export["rows"] if item["raw"]["Type"] == "EQUITY"]
    values = [(prior.number(r, "Quantity"), prior.number(r, "Market Value")) for r in rows]
    q = old["quantities"]
    exceptions = [int(q["rows"][code]["exported"]) for code in q["exceptions"]]
    schedule = schedule_check(common + [right], values, exceptions)
    balance = balance_column(pages[76])
    nav = balance["nav"]
    short_term = pages[64].split("Total Short-Term Securities")[0].replace(",", "")
    money_market = [int(v) for _, v in re.findall(pattern, short_term, re.M)]
    investments = sum(v for k, v in balance["assets"].items() if k.startswith("Investments"))
    require(nav == old["indexed_lead"] and len(money_market) == 2
            and schedule["total"] + sum(money_market) == investments == nav + 73_408_223,
            "schedule to NAV mismatch")
    change = bridge(D(old["balance"]["netAssets"]), q["outstanding"], nav, balance["shares"],
                    old["issuer_equities"] - old["filed_equities"], balance["assets"]["Capital shares sold"])
    # Page 65 shows long December 18 notionals in thousands and cumulative P/L in dollars.
    futures = {}
    for ticker, label in (("RVYZ6", "Russell 1000 Value"), ("NQZ6", "Nasdaq 100")):
        line, = [s for s in pages[64].splitlines() if s.startswith(label)]
        count, expiry, thousands, pnl = line.rsplit("..", 1)[1].replace(",", "").replace("$", "").split()
        row, = [r for r in old["issuer_non_equity"] if r["Ticker"] == ticker]
        require(expiry == "12/18/26" and int(count) == prior.number(row, "Quantity")
                and int(thousands) == round(prior.number(row, "Notional Value") / 1000), "future mismatch")
        futures[ticker] = dict(contracts=int(count), thousands=int(thousands),
                               cumulative=int(pnl.replace("(", "-").replace(")", "")))
    return dict(scope=old["scope"], historical_version_verified=None, strict_backtest_usable=False,
                strict_handoff=False, filing_history=old["filing_history"], schedule=schedule,
                balance=balance, bridge=change, futures=futures, statement_minus_export=nav - old["issuer_total"],
                institutional=money_market[0], treasury=money_market[1], investments=investments,
                identifiers=filing_check(runs / "aligned-78-20261224/cache", fund["matches"]),
                nav_supported=False, verified_sector_links=0, sector_compatible=False,
                overlap_upper=None, sector_upper=None, blockers=old["blockers"] + ["CVR instrument conflict"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = replay(args.run)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")


if __name__ == "__main__":
    main()
