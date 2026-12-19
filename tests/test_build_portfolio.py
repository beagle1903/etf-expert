from copy import deepcopy
import hashlib
from pathlib import Path
import json
import shutil
import sys

import pytest


sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from build_portfolio import build


def fund(symbol, fee, *, exposure=None, identifier=None, strategy="equity"):
    source = {"url": "https://fund.example/evidence"}
    return {
        "listing": {"market": "EU", "venue": "XETR", "symbol": symbol, "strategy": strategy},
        "identifier": {"type": "ISIN", "value": identifier or f"IE000000{ord(symbol[0]):03d}0"},
        "trading_currency": "EUR", "listing_source": source, "fee_and_exposure_source": source,
        "exposure": exposure or f"Benchmark {symbol}",
        "annual_fees": [{"metric": "ter", "annual_basis_points": fee, "as_of": "2026-11-06"}],
        "bond_risk": {
            "duration_years": "4.30", "duration_method": "effective", "duration_as_of": "2026-11-06",
            "credit_weights_percent": {"BBB": "98", "BB": "1", "Not Rated": "1"},
            "credit_as_of": "2026-10-31", "source": source,
        } if strategy == "bond" else None,
    }


def profile():
    return {
        "as_of": "2026-11-18", "market": "EU", "currency": "EUR", "selection_mode": "legacy_fee",
        "initial_cash": "1000.01", "recurring_cash": "0.02",
        "allocations": [{"strategy": "equity", "positions": 3, "weight_bps": 10000, "fee_metric": "ter"}],
    }


def test_full_scope_fee_sorting_and_exact_rounding():
    funds = [fund("C", 15), fund("B", 15), fund("A", 20), fund("Z", 5)]
    result = build(funds, profile())
    assert result == build(list(reversed(funds)), profile())
    assert result["counts"]["requested"] == result["counts"]["eligible"] == 4
    assert result["counts"]["shortlisted"] is None
    positions = result["positions"]
    assert [p["symbol"] for p in positions] == ["Z", "B", "C"]
    assert [p["weight_bps"] for p in positions] == [3334, 3333, 3333]
    assert [p["initial_cash_cents"] for p in positions] == [33341, 33330, 33330]
    assert [p["recurring_cash_cents"] for p in positions] == [1, 1, 0]
    assert result["cash"]["initial_allocated_cents"] == 100001
    assert result["cash"]["recurring_allocated_cents"] == 2


def test_same_class_and_equal_exposure_share_the_capacity():
    one = fund("A", 10, exposure="Same benchmark")
    duplicate = fund("B", 12, exposure=" same   benchmark ", identifier=one["identifier"]["value"])
    related = fund("C", 13, exposure="Same benchmark")
    rows = [one, duplicate, related, fund("D", 15), fund("E", 20)]
    result = build(rows, profile())
    assert [p["symbol"] for p in result["positions"]] == ["A", "D", "E"]
    candidates = {r["symbol"]: r for r in result["candidates"]}
    assert candidates["B"]["selection"] == "share class already selected"
    assert candidates["C"]["selection"] == "exposure label already selected in this asset class"
    duplicate["exposure"] = "Inconsistent benchmark claim"
    result = build(rows, profile())
    assert [p["symbol"] for p in result["positions"]] == ["C", "D", "E"]
    assert {r["symbol"] for r in result["candidates"] if r["screen_status"] == "unknown"} == {"A", "B"}


