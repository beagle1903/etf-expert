"""Replay synthetic chart responses without live requests or account files."""

from datetime import date, datetime
import json
from statistics import stdev

import pytest

from etf_expert import collect_risk_prices, daily, daily_prices, radar
from etf_expert.cli import main
from etf_expert.us_sessions import close_time, sessions
from test_daily_prices import Response, chart


END = date(2026, 12, 11)
DAYS = sessions(date(2026, 10, 1), END, datetime.fromisoformat("2026-12-12T00:00Z"))[-23:]
# Previous week 100 -> 90, latest week 90 -> 97. Still exactly 3% below the high.
TURN = [100] * 12 + [98, 96, 94, 92, 90, 91, 92, 93, 94, 97]
DROP = [100] * 16 + [99, 98, 97, 96, 95, 90]
QUIET = [100, 101] * 11


@pytest.fixture
def snapshot(monkeypatch, tmp_path):
    def save(name, curves, *, watch=None):
        days = DAYS[-len(next(iter(curves.values()))):]

        def fetch(request, timeout):
            symbol = request.full_url.split("?")[0].split("/")[-1]
            values = curves.get(symbol, QUIET)
            result = chart()
            result["meta"]["symbol"] = symbol
            if symbol == "IEFA":
                result["meta"]["exchangeName"] = "BTS"
            result["timestamp"] = [int(close_time(date.fromisoformat(d)).timestamp()) for d in days]
            result["indicators"] = dict(quote=[dict(close=[100] * len(days))], adjclose=[dict(adjclose=values)])
            return Response(json.dumps(dict(chart=dict(result=[result]))).encode())

        monkeypatch.setattr(collect_risk_prices, "urlopen", fetch)
        folder = tmp_path / name
        if watch is not None:
            folder, _ = daily.collect(folder, END, watch or None)
        else:
            daily_prices.collect(folder, list(curves), date.fromisoformat(days[0]), END)
        monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: pytest.fail("network on replay"))
        return folder
    return save


