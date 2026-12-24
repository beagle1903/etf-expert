"""Synthetic checks for the September evidence pilot. No issuer data required."""

import json
from decimal import Decimal
from itertools import combinations

import pytest

from etf_expert import aligned_holdings as pilot, holdings_evidence as holdings


def test_symbol_and_class_checks_include_excluded_listings():
    fund = dict(symbol="A", venue="P", identity="CUSIP:example", currency="USD", market="US",
                strategy="equity", exposure="example", share_class="C1")
    row = dict(fund, screen_status="passed")
    other = dict(row, screen_status="unknown", venue="Q", identity=None)

    def matches(extra):
        checks = pilot.identities([row, extra], {"A": fund})
        return checks["funds"]["A"]["unique_eligible_link"]

    assert matches(dict(other, market="DE"))
    assert not matches(other)
    assert not matches(dict(other, symbol="B", identity=row["identity"]))
    assert not matches(dict(row, screen_status="failed"))
    broken = pilot.identities([dict(row, venue="Q")], {"A": fund})
    assert not broken["funds"]["A"]["unique_eligible_link"]
    second = dict(fund, symbol="B", identity="CUSIP:second")
    duplicate = pilot.identities([row, dict(second, screen_status="passed")], {"A": fund, "B": second})
    assert not any(r["unique_eligible_link"] for r in duplicate["funds"].values())


def test_five_fund_denominator_and_one_sided_rejection():
    symbols = list("ABCDEFGHIJ")
    pairs = {f"{a}/{b}": dict(cap_result="unknown") for a, b in combinations(symbols, 2)}
    pairs["A/B"]["cap_result"] = "fail"
    result = pilot.five_fund_checks(symbols, pairs, lambda _: pilot.sector_input(None, "missing evidence"))
    assert result["total"] == 252
    assert result["fully_evaluable"] == 0
    assert result["results"] == {"fail": 56, "unknown": 196}
    assert len(result["combinations"]["A/B/C/D/E"]["unknown_pairs"]) == 9
    assert len(result["combinations"]["B/C/D/E/F"]["unknown_pairs"]) == 10


def test_five_fund_full_equity_denominator():
    pairs = {f"{a}/{b}": dict(cap_result="pass") for a, b in combinations("ABCDE", 2)}

    def sources(symbol):
        return ("2026-09-30", "test", "v1"), {symbol: Decimal(100)}, Decimal(0), None

    result = pilot.five_fund_checks("ABCDE", pairs, sources)
    assert result["fully_evaluable"] == 1 and result["results"] == {"pass": 1}
    concentrated = pilot.five_fund_checks("ABCDE", pairs, lambda _: sources("A"))
    assert concentrated["results"] == {"fail": 1}


def test_xml_replay_rejects_substitution_and_live_collection(tmp_path):
    req = dict(fund="IVV", id="a", url="https://example.org/filing", requested_date=pilot.PERIOD,
               adapter="nport-research")
    with pytest.raises(ValueError, match="reviewed September"):
        holdings.parse(b"<unreviewed/>", req)
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps(dict(funds=["IVV"], requests=[req], comparison_date="2026-12-06",
                                      max_age_days=180)))
    with pytest.raises(ValueError, match="frozen replay only"):
        holdings.collect(cohort, tmp_path / "new")
    assert not (tmp_path / "new").exists()


def test_changed_input_rejected_before_replay(tmp_path, monkeypatch):
    raw = json.dumps({"plan.json": pilot.digest(b"original")}).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(pilot, "MANIFEST", pilot.digest(raw))
    (tmp_path / "plan.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed input plan.json"):
        pilot.replay(tmp_path)
    (tmp_path / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed manifest.json"):
        pilot.replay(tmp_path)


def test_table_checks_date_identity_and_row_differences(tmp_path):
    (tmp_path / "live").mkdir()
    base = tmp_path / "live/a-all"
    fields = dict(asOfDate=dict(value=20260930),
                  issueName=dict(label="Name", value=["A  B"], formattedValue=["A  B"]),
                  isin=dict(label="ISIN", value=["invalid"], formattedValue=["invalid"]))
    table = dict(productId=1, fundName="Test",
                 pageScopeData=dict(ticker="A", portfolioId="1", productName="Test"),
                 componentsByNameMap=dict(holdings=dict(containersByNameMap=dict(
                     all=dict(dataPointsByNameMap=fields)))))
    csv = dict(request=dict(title="Test"), rows=[dict(row=1, raw=dict(Name="A B"))])

    def check(product="1"):
        raw = json.dumps(table).encode()
        base.with_suffix(".raw").write_bytes(raw)
        base.with_suffix(".json").write_text(json.dumps(dict(status=200, error=None, bytes=len(raw),
                                                            sha256=pilot.digest(raw))))
        return pilot.check_table(tmp_path, dict(symbol="A", product=product), csv)

    result = check()
    assert result["differences"] == [dict(row=1, field="Name", whitespace_only=True)]
    assert result["valid_isin_rows"] == 0
    with pytest.raises(ValueError, match="product or date"):
        check("2")
    fields["asOfDate"]["value"] = 20261130
    with pytest.raises(ValueError, match="product or date"):
        check()
