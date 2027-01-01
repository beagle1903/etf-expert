"""Offline rebalancing with synthetic daily price replays."""

from copy import deepcopy
from decimal import Decimal

import pytest

from etf_expert import rebalance
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.portfolio_review import prepare
from test_cli import invoke, write
from test_contribution import DAY, example, holding, prices, rules


def drift():
    return dict(example(), positions=[holding("AAA", 50, 14), holding("BBB", 25, 8, "bond")])


def inputs(tmp_path, monkeypatch, data=None, config=None, quotes=None):
    source = write(tmp_path / "account.json", data or drift())
    history = tmp_path / "policy"
    if config != {}:
        save_policy(history, config or rules())
    folder = prices(tmp_path, monkeypatch, quotes or {"AAA": 50, "BBB": 25})
    return source, history, folder


def simulate(tmp_path, monkeypatch, *, deposit="250", data=None, config=None, quotes=None, **options):
    source, history, folder = inputs(tmp_path, monkeypatch, data, config, quotes)
    evidence = prepare(source, DAY, history, prices=folder)
    original = deepcopy(evidence)
    result = rebalance.plan(evidence, deposit, **options)
    assert evidence == original
    rebalance.markdown(result)
    if result["blockers"]:
        assert not result["scenarios"]
        return result
    cases = result["scenarios"]
    for name, case in cases.items():
        cash = cases["hold"]["cash"] + case["deposit"]
        for old, row in zip(cases["hold"]["positions"], case["positions"], strict=True):
            order = case["trades"].get(row["symbol"])
            delta = 0
            if order:
                delta = order["quantity"] * (1 if order["side"] == "buy" else -1)
                assert delta % result["terms"]["share_step"] == 0
                cash += order["net_cash"]
            assert row["quantity"] == old["quantity"] + delta >= 0
            assert row["value"] == row["quantity"] * row["price"]
        assert cash == case["cash"] >= 0
        assert cash == cases["hold"]["cash"] + case["deposit"] + case["proceeds"] - case["purchases"] - case["fees"]
        assert case["invested"] == sum(row["value"] for row in case["positions"])
        assert case["total"] == cash + case["invested"] == cases["hold"]["total"] + case["deposit"] - case["costs"]
        if name == "wait":
            assert cash >= cases["hold"]["cash"] and not case["proceeds"]
        else:
            assert not case["deposit"]
    return result


def test_installed_partial_trim_and_buy_with_immutable_inputs(tmp_path, monkeypatch):
    source, history, folder = inputs(tmp_path, monkeypatch, config=rules(risk_tolerance="high"))
    original = {path: path.read_bytes() for path in (source, *history.iterdir(), *folder.iterdir())}
    args = ["rebalance", source, "--history", history, "--prices", folder, "--as-of", DAY,
            "--contribution", "250", "--output", "out"]
    invoke(tmp_path, *args)
    invoke(tmp_path, *args, status=2)
    assert all(path.read_bytes() == body for path, body in original.items())
    out = tmp_path / "out"
    assert {p.name for p in out.iterdir()} == {"rebalance.json", "rebalance.md"}
    report = read_json(out / "rebalance.json")
    assert report["evidence"]["prices"]["session"] == DAY
    assert report["evidence"]["prices"]["positions"][0]["source"]["collected_at_utc"]
    hold, now = (report["scenarios"][key] for key in ("hold", "rebalance"))
    assert hold["breaches"] and not hold["trades"]
    assert not now["breaches"] and now["status"] == "within review limits"
    assert Decimal(now["trades"]["AAA"]["quantity"]) == 2
    assert Decimal(now["trades"]["BBB"]["quantity"]) == 4
    assert Decimal(now["proceeds"]) == Decimal(now["purchases"]) == Decimal(now["cash"]) == 100
    assert Decimal(now["turnover_pct"]) == 20
    assert [Decimal(row["policy_weight_pct"]) for row in now["positions"]] == [60, 30]
    summary = (out / "rebalance.md").read_text(encoding="utf-8")
    assert all(token in summary for token in ("sell 2", "buy 4", "Taxes", "Whole shares", "No orders"))


def test_deposit_alone_resolves_drift(tmp_path, monkeypatch):
    data = dict(example(), account_total="900", cash=0)
    cases = simulate(tmp_path, monkeypatch, data=data, deposit="100")["scenarios"]
    assert cases["hold"]["breaches"]
    wait = cases["wait"]
    assert not wait["breaches"] and not wait["trades"] and wait["total"] == 1000
    assert wait["turnover_pct"] == 0 and wait["cash"] == 100


def test_wait_can_buy_without_using_existing_cash(tmp_path, monkeypatch):
    cases = simulate(tmp_path, monkeypatch, deposit="500", data=example())["scenarios"]
    assert not cases["rebalance"]["trades"]
    # Stopping one bond share short of the exact target still clears the 200 bp trigger.
    assert cases["wait"]["purchases"] == 425 and not cases["wait"]["breaches"]
    assert cases["wait"]["cash"] == 175


@pytest.mark.parametrize("step", ["0.01", "0.00001"])
def test_fee_spread_and_post_cost_cap(tmp_path, monkeypatch, step):
    result = simulate(tmp_path, monkeypatch, fee="1.01", spread_bps=13, step=step)
    case = result["scenarios"]["rebalance"]
    assert case["fees"] == Decimal("2.02") and case["costs"] > case["fees"]
    assert not case["breaches"]
    assert case["trades"]["AAA"]["quantity"] > 2  # 2 shares would breach the post-fee cap
    assert case["positions"][0]["policy_weight_pct"] <= 60
    for order in case["trades"].values():
        assert order["spread"] == order["gross"] * Decimal("0.0013")
        assert 0 <= order["rounding"] < Decimal("0.01")