def test_full_briefing_watchlist_and_market_drop(snapshot, capsys):
    watch = ["IWM", "SPY", "IEFA:Z", "IVV", "OTHER"]
    folder = snapshot("daily", dict(SPY=TURN, IWM=DROP, VB=DROP, IEFA=QUIET), watch=watch)
    assert main(["radar", str(folder), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report == radar.replay(folder)
    assert (report["requested"], report["assessed"], report["flagged"], report["unresolved"]) == (5, 4, 1, 1)
    assert [r["listing"]["symbol"] for r in report["rows"]] == ["IWM", "SPY", "IEFA", "IVV", "OTHER"]
    drop, turn, quiet, anchor, unknown = report["rows"]
    assert drop["benchmark"] == "VB:P" and drop["metrics"]["excess5_pp"] == 0
    assert drop["status"] == "unflagged" and "Both fund and proxy fell" in " ".join(drop["conflicting"])
    assert quiet["benchmark"] == "VEA:P" and anchor["benchmark"] == "SPY:P"
    assert unknown["status"] == "unresolved" and unknown["metrics"]["return5_pct"] is not None
    assert unknown["metrics"]["excess20_pp"] is None
    assert turn["status"] == "flagged" and turn["benchmark"] == "IVV:P"
    assert turn["supporting"] and "Twenty-session return remains negative." in turn["conflicting"]
    m = turn["metrics"]
    assert (m["drawdown20_pct"], m["prior5_pct"], m["return20_pct"]) == (-3, -10, -3)
    assert m["return5_pct"] == round(700 / 90, 6)
    assert m["excess5_pp"] == round(700 / 90 - 1, 6)
    assert m["excess20_pp"] == -3
    sd = stdev(100 * (b - a) / a for a, b in zip(TURN, TURN[1:-1]))
    assert m["volatility20_pct"] == round(sd, 6)
    assert m["move_sd"] == round(300 / 94 / sd, 6)
    assert report["sources"]["VB"]["source"]["collected_at_utc"]
    assert report["sessions"] == DAYS[1:]
    assert main(["radar", str(folder)]) == 1
    text = capsys.readouterr().out
    assert "Closer look** SPY" in text and "Cautions" in text and "Gaps" in text
    with pytest.raises(SystemExit):
        main(["radar", str(folder), "--symbols", "SPY"])
    (folder / "inputs.json").write_bytes(b"{}")
    with pytest.raises(SystemExit):
        main(["radar", str(folder)])


@pytest.mark.parametrize("fund,base,reason", [
    (TURN[:-1] + [98], QUIET, "depth threshold"),
    (TURN[:7] + TURN[12:17] + [90] * 5 + TURN[17:], QUIET, "reversal"),
    (TURN[:-1] + [94.1], QUIET, "volatility-adjusted"),
    (TURN, QUIET[:-1] + [110], "Trailed the proxy"),
])
def test_no_flag_if_one_condition_fails(snapshot, capsys, fund, base, reason):
    folder = snapshot("quiet", dict(SPY=fund, IVV=base))
    assert main(["radar", str(folder), "--symbols", "SPY:P"]) == 0
    text = capsys.readouterr().out
    assert "No supported flags" in text and reason in text
    row, = radar.replay(folder, symbols=["SPY"])["rows"]
    assert row["status"] == "unflagged" and len(row["supporting"]) == 3


@pytest.mark.parametrize("benchmark", ["VEA:P", "IVV:Q", "SPY:P", "VOO:P"])
def test_incompatible_self_or_absent_proxy_never_falls_back(snapshot, benchmark):
    folder = snapshot("benchmark", dict(SPY=TURN, IVV=QUIET, VEA=QUIET))
    row, = radar.replay(folder, symbols=["SPY"], benchmark=benchmark)["rows"]
    assert row["benchmark"] == benchmark and row["status"] == "unresolved"
    assert row["unresolved"] and row["metrics"]["excess5_pp"] is None
    assert row["metrics"]["drawdown20_pct"] == -3


def test_valid_override_requires_only_21_proxy_closes_and_respects_target_pin(snapshot):
    folder = snapshot("override", dict(IVV=TURN, VOO=[None] + QUIET[1:]))
    report = radar.replay(folder, symbols=["IVV"], benchmark="voo:p")
    row, = report["rows"]
    assert row["benchmark"] == "VOO:P" and row["benchmark_consecutive"] == 21
    assert row["status"] == "flagged"
    assert "US large cap proxy VOO:P returned +1.00%" in radar.markdown(report)
    wrong, = radar.replay(folder, symbols=["IVV:Q"], benchmark="VOO:P")["rows"]
    assert wrong["status"] == "unresolved" and "mismatch" in wrong["unresolved"][0]
    assert wrong["metrics"]["drawdown20_pct"] is None


def test_missing_history_short_window_and_zero_volatility(snapshot):
    gap = TURN.copy()
    gap[4] = None
    folder = snapshot("missing", dict(SPY=gap, IVV=QUIET, VOO=[100] * 22, IWM=TURN, VB=gap))
    report = radar.replay(folder, symbols=["SPY", "VOO", "IWM", "ABSENT"])
    assert report["requested"] == report["unresolved"] == 4
    assert report["assessed"] == report["flagged"] == 0
    short, flat, proxy, missing = report["rows"]
    assert DAYS[5] in short["unresolved"][0] and short["consecutive"] == 17
    assert short["metrics"]["drawdown20_pct"] is None and short["metrics"]["return5_pct"] > 0
    assert flat["metrics"]["move_sd"] is None and "zero prior volatility" in flat["unresolved"][0]
    assert "VB:P history" in proxy["unresolved"][0] and proxy["metrics"]["excess20_pp"] is None
    assert "missing listing" in missing["unresolved"][0]
    assert "unusable adjusted_close" in report["sources"]["SPY"]["errors"][0]
    early = radar.replay(folder, session=DAYS[1])
    assert early["unresolved"] == early["requested"] == 5
    assert "short history" in early["rows"][0]["unresolved"][0]


def test_later_fund_and_benchmark_data_cannot_change_earlier_flags(snapshot):
    def earlier(name, extra, proxy):
        folder = snapshot(name, dict(SPY=TURN + [extra], IVV=QUIET + [proxy]))
        return radar.replay(folder, session=DAYS[-2], symbols=["SPY"])
    original = earlier("first", 80, 120)
    changed = earlier("second", 1000, None)
    assert original["flagged"] == changed["flagged"] == 1
    assert original["sessions"] == changed["sessions"] == DAYS[:-1]
    assert original["rows"] == changed["rows"]
    assert original["prices_sha256"] != changed["prices_sha256"]


def test_empty_watchlist_invalid_inputs_and_edited_prices(snapshot):
    folder = snapshot("benchmarks", dict(IVV=QUIET), watch=[])
    report = radar.replay(folder)
    assert report["requested"] == 0 and "no watchlist" in radar.markdown(report)
    prices = folder / "prices"
    for args in [["--benchmark", "IVV"], ["--session", "2026-12-12"], ["--symbols", "VB", "VB"]]:
        with pytest.raises(SystemExit):
            main(["radar", str(prices), *args])
    (prices / "daily.json").write_bytes(b"{}")
    with pytest.raises(SystemExit):
        main(["radar", str(prices)])