def test_bond_limits_and_explicit_exclusions_change_the_positions():
    equities = [fund(s, 15) for s in "ABC"]
    bonds = [fund("D", 10, strategy="bond"), fund("E", 11, strategy="bond"), fund("F", 12, strategy="bond")]
    bonds[0]["bond_risk"]["duration_years"] = "4.31"
    bonds[2]["bond_risk"]["credit_weights_percent"] = {"BBB": "99", "BB": "1"}
    item = profile()
    item["excluded_symbols"] = ["a"]
    item["allocations"] = [
        {"strategy": "equity", "positions": 2, "weight_bps": 6001, "fee_metric": "ter"},
        {"strategy": "bond", "positions": 1, "weight_bps": 3999, "fee_metric": "ter", "fee_cap_bps": 12,
         "max_duration_years": "4.30", "max_below_ig_pct": "1"},
    ]
    result = build(equities + bonds, item)
    assert [p["symbol"] for p in result["positions"]] == ["F", "B", "C"]
    assert [p["weight_bps"] for p in result["positions"]] == [3999, 3001, 3000]
    rows = {r["symbol"]: r for r in result["candidates"]}
    assert rows["A"]["screen_status"] == rows["D"]["screen_status"] == "failed"
    assert rows["E"]["screen_status"] == "unknown"
    assert result["counts"]["eligible"] == 3


def test_infeasible_profile_keeps_reasons_and_withholds_cash():
    item = profile()
    item["allocations"] = [
        {"strategy": "equity", "positions": 1, "weight_bps": 9000, "fee_metric": "ter"},
        {"strategy": "bond", "positions": 1, "weight_bps": 1000, "fee_metric": "ter"},
    ]
    result = build([fund("A", 0), fund("B", 0)], item)
    assert result["status"] == "infeasible" and result["positions"] == []
    assert result["counts"]["requested"] == 2 and result["counts"]["eligible"] == 2
    assert result["cash"]["initial_allocated_cents"] == 0
    assert result["cash"]["initial_unallocated_cents"] == 100001
    assert result["blockers"] == ["bond needs 1 distinct positions and only 0 fit the rules"]


def test_saved_portfolio_retains_dated_evidence_with_shared_source_url():
    item = profile()
    item["allocations"] = [
        {"strategy": "bond", "positions": 1, "weight_bps": 10000, "fee_metric": "ter", "hedged_to": "EUR"},
    ]
    record = fund("A", 12, strategy="bond")
    record["listing_source"]["collected_at_utc"] = "2026-11-18T08:00:00Z"
    record["currency_hedge"] = {
        "target": "EUR", "as_of": "2026-11-06",
        "source": {**record["listing_source"], "collected_at_utc": "2026-11-18T09:00:00Z"},
    }
    result = json.loads(json.dumps(build([record], item)))
    assert result["status"] == "allocated"
    for row in (result["candidates"][0], result["positions"][0]):
        assert row["sources"] == ["https://fund.example/evidence"]
        assert row["evidence"] == record
        assert "reported bond hedge matches EUR" in row["reasons"]


def test_invalid_profile_reports_inexact_cash_and_invalid_weights():
    item = profile()
    wrong_cash = deepcopy(item)
    wrong_cash["initial_cash"] = "1000.001"
    with pytest.raises(ValueError, match="decimal places"):
        build([], wrong_cash)
    item["allocations"][0]["weight_bps"] = 9000
    with pytest.raises(ValueError, match="sum to 10,000"):
        build([], item)


@pytest.mark.parametrize("field,value", [
    ("risk_tolerance", None), ("risk_tolerance", "Medium"), ("risk_tolerance", []),
    ("investment_horizon_months", None), ("investment_horizon_months", True),
    ("investment_horizon_months", 0), ("investment_horizon_months", 1201),
    ("investment_horizon_months", 36.0), ("investment_horizon_months", "36"),
])
def test_invalid_preferences_are_not_silently_unspecified(field, value):
    with pytest.raises(ValueError, match=field):
        build([], {**profile(), field: value})


