"""Buy-only contribution scenarios with replayed synthetic ETF closes."""

from copy import deepcopy
from datetime import date
from decimal import Decimal
import json

import pytest

from etf_expert import collect_risk_prices, contribution, daily_prices
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.portfolio_review import choices, prepare
from test_cli import invoke, write
from test_daily_prices import chart, Response, START
from test_portfolio_diagnostics import account, fund
from test_portfolio_review import FIXTURE, policy


DAY = "2025-07-03"


def prices(tmp_path, monkeypatch, quotes):
    responses = []
    for symbol, price in quotes.items():
        raw = chart()
        raw["meta"]["symbol"] = symbol
        raw["indicators"]["quote"][0]["close"][-1] = price
        responses.append(Response(json.dumps(dict(chart=dict(result=[raw], error=None))).encode()))
    monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: responses.pop(0))
    folder = tmp_path / "prices"
    daily_prices.collect(folder, list(quotes), START, date.fromisoformat(DAY))
    return folder


def holding(symbol, price, quantity, kind="equity"):
    return dict(fund(symbol, str(Decimal(str(price)) * quantity), kind),
                quantity=quantity, quantity_basis_date=DAY)


def example():
    return dict(account(), as_of=DAY, positions=[holding("AAA", 50, 12), holding("BBB", 25, 12, "bond")])


def rules(**changes):
    return policy(**(dict(effective_from="2025-01-01", max_fund_weight_bps=6000) | changes))


def scenario(tmp_path, monkeypatch, data=None, config=None, quotes=None, candidate=None, fee=None):
    saved = tmp_path / "history"
    if config != {}:
        save_policy(saved, config or rules())
    folder = prices(tmp_path, monkeypatch, quotes or {"AAA": 50, "BBB": 25})
    path = write(tmp_path / "account.json", data or example())
    listing = write(tmp_path / "candidate.json", candidate) if candidate else None
    evidence = prepare(path, DAY, saved, prices=folder, candidate=listing)
    original = deepcopy(evidence)
    result = contribution.plan(evidence, "500", "USD", fee, choices)
    assert evidence == original
    budget = result["budget"]
    assert sum(r["purchase"] + r["fee"] for r in result["rows"]) + budget["remaining"] == 500
    assert budget["purchases"] + budget["fees"] + budget["remaining"] == 500
    assert budget["remaining"] >= 0
    contribution.markdown(result)
    return result


def test_installed_contribution_separate_from_actual_review(tmp_path, monkeypatch):
    folder = prices(tmp_path, monkeypatch, {"AAA": 50, "BBB": 25})
    source = write(tmp_path / "account.json", example())
    history = tmp_path / "history"
    save_policy(history, rules())
    inputs = [source, *history.iterdir(), *folder.iterdir()]
    original = {path: path.read_bytes() for path in inputs}
    args = ["review-portfolio", source, "--as-of", DAY, "--history", history, "--prices", folder,
            "--contribution", "500", "--currency", "USD", "--output", "scenario"]
    invoke(tmp_path, *args)
    out = tmp_path / "scenario"
    result = read_json(out / "contribution.json")
    assert result["blockers"] == []
    assert result["budget"] == dict(currency="USD", contribution="500.00", existing_cash="100.00",
                                    purchases="450.00", fee_per_buy="0.00", fees="0.00",
                                    remaining="50.00", cash_after="150.00")
    assert result["post_deposit_total"] == result["account_after"] == "1500.00"
    assert result["before"]["equity"]["gap"] == "300.00"
    assert result["before"]["bond"]["gap"] == "150.00"
    assert all(Decimal(row["gap"]) == 0 for row in result["after"].values())
    assert [row["shares"] for row in result["rows"]] == [6, 6]
    assert [Decimal(row["weight_before_pct"]) for row in result["rows"]] == [40, 20]
    assert [Decimal(row["weight_after_pct"]) for row in result["rows"]] == [60, 30]
    assert result["evidence"]["checks"][0]["allowed"][0] == "Hold"
    assert result["evidence"]["snapshot"]["positions"][0]["quantity"] == "12"
    summary = (out / "contribution.md").read_text(encoding="utf-8")
    assert "Whole shares" in summary and "50.00 unspent" in summary and "300.00" in summary
    assert {file.name for file in out.iterdir()} == {"contribution.md", "contribution.json"}
    invoke(tmp_path, *args, status=2)
    assert all(path.read_bytes() == raw for path, raw in original.items())


def test_rounding_fees_and_post_fee_caps(tmp_path, monkeypatch):
    data = dict(example(), positions=[holding("AAA", 49.9991, 12), holding("BBB", 25, 12, "bond")],
                cash="100.0108")
    result = scenario(tmp_path, monkeypatch, data, quotes={"AAA": 49.9991, "BBB": 25}, fee="1.05")
    a, b = result["rows"]
    assert (a["shares"], a["purchase"]) == (5, Decimal("250.00"))
    assert (b["shares"], b["purchase"]) == (5, Decimal("125.00"))
    assert result["account_after"] == Decimal("1497.90")
    assert result["budget"]["fees"] == Decimal("2.10")
    assert result["budget"]["remaining"] == Decimal("122.90")
    assert result["budget"]["cash_after"] == Decimal("222.9108")
    assert a["weight_after_pct"] <= 60


def test_fund_limit_and_missing_candidate_price(tmp_path, monkeypatch):
    candidate = dict(symbol="CCC", market="US", venue="P", classification=fund("CCC", 1)["classification"])
    result = scenario(tmp_path, monkeypatch, config=rules(max_fund_weight_bps=4500), candidate=candidate)
    a, b, c = result["rows"]
    assert (a["shares"], a["binding"]) == (1, "fund limit")
    assert b["shares"] == 6
    assert c["shares"] == 0 and "no market close" in c["reason"]
    assert result["budget"]["remaining"] == 300


