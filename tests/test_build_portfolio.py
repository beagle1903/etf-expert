from copy import deepcopy
from pathlib import Path
import json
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
        "as_of": "2026-11-18", "market": "EU", "currency": "EUR",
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
    for changes in ({"annual_basis_points": 26}, {"as_of": "2025-01-01"}, {"as_of": None},
                    {"as_of": "2027-01-01"}, {"source": {"url": ""}}):
        r["annual_fees"] = [{**gross, **changes}]
        assert not build([r], p)["positions"]
        r["annual_fees"] = [gross, {**gross, "metric": "expense_ratio", **changes}]
        assert not build([r], p)["positions"]
    primary = dict(gross, metric="expense_ratio", annual_basis_points=12)
    r["annual_fees"] = [gross, primary]
    assert build([r], p)["positions"][0]["ranking_fee_metric"] == "expense_ratio"
    r["annual_fees"].append(dict(primary, annual_basis_points=13))
    assert not build([r], p)["positions"]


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