def test_whole_share_infeasible_and_fractional_solution(tmp_path, monkeypatch):
    data = dict(example(), positions=[dict(holding("AAA", 50, 13), quantity="13.5", value=675),
                                      holding("BBB", 25, 9, "bond")])
    whole = simulate(tmp_path, monkeypatch, data=data)["scenarios"]["rebalance"]
    assert whole["status"] == "infeasible in search" and whole["breaches"]
    other = tmp_path / "other"
    other.mkdir()
    partial = simulate(other, monkeypatch, data=data, step="0.5")["scenarios"]["rebalance"]
    assert not partial["breaches"] and partial["trades"]["AAA"]["quantity"] == Decimal("1.5")


def test_excluded_cash_and_minimum_turnover(tmp_path, monkeypatch):
    config = rules(cash_treatment="exclude", targets_bps=dict(equity=6000, bond=4000),
                   max_fund_weight_bps=7000, rebalance_threshold_bps=500)
    cases = simulate(tmp_path, monkeypatch, data=example(), config=config)["scenarios"]
    case = cases["rebalance"]
    assert not case["breaches"] and case["traded"] == 25
    assert case["comparison"]["denominator"] == 925 and case["cash"] == 75
    assert case["comparison"]["classes"]["equity"]["deviation_pp"] > 0


@pytest.mark.parametrize("problem,reason", [
    ("missing", "no market close"), ("stale", "share basis"), ("mismatch", "conflicts"),
    ("unknown", "no documented classification"), ("policy", "no effective personal policy"),
    ("cash", "existing cash unknown"), ("total", "does not reconcile"),
])
def test_incomplete_evidence_blocks_all_sizing(tmp_path, monkeypatch, problem, reason):
    data = drift()
    if problem == "stale":
        data["positions"][0]["quantity_basis_date"] = "2025-07-02"
    elif problem == "unknown":
        del data["positions"][0]["classification"]
    elif problem == "cash":
        data.update(cash=None, invested_total=900)
    elif problem == "total":
        data["account_total"] = 1001
    quotes = {"AAA": 50} if problem == "missing" else {"AAA": 51, "BBB": 25} if problem == "mismatch" else None
    result = simulate(tmp_path, monkeypatch, data=data, quotes=quotes, config={} if problem == "policy" else None)
    assert reason in str(result["blockers"])
    assert reason in rebalance.markdown(result)


def test_missing_caps_remain_unverified_even_at_target(tmp_path, monkeypatch):
    config = rules()
    del config["max_positions"], config["max_fund_weight_bps"]
    report = simulate(tmp_path, monkeypatch, data=example(), config=config, deposit="100")
    summary = rebalance.markdown(report)
    for case in report["scenarios"].values():
        assert not case["breaches"] and case["status"] == "unverified"
        for limit in ("Position count", "AAA fund weight", "BBB fund weight", "Equity preference"):
            note = f"{limit} — no limit specified"
            assert note in case["unknown"]
            assert summary.count(note) == 3
    assert "within review limits" not in summary


def test_unknown_bond_limits_do_not_pass(tmp_path, monkeypatch):
    result = simulate(tmp_path, monkeypatch, data=example(), config=rules(risk_tolerance="medium"))
    cases = result["scenarios"]
    assert cases["hold"]["status"] == "unverified"
    assert cases["wait"]["unknown"] and "BBB" not in cases["wait"]["trades"]


def test_count_cap_requires_full_exit_and_retains_row(tmp_path, monkeypatch):
    data = example()
    data["positions"][1:] = [holding("BBB", 25, 8, "bond"), holding("CCC", 25, 4, "bond")]
    cases = simulate(tmp_path, monkeypatch, data=data, config=rules(max_positions=2),
                     quotes={"AAA": 50, "BBB": 25, "CCC": 25})["scenarios"]
    assert cases["hold"]["comparison"]["position_limit"]["status"] == "breach"
    case = cases["rebalance"]
    assert case["comparison"]["position_count"] == 2 and not case["breaches"]
    assert case["trades"]["CCC"]["quantity"] == 4
    assert case["positions"][2]["quantity"] == 0
    assert case["trades"]["BBB"]["quantity"] == 4


def test_no_sale_when_fee_consumes_proceeds(tmp_path, monkeypatch):
    cases = simulate(tmp_path, monkeypatch, fee="700")["scenarios"]
    assert all(not case["trades"] for case in cases.values())
    assert cases["rebalance"]["status"] == "infeasible in search"


def test_subcent_close_mark_and_signed_cash_rounding(tmp_path, monkeypatch):
    data = drift()
    data["positions"][0]["value"] = "699.99"
    data["cash"] = "100.01"
    result = simulate(tmp_path, monkeypatch, data=data, quotes={"AAA": 49.9999, "BBB": 25.0001},
                      config=rules(max_fund_weight_bps=6500))
    assert result["mark_adjustment"] == Decimal("0.0094")
    case = result["scenarios"]["rebalance"]
    assert case["proceeds"] == Decimal("99.99")
    assert case["purchases"] == Decimal("100.01")
    assert case["costs"] == Decimal("0.0194")


@pytest.mark.parametrize("options", [dict(step="0"), dict(step="2"), dict(spread_bps=10000),
                                      dict(fee="-1"), dict(fee="0.001")])
def test_invalid_terms(options):
    with pytest.raises(ValueError):
        rebalance.plan({}, "100", **options)