@pytest.mark.parametrize("months,cap,duration,credit", [
    (1, 0, "1", "0"), (35, 0, "1", "0"),
    (36, 6000, "3", "10"), (83, 6000, "3", "10"),
    (84, 10000, None, None), (1200, 10000, None, None),
])
def test_horizon_boundaries_control_equity_and_bond_rules(months, cap, duration, credit):
    item = profile()
    item["investment_horizon_months"] = months
    item["allocations"] = [{"strategy": "bond", "positions": 1, "weight_bps": 10000, "fee_metric": "ter"}]
    result = build([fund("D", 10, strategy="bond")], item)
    policy = result["preference_policy"]
    constraints = policy["effective_constraints"]
    assert constraints["max_equity_weight_bps"] == cap
    assert constraints["allocations"][0]["max_duration_years"] == duration
    assert constraints["allocations"][0]["max_below_ig_pct"] == credit
    assert result["status"] == ("allocated" if months >= 84 else "infeasible")


def balanced_profile(**preferences):
    return {**profile(), **preferences, "allocations": [
        {"strategy": "equity", "positions": 1, "weight_bps": 3000, "fee_metric": "ter"},
        {"strategy": "bond", "positions": 1, "weight_bps": 7000, "fee_metric": "ter"},
    ]}


def test_risk_and_horizon_independently_change_selection_on_same_cohort():
    long_bond = fund("D", 5, strategy="bond")
    short_bond = fund("E", 10, strategy="bond")
    short_bond["bond_risk"].update(duration_years="2", credit_weights_percent={"AAA": "100"})
    records = [fund("A", 5), long_bond, short_bond]
    for preferences, expected in [({"risk_tolerance": "high"}, "D"),
                                  ({"risk_tolerance": "medium"}, "D"),
                                  ({"risk_tolerance": "low"}, "E"),
                                  ({"investment_horizon_months": 84}, "D"),
                                  ({"investment_horizon_months": 36}, "E")]:
        item = balanced_profile(**preferences)
        original = deepcopy(item)
        result = build(records, item)
        assert result["status"] == "allocated"
        assert [p["symbol"] for p in result["positions"]] == [expected, "A"]
        assert [p["weight_bps"] for p in result["positions"]] == [7000, 3000]
        assert result["counts"]["requested"] == 3
        assert item == original


def test_combined_preferences_and_explicit_bond_caps_use_strictest_limits():
    item = balanced_profile(risk_tolerance="low", investment_horizon_months=36)
    item["allocations"][1].update(max_duration_years=2, max_below_ig_pct=50, hedged_to="EUR")
    result = build([], item)
    limits = result["preference_policy"]["effective_constraints"]
    assert limits["max_equity_weight_bps"] == 3000
    assert limits["allocations"][1]["max_duration_years"] == "2"
    assert limits["allocations"][1]["max_below_ig_pct"] == "0"
    assert limits["allocations"][1]["hedged_to"] == "EUR"
    assert result["preference_policy"]["weight_check"] == "passed"
    assert result["status"] == "infeasible"  # No eligible funds; a weight pass is not an allocation pass.


@pytest.mark.parametrize("preferences", [{"risk_tolerance": "medium"}, {"investment_horizon_months": 83},
                                         {"risk_tolerance": "high", "investment_horizon_months": 1}])
def test_conflicting_weights_withhold_cash_and_keep_all_candidates(preferences):
    item = {**profile(), **preferences}
    records = [fund(s, 10) for s in "ABC"]
    result = build(records, item)
    assert result["status"] == "infeasible" and not result["positions"]
    assert "Requested equity weight 10000 bp exceeds" in result["blockers"][0]
    assert result["preference_policy"]["weight_check"] == "failed"
    assert result["cash"]["initial_unallocated_cents"] == 100001
    assert result["cash"]["recurring_unallocated_cents"] == 2
    assert result["counts"]["requested"] == 3
    assert all(not row["selected"] and "withheld" in row["selection"] for row in result["candidates"])


