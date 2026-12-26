"""Offline personal policy validation, history and installed CLI checks."""

import json

import pytest

from etf_expert.investment_policy import policy_as_of, resolve, save_policy
from test_cli import invoke, write


START = "2026-01-01"


def policy(date=START, **rules):
    return dict(schema_version=1, effective_from=date, **rules)


def test_user_choices_defaults_and_shared_caps(tmp_path):
    targets = {"equity": {"min": 5000, "max": 6000}, "bond": {"min": 3000, "max": 4000}, "cash": 1000}
    data = policy(base_currency="TRY", investment_horizon_months=36, risk_tolerance="high",
                  objective="growth_and_income", targets_bps=targets, cash_treatment="include",
                  max_positions=3, max_fund_weight_bps=3000, defaults={"rebalance_threshold_bps": 250})
    report = save_policy(tmp_path, data)
    assert report == policy_as_of(tmp_path, START)
    assert report["schema_version"] == 1
    assert report["rules"]["targets_bps"] == {"source": "user", "value": targets}
    assert report["rules"]["rebalance_threshold_bps"] == {"source": "default", "value": 250}
    assert not any(report["missing_for"].values())
    limits = report["preference_limits"]
    assert limits["version"] == "illustrative-preferences-v1"
    assert limits["max_equity_weight_bps"] == 6000
    assert limits["max_duration_years"] == 3
    assert limits["max_below_ig_pct"] == 10
    assert len(limits["explanations"]) == 2


def test_partial_policy_keeps_independent_checks():
    report = resolve(policy(max_positions=4, cash_treatment="exclude",
                            targets_bps={"equity": 10000, "bond": 0}))
    assert report["preference_limits"] is None
    assert report["rules"]["objective"] == {"source": "unknown", "value": None}
    missing = report["missing_for"]
    assert missing["account_values"] == missing["position_count"] == missing["target_drift"] == []
    assert missing["rebalancing"] == ["rebalance_threshold_bps"]
    assert missing["fund_weight_limit"] == ["max_fund_weight_bps"]
    assert missing["base_currency_valuation"] == ["base_currency"]


def test_valid_targets_do_not_imply_position_count_or_risk_tolerance():
    report = resolve(policy(investment_horizon_months=35, cash_treatment="include",
                            targets_bps={"equity": 0, "bond": 9000, "cash": 1000}))
    assert report["preference_limits"]["max_equity_weight_bps"] == 0
    assert report["rules"]["risk_tolerance"]["source"] == "unknown"
    assert report["missing_for"]["position_count"] == ["max_positions"]
    assert report["missing_for"]["target_drift"] == []


@pytest.mark.parametrize("invalid, message", [
    ({"schema_version": True}, "schema_version"),
    ({"schema_version": 2}, "schema_version"),
    ({"effective_from": "2026-02-29"}, "effective_from"),
    ({"base_currency": "dollar"}, "base_currency"),
    ({"base_currency": None}, "base_currency"),
    ({"initial_cash": 1000}, "initial_cash"),
    ({"objective": "other"}, "objective"),
    ({"investment_horizon_months": False}, "investment_horizon_months"),
    ({"risk_tolerance": "maximum"}, "risk_tolerance"),
    ({"max_positions": 0}, "max_positions"),
    ({"max_positions": True}, "max_positions"),
    ({"max_fund_weight_bps": 10001}, "max_fund_weight_bps"),
    ({"defaults": {"rebalance_threshold_bps": 0}}, "rebalance_threshold_bps"),
    ({"defaults": {"objective": "income"}, "objective": "growth"}, "once"),
    ({"cash_treatment": "infer"}, "cash_treatment"),
    ({"targets_bps": {"equity": 5000, "bond": 5000}}, "cash_treatment"),
    ({"cash_treatment": "include", "targets_bps": {"equity": 5000, "bond": 5000}}, "cash"),
    ({"cash_treatment": "exclude", "max_positions": 3, "max_fund_weight_bps": 3300}, "cannot cover"),
])
def test_invalid_rules_never_written(tmp_path, invalid, message):
    with pytest.raises(ValueError, match=message):
        save_policy(tmp_path, policy() | invalid)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("targets, overrides, message", [
    ({"equity": 6000, "bond": 3999}, {}, "10000"),
    ({"equity": 6000, "bond": 4001}, {}, "10000"),
    ({"equity": 6000, "cash": 4000, "bond": 0}, {}, "cash"),
    ({"bond": 10000}, {}, "equity"),
    ({"equity": False, "bond": 10000}, {}, "integer"),
    ({"equity": -100, "bond": 10000}, {}, "integer"),
    ({"equity": {"min": 5010, "max": 5000}, "bond": 5000}, {}, "range"),
    ({"equity": {"min": 5000}, "bond": 5000}, {}, "range"),
    ({"equity": {"min": 0, "max": 4500}, "bond": 5000}, {}, "10000"),
    ({"equity": {"min": 6000, "max": 7000}, "bond": 5000}, {}, "10000"),
    ({"equity": 6000, "bond": 4000}, {"risk_tolerance": "low"}, "cap 3000"),
    ({"equity": 6000, "bond": 4000}, {"defaults": {"investment_horizon_months": 35}}, "cap 0"),
    ({"equity": 6000, "bond": 4000}, {"max_positions": 2, "max_fund_weight_bps": 5000}, "cannot fit"),
])
def test_contradictory_targets(targets, overrides, message):
    with pytest.raises(ValueError, match=message):
        resolve(policy(cash_treatment="exclude", targets_bps=targets, **overrides))


