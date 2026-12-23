"""Synthetic N-PORT research cases. No external services or private filings."""

import hashlib
import json
from decimal import Decimal

import pytest

from etf_expert import holdings_evidence, nport_overlap as n

A, B = "US0378331005", "US5949181045"


def row(value, isin=A, *, pct=None, asset="EC", payoff="Long", extra=""):
    identifier = f'<isin value="{isin}"/>' if isin else ""
    weight = f"{value}.000000000000" if pct is None else pct
    return f"""<invstOrSec><identifiers>{identifier}</identifiers>
    <units>NS</units><curCd>USD</curCd><assetCat>{asset}</assetCat><issuerCat>CORP</issuerCat>
    <payoffProfile>{payoff}</payoffProfile><valUSD>{value}</valUSD><pctVal>{weight}</pctVal>
    {extra}</invstOrSec>"""


def xml(*rows, nav=100, cash=0, liabilities=0):
    return f"""<edgarSubmission xmlns="urn:example"><formData>
    <genInfo><repPdDate>2026-09-30</repPdDate></genInfo>
    <fundInfo><totAssets>{nav + liabilities}</totAssets><totLiabs>{liabilities}</totLiabs>
    <netAssets>{nav}</netAssets><assetsAttrMiscSec>0</assetsAttrMiscSec>
    <cshNotRptdInCorD>{cash}</cshNotRptdInCorD></fundInfo>
    <invstOrSecs>{''.join(rows)}</invstOrSecs></formData></edgarSubmission>""".encode()


def test_partial_conservative_cap():
    first = n.analyze(xml(row(90), row(5, None), cash=5))
    second = n.analyze(xml(row(25), row(70, B), row(5, "US0378331000")))
    assert first["unmatched_equity_rows"] == [2] and second["unmatched_equity_rows"] == [3]
    assert first["unresolved_nav_pct"] == 10 and first["unresolved_disclosed_pct"] == 5
    result = n.overlap({"IVV": first, "IVE": second})
    assert (result["lower_pct"], result["upper_pct"], result["exact_pct"]) == (25, 40, None)
    assert result["cap_result"] == "pass"
    assert n.overlap({"IVV": first, "IVE": first})["cap_result"] == "fail"
    third = n.analyze(xml(row(45), row(55, B)))
    ambiguous = n.overlap({"IVV": first, "IVE": third})
    assert (ambiguous["lower_pct"], ambiguous["upper_pct"]) == (45, 55)
    assert ambiguous["cap_result"] == "unknown"


def test_reported_precision_and_signed_value():
    first = n.analyze(xml(row(1, pct="33.333333333333"), nav=3, cash=2))
    assert first["bounds_usable"] and first["status"] == "partial"
    assert first["positions"][A] == Decimal("33.333333333333")
    assert first["rows"][0]["difference_pct"] < 0
    short = n.analyze(xml(row(-2, pct="-66.666666666666", payoff="Short"), nav=3, cash=5))
    assert short["rows"][0]["reconciled"] and short["invalid_weight_rows"] == [1]
    assert short["disclosed_weight_pct"] == Decimal("-66.666666666666")
    assert short["kinds"] == {"short": 1}
    future = n.analyze(xml(row(-2, pct="-66.66666666666", asset="DE"), nav=3, cash=5))
    assert future["reconciled_rows"] == 1 and not future["bounds_usable"]


@pytest.mark.parametrize("bad,reason", [
    (xml(row(100, pct="")), "missing or invalid"),
    (xml(row(100, pct="99.999999999999")), "mismatch"),
    (xml(row(100, pct="100.0")), "precision"),
    (xml(row(100), row(1, B)), "exceeds 100"),
    (xml(row(60), row(40)), "duplicate"),
    (xml(row(100)).replace(b"CORP", b"RF"), "unsupported fund"),
    (xml(row(100)).replace(b"<totAssets>100", b"<totAssets>99"), "balance sheet"),
    (xml(row(90), row(10, B, pct="")), "unreconciled"),
    (xml(row(90), row(10, B, pct="9.000000000000")), "mismatch"),
    (xml(row(90), row(11, None), liabilities=1), "direct equity value"),
    (xml(row(100, None)), "no resolved"),
])
def test_withhold(bad, reason):
    fund = n.analyze(bad)
    result = n.overlap({"IVV": fund, "IVE": n.analyze(xml(row(100)))})
    assert result["cap_result"] == "unknown"
    assert result["lower_pct"] is result["upper_pct"] is None
    assert any(reason in message for message in result["blockers"]["IVV"])
    if reason == "missing or invalid":
        assert fund["disclosed_weight_pct"] is None and fund["positions"] == {}
    if reason == "duplicate":
        assert fund["duplicate_rows"] == [dict(identity=A, row=2)]


@pytest.mark.parametrize("source,reason", [
    (xml(row(99), row(1, B, asset="DE")), "unsupported derivative"),
    (xml(row(99), row(1, B, extra="<derivativeInfo/>")), "unsupported derivative"),
    (xml(row(99), row(1, B, extra='<securityLending><cashCollateralCondition '
                                 'isCashCollateral="Y"/></securityLending>')), "collateral"),
    (xml(row(99), row(1, B).replace("CORP", "RF")), "unsupported fund"),
    (xml(row(100), liabilities=1), "liabilities"),
    (xml(row(99)), "unexplained"),
    (xml(row(99)).replace(b"<assetsAttrMiscSec>0", b"<assetsAttrMiscSec>1"), "miscellaneous"),
])
def test_only_verified_shares_can_establish_failure(source, reason):
    fund = n.analyze(source)
    for other, expected, decision in [(A, fund["resolved_weight_pct"], "fail"), (B, 0, "unknown")]:
        result = n.overlap({"IVV": fund, "IVE": n.analyze(xml(row(100, other)))})
        assert result["lower_pct"] == expected and result["cap_result"] == decision
        assert result["upper_pct"] is result["exact_pct"] is result["economic_overlap_pct"] is None
        assert any(reason in message for message in result["blockers"]["IVV"])


