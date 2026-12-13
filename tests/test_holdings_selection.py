"""Holdings-first selection: synthetic security portfolios, never live evidence."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from etf_expert.build_portfolio import build, main
from etf_expert.risk_report import report
from test_build_portfolio import fund, profile


# Distinct, checksum-valid security ISINs. Sector names are synthetic classifications.
A = [("US0378331005", "50", "Technology"), ("US02079K3059", "50", "Communication")]
C = [("US46625H1005", "50", "Financial"), ("US4781601046", "50", "Healthcare")]
D = [("US9311421039", "50", "Consumer"), ("US0846707026", "50", "Financial")]


def setup(tmp_path, portfolios=None, positions=3):
    portfolios = portfolios or {"ITOT": A, "IVV": A, "MLRG": A, "DIVERSE_C": C, "DIVERSE_D": D}
    root = tmp_path / "holdings"
    root.mkdir()
    cohort = dict(comparison_date="2026-12-11", max_age_days=31, funds=list(portfolios), requests=[])
    records = []
    for i, (symbol, holdings) in enumerate(portfolios.items()):
        request = dict(id=f"fund{i}", fund=symbol, url=f"https://issuer.example/{symbol}", adapter="dated-csv")
        cohort["requests"].append(request)
        content = ("Observation Date,2026-12-10\nScope,full\nWeight Unit,percent\nWeight Basis,NAV\n"
                   "Sector Taxonomy,GICS\nTaxonomy Version,2023\nISIN,Type,Weight,Sector\n")
        content += "".join(f"{isin},EQUITY,{weight},{sector}\n" for isin, weight, sector in holdings)
        raw = content.encode()
        (root / f"fund{i}.raw").write_bytes(raw)
        (root / f"fund{i}.json").write_text(json.dumps(dict(request=request, started="2026-12-11T12:00:00+00:00",
             finished="2026-12-11T12:00:01+00:00", error=None, status=200, bytes=len(raw), sha256=sha256(raw).hexdigest())))
        records.append(fund(symbol, 3 if i < 3 else 9 + i, identifier=fund(chr(65+i), 0)["identifier"]["value"]))
    (root / "cohort.json").write_text(json.dumps(cohort))
    for record in records:
        record["listing"].update(market="US", venue="P")
        record["trading_currency"] = "USD"
    rules = profile()
    rules.update(market="US", currency="USD")
    rules.pop("selection_mode")
    rules["as_of"] = "2026-12-11"
    rules["allocations"][0]["positions"] = positions
    return records, rules, root


def test_default_replaces_three_overlapping_benchmarks_with_actual_diversification(tmp_path):
    records, rules, root = setup(tmp_path)
    result = build(records, rules, holdings_run=root)
    assert result["status"] == "allocated"
    chosen = {p["symbol"] for p in result["positions"]}
    assert len(chosen & {"ITOT", "IVV", "MLRG"}) == 1
    assert chosen >= {"DIVERSE_C", "DIVERSE_D"}
    assert result["selection_policy"]["effective_caps"] == {"max_pairwise_overlap_bps": 5000, "max_sector_weight_bps": 4000}
    assert result["diversification"]["selected_score"][0] == "0"
    assert any(p["upper_pct"] == "100" and p["status"] == "fail" for p in result["diversification"]["pair_checks"])
    assert result["counts"]["requested"] == result["counts"]["eligible"] == result["counts"]["holdings_supported"] == 5
    assert result["diversification"]["requested"] == {}
    assert "max_pairwise_overlap_bps" not in rules
    assert sum(p["weight_bps"] for p in result["positions"]) == 10000
    assert result == build(records[::-1], rules, holdings_run=root)
    # The risk report replays the same new policy and uses its effective default caps.
    saved = json.loads(json.dumps(result))
    risk = report(records, rules, saved, holdings_run=root)
    controls = {c["control"]: c for c in risk["compliance"]}
    assert controls["max_pairwise_overlap_bps"]["status"] == "pass"
    assert controls["max_sector_weight_bps"]["status"] == "pass"


def test_overlap_objective_precedes_fee_and_ignores_benchmark_spelling(tmp_path):
    # A/B overlap 50%; A/C overlap zero. All are within explicitly relaxed sector caps.
    b = [("US0378331005", "50", "Technology"), ("US9311421039", "50", "Consumer")]
    records, rules, root = setup(tmp_path, {"A": A, "B": b, "C": C}, positions=2)
    records[2]["annual_fees"][0]["annual_basis_points"] = 20
    for rec in records:
        rec["exposure"] = "Exactly the same benchmark label"
    rules["max_sector_weight_bps"] = 10000
    result = build(records, rules, holdings_run=root)
    assert {r["symbol"] for r in result["positions"]} == {"A", "C"}
    assert result["diversification"]["selected_score"][:2] == ["0", "2500"]


def test_sector_concentration_precedes_fee_when_overlap_ties(tmp_path):
    # A/C and A/D both have zero overlap; C has a concentrated sector.
    concentrated = [(isin, weight, "Technology") for isin, weight, _ in C]
    records, rules, root = setup(tmp_path, {"A": A, "C": concentrated, "D": D}, positions=2)
    records[0]["annual_fees"][0]["annual_basis_points"] = 1
    records[1]["annual_fees"][0]["annual_basis_points"] = 1
    records[2]["annual_fees"][0]["annual_basis_points"] = 20
    rules["max_sector_weight_bps"] = 10000
    result = build(records, rules, holdings_run=root)
    assert {r["symbol"] for r in result["positions"]} == {"A", "D"}
    assert result["diversification"]["selected_score"][:2] == ["0", "2500"]


def test_no_holdings_means_withheld_not_three_fee_sorted_funds(tmp_path):
    records, rules, _ = setup(tmp_path)
    result = build(records, rules)
    assert result["status"] == "unknown_evidence"
    assert not result["positions"]
    assert result["cash"]["initial_unallocated_cents"] == 100001
    assert len(result["diversification"]["candidate_evidence"]) == len(records)
    legacy = build(records, rules, selection_mode="legacy_fee")
    assert [p["symbol"] for p in legacy["positions"]] == ["ITOT", "IVV", "MLRG"]
    assert "selection_policy" not in legacy


@pytest.mark.parametrize("variant", ["stale", "future", "different_date", "bad_hash", "partial", "taxonomy"])
def test_missing_incompatible_or_uncertain_evidence_never_passes(tmp_path, variant):
    records, rules, root = setup(tmp_path, {"A": A, "C": C}, positions=2)
    path = root / "fund1.raw"
    data = path.read_bytes()
    changes = {"stale": (b"2026-12-10", b"2025-12-10"), "future": (b"2026-12-10", b"2026-12-12"),
               "different_date": (b"2026-12-10", b"2026-12-09"), "partial": (b"50", b"10"),
               "taxonomy": (b"GICS", b"ICB")}
    if variant != "bad_hash":
        data = data.replace(*changes[variant])
        meta_path = root / "fund1.json"
        meta = json.loads(meta_path.read_text())
        meta.update(bytes=len(data), sha256=sha256(data).hexdigest())
        meta_path.write_text(json.dumps(meta))
    else:
        data += b"changed"
    path.write_bytes(data)
    result = build(records, rules, holdings_run=root)
    assert result["status"] == "unknown_evidence"
    assert not result["positions"]


def test_partial_coverage_keeps_full_universe_and_reports_exclusions(tmp_path):
    records, rules, root = setup(tmp_path)
    missing = fund("NO_CACHE", 0)
    missing["listing"].update(market="US", venue="P")
    missing["trading_currency"] = "USD"
    records.append(missing)
    result = build(records, rules, holdings_run=root)
    assert result["status"] == "allocated"
    assert result["counts"]["eligible"] == 6
    assert result["counts"]["holdings_supported"] == 5
    missing = next(x for x in result["diversification"]["candidate_evidence"] if x["symbol"] == "NO_CACHE")
    assert not missing["usable_holdings"] and "absent" in missing["reason"]
    assert "NO_CACHE" not in {p["symbol"] for p in result["positions"]}


def test_search_limit_withholds_even_if_feasible_portfolio_already_found(tmp_path, monkeypatch):
    from etf_expert import diversification
    records, rules, root = setup(tmp_path)
    monkeypatch.setattr(diversification, "MAX_ALTERNATIVES", 9)
    result = build(records, rules, holdings_run=root)
    assert result["status"] == "search_limit"
    assert not result["positions"]
    assert any(x["status"] == "pass" for x in result["diversification"]["alternatives"])


def test_cli_defaults_to_holdings_and_has_explicit_legacy_replay(tmp_path):
    records, rules, _ = setup(tmp_path)
    snapshot, settings, output = [tmp_path / f"{name}.json" for name in ["snapshot", "profile", "output"]]
    snapshot.write_text(json.dumps({"records": records}))
    settings.write_text(json.dumps(rules))
    args = [str(snapshot), str(settings), "--output", str(output)]
    assert main(args) == 1
    assert json.loads(output.read_text())["status"] == "unknown_evidence"
    assert main(args + ["--selection-mode", "legacy_fee"]) == 0
    assert json.loads(output.read_text())["counts"]["selected"] == 3


def test_invalid_mode_and_impossible_caps_do_not_relax_rules(tmp_path):
    records, rules, root = setup(tmp_path)
    with pytest.raises(ValueError, match="selection_mode"):
        build(records, rules | {"selection_mode": "anything"})
    result = build(records, rules | {"max_fund_weight_bps": 3000}, holdings_run=root)
    assert result["status"] == "infeasible" and not result["positions"]


def test_fees_break_only_equal_diversification_scores(tmp_path):
    records, rules, root = setup(tmp_path, {"A": A, "C": C, "D": D}, positions=2)
    for rec, fee in zip(records, [3, 9, 4], strict=True):
        rec["annual_fees"][0]["annual_basis_points"] = fee
    result = build(records, rules, holdings_run=root)
    assert {p["symbol"] for p in result["positions"]} == {"A", "D"}
    assert result["diversification"]["selected_score"][2] == {"equity": "3.5"}


def test_explicit_caps_override_defaults_without_a_hidden_fallback(tmp_path):
    records, rules, root = setup(tmp_path, {"A": A, "B": A, "C": A})
    assert build(records, rules, holdings_run=root)["status"] == "infeasible"
    relaxed = rules | {"max_pairwise_overlap_bps": 10000, "max_sector_weight_bps": 10000}
    result = build(records, relaxed, holdings_run=root)
    assert result["status"] == "allocated"
    assert result["selection_policy"]["effective_caps"] == {
        "max_pairwise_overlap_bps": 10000, "max_sector_weight_bps": 10000}
    assert result["diversification"]["selected_score"][0] == "100"
