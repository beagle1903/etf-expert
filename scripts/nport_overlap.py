"""Offline research on the two frozen September 2026 N-PORT originals only."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, ROUND_DOWN, localcontext

if __package__:
    from . import nport_pilot as pilot
    from .diversification import disposition
    from .holdings_evidence import matched_weight, pair, valid_isin
else:
    import nport_pilot as pilot
    from diversification import disposition
    from holdings_evidence import matched_weight, pair, valid_isin

ORIGINALS = "nport-83-20261222T072741565516Z"
HISTORY = "nport-84-20261222T075248Z"
# Only the reviewed runs. Never execute code from an input folder.
REQUESTS = "80d1051bf26f74551b455d4f290c153955bb915e4a34c910a2b6a43b46db1ba5"
MANIFEST = "0b5e12b950d916695e8a7276e6c5a68ebfd18f1154e635f3fd3e7e3fc4e8af0f"
COMPARISON = "6bb6071fff2e52bd6b4e8bcc0d49250566e9d1a8bb4b7a3e1632f0256428222e"
CUTOFF = date(2026, 12, 6)
MAX_AGE = 180  # Saved profile uses the default in build_portfolio.
CAP = 50
require = pilot.require


def pinned(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, f"changed {path.name}")
    return json.loads(raw)


def research_decision(history, acquisition, ticker):
    """Apply #84 separately without changing the saved strict handoff."""
    item = history["funds"][ticker]
    source = item["original"]
    checked = acquisition["funds"][ticker]
    require(acquisition["handoff"] is False and history["handoff"] is False
            and checked["verified"] is True and source["verified_identity"] is True,
            "expected verified originals with strict handoff withheld")
    require((source["accession"], source["series"], source["share_class"]) == pilot.FUNDS[ticker]
            and (source["cik"], source["form"], source["report"]) ==
            (pilot.CIK, "NPORT-P", pilot.PERIOD), "fund or period mismatch")
    age = (CUTOFF - date.fromisoformat(source["report"])).days
    indexed = date.fromisoformat(item["provider_index_day"])
    require(history["cutoff"] == CUTOFF.isoformat() and 0 <= age <= MAX_AGE
            and item["provider_seen_by_cutoff"] is True
            and checked["filed"] == source["filed"] == indexed.isoformat()
            and date.fromisoformat(source["report"]) <= indexed <= CUTOFF
            and indexed <= datetime.fromisoformat(source["collected"]).date(),
            "stale or missing pre-cutoff indexing evidence")
    require(history["as_of_ET"] == "2026-12-22T02:53:30" and history["trust_records"] == 171
            and history["amendments_in_window"] == 0 and item["amendments_observed"] == []
            and item["latest_observed"] == source["accession"] and source["conflict"] is None,
            "incomplete search or conflicting filing history")
    return dict(original_verified=True, indexed_before_cutoff=True, amendments_observed=0,
                historical_version_verified=None, correction_history_complete=None,
                research_usable=True, strict_backtest_usable=False, age_days=age,
                evidence=item)


def decimal(text):
    if text and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text):
        return Decimal(text)
    return None


def classify(node):
    conditional = node.find("assetConditional")
    issuer_info = node.find("issuerConditional")
    asset = conditional.get("assetCat") if conditional is not None else node.findtext("assetCat")
    issuer = issuer_info.get("issuerCat") if issuer_info is not None else node.findtext("issuerCat")
    payoff = node.findtext("payoffProfile")
    lending = node.find("securityLending")
    collateral = lending is not None and any(
        "Collateral" in child.tag and ("Y" in child.attrib.values() or child.text == "Y")
        for child in lending)
    if node.find("derivativeInfo") is not None or asset == "DE":
        kind = "derivative"
    elif payoff == "Short":
        kind = "short"
    elif collateral:
        kind = "collateral"
    elif issuer in {"RF", "PF"}:
        kind = "fund"
    elif asset == "EC" and issuer == "CORP" and payoff == "Long" and node.findtext("units") == "NS":
        kind = "equity"
    else:
        kind = "other"
    return dict(kind=kind, asset=asset, issuer=issuer, payoff=payoff, collateral=collateral,
                asset_description=conditional.get("desc") if conditional is not None else None,
                loaned=node.find("securityLending/loanByFundCondition") is not None,
                notional=node.findtext("derivativeInfo//notionalAmt"),
                notional_currency=node.findtext("derivativeInfo//curCd"))


