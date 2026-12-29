"""Offline end-to-end account monitoring with synthetic valuations and fills."""

from datetime import date, datetime, time, UTC
from decimal import Decimal

import pytest

from etf_expert import daily_prices, portfolio_review, recommendations
from etf_expert.cli import main
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.monitor import monitor
from etf_expert.portfolio_review import prepare, worksheet
from etf_expert.us_sessions import scheduled_sessions
from test_cli import invoke, write
from test_daily_prices import chart, serve, START, END
from test_portfolio_diagnostics import account, fund
from test_portfolio_review import policy


FIRST, NEXT = str(START), "2025-07-03"


def statement(day=NEXT, value=900, shares=9, cash=100):
    position = dict(fund("IVV", value), quantity=shares, quantity_basis_date=day)
    return dict(account(), as_of=day, account_total=value + cash, positions=[position], cash=cash)


@pytest.fixture
def reviewed(tmp_path, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime.fromisoformat(FIRST + "T21:00Z")

    monkeypatch.setattr(portfolio_review, "datetime", Clock)
    history = tmp_path / "policy"
    save_policy(history, policy(effective_from=FIRST, max_fund_weight_bps=9100,
                                targets_bps=dict(equity=9000, bond=0, cash=1000)))
    source = write(tmp_path / "account.json", statement(FIRST))
    notes = worksheet(prepare(source, FIRST, history))
    notes["priorities"] = "Keep within policy"
    notes["decisions"][0].update(action="Hold", reason="On target", conviction="medium",
                                  conviction_reason="Dated evidence", counterargument="Concentration",
                                  reassess_when="Above fund cap")
    path = write(tmp_path / "notes.json", notes)
    main(["review-portfolio", str(source), "--as-of", FIRST, "--history", str(history),
          "--decisions", str(path), "--output", str(tmp_path / "review"), "--ledger", str(tmp_path / "ledger")])
    return tmp_path / "review/review.json"


def replay(root, reviewed, *args, day=NEXT):
    inputs = [reviewed, *list((root / "policy").glob("*.json")), *list((root / "ledger").rglob("*.json"))]
    original = [path.read_bytes() for path in inputs]
    command = ["monitor", reviewed, "--as-of", day, *args]
    folder = root / "output"
    if day == str(END):
        invoke(root, *command, "--output", folder)
        invoke(root, *command, "--verify", folder)
    else:
        main(list(map(str, [*command, "--output", folder])))
        main(list(map(str, [*command, "--verify", folder])))
    assert original == [path.read_bytes() for path in inputs]
    summary = (folder / "monitor.md").read_text(encoding="utf-8")
    report = read_json(folder / "monitor.json")
    assert FIRST in summary and NEXT in summary and "Above fund cap" in summary
    assert report["status"].upper() in summary
    return report


def events(root, *rows):
    return write(root / "activity.json", dict(account="US funds", currency="USD", source="Broker",
                 collected_at_utc=NEXT + "T23:00Z", events=rows))


@pytest.mark.parametrize("value,status", [(901, "quiet"), (1200, "attention")])
def test_quiet_and_crossing(tmp_path, reviewed, value, status):
    update = write(tmp_path / "later.json", statement(value=value))
    report = replay(tmp_path, reviewed, "--account", update)
    assert report["status"] == status and not report["gaps"]
    assert report["reconciliation"]["supported_price_effect"] == str(value - 900)
    assert report["positions"][0]["prior_decision"]["action"] == "Hold"
    assert Decimal(report["risk"]["largest_pct"]["change_pp"]) > 0
    if status == "attention":
        assert report["attention"][0]["priority"] == 1
        assert any("Crossed 200 bp" in alert["reason"] for alert in report["attention"])
        assert any("Reassess prior Hold" in alert["reason"] for alert in report["attention"])
    else:
        assert not report["attention"]
    args = ["monitor", str(reviewed), "--as-of", NEXT, "--account", str(update)]
    with pytest.raises(SystemExit):
        main([*args, "--output", str(tmp_path / "output")])
    (tmp_path / "output/monitor.md").write_text("edited")
    with pytest.raises(SystemExit):
        main([*args, "--verify", str(tmp_path / "output")])


def test_documented_cash_separate_from_unexplained_balances(tmp_path, reviewed):
    update = write(tmp_path / "later.json", statement(cash=181))
    result = monitor(reviewed, NEXT, account=update)
    assert result["status"] == "incomplete" and result["reconciliation"]["unexplained_cash"] == 81
    assert not result["activity"]["events"]
    activity = events(tmp_path, dict(id="1", date=NEXT, type="deposit", amount=100),
                      dict(id="2", date=NEXT, type="withdrawal", amount=20),
                      dict(id="3", date=NEXT, type="distribution", amount=1))
    report = replay(tmp_path, reviewed, "--account", update, "--events", activity)
    assert report["status"] == "attention"
    bridge = report["reconciliation"]
    assert bridge["unexplained_total"] == bridge["unexplained_cash"] == bridge["supported_price_effect"] == "0"
    assert bridge["documented_cash_change"] == "81"
    assert report["activity"]["totals"]["distribution"] == "1"


def test_quantity_difference_and_verified_ledger_trade(tmp_path, reviewed):
    update = write(tmp_path / "later.json", statement(shares=8, value=808, cash=198))
    result = monitor(reviewed, NEXT, account=update)
    assert result["status"] == "incomplete"
    assert result["positions"][0]["price_effect"] is None
    assert result["positions"][0]["unexplained_quantity"] == -1
    assert result["reconciliation"]["unexplained_total"] == 6
    ledger = tmp_path / "ledger"
    rows = recommendations.timeline(recommendations.load_reviews(ledger))
    fill = dict(id="1", review=rows[0]["review"], row=1, symbol="IVV", side="sell",
                executed_at=NEXT + "T14:00Z", quantity="1", unit_price="99", fees="1")
    recommendations.record_fill(ledger, rows, write(tmp_path / "fill.json", fill))
    report = replay(tmp_path, reviewed, "--account", update, "--ledger", ledger)
    assert report["status"] == "attention"
    assert report["positions"][0]["price_effect"] == "7"
    assert report["reconciliation"]["unexplained_total"] == "0"
    assert report["activity"]["events"][0]["executed_at"] == fill["executed_at"]
    trade = dict(id="sale", type="sell", date=NEXT, symbol="IVV", quantity=1, unit_price=99, fees=1)
    with pytest.raises(ValueError, match="one trade source"):
        monitor(reviewed, NEXT, account=update, ledger=ledger, events=events(tmp_path, trade))


def test_added_and_removed_positions_and_missing_fees(tmp_path, reviewed):
    later = statement()
    later["positions"] = [dict(fund("VB", 900), quantity=18)]
    update = write(tmp_path / "later.json", later)
    sell = dict(id="1", date=NEXT, type="sell", symbol="IVV", quantity=9, unit_price=100, fees=0)
    buy = dict(id="2", date=NEXT, type="buy", symbol="VB", quantity=18, unit_price=50, fees=None)
    result = monitor(reviewed, NEXT, account=update, events=events(tmp_path, sell, buy))
    assert result["status"] == "incomplete" and result["reconciliation"]["unexplained_cash"] is None
    buy["fees"] = 0
    report = replay(tmp_path, reviewed, "--account", update, "--events", events(tmp_path, sell, buy))
    assert report["status"] == "attention"
    a, b = report["positions"]
    assert a["after"] is None and b["before"] is None and b["prior_decision"] is None
    assert [a["value_change"], b["value_change"]] == ["-900", "900"]


@pytest.mark.parametrize("close", [99, None])
def test_verified_estimate_or_missing_quote(tmp_path, monkeypatch, reviewed, close):
    response = chart()
    response["indicators"]["quote"][0]["close"][-1] = close
    serve(monkeypatch, response)
    prices = tmp_path / "prices"
    daily_prices.collect(prices, ["IVV"], START, END)
    assert monitor(reviewed, str(END), prices=prices)["status"] == "incomplete"
    report = replay(tmp_path, reviewed, "--prices", prices, "--confirm-basis", NEXT, day=str(END))
    assert report["estimate"] and report["after"]["as_of"] == NEXT
    assert report["prices"]["positions"][0]["source"]["collected_at_utc"]
    if close:
        assert report["after"]["account_total"] == "991" and report["status"] == "quiet"
        assert report["activity"]["totals"]["distribution"] == "0"
    else:
        assert report["status"] == "incomplete" and report["after"]["account_total"] is None
        assert report["risk"]["largest_pct"]["after"] is None
        assert any("no market close" in gap for gap in report["gaps"])
    (prices / "daily.json").write_text("{}")
    with pytest.raises(ValueError, match="replay"):
        monitor(reviewed, str(END), prices=prices)


def test_fail_closed(tmp_path, reviewed):
    path = tmp_path / "update.json"
    for changes in (dict(as_of=FIRST), dict(account="Other"), dict(currency="EUR"),
                    dict(positions=statement()["positions"] * 2)):
        with pytest.raises(ValueError):
            monitor(reviewed, NEXT, account=write(path, statement() | changes))
    data = statement(value=1200)
    data["positions"][0]["venue"] = "Q"
    report = monitor(reviewed, NEXT, account=write(path, data))
    assert not any(a["subject"] == "IVV" and a["priority"] == 1 for a in report["attention"])
    row = report["positions"][0]
    assert row["value_change"] is None and row["prior_decision"] is None
    update = write(path, statement())
    deposit = dict(id="1", date=NEXT, type="deposit", amount=1)
    for rows in ([deposit, deposit], [deposit | dict(date=FIRST)], [deposit | dict(amount=-1)]):
        with pytest.raises(ValueError):
            monitor(reviewed, NEXT, account=update, events=events(tmp_path, *rows))
    record = read_json(reviewed)
    record["evidence"]["policy"]["version"] = "changed"
    with pytest.raises(ValueError, match="Evidence changed"):
        monitor(write(reviewed, record), NEXT, account=update)


def test_risk_and_partial_account_prices(tmp_path, monkeypatch, reviewed):
    days = list(scheduled_sessions(date(2025, 5, 1), date.fromisoformat(NEXT)))[-22:]
    response = chart()
    response["timestamp"] = [int(datetime.combine(day, time(13, 30), UTC).timestamp()) for day in days]
    response["indicators"] = dict(quote=[dict(close=[100] * 21 + [99])],
                                  adjclose=[dict(adjclose=[100] * 21 + [90])])
    serve(monkeypatch, response)
    prices = tmp_path / "prices"
    daily_prices.collect(prices, ["IVV"], days[0], days[-1])
    later = statement(value=891)
    path = write(tmp_path / "update.json", later)
    report = monitor(reviewed, NEXT, account=path, prices=prices)
    assert report["positions"][0]["drawdown20"]["change_pp"] == -10
    assert report["reconciliation"]["supported_price_effect"] == -9
    assert report["status"] == "quiet"
    mismatch = monitor(reviewed, NEXT, account=write(path, statement(value=892)), prices=prices)
    assert mismatch["status"] == "incomplete"
    assert any("conflicts" in gap for gap in mismatch["gaps"])
    later["positions"].append(dict(fund("VB", 20), quantity=1, quantity_basis_date=NEXT))
    later["cash"] -= 20
    buy = dict(id="buy", date=NEXT, type="buy", symbol="VB", quantity=1, unit_price=20, fees=0)
    report = monitor(reviewed, NEXT, account=write(path, later), prices=prices, events=events(tmp_path, buy))
    assert report["status"] == "incomplete"
    assert report["prices"]["valued_count"] == 1 and report["prices"]["invested_value"] is None
    assert report["positions"][0]["drawdown20"]["change_pp"] == -10
    assert report["positions"][1]["drawdown20"]["change_pp"] is None
    assert any("VB: no market close" in gap for gap in report["gaps"])


def test_unknown_class_and_invalid_options(tmp_path, reviewed):
    later = statement()
    del later["positions"][0]["classification"]
    report = monitor(reviewed, NEXT, account=write(tmp_path / "update.json", later))
    assert report["status"] == "incomplete" and report["risk"]["equity_pct"]["after"] is None
    assert report["checks"]["classes"]["equity"]["deviation_pp"] is None
    for option in (dict(as_of=FIRST), dict(as_of=NEXT, confirm_basis=NEXT, account=tmp_path / "update.json"),
                   dict(as_of=NEXT)):
        with pytest.raises(ValueError):
            monitor(reviewed, **option)


def test_missing_policy_and_missing_quantity(tmp_path):
    from test_portfolio_review import unknown_review

    source = write(tmp_path / "before.json", statement(FIRST, shares=None))
    evidence = prepare(source, FIRST, tmp_path / "empty")
    path = tmp_path / "review.json"
    path.write_text(portfolio_review.encode(unknown_review(evidence)), encoding="utf-8")
    result = monitor(path, NEXT, account=write(tmp_path / "later.json", statement()))
    assert result["status"] == "incomplete"
    assert result["positions"][0]["price_effect"] is None
    assert any("no effective personal policy" in gap for gap in result["gaps"])