def test_history_is_selected_by_date_and_can_replay_backdated_changes(tmp_path):
    before = policy_as_of(tmp_path, "2025-12-31")
    assert before["version"] == "none" and before["source"] is None
    save_policy(tmp_path, policy("2026-06-01", objective="income"))
    save_policy(tmp_path, policy(objective="growth", max_positions=9))
    assert policy_as_of(tmp_path, "2025-12-31") == before
    original = policy_as_of(tmp_path, "2026-05-31")
    assert original["effective_from"] == START
    assert original["rules"]["objective"]["value"] == "growth"
    june = policy_as_of(tmp_path, "2026-06-01")
    assert june["rules"]["max_positions"]["source"] == "unknown"
    assert june["rules"]["objective"]["value"] == "income"
    save_policy(tmp_path, policy("2026-03-01", defaults={"risk_tolerance": "low"}))
    assert policy_as_of(tmp_path, "2026-05-31")["effective_from"] == "2026-03-01"
    assert policy_as_of(tmp_path, "2026-05-31", original["version"]) == original
    assert policy_as_of(tmp_path, "2026-05-31", "none")["source"] is None
    with pytest.raises(ValueError, match="before"):
        policy_as_of(tmp_path, "2026-05-31", june["version"])
    with pytest.raises(ValueError, match="as_of"):
        policy_as_of(tmp_path, "20260531")


def test_no_overwrite_or_silent_fallback(tmp_path):
    save_policy(tmp_path, policy("2025-12-01"))
    first = save_policy(tmp_path, policy(objective="growth"))
    with pytest.raises(ValueError, match="already exists"):
        save_policy(tmp_path, policy(objective="income"))
    assert policy_as_of(tmp_path, START) == first
    with pytest.raises(ValueError, match="mismatch"):
        policy_as_of(tmp_path, START, first["version"] + "a")
    path = tmp_path / f"{START}.json"
    saved = json.loads(path.read_text())
    saved["policy"]["objective"] = "income"
    write(path, saved)
    with pytest.raises(ValueError, match="mismatch"):
        policy_as_of(tmp_path, START)


def test_installed_cli_keeps_profiles_and_pool_untouched(tmp_path):
    runs = tmp_path / "data/runs"
    pool = runs / "pool"
    pool.mkdir(parents=True)
    write(runs / "profile.json", {"initial_cash": "1000.01", "allocations": [{"weight_bps": 10000, "positions": 3}]})
    write(pool / "current.json", {"snapshot": "prior"})
    write(pool / "prior.json", {"history": ["original"]})

    def protected():
        return {p: p.read_bytes() for p in runs.rglob("*") if p.is_file() and "policies" not in p.parts}

    baseline = protected()
    source = write(tmp_path / "input.json", policy(objective="growth"))
    absent = json.loads(invoke(tmp_path, "policy", "show", "--as-of", START).stdout)
    assert all(entry["source"] == "unknown" for entry in absent["rules"].values())
    assert "dedicated" in invoke(tmp_path, "policy", "save", source, "--history", pool, status=2).stderr
    first = invoke(tmp_path, "policy", "save", source).stdout
    version = json.loads(first)["version"]
    write(source, policy("2026-02-01", objective="income"))
    invoke(tmp_path, "policy", "save", source)
    assert invoke(tmp_path, "policy", "show", "--as-of", START, "--version", version).stdout == first
    source.write_text('{"objective":"growth","objective":"income"}')
    assert "Duplicate" in invoke(tmp_path, "policy", "save", source, status=2).stderr
    assert protected() == baseline