def position(node, nav, index):
    row = classify(node)
    ids = [x.get("value", "") for x in node.findall("identifiers/isin")]
    identity = ids[0] if len(ids) == 1 and valid_isin(ids[0]) else None
    raw = {key: node.findtext(key) for key in ("title", "cusip", "curCd", "valUSD", "pctVal")}
    value, weight = decimal(raw["valUSD"]), decimal(raw["pctVal"])
    expected = value * 100 / nav if value is not None else None
    errors = []
    matches = False
    if weight is None or value is None:
        errors.append("missing or invalid USD value or weight")
    else:
        # Both originals truncate magnitudes to 12 places (11 on the signed future).
        places = -weight.as_tuple().exponent
        precision = 11 if row["kind"] == "derivative" and value < 0 else 12
        matches = places == precision and expected.quantize(weight, rounding=ROUND_DOWN) == weight
        if not matches:
            errors.append("NAV percentage or precision mismatch")
        if weight < 0 or value < 0:
            errors.append("negative value or weight")
        if weight > 100:
            errors.append("weight above 100%")
    if row["kind"] != "equity":
        errors.append("unsupported " + row["kind"])
    if raw["curCd"] != "USD":
        errors.append("unsupported currency")
    return dict(**row, row=index, raw=raw, isins=ids, identity=identity, weight_pct=weight,
                expected_pct=expected, reconciled=matches, errors=errors,
                difference_pct=weight - expected if weight is not None and expected is not None else None)


def analyze(raw):
    """Separate signed filing diagnostics from the nonnegative overlap model."""
    root = ET.fromstring(raw)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    info = root.find("formData/fundInfo")
    observed = root.findtext("formData/genInfo/repPdDate")
    require(info is not None and observed == pilot.PERIOD, "missing fund data or wrong period")
    balance = {key: decimal(info.findtext(key)) for key in
               ("totAssets", "totLiabs", "netAssets", "assetsAttrMiscSec", "cshNotRptdInCorD")}
    nav, cash = balance["netAssets"], balance["cshNotRptdInCorD"]
    require(nav is not None and nav > 0, "invalid net assets")
    errors = set()
    lower_errors = set()
    if (None in balance.values() or balance["totLiabs"] < 0
            or balance["totAssets"] - balance["totLiabs"] != nav):
        lower_errors.add("incomplete or inconsistent balance sheet")
    if balance["totLiabs"] != 0:
        errors.add("liabilities outside nonnegative model")
    if balance["assetsAttrMiscSec"] != 0:
        errors.add("unresolved miscellaneous assets")
    if cash is None or cash < 0:
        errors.add("missing or negative cash")

    nodes = root.findall("formData/invstOrSecs/invstOrSec")
    require(nodes, "no holdings")
    rows = [position(node, nav, i) for i, node in enumerate(nodes, 1)]
    positions, duplicates, missing, seen = {}, [], [], set()
    for row in rows:
        errors.update(row["errors"])
        if not row["reconciled"]:
            lower_errors.add("unreconciled NAV percentage")
        if row["kind"] != "equity":
            continue
        lower_errors.update(row["errors"])
        code = row["identity"]
        if code is None:
            missing.append(row["row"])
            continue
        if code in seen:
            duplicates.append(dict(identity=code, row=row["row"]))
            lower_errors.add("duplicate equity ISIN requires review")
        seen.add(code)
        if not row["errors"]:
            positions[code] = positions.get(code, Decimal(0)) + row["weight_pct"]

    weights = [row["weight_pct"] for row in rows]
    values = [decimal(row["raw"]["valUSD"]) for row in rows]
    disclosed = sum(weights) if None not in weights else None
    resolved = sum(positions.values(), Decimal(0))
    remainder = nav - sum(values) - cash if None not in values and cash is not None else None
    if remainder != 0:
        errors.add("unexplained NAV after positions and cash")
    if (disclosed is not None and disclosed > 100) or resolved > 100:
        errors.add("disclosed weight exceeds 100%")
    if not positions:
        lower_errors.add("no resolved long equities")
    if sum(value for row, value in zip(rows, values) if row["kind"] == "equity"
           and value is not None) > nav:
        lower_errors.add("direct equity value exceeds NAV")
    errors.update(lower_errors)
    # Truncated positive weights are lower bounds. Their omitted fractions,
    # cash and unidentified equities all stay in the remaining NAV budget.
    return dict(metadata=dict(observation_date=observed, weight_basis="NAV", currency="USD"),
                reconciled_rows=sum(row["reconciled"] for row in rows),
                balance_usd=balance, residual_after_cash_usd=remainder,
                disclosed_weight_pct=disclosed, resolved_weight_pct=resolved,
                unresolved_nav_pct=100 - resolved,
                unresolved_disclosed_pct=disclosed - resolved if disclosed is not None else None,
                unexplained_residual_pct=100 - disclosed if disclosed is not None else None,
                kinds=Counter(row["kind"] for row in rows),
                invalid_weight_rows=[row["row"] for row in rows if not row["reconciled"]
                                     or not 0 <= row["weight_pct"] <= 100],
                duplicate_rows=duplicates, unmatched_equity_rows=missing,
                lower_bound_errors=sorted(lower_errors),
                bounds_usable=not errors, errors=sorted(errors),
                status="unsupported" if errors else "complete" if resolved == 100 else "partial",
                positions=positions, rows=rows)