def test_missing_bond_risk_evidence_cannot_pass_preferences_and_legacy_has_no_policy():
    item = balanced_profile(risk_tolerance="low")
    bond = fund("D", 5, strategy="bond")
    bond["bond_risk"] = None
    result = build([fund("A", 5), bond], item)
    row = next(row for row in result["candidates"] if row["symbol"] == "D")
    assert result["status"] == "infeasible" and row["screen_status"] == "unknown"
    assert result["preference_policy"]["requested"]["investment_horizon_months"] is None
    assert result["preference_policy"]["version"] == "illustrative-preferences-v1"
    assert "preference_policy" not in build([fund(s, 5) for s in "ABC"], profile())


@pytest.mark.parametrize("risk,equity", [("low", 3000), ("medium", 6000)])
def test_equity_cap_is_inclusive_and_one_bp_above_is_infeasible(risk, equity):
    item = balanced_profile(risk_tolerance=risk)
    bond = fund("D", 5, strategy="bond")
    bond["bond_risk"].update(duration_years="1", credit_weights_percent={"AAA": "100"})
    item["allocations"][0]["weight_bps"] = equity
    item["allocations"][1]["weight_bps"] = 10000 - equity
    assert build([fund("A", 5), bond], item)["status"] == "allocated"
    item["allocations"][0]["weight_bps"] += 1
    item["allocations"][1]["weight_bps"] -= 1
    assert build([fund("A", 5), bond], item)["preference_policy"]["weight_check"] == "failed"


def test_short_horizon_can_allocate_bonds_but_low_tolerance_rejects_credit_risk():
    item = profile()
    item.update(investment_horizon_months=1, risk_tolerance="high")
    item["allocations"] = [{"strategy": "bond", "positions": 1, "weight_bps": 10000, "fee_metric": "ter"}]
    bond = fund("D", 5, strategy="bond")
    bond["bond_risk"].update(duration_years="1", credit_weights_percent={"AAA": "100"})
    assert build([bond], item)["status"] == "allocated"
    bond["bond_risk"]["duration_years"] = "1.01"
    assert build([bond], item)["status"] == "infeasible"
    item = balanced_profile(risk_tolerance="low")
    bond["bond_risk"].update(duration_years="2", credit_weights_percent={"AAA": "99", "BB": "1"})
    result = build([fund("A", 5), bond], item)
    assert result["status"] == "infeasible"
    assert any("below-investment-grade weight 1% exceeds 0%" in reason
               for row in result["candidates"] for reason in row["reasons"])


def test_gross_fallback_requires_absent_primary_and_keeps_actual_basis():
    p = profile()
    a = p["allocations"][0]
    a.update(positions=1, fee_metric="expense_ratio", fee_cap_bps=25)
    r = fund("A", 25)
    gross = r["annual_fees"][0]
    gross["metric"] = "gross_expense_ratio"
    assert not build([r], p)["positions"]
    a["allow_gross_fallback"] = True
    assert build([r], p)["positions"][0]["ranking_fee_metric"] == "gross_expense_ratio"
    primary = dict(gross, metric="expense_ratio", annual_basis_points=12)
    r["annual_fees"] = [gross, primary]
    assert build([r], p)["positions"][0]["ranking_fee_metric"] == "expense_ratio"
    for claim, other_fees in ((primary, [gross]), (gross, [])):
        r["annual_fees"] = [claim, dict(claim, annual_basis_points=13), *other_fees]
        result = build([r], p)
        row = result["candidates"][0]
        assert row["screen_status"] == "unknown"
        assert row["ranking_fee_metric"] == claim["metric"]
        assert "conflicting fee amounts" in row["reasons"][0]
        assert not result["positions"]


