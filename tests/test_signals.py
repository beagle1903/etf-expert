"""Frozen, synthetic Yahoo responses. No network or active research pool."""

from datetime import date, datetime
import json

import pytest

from etf_expert import collect_risk_prices, daily, daily_prices, signals
from etf_expert.cli import main
from etf_expert.investment_policy import save_policy
from etf_expert.portfolio_review import prepare, validate
from etf_expert.review_markdown import markdown
from etf_expert.us_sessions import close_time, sessions
from test_cli import write
from test_daily_prices import Response, chart
from test_portfolio_diagnostics import account, fund
from test_portfolio_review import policy, unknown_review


END = date(2026, 12, 11)
DAYS = sessions(date(2026, 10, 1), END, datetime.fromisoformat("2026-12-12T00:00Z"))[-22:]


@pytest.fixture
def quotes(monkeypatch):
    flat = [100] * 22
    responses = {}
    for symbol, values in {
        "IVV": flat, "VB": flat[:-2] + [99, 103], "VEA": flat[:-2] + [101, 97],
        "UP": list(range(100, 122)), "DOWN": list(range(121, 99, -1)),
        "TIE": flat[:-1] + [103], "SPLIT": flat, "OTHER": flat,
    }.items():
        result = responses[symbol] = chart()
        result["meta"]["symbol"] = symbol
        result["timestamp"] = [int(close_time(date.fromisoformat(d)).timestamp()) for d in DAYS]
        result["indicators"] = dict(quote=[dict(close=values.copy())], adjclose=[dict(adjclose=values.copy())])
        result["events"] = {}
    responses["SPLIT"]["indicators"]["quote"][0]["close"][:-1] = [200] * 21
    responses["SPLIT"]["events"] = dict(splits={"event": dict(numerator=2, denominator=1)})

    def fetch(request, timeout):
        symbol = request.full_url.split("?")[0].split("/")[-1]
        return Response(json.dumps(dict(chart=dict(result=[responses[symbol]]))).encode())

    monkeypatch.setattr(collect_risk_prices, "urlopen", fetch)
    return responses


def collect(folder, symbols):
    return daily_prices.collect(folder, list(symbols), date.fromisoformat(DAYS[0]), END)


def test_complete_briefing_and_pinned_replay(tmp_path, quotes, monkeypatch):
    folder, briefing = daily.collect(tmp_path, END, ["TIE", "UP", "DOWN", "SPLIT"])
    report = briefing["signals"]
    assert report["status"] == "complete" and report["sessions"] == DAYS
    assert (report["ranked"], report["requested"]) == (6, 7)
    ref, vb, vea, tie, up, down, split = report["rows"]
    assert ref["excluded"] == "reference symbol" and ref["current"]["rsi14"] == 50
    assert up["current"] == dict(close=121, sma5=119, sma20=111.5, rsi14=100,
                                  return5_pct=round(500 / 116, 6), return20_pct=round(2000 / 101, 6),
                                  excess20_pp=round(2000 / 101, 6))
    assert down["current"]["rsi14"] == 0
    assert [r["rank"] for r in report["rows"]] == [None, 2, 5, 2, 1, 6, 4]
    assert vb["tied"] and tie["tied"] and not up["tied"]
    assert vb["current"]["rsi14"] == 80 and vb["changes"] == dict(rsi14=80, excess20_pp=4)
    assert vea["current"]["rsi14"] == 20 and vea["changes"]["excess20_pp"] == -4
    assert "close moved above SMA20" in vb["crossings"]
    assert "close moved below SMA20" in vea["crossings"]
    assert split["current"]["return20_pct"] == 0 and split["crossings"] == []
    assert briefing["symbols"]["SPLIT"]["price_change_pct"] == -50
    text = (folder / "briefing.md").read_text(encoding="utf-8")
    assert "70 upward" in text and "30 downward" in text and "2 tied" in text
    assert "excess reached or crossed 0 upward" in text
    assert "Ranked 6/7" in text
    monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: pytest.fail("network"))
    assert daily.verified_replay(folder) == briefing


def test_missing_middle_and_final_sessions_preserve_scope(tmp_path, quotes):
    val = quotes["VB"]
    val["timestamp"].pop(3)
    val["indicators"]["quote"][0]["close"].pop(3)
    val["indicators"]["adjclose"][0]["adjclose"].pop(3)
    quotes["VEA"]["indicators"]["adjclose"][0]["adjclose"][-1] = None
    _, briefing = daily.collect(tmp_path, END, ["UP"])
    report = briefing["signals"]
    assert report["status"] == "partial" and (report["ranked"], report["requested"]) == (1, 4)
    _, vb, vea, up = report["rows"]
    assert vb["consecutive"] == 18 and DAYS[3] in vb["excluded"]
    assert vb["current"]["rsi14"] == 80 and vb["current"]["sma20"] is None
    assert briefing["symbols"]["VB"]["adjusted_change_pct"] is not None
    assert "stale" in vea["gap"] and vea["current"]["close"] is None
    assert vea["previous"]["return20_pct"] == 1
    assert not vea["crossings"] and up["rank"] == 1