def cache_diagnostic(raw, request):
    """Expose the two reviewed XMLs to normal replay without enabling selection."""
    digests = {
        "IVV": "5f78cfcccff664ca3014ddaf6f4d9d4d24f86e2dc665a714f6e2feca29453c62",
        "IVE": "dd4c7d75ffc6405da5f05d2215c16d675d6b8879f2dc31a4b74df0c75eb22f78",
    }
    ticker = request["fund"]
    require(hashlib.sha256(raw).hexdigest() == digests.get(ticker)
            and request.get("requested_date") == pilot.PERIOD
            and any(r["ticker"] == ticker and r["file"].endswith(".xml")
                    and r["url"] == request["url"] for r in pilot.plan()["requests"]),
            "expected reviewed September N-PORT original and source")
    with localcontext() as ctx:
        ctx.prec = 50
        result = analyze(raw)
    result["errors"].append("research only; separate filing history review required")
    result.update(status="conflicting", bounds_usable=False, strict_backtest_usable=False)
    return result


def overlap(funds):
    left, right = funds["IVV"], funds["IVE"]
    result = pair(left, right)
    # Gross long equities alone can prove a breach. Other assets and
    # liabilities cannot subtract from matched shares under this definition.
    # Never infer an upper bound from a signed or incomplete balance.
    aligned = left["metadata"]["observation_date"] == right["metadata"]["observation_date"]
    if aligned and not left["lower_bound_errors"] and not right["lower_bound_errors"]:
        x, y = left["positions"], right["positions"]
        result["shared_equity_isins"] = len(x.keys() & y.keys())
        if result["lower_pct"] is None:
            result.update(lower_pct=matched_weight(x, y),
                          observation_date=left["metadata"]["observation_date"],
                          reason="verified long equity minimum weights only; no safe NAV upper bound")
    return dict(**result, metric="direct_long_equity_pct_nav", cap_pct=CAP,
                economic_overlap_pct=None,
                cap_result=disposition(result["lower_pct"], result["upper_pct"], CAP),
                blockers={k: v["errors"] for k, v in funds.items() if v["errors"]})


def replay(runs):
    folder, history_dir = runs / ORIGINALS, runs / HISTORY
    manifest = pinned(history_dir / "manifest.json", MANIFEST)
    for name, (length, digest) in manifest.items():
        raw = (history_dir / name).read_bytes()
        require(len(raw) == length and hashlib.sha256(raw).hexdigest() == digest,
                f"changed history evidence {name}")
    history = pinned(history_dir / "comparison.json", COMPARISON)
    records = pinned(folder / "requests.json", REQUESTS)
    acquisition = pilot.process(folder)
    funds = {}
    with localcontext() as ctx:
        ctx.prec = 50
        for ticker in pilot.FUNDS:
            decision = research_decision(history, acquisition, ticker)
            name = ticker + "-primary_doc.xml"
            record, = [r for r in records if r["file"] == name]
            raw = pilot.verify_record(folder, {"file": name}, record)
            funds[ticker] = dict(**analyze(raw), research=decision, xml=record)
        return dict(scope="research only", strict_backtest_usable=False,
                    strict_handoff=history["handoff"], sector_evidence=None,
                    comparison_date=history["cutoff"], max_age_days=MAX_AGE,
                    search=dict(start_ET="2026-09-30T00:00:00", end_ET=history["as_of_ET"],
                                coverage=history["coverage"], filings=history["trust_records"],
                                excluded_control=history["excluded_control"]),
                    sources={ORIGINALS: REQUESTS, HISTORY: MANIFEST, "comparison.json": COMPARISON},
                    funds=funds, overlap=overlap(funds))


def write_report(runs, output):
    result = replay(runs)
    raw = (json.dumps(result, indent=2, sort_keys=True, default=str) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(raw)
    print(json.dumps(result["overlap"], indent=2, default=str))