@pytest.mark.parametrize("changes, status, reason", [
    ({"annual_basis_points": 26}, "failed", "exceeds 25 bp"),
    ({"as_of": "2025-01-01"}, "unknown", "days old"),
    ({"as_of": None}, "unknown", "no fee observation"),
    ({"as_of": "2027-01-01"}, "unknown", "no fee observation"),
    ({"source": {"url": ""}}, "unknown", "fee source missing"),
    ({"annual_basis_points": -1}, "unknown", "invalid fee amount"),
    ({"raw_percent": "0.15"}, "unknown", "unit conversion"),
])
def test_gross_fallback_cannot_bypass_bad_primary_or_gross(changes, status, reason):
    p = profile()
    p["allocations"][0].update(positions=1, fee_metric="expense_ratio", fee_cap_bps=25,
                               allow_gross_fallback=True)
    r = fund("A", 10)
    gross = dict(r["annual_fees"][0], metric="gross_expense_ratio")
    for metric in ("expense_ratio", "gross_expense_ratio"):
        r["annual_fees"] = [dict(gross, metric=metric, **changes)]
        if metric == "expense_ratio":
            r["annual_fees"].append(gross)
        result = build([r], p)
        row = result["candidates"][0]
        assert row["ranking_fee_metric"] == metric
        assert row["screen_status"] == status
        assert any(reason in message for message in row["reasons"])
        assert not result["positions"]


def test_gross_fallback_screens_and_ranks_before_waivers_and_keeps_other_metrics_separate():
    p = profile()
    p["allocations"][0].update(positions=1, fee_metric="expense_ratio", fee_cap_bps=25,
                               allow_gross_fallback=True)
    waived, cheaper, over, net_only, ter_only = [fund(s, 9) for s in "ABCDE"]
    net = dict(waived["annual_fees"][0], metric="net_expense_ratio", annual_basis_points=20)
    for record, gross in ((waived, 22), (over, 26)):
        record["annual_fees"] = [net, dict(net, metric="gross_expense_ratio", annual_basis_points=gross)]
    cheaper["annual_fees"] = [dict(net, metric="expense_ratio", annual_basis_points=21)]
    net_only["annual_fees"] = [net]
    result = build([waived, cheaper, over, net_only, ter_only], p)
    rows = {row["symbol"]: row for row in result["candidates"]}
    assert [row["symbol"] for row in result["positions"]] == ["B"]
    assert rows["A"]["ranking_fee_metric"] == "gross_expense_ratio"
    assert rows["A"]["ranking_fee_bps"] == "22"
    assert rows["C"]["screen_status"] == "failed"
    for symbol in ("D", "E"):
        assert rows[symbol]["screen_status"] == "unknown"
        assert "requested fee metric missing" in rows[symbol]["reasons"][0]


def test_group_selection_preserves_eligibility_and_withholds_incomplete_allocations():
    p = profile()
    a = p["allocations"][0]
    a.update(positions=2, exposure_groups={"US": ["benchmark A", "Benchmark  B"], "other": ["Benchmark D"]})
    funds = [fund(s, i) for i, s in enumerate("ABCD", 1)]
    result = build(funds, p)
    assert result["counts"]["eligible"] == 4
    assert [(r["symbol"], r["exposure_group"]) for r in result["positions"]] == [("A", "US"), ("D", "other")]
    assert result == build(funds[::-1], p)
    assert build(funds[:3], p)["status"] == "infeasible"
    assert not build(funds[:3], p)["positions"]


@pytest.mark.parametrize("options", [
    {"allow_gross_fallback": True}, {"allow_gross_fallback": "yes"},
    {"exposure_groups": {}}, {"exposure_groups": {"a": ["X"], "b": [" x "]}},
    {"exposure_groups": {"a": "X"}}, {"exposure_groups": {"a": [" "]}},
])
def test_reject_invalid_optional_selection_rules(options):
    p = profile()
    p["allocations"][0].update(options)
    with pytest.raises(ValueError):
        build([], p)


@pytest.mark.parametrize("flag", ["expense_ratio", "fee", "gross_expense_ratio"])
def test_gross_fallback_respects_conflict_flags_without_primary_claim(flag):
    p = profile()
    p["allocations"][0].update(
        positions=1, fee_metric="expense_ratio", fee_cap_bps=25,
        allow_gross_fallback=True,
    )
    r = fund("A", 10)
    r["annual_fees"][0]["metric"] = "gross_expense_ratio"
    assert build([r], p)["counts"]["eligible"] == 1
    r["conflicts"] = [flag]
    result = build([r], p)
    assert result["counts"]["eligible"] == 0
    assert not result["positions"]
    assert result["candidates"][0]["screen_status"] == "unknown"