@pytest.mark.parametrize("slots,expected", [(3, 0), (4, 5)])
def test_new_listing_respects_slots_and_shared_gap(tmp_path, monkeypatch, slots, expected):
    candidate = dict(symbol="CCC", market="US", venue="P", classification=fund("CCC", 1)["classification"])
    data = example()
    data["positions"][1:] = [holding("BBB", 25, 8, "bond"), holding("DDD", 25, 4, "bond")]
    result = scenario(tmp_path, monkeypatch, data, rules(max_fund_weight_bps=4500, max_positions=slots),
                      candidate=candidate, quotes={"AAA": 50, "BBB": 25, "CCC": 50, "DDD": 25})
    assert result["rows"][-1]["shares"] == expected


@pytest.mark.parametrize("case", ["missing", "stale", "unknown", "policy", "no cash", "threshold", "bond"])
def test_no_supported_additions_leave_full_budget(tmp_path, monkeypatch, case):
    data, config, quotes = example(), rules(), None
    if case == "missing":
        quotes = {"AAA": 50}
    elif case == "stale":
        data["as_of"] = "2025-07-02"
    elif case == "unknown":
        del data["positions"][0]["classification"]
    elif case == "policy":
        config = {}
    elif case == "no cash":
        data.update(cash=None, invested_total=900)
    elif case == "threshold":
        config = rules(rebalance_threshold_bps=2500)
    elif case == "bond":
        config = rules(risk_tolerance="medium", max_fund_weight_bps=4000)
    result = scenario(tmp_path, monkeypatch, data, config, quotes, fee="1")
    assert result["blockers"] and result["budget"]["remaining"] == 500
    assert result["budget"]["fees"] == 0
    if case == "bond":
        assert "bond preference" in result["rows"][1]["reason"]


def test_cash_excluded_uses_actual_invested_denominator(tmp_path, monkeypatch):
    config = rules(cash_treatment="exclude", targets_bps=dict(equity=6000, bond=4000))
    result = scenario(tmp_path, monkeypatch, config=config)
    assert [row["shares"] for row in result["rows"]] == [0, 4]
    assert result["after"]["bond"]["policy_weight_pct"] == 40
    assert result["budget"]["cash_after"] == 500


def test_unresolved_import_and_currency_mismatch(tmp_path):
    data = read_json(FIXTURE / "screenshot.json")
    data["sections"][0]["positions"][0]["ambiguous_fields"] = ["symbol"]
    invoke(tmp_path, "import-portfolio", write(tmp_path / "input.json", data), "--output", "import", status=1)
    args = ["review-portfolio", "import/snapshot.json", "--section", 1, "--as-of", "2026-12-11"]
    invoke(tmp_path, *args, "--contribution", "500", "--currency", "EUR", "--output", "result")
    result = read_json(tmp_path / "result/contribution.json")
    assert result["post_deposit_total"] is None and result["budget"]["remaining"] == "500.00"
    assert len(result["rows"]) == 9 and "currencies differ" in str(result["blockers"])


@pytest.mark.parametrize("options", [["--contribution", "500"], ["--fee-per-buy", "1"],
                                     ["--contribution", "0", "--currency", "USD"],
                                     ["--contribution", "5.001", "--currency", "USD"],
                                     ["--contribution", "500", "--currency", "USD", "--decisions", "notes"]])
def test_bad_options_never_write(tmp_path, options):
    path = write(tmp_path / "account.json", example())
    invoke(tmp_path, "review-portfolio", path, "--as-of", DAY, *options, "--output", "out", status=2)
    assert not (tmp_path / "out").exists()



def test_second_fee_cannot_push_first_purchase_over_fund_cap(tmp_path, monkeypatch):
    data = example()
    data["positions"][0] = holding("AAA", 49.96, 12)
    data["cash"] = "100.48"
    result = scenario(tmp_path, monkeypatch, data, rules(max_fund_weight_bps=5000),
                      quotes={"AAA": 49.96, "BBB": 25}, fee="1")
    first, second = result["rows"]
    assert first["value_after"] == Decimal("749.40") and first["weight_after_pct"] < 50
    assert second["shares"] == 0 and "fee would exceed a fund limit" in second["reason"]
    assert result["budget"]["fees"] == 1


def test_cash_above_target_is_never_spent_beyond_the_deposit(tmp_path, monkeypatch):
    data = dict(example(), cash=900, positions=[holding("AAA", 50, 2)])
    result = scenario(tmp_path, monkeypatch, data)
    assert result["budget"]["purchases"] == 500 and result["budget"]["cash_after"] == 900
    assert result["after"]["equity"]["gap"] == 300


def test_missing_price_run_still_shows_dated_broker_gaps(tmp_path):
    history = tmp_path / "history"
    save_policy(history, rules())
    evidence = prepare(write(tmp_path / "account.json", example()), DAY, history)
    result = contribution.plan(evidence, "500", "USD", None, choices)
    assert result["before"]["equity"]["gap"] == 300
    assert result["budget"]["remaining"] == 500 and result["budget"]["cash_after"] == 600
    assert "same-session market prices" in contribution.markdown(result)


def test_range_stops_at_upper_cash_boundary(tmp_path, monkeypatch):
    config = rules(targets_bps=dict(equity=6000, bond=dict(min=2000, max=3000), cash=dict(min=1000, max=2500)))
    result = scenario(tmp_path, monkeypatch, config=config)
    assert result["rows"][0]["binding"] == "cash reserve"
    assert result["budget"]["purchases"] == 200 and result["budget"]["cash_after"] == 400