@pytest.mark.parametrize("problem", ["currency", "venue", "absent", "incomplete"])
def test_no_fallback_to_another_benchmark(tmp_path, quotes, problem):
    if problem == "absent":
        del quotes["IVV"]
    elif problem == "incomplete":
        quotes["IVV"]["indicators"]["adjclose"][0]["adjclose"][4] = None
    else:
        field, value = ("currency", "EUR") if problem == "currency" else ("exchangeName", "NMS")
        quotes["IVV"]["meta"][field] = value
    prices = collect(tmp_path / "prices", quotes)
    report = signals.build(prices)
    assert report["benchmark_gap"] and report["ranked"] == 0
    vb = next(r for r in report["rows"] if r["symbol"] == "VB")
    assert vb["current"]["return20_pct"] == 3 and vb["current"]["excess20_pp"] is None
    assert vb["excluded"] == "IVV return unavailable"
    alternate = signals.build(prices, benchmark="VEA")
    vb = next(r for r in alternate["rows"] if r["symbol"] == "VB")
    assert vb["current"]["excess20_pp"] == 6


def test_historical_window_and_revisions(tmp_path, quotes, capsys):
    folder = tmp_path / "prices"
    collect(folder, ["IVV", "VB"])
    args = ["signals", str(folder), "--session", DAYS[-2]]
    assert main(args) == 1  # 21 closes, prior 20-session return unavailable
    original = capsys.readouterr().out
    old = json.loads(original)["rows"][1]
    assert old["current"]["return20_pct"] == -1 and old["previous"]["return20_pct"] is None
    assert old["gap"] == "short history"
    quotes["VB"]["indicators"]["adjclose"][0]["adjclose"][-1] = 1000
    later = collect(tmp_path / "later", ["IVV", "VB"])
    assert signals.build(later, session=DAYS[-2])["rows"][1] == old
    quotes["VB"]["indicators"]["adjclose"][0]["adjclose"][-2] = 200
    changed = collect(tmp_path / "revision", ["IVV", "VB"])
    assert signals.build(changed, session=DAYS[-2])["rows"][1] != old
    assert main(args) == 1 and capsys.readouterr().out == original
    with pytest.raises(SystemExit):
        main(["signals", str(folder), "--session", "2026-12-12"])
    (folder / "daily.json").write_bytes(b"changed")
    with pytest.raises(SystemExit):
        main(args)


def test_minimum_history_and_gaps_at_window_edges(tmp_path, quotes):
    prices = collect(tmp_path / "prices", ["IVV", "VB"])
    for key, length in [("sma5", 5), ("return5_pct", 6), ("rsi14", 15),
                        ("sma20", 20), ("return20_pct", 21), ("excess20_pp", 21)]:
        row = signals.build(prices, session=DAYS[length - 1])["rows"][1]
        assert row["current"][key] is not None and row["previous"][key] is None
    quotes["IVV"]["indicators"]["adjclose"][0]["adjclose"][0] = None
    prices = collect(tmp_path / "gap", ["IVV", "VB"])
    report = signals.build(prices)
    assert report["ranked"] == 1 and report["status"] == "partial"
    vb = report["rows"][1]
    assert vb["current"]["excess20_pp"] == 3 and vb["changes"]["excess20_pp"] is None
    assert not any("excess" in event for event in vb["crossings"])


def test_review_scopes_ranks_and_preserves_actions(tmp_path, quotes):
    folder = tmp_path / "prices"
    collect(folder, quotes)
    history = tmp_path / "history"
    save_policy(history, policy(max_fund_weight_bps=6000))
    holding = dict(fund("VB", 515), quantity=5, quantity_basis_date=str(END))
    path = write(tmp_path / "account.json", dict(account(), positions=[holding], cash=485))
    candidate = write(tmp_path / "new.json", dict(symbol="NEW", market="US", venue="P"))
    proof = prepare(path, str(END), history, prices=folder, candidate=candidate)
    assert proof["checks"] == prepare(path, str(END), history, candidate=candidate)["checks"]
    report = proof["signals"]
    assert (report["ranked"], report["requested"]) == (1, 2)
    assert report["rows"][1]["excluded"] == "missing listing in price run"
    notes = unknown_review(proof)
    assert "70 upward" in markdown(notes) and "Ranked 1/2" in markdown(notes)
    assert "signals" not in prepare(path, "2026-12-12", history, prices=folder)
    for venue in (None, "Q"):
        holding["venue"] = venue
        write(path, dict(account(), positions=[holding], cash=485))
        check = prepare(path, str(END), history, prices=folder)
        assert "mismatch" in check["signals"]["rows"][0]["gap"]
    proof["signals"]["ranked"] = 0
    with pytest.raises(ValueError, match="Evidence changed"):
        validate(proof, {k: v for k, v in notes.items() if k not in ("evidence", "recorded_at_utc")})