@pytest.mark.parametrize("key,value", [
    ("max_fund_weight_bps", 0), ("max_fund_weight_bps", True),
    ("max_sector_weight_bps", 10001), ("max_sector_weight_bps", 50.0),
    ("max_pairwise_overlap_bps", None), ("max_pairwise_overlap_bps", "5000"),
])
def test_diversification_caps_require_integer_basis_points(key, value):
    with pytest.raises(ValueError, match=key):
        build([], {**profile(), key: value})


def diversification_profile(**caps):
    result = profile()
    result["as_of"] = "2026-12-11"
    result["allocations"][0]["positions"] = 2
    return result | caps


def synthetic_fund(symbol, fee, **options):
    codes = {"SYNTH_A": "A", "SYNTH_B": "B", "SYNTH_PARTIAL": "C"}
    identifier = fund(codes[symbol], fee)["identifier"]["value"]
    return fund(symbol, fee, identifier=identifier, **options)


def synthetic_holdings():
    return Path(__file__).parent / "fixtures" / "holdings-evidence"


def staged_holdings(tmp_path, **replacements):
    """Build a separate synthetic cache and update digests for changed observations."""
    root = tmp_path / "holdings"
    shutil.copytree(synthetic_holdings(), root)
    for source, changes in replacements.items():
        path = root / f"{source}.raw"
        raw = path.read_bytes()
        for before, after in changes:
            assert before in raw
            raw = raw.replace(before, after)
        path.write_bytes(raw)
        request_path = path.with_suffix(".json")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        request_path.write_text(json.dumps(request | {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}),
                                encoding="utf-8")
    return root


def test_controlled_legacy_behavior_and_equal_weight_cap():
    records = [fund("A", 1), fund("B", 2), fund("C", 3)]
    legacy = profile()
    result = build(records, legacy)
    assert "diversification" not in result
    at_cap = build(records, legacy | {"max_fund_weight_bps": 3334})
    assert at_cap["positions"] == result["positions"]
    blocked = build(records, legacy | {"max_fund_weight_bps": 3333})
    assert blocked["status"] == "infeasible"
    assert blocked["diversification"]["fund_weight"]["maximum_required_bps"] == 3334
    assert blocked["diversification"]["fund_weight"]["status"] == "fail"
    assert blocked["cash"]["initial_unallocated_cents"] == 100001
    assert blocked["cash"]["recurring_unallocated_cents"] == 2
    assert blocked["counts"]["eligible"] == 3


def test_diversification_reports_known_overlap_and_aggregate_sector_breach():
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2)]
    item = diversification_profile(max_pairwise_overlap_bps=4999, max_sector_weight_bps=7499)
    result = build(records, item, holdings_run=synthetic_holdings())
    diagnostics = result["diversification"]
    assert result["status"] == "infeasible"
    trial, = diagnostics["alternatives"]
    pair, = diagnostics["pair_checks"]
    assert pair["exact_pct"] == "50" and pair["observation_date"] == "2026-12-10"
    assert pair["status"] == trial["overlap_status"] == "fail"
    assert trial["pair_check_indexes"] == [0]
    sector = trial["sectors"]
    assert sector["status"] == "fail"
    assert sector["equity_denominator_bps_of_portfolio"] == 10000
    assert sector["largest_sector_lower_bps_of_equity"] == "7500"
    assert sector["sectors"]["technology"]["upper_bps_of_portfolio"] == "7500"
    assert build(records, item | {"max_pairwise_overlap_bps": 5000, "max_sector_weight_bps": 7500},
                 holdings_run=synthetic_holdings())["status"] == "allocated"


