"""Offline performance checks with synthetic broker statements and ledger fills."""

from decimal import Decimal
import json
import shutil

import pytest

from etf_expert import performance, recommendations
from etf_expert.account_returns import money_weighted
from etf_expert.cli import main
from test_cli import invoke, write
from test_recommendations import review


START, MID, END = "2025-07-01", "2025-07-02", "2025-07-03"
STAMP = "2025-07-04T02:00:00Z"


def account(day, cash=100, value=900, quantity=9):
    return dict(schema_version=1, account="US funds", currency="USD", as_of=day,
                cash=cash, account_total=cash + value,
                positions=[dict(symbol="IVV", quantity=quantity, value=value, market="US", venue="P")])


def cash(kind, value, day=MID):
    return dict(id=kind, type=kind, date=day, amount=value)


def trade(**fields):
    return dict(id="order", type="buy", date=MID, symbol="IVV", quantity=1, unit_price=100, fees=0) | fields


def example(*events, closing=None, **history):
    record = dict(account="US funds", currency="USD", start=START, end=END, source="synthetic statement",
                  collected_at_utc=STAMP, complete=True, flow_timing="end_of_day", events=list(events))
    return dict(schema_version=1, opening=account(START), closing=closing or account(END),
                history=record | history, ledger=None)


def index(**changes):
    return dict(name="Synthetic TR", source="synthetic index", collected_at_utc=STAMP, currency="USD",
                treatment="total_return", levels={START: 100, MID: 110, END: 121}) | changes


def report(data):
    return json.loads(performance.build(data)["performance.json"])


def args(root, data):
    opening, closing, history = [write(root / (key + ".json"), data[key]) for key in ("opening", "closing", "history")]
    return ["performance", "measure", str(opening), str(closing), "--history", str(history),
            "--output", str(root / "run")]


def test_flat_deposit_and_withdrawal_are_not_gain():
    data = example(cash("deposit", 500), cash("withdrawal", 200, END),
                   closing=account(END, cash=400), valuations={MID: 1500})
    result = report(data)
    assert result["net_contributions"] == "300"
    assert result["investment_gain"] == "0"
    assert result["returns"]["time_weighted_pct"] == result["returns"]["money_weighted_pct"] == "0"
    assert result["reconciliation"]["unexplained_total"] == "0"


def test_distinct_period_returns_and_cash_matched_benchmark():
    # First half returns 0%, second half 15.5%. The period IRR solves
    # 1000*x^2 + 1000*x = 2310 at x = 1.1. Index earns 10% in both halves.
    data = example(cash("deposit", 1000), closing=account(END, cash=1100, value=1210),
                   valuations={MID: 2000}, benchmark=index())
    result = report(data)
    assert result["investment_gain"] == "310"
    assert Decimal(result["returns"]["time_weighted_pct"]) == Decimal("15.5")
    assert float(result["returns"]["money_weighted_pct"]) == pytest.approx(21)
    b = result["hypothetical_benchmark"]
    assert Decimal(b["closing"]) == 2310 and Decimal(b["investment_gain"]) == 310
    assert Decimal(b["actual_minus_benchmark"]["time_weighted_pp"]) == Decimal("-5.5")
    assert Decimal(b["actual_minus_benchmark"]["money_weighted_pp"]) == 0

    data["history"]["valuations"] = {MID: None}
    result = report(data)
    assert result["returns"]["time_weighted_pct"] is None and MID in result["returns"]["time_weighted_gap"]
    assert float(result["returns"]["money_weighted_pct"]) == pytest.approx(21)
    assert result["hypothetical_benchmark"]["actual_minus_benchmark"]["time_weighted_pp"] is None


def test_installed_reinvestment_fees_and_independent_replay(tmp_path):
    data = example(cash("distribution", 100), trade(fees=1), cash("fee", 2),
                   closing=account(END, cash=97, value=1000, quantity=10), benchmark=index())
    saved = invoke(tmp_path, *args(tmp_path, data)).stdout
    result = json.loads(saved)
    assert result["totals"]["fees"] == "3" and result["net_contributions"] == "0"
    assert result["investment_gain"] == "97"
    assert Decimal(result["returns"]["time_weighted_pct"]) == Decimal("9.7")
    assert float(result["returns"]["money_weighted_pct"]) == pytest.approx(9.7)
    assert result["reconciliation"]["supported_price_effect"] == "0"
    folder = tmp_path / "run"
    (tmp_path / "history.json").unlink()
    assert "Investment gain after fees — 97" in (folder / "performance.md").read_text(encoding="utf-8")
    assert invoke(tmp_path, "performance", "replay", folder).stdout == saved
    frozen = json.loads((folder / "evidence.json").read_bytes())
    frozen["history"]["events"][0]["amount"] = 200
    write(folder / "evidence.json", frozen)
    assert "does not replay" in invoke(tmp_path, "performance", "replay", folder, status=2).stderr


