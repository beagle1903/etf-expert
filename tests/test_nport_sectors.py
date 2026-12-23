"""Synthetic classifications only. No issuer files or vendor access required."""

import hashlib
import json
from decimal import Decimal

import pytest

from etf_expert import holdings_evidence, nport_sectors as sectors


A, B = "US0378331005", "US5949181045"


def record(isin=A, label="One", **changes):
    return dict(isin=isin, as_of=sectors.PERIOD, source="fixture", taxonomy="test",
                version="1", sector=label) | changes


def holding(a, b, cash, *, signed=False):
    return dict(metadata=dict(observation_date=sectors.PERIOD),
                research=dict(research_usable=True, strict_backtest_usable=False,
                              historical_version_verified=None, correction_history_complete=None),
                lower_bound_errors=[], bounds_usable=not signed,
                errors=["unsupported derivative"] if signed else [],
                rows=[dict(row=3, kind="derivative", errors=["unsupported derivative"])] if signed else [],
                balance_usd=dict(netAssets="100", cshNotRptdInCorD=str(cash)),
                resolved_weight_pct=str(a + b), positions={A: str(a), B: str(b)})


def test_reclassification_and_shared_isin():
    history = [record(as_of="2026-09-29"), record(label="Two"),
               record(label="Three", as_of="2026-10-01"), record("outside")]
    mapping = sectors.match_snapshot({A, B}, history)
    assert mapping["basis"]["as_of"] == sectors.PERIOD
    assert mapping["records"] == history
    assert [r["index"] for r in mapping["excluded"]] == [0, 2, 3]
    assert mapping["matches"][A]["record_indices"] == [1]
    assert mapping["matches"][B]["reason"] == "unmatched ISIN"
    for symbol, weight in (("IVV", 35), ("IVE", 45)):
        result = sectors.fund_result(symbol, holding(weight, 5, 95 - weight), mapping)
        assert result["unmatched_isins"] == [B]
        assert result["unclassified_direct_nav_pct"] == 5
        assert result["sector_report"]["status"] == ("pass" if weight == 35 else "fail")
        assert set(result["sector_report"]["sectors"]) == {"two"}


@pytest.mark.parametrize("changes", [
    {"version": "2"}, {"version": None}, {"taxonomy": "other"}, {"source": "other"},
])
def test_no_crosswalk(changes):
    mapping = sectors.match_snapshot({A, B}, [record(), record(B, **changes)])
    assert not mapping["basis"] and "incompatible" in mapping["reason"]
    result = sectors.fund_result("IVE", holding(70, 20, 10), mapping)
    assert result["classified_nav_pct"] == 0 and result["unknown_nav_pct"] == 90
    assert result["sector_report"]["status"] == "unknown"


@pytest.mark.parametrize("records,reason", [
    ([record(), record()], "ambiguous"),
    ([record(), record(label="Two")], "conflicting"),
    ([record(label=" Unknown ")], "missing sector"),
    ([record(label=None)], "missing sector"),
    ([record(as_of="2026-10-01")], "no matching dated evidence"),
])
def test_no_guess(records, reason):
    mapping = sectors.match_snapshot({A}, records)
    match = mapping["matches"][A]
    assert not match["sector"] and reason in match["reason"]
    assert len(match["record_indices"]) + len(mapping["excluded"]) == len(records)


def test_unknown_mass_straddles_cap():
    mapping = sectors.match_snapshot({A, B}, [record(), record(B, "-")])
    result = sectors.fund_result("IVV", holding(35, 10, 55), mapping)
    report = result["sector_report"]
    assert report["status"] == "unknown"
    assert report["equity_denominator_bps_of_portfolio"] == 10000
    assert Decimal(report["cash_bps_of_equity"]) == 5500
    assert Decimal(report["sectors"]["one"]["lower_bps_of_equity"]) == 3500
    assert Decimal(report["sectors"]["one"]["upper_bps_of_equity"]) == 4500
    assert Decimal(report["unseen_sector_upper_bps_of_equity"]) == 1000


def test_signed_nav_cannot_prove_pass_even_with_labels():
    mapping = sectors.match_snapshot({A, B}, [record(), record(B, "Two")])
    result = sectors.fund_result("IVE", holding(34, 30, 36, signed=True), mapping)
    assert not result["bounds_usable"]
    assert result["excluded_rows"][0]["row"] == 3
    assert result["sector_report"]["status"] == "unknown"
    assert result["sector_report"]["sectors"]["one"]["upper_bps_of_equity"] is None


def test_replay_missing_source_and_integrity(tmp_path, monkeypatch):
    report = dict(scope="research only", comparison_date="2026-12-06", strict_handoff=False,
                  strict_backtest_usable=False, funds=dict(IVV=holding(60, 40, 0), IVE=holding(40, 50, 10)))
    path = tmp_path / "input.json"

    def pin_fixture():
        path.write_bytes(json.dumps(report).encode())
        monkeypatch.setattr(sectors, "REPORT_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())

    pin_fixture()
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    for output in (first, second):
        assert holdings_evidence.main(["nport-sectors", str(path), str(output)]) == 0
    assert first.read_bytes() == second.read_bytes()
    result = json.loads(first.read_bytes())
    assert result["comparison"] == "unknown" and result["distinct_equity_isins"] == 2
    assert result["strict_handoff"] is result["strict_backtest_usable"] is False
    assert result["mapping"]["basis"] is None and result["mapping"]["reason"] == sectors.BLOCKER
    for symbol, fund in result["funds"].items():
        assert fund["research"] == report["funds"][symbol]["research"]
        assert fund["unmatched_isins"] == [A, B]
        assert Decimal(fund["unknown_nav_pct"]) == (100 if symbol == "IVV" else 90)
        assert fund["sector_report"]["status"] == "unknown"
        assert fund["sector_report"]["largest_sector_upper_bps_of_equity"] is None
    with pytest.raises(FileExistsError):
        sectors.write_report(path, first)
    path.write_bytes(b"{}")
    with pytest.raises(SystemExit):
        holdings_evidence.main(["nport-sectors", str(path), str(tmp_path / "blocked.json")])
    assert not (tmp_path / "blocked.json").exists()
    report["funds"]["IVV"]["lower_bound_errors"] = ["duplicate equity ISIN requires review"]
    pin_fixture()
    with pytest.raises(ValueError, match="verified September"):
        sectors.replay(path)