@pytest.mark.parametrize("shared,decision", [(49, "unknown"), (50, "unknown"), (51, "fail")])
def test_signed_filing_uses_original_nav_without_rescaling(shared, decision):
    future = row(-1, B, asset="DE", pct="-1.00000000000")
    collateral = row(4, B, extra="<securityLending><isCashCollateral>Y</isCashCollateral></securityLending>")
    first = n.analyze(xml(row(shared), row(99 - shared, None), collateral, future, liabilities=2))
    second = n.analyze(xml(row(75), row(25, B)))
    assert first["disclosed_weight_pct"] == 102 and not first["bounds_usable"]
    assert first["unmatched_equity_rows"] == [2]
    result = n.overlap({"IVV": first, "IVE": second})
    assert result["shared_equity_isins"] == 1 and result["lower_pct"] == shared
    assert result["upper_pct"] is result["exact_pct"] is None
    assert result["cap_result"] == decision
    second["metadata"]["observation_date"] = "2026-09-29"
    blocked = n.overlap({"IVV": first, "IVE": second})
    assert blocked["lower_pct"] is None and blocked["cap_result"] == "unknown"


@pytest.fixture
def evidence():
    history = dict(handoff=False, cutoff="2026-12-06", as_of_ET="2026-12-22T02:53:30",
                   trust_records=171, amendments_in_window=0, coverage={}, excluded_control={}, funds={})
    acquisition = dict(handoff=False, funds={})
    for ticker, (accession, series, share) in n.pilot.FUNDS.items():
        source = dict(accession=accession, series=series, share_class=share, verified_identity=True,
                      cik=n.pilot.CIK, form="NPORT-P", report=n.pilot.PERIOD, conflict=None,
                      filed="2026-11-25", collected="2026-12-22T07:00:00+00:00")
        history["funds"][ticker] = dict(original=source, provider_index_day=source["filed"],
                                        provider_seen_by_cutoff=True, amendments_observed=[],
                                        latest_observed=accession)
        acquisition["funds"][ticker] = dict(verified=True, filed=source["filed"])
    return history, acquisition


@pytest.mark.parametrize("field,value", [
    ("series", "wrong"), ("accession", "wrong"), ("share_class", "wrong"),
    ("report", "2025-09-30"), ("verified_identity", False), ("conflict", "correction"),
    ("provider_index_day", "2026-12-07"), ("provider_seen_by_cutoff", False),
    ("amendments_observed", ["other"]), ("trust_records", 170), ("handoff", True),
])
def test_research_gate(evidence, field, value):
    history, acquisition = evidence
    item = history["funds"]["IVV"]
    target = next(obj for obj in [history, item, item["original"]] if field in obj)
    target[field] = value
    with pytest.raises(ValueError):
        n.research_decision(history, acquisition, "IVV")


def test_stale(evidence, monkeypatch):
    monkeypatch.setattr(n, "MAX_AGE", 66)
    with pytest.raises(ValueError, match="stale"):
        n.research_decision(*evidence, "IVE")


def test_offline_command_and_tampering(tmp_path, monkeypatch, evidence):
    history, acquisition = evidence
    originals, search = tmp_path / n.ORIGINALS, tmp_path / n.HISTORY
    originals.mkdir()
    search.mkdir()

    def pin(path, data, name):
        raw = json.dumps(data).encode()
        path.write_bytes(raw)
        monkeypatch.setattr(n, name, hashlib.sha256(raw).hexdigest())

    records = []
    for ticker in n.pilot.FUNDS:
        raw = xml(row(100, A if ticker == "IVV" else B))
        path = originals / f"{ticker}-primary_doc.xml"
        path.write_bytes(raw)
        records.append(dict(file=path.name, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
    pin(originals / "requests.json", records, "REQUESTS")
    pin(search / "comparison.json", history, "COMPARISON")
    body = search / "page.body"
    body.write_bytes(b"abcd")
    pin(search / "manifest.json", {body.name: [4, hashlib.sha256(b"abcd").hexdigest()]}, "MANIFEST")
    # Index, submission and XML identity replay is exercised in test_nport_pilot.
    monkeypatch.setattr(n.pilot, "process", lambda folder: acquisition)
    outputs = [tmp_path / f"{i}.json" for i in range(2)]
    for output in outputs:
        assert holdings_evidence.main(["nport-replay", str(tmp_path), str(output)]) == 0
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    result = json.loads(outputs[0].read_bytes())
    assert result["strict_handoff"] is result["strict_backtest_usable"] is False
    assert result["overlap"]["cap_result"] == "pass"
    for fund in result["funds"].values():
        decision = fund["research"]
        assert decision["research_usable"] and not decision["strict_backtest_usable"]
        assert decision["historical_version_verified"] is decision["correction_history_complete"] is None
    with pytest.raises(FileExistsError):
        n.write_report(tmp_path, outputs[0])
    path.write_bytes(raw.replace(B.encode(), A.encode()))
    with pytest.raises(ValueError, match="changed file"):
        n.replay(tmp_path)
    body.write_bytes(b"abce")
    with pytest.raises(ValueError, match="changed history"):
        n.replay(tmp_path)
    (search / "manifest.json").write_bytes(b"{}")
    with pytest.raises(SystemExit):
        holdings_evidence.main(["nport-replay", str(tmp_path), str(tmp_path / "blocked.json")])
    assert not (tmp_path / "blocked.json").exists()