def test_controlled_search_finds_later_verified_combination(tmp_path):
    root = staged_holdings(tmp_path, synthetic2=[
        (b"ICB", b"GICS"), (b"US0378331005,EQUITY,60,Technology", b"US02079K3059,EQUITY,60,Communication"),
    ])
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2), synthetic_fund("SYNTH_PARTIAL", 3)]
    item = diversification_profile(max_pairwise_overlap_bps=4000, max_sector_weight_bps=7000)
    result = build(records, item, holdings_run=root)
    assert result == build(list(reversed(records)), item, holdings_run=root)
    assert result["status"] == "allocated"
    assert [p["symbol"] for p in result["positions"]] == ["SYNTH_A", "SYNTH_PARTIAL"]
    diagnostics = result["diversification"]
    assert [x["status"] for x in diagnostics["alternatives"]] == ["fail", "pass"]
    chosen = diagnostics["alternatives"][-1]
    pair = diagnostics["pair_checks"][chosen["pair_check_indexes"][0]]
    assert (pair["lower_pct"], pair["upper_pct"], pair["exact_pct"]) == ("0", "40", None)
    assert chosen["sectors"]["unknown_bps_of_equity"] == "2000"
    assert chosen["sectors"]["largest_sector_upper_bps_of_equity"] == "7000"
    assert result["allocation_capacity"]["equity"]["fee_at_selection_cutoff_bps"] == "3"


def test_controlled_alternatives_obey_exposure_groups(tmp_path):
    root = staged_holdings(tmp_path, synthetic2=[
        (b"top-ten", b"full"),
        (b"US0378331005,EQUITY,60,Technology", b"US5949181045,EQUITY,20,Technology"),
        (b"UNKNOWN,EQUITY,20,-", b"US0231351067,EQUITY,80,Consumer"),
    ])
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2), synthetic_fund("SYNTH_PARTIAL", 3)]
    item = diversification_profile(max_pairwise_overlap_bps=4000)
    item["allocations"][0]["exposure_groups"] = {
        "first": ["Benchmark SYNTH_A", "Benchmark SYNTH_PARTIAL"], "second": ["Benchmark SYNTH_B"],
    }
    result = build(records, item, holdings_run=root)
    assert [p["symbol"] for p in result["positions"]] == ["SYNTH_B", "SYNTH_PARTIAL"]
    alternatives = result["diversification"]["alternatives"]
    assert [x["status"] for x in alternatives] == ["fail", "fail", "pass"]
    assert "exposure group" in alternatives[1]["reason"]


def test_incomplete_or_missing_overlap_cannot_pass():
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_PARTIAL", 2)]
    item = diversification_profile(max_pairwise_overlap_bps=9999, max_sector_weight_bps=10000)
    result = build(records, item, holdings_run=synthetic_holdings())
    assert result["status"] == "unknown_evidence"
    diagnostics = result["diversification"]
    sector = diagnostics["alternatives"][0]["sectors"]
    assert sector["status"] == "unknown" and "incompatible" in sector["reason"]
    pair, = diagnostics["pair_checks"]
    assert (pair["lower_pct"], pair["upper_pct"], pair["status"]) == ("60", "100", "unknown")
    assert result["cash"]["initial_unallocated_cents"] == 100001
    missing = build(records, item | {"max_pairwise_overlap_bps": 10000})
    pair, = missing["diversification"]["pair_checks"]
    assert pair["upper_pct"] is None and pair["status"] == "unknown"