def test_ledger_trades_include_actual_fees_across_reviews_and_filter_dates(tmp_path, monkeypatch):
    review(tmp_path, monkeypatch, "one", "2025-07-01T15:00Z")
    review(tmp_path, monkeypatch, "two", "2025-07-01T16:00Z")
    ledger = tmp_path / "ledger"
    rows = recommendations.timeline(recommendations.load_reviews(ledger))
    for i, at in enumerate(["2025-07-03T01:00Z", "2025-07-03T15:00Z", "2025-07-04T15:00Z"]):
        fill = dict(id=str(i), review=rows[0 if i == 0 else 2]["review"], row=1, symbol="IVV",
                    side="sell", executed_at=at, quantity="1", unit_price="101", fees="1")
        recommendations.record_fill(ledger, rows, write(tmp_path / "fill.json", fill))
    data = example(closing=account(END, cash=300, value=700, quantity=7))
    command = args(tmp_path, data) + ["--ledger", str(ledger)]
    main(command)
    run = tmp_path / "run"
    result = json.loads((run / "performance.json").read_bytes())
    assert result["investment_gain"] == "0" and result["totals"]["fees"] == "2"
    assert result["excluded_fills"] == [dict(id="2", date="2025-07-04", reason="outside interval")]
    frozen = json.loads((run / "evidence.json").read_bytes())
    assert frozen["ledger"]["included"][0]["date"] == MID
    assert "decisions" not in str(frozen)
    data["history"]["events"] = [trade()]
    write(tmp_path / "history.json", data["history"])
    with pytest.raises(SystemExit):
        main(command)
    shutil.rmtree(ledger)
    main(["performance", "replay", str(run)])


@pytest.mark.parametrize("data,reason", [
    (example(complete=False), "not been confirmed"),
    (example(trade(fees=None), closing=account(END, 0, 1000, 10)), "Missing trade fees"),
    (example(closing=account(END, 101)), "Unexplained cash"),
    (example(closing=account(END, quantity=8)), "unmatched shares"),
    (example(closing=account(END, quantity=None)), "unknown or unmatched"),
    (example(cash("distribution", 10), dict(cash("distribution", "10.0"), id="copy"),
             closing=account(END, cash=120)), "Possible duplicate"),
])
def test_incomplete_activity_withholds_results(data, reason):
    result = report(data)
    assert reason in str(result["gaps"])
    assert result["investment_gain"] is None and result["returns"] is None
    if "cash" in reason:
        assert result["reconciliation"]["unexplained_total"] == "1"


@pytest.mark.parametrize("change,reason", [
    (dict(currency="TRY"), "currency"), (dict(treatment="price"), "total-return"),
    (dict(levels={START: 100, END: 110}), MID), (dict(collected_at_utc="2025-07-02T00:00Z"), "dates"),
    (dict(levels={START: 100, MID: 1, END: 110}), "depleted")
])
def test_incompatible_benchmark_does_not_hide_account(change, reason):
    data = example(cash("withdrawal", 50), closing=account(END, cash=50), valuations={MID: 950},
                   benchmark=index(**change))
    result = report(data)
    assert result["investment_gain"] == "0"
    assert reason in result["hypothetical_benchmark"]["gap"]


def test_ambiguous_irr_and_unknown_flow_timing():
    # Withdrawal followed by a contribution. Never select a convenient root.
    value, reason = money_weighted(START, END, Decimal(100), Decimal(100), {MID: -230, END: 232})
    assert value is None and "ambiguous" in reason
    result = report(example(cash("deposit", 10), closing=account(END, 110), flow_timing=None))
    assert result["investment_gain"] == "0" and "timing" in result["returns_gap"]


def test_reject_duplicates_wrong_account_and_outside_period():
    for data in (example(cash("fee", 2), cash("fee", 1)), example(cash("deposit", 1, START)),
                 example(currency="TRY"), example(end=MID), example(start=None)):
        with pytest.raises(ValueError):
            report(data)


def test_round_trip_and_inconsistent_daily_evidence():
    purchase = trade(symbol="OTHER", market="US", venue="Q")
    sale = dict(purchase, type="sell", date=END, unit_price=95, id="sale")
    result = report(example(purchase, sale, closing=account(END, cash=95)))
    assert result["investment_gain"] == "-5"
    assert result["reconciliation"]["supported_price_effect"] == "-5"
    assert Decimal(result["returns"]["time_weighted_pct"]) == Decimal("-0.5")
    result = report(example(dict(purchase, unit_price=101), sale, closing=account(END, cash=94)))
    assert "negative end-of-day cash" in str(result["gaps"])
    data = example(cash("deposit", 500), closing=account(END, cash=600), valuations={MID: 550})
    assert "below documented cash" in str(report(data)["gaps"])


def test_missing_cash_conflicting_identity_and_refunded_deposit():
    data = example(cash("deposit", 500), cash("withdrawal", 500))
    assert report(data)["returns"]["time_weighted_pct"] == "0"
    data["opening"]["cash"] = None
    assert "missing cash" in str(report(data)["gaps"])
    data["closing"]["positions"][0]["venue"] = "Q"
    assert "conflicting market" in str(report(data)["gaps"])


def test_intermediate_withdrawal_and_final_deposit():
    data = example(cash("withdrawal", 50), cash("deposit", 150, END),
                   closing=account(END, cash=200), valuations={MID: 950})
    result = report(data)
    assert result["net_contributions"] == "100" and result["investment_gain"] == "0"
    assert result["returns"]["money_weighted_pct"] == "0"
    assert result["returns"]["time_weighted_pct"] == "0"


@pytest.mark.parametrize("growth", [Decimal("0.9"), Decimal("1.1")])
def test_mixed_flows_with_unique_irr(growth):
    # Withdraw on the first day and add money on the second. Both the
    # start and end balances cover all intervening cash flows.
    final = ((1000 * growth - 50) * growth + 100) * growth
    value, reason = money_weighted(START, "2025-07-04", Decimal(1000), final, {MID: -50, END: 100})
    assert reason is None and value == (growth**3 - 1) * 100