def test_sector_equity_denominator_cash_and_cross_sleeve_pairs(tmp_path):
    root = staged_holdings(tmp_path, synthetic2=[
        (b"UNKNOWN,EQUITY,20,-", b",CASH,20,Technology"), (b"ICB", b"GICS"),
    ])
    records = [synthetic_fund("SYNTH_PARTIAL", 1), synthetic_fund("SYNTH_A", 2, strategy="bond")]
    item = diversification_profile(max_sector_weight_bps=8000, max_pairwise_overlap_bps=10000)
    item["allocations"] = [
        {"strategy": "equity", "positions": 1, "weight_bps": 6000, "fee_metric": "ter"},
        {"strategy": "bond", "positions": 1, "weight_bps": 4000, "fee_metric": "ter"},
    ]
    result = build(records, item, holdings_run=root)
    assert result["status"] == "allocated"
    diagnostics = result["diversification"]
    sector = diagnostics["alternatives"][0]["sectors"]
    assert sector["equity_denominator_bps_of_portfolio"] == 6000
    assert sector["cash_bps_of_portfolio"] == sector["unknown_bps_of_portfolio"] == "1200"
    assert sector["cash_bps_of_equity"] == sector["unknown_bps_of_equity"] == "2000"
    assert sector["sectors"]["technology"]["lower_bps_of_equity"] == "6000"
    assert sector["sectors"]["technology"]["upper_bps_of_portfolio"] == "4800"
    pair, = diagnostics["pair_checks"]
    assert pair["symbols"] == ["SYNTH_A", "SYNTH_PARTIAL"]


@pytest.mark.parametrize("variant", ["future", "stale", "misaligned", "corrupt", "ambiguous"])
def test_allocation_honors_frozen_evidence_and_observation_dates(tmp_path, variant):
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2)]
    item = diversification_profile(max_pairwise_overlap_bps=10000)
    root = synthetic_holdings()
    if variant == "future":
        item["as_of"] = "2026-12-09"
    elif variant == "stale":
        item["max_age_days"] = 0
        for record in records:
            record["annual_fees"][0]["as_of"] = item["as_of"]
    elif variant == "misaligned":
        root = staged_holdings(tmp_path, synthetic1=[(b"2026-12-10", b"2026-12-09")])
    elif variant == "corrupt":
        root = staged_holdings(tmp_path)
        with (root / "synthetic1.raw").open("ab") as stream:
            stream.write(b"modified")
    else:
        other = synthetic_fund("SYNTH_A", 1)
        other["listing"]["venue"] = "XLON"
        records.append(other)
    result = build(records, item, holdings_run=root)
    assert result["status"] == "unknown_evidence"
    diagnostic = result["diversification"]
    assert all(p["lower_pct"] is None for p in diagnostic["pair_checks"])
    source = diagnostic["evidence"]["funds"]["SYNTH_B"]["requests"][0]
    if variant in ("future", "stale"):
        assert "future or stale relative to allocation profile" in source["errors"]
    if variant == "corrupt":
        assert "raw cache digest/length mismatch" in source["errors"]


def test_search_limit_retains_candidates_and_unallocated_cash():
    records = [fund(s, 1) for s in "ABCDEFGHIJKLM"]
    item = diversification_profile(max_pairwise_overlap_bps=10000)
    item["allocations"][0]["positions"] = 6
    result = build(records, item)
    assert result["status"] == "search_limit"
    assert result["counts"]["requested"] == 13
    assert result["cash"]["initial_unallocated_cents"] == 100001
    diagnostics = result["diversification"]
    assert len(diagnostics["alternatives"]) == diagnostics["max_alternatives"]
    assert all(x["status"] == "unknown" for x in diagnostics["alternatives"])


def test_cli_writes_withheld_diagnostics_and_protects_holdings_cache(tmp_path):
    from build_portfolio import main

    snapshot, profile_path, output = (tmp_path / name for name in ("snapshot.json", "profile.json", "out.json"))
    snapshot.write_text(json.dumps({"records": [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2)]}), encoding="utf-8")
    profile_path.write_text(json.dumps(diversification_profile(max_pairwise_overlap_bps=4999)), encoding="utf-8")
    root = synthetic_holdings()
    args = [str(snapshot), str(profile_path), "--holdings-run", str(root), "--output"]
    assert main([*args, str(output)]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "infeasible"
    with pytest.raises(SystemExit) as error:
        main([*args, str(root / "cohort.json")])
    assert error.value.code == 2
