from datetime import date, datetime
import json

import pytest

from etf_expert import collect_risk_prices, daily, daily_prices
from etf_expert.cli import main
from test_daily_prices import Response, chart


AS_OF = date(2025, 7, 6)


@pytest.fixture
def quotes(monkeypatch):
    # The two completed sessions before the July 4 holiday were July 2 and 3.
    prices = {"IVV": (99, 99), "VB": (98, 98), "VEA": (101, 101)}

    def fetch(request, timeout):
        symbol = request.full_url.split("?")[0].split("/")[-1]
        pair = prices[symbol]
        if isinstance(pair, Exception):
            raise pair
        result = chart()
        result["meta"]["symbol"] = symbol
        result["indicators"]["quote"][0]["close"] = [100, pair[0]]
        result["indicators"]["adjclose"][0]["adjclose"] = [100, pair[1]]
        return Response(json.dumps(dict(chart=dict(result=[result]))).encode())

    monkeypatch.setattr(collect_risk_prices, "urlopen", fetch)
    return prices


def test_first_run_standalone_cli(tmp_path, monkeypatch, quotes, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["daily", "collect", "--as-of", str(AS_OF)]) == 0
    folder, = (tmp_path / "data/runs/daily").iterdir()
    report = daily.verified_replay(folder)
    assert list(report["symbols"]) == ["IVV", "VB", "VEA"]
    assert report["previous_session"] == "2025-07-02"
    assert report["session"] == "2025-07-03"
    assert report["calendar_notes"] == [
        "2025-07-04 holiday/closure", "2025-07-05 weekend", "2025-07-06 weekend"]
    assert report["prior_session"] is None
    assert report["movers"] == ["VB", "IVV", "VEA"]
    assert report["risks"] and report["research"]
    assert report["alert_changes"]["new"] == ["VB drop"]
    for row in report["symbols"].values():
        assert row["source"]["url"].startswith("https://")
        assert row["source"]["collected_at_utc"] >= report["cutoff_utc"]
    output = capsys.readouterr().out
    assert "First run" in output and "VB -2.00%" in output
    assert (folder / "briefing.md").read_text(encoding="utf-8") in output
    assert not (tmp_path / "data/runs/pool").exists()


def test_saved_explicit_and_partial_replay(tmp_path, quotes, monkeypatch, capsys):
    saved = tmp_path / "watchlist.txt"
    saved.write_text("ivv:P\nVTI\nSPY", encoding="utf-8-sig")
    quotes.update(VTI=(97, 100), SPY=(104, 104))
    first, report = daily.collect(tmp_path, AS_OF)
    assert report["watchlist"] == ["IVV", "VTI", "SPY"]
    vti = report["symbols"]["VTI"]
    assert (vti["price_change_pct"], vti["adjusted_change_pct"]) == (-3, 0)
    assert report["movers"][0] == "SPY"
    quotes.update(IVV=TimeoutError("timeout"), VB=(None, 99), VTI=(102, None), VEA=(104, 104))
    assert main(["daily", "collect", "--history", str(tmp_path), "--as-of", str(AS_OF),
                 "--symbols", "vti"]) == 1
    live = capsys.readouterr().out
    assert "partial" in live and "stale" in live and "timeout" in live
    assert "Missing benchmarks** IVV, VB" in live
    second, = [p for p in tmp_path.iterdir() if p.is_dir() and p != first]
    report = daily.verified_replay(second)
    assert list(report["symbols"]) == ["IVV", "VB", "VEA", "VTI"]
    assert report["movers"] == ["VEA"]
    assert report["alert_changes"] == dict(new=["IVV data gap", "VB data gap", "VEA rise", "VTI data gap"],
                                            continuing=[], resolved=[], unassessed=["VB drop", "SPY rise"])
    assert report["symbols"]["VTI"]["adjusted_change_pct"] is None
    assert saved.read_text(encoding="utf-8-sig").split() == ["ivv:P", "VTI", "SPY"]

    monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: pytest.fail("network"))
    first.rename(tmp_path / "archived")
    saved.unlink()
    assert main(["daily", "replay", str(second)]) == 1
    assert capsys.readouterr().out == live
    next((second / "prices").glob("*.raw")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="replay"):
        daily.verified_replay(second)


def test_latest_eligible_prior_and_alert_changes(tmp_path, quotes):
    quotes.update(IVV=TimeoutError("timeout"))
    daily.collect(tmp_path, AS_OF)
    older, report = daily.collect(tmp_path, date(2025, 7, 4))
    assert report["prior_session"] is None
    quotes.update(VEA=(104, 104))
    _, report = daily.collect(tmp_path, AS_OF)
    assert report["alert_changes"]["continuing"] == ["IVV data gap", "VB drop"]
    quotes.update(IVV=(100, 100), VB=(99, 99))
    last, report = daily.collect(tmp_path, AS_OF)
    assert report["alert_changes"] == dict(new=[], continuing=["VEA rise"],
                                            resolved=["IVV data gap", "VB drop"], unassessed=[])
    assert older < last
    (last / "briefing.md").write_bytes(b"edited")
    with pytest.raises(ValueError, match="briefing does not replay"):
        daily.collect(tmp_path, AS_OF)


def test_no_comparisons_on_total_failure(tmp_path, quotes):
    for symbol in quotes:
        quotes[symbol] = TimeoutError("timeout")
    _, report = daily.collect(tmp_path, AS_OF)
    assert report["status"] == "partial"
    assert report["movers"] == []
    assert report["missing_benchmarks"] == list(quotes)
    assert len(report["alert_changes"]["new"]) == len(quotes)


def test_exact_move_and_venue_change():
    assert daily.change_pct([10.5, 10.71]) == 2
    prior = dict(symbols={"ABC": dict(venue="P", alerts=["rise"])})
    rows = {"ABC": dict(listing=dict(venue="Q"), status="complete", alerts=["rise"])}
    changes = daily.transitions(rows, prior)
    assert changes == dict(new=["ABC rise"], continuing=[], resolved=[], unassessed=["ABC rise"])


def test_two_session_briefing_is_still_a_valid_baseline(tmp_path, quotes):
    folder = tmp_path / "2025-07-06_20250706T210000Z"
    prices = daily_prices.collect(folder / "prices", list(quotes), date(2025, 7, 2), AS_OF)
    inputs = dict(watchlist=[], prior=None)
    legacy = daily.build(prices, inputs)
    assert legacy["policy"] == "daily-briefing-v1" and "signals" not in legacy
    (folder / "inputs.json").write_bytes(daily_prices.encode(inputs))
    (folder / "briefing.json").write_bytes(daily_prices.encode(legacy))
    (folder / "briefing.md").write_bytes(daily.markdown(legacy))
    _, report = daily.collect(tmp_path, AS_OF)
    assert report["alert_changes"]["continuing"] == ["VB drop"]
    assert report["signals"]["status"] == "partial"


def test_reject_bad_watchlist_and_unavailable_prior_close(tmp_path):
    saved = tmp_path / "custom.txt"
    saved.write_text("IVV IVV:P")
    with pytest.raises(ValueError, match="duplicate"):
        daily.collect(tmp_path, AS_OF, path=saved)
    with pytest.raises(ValueError, match="two completed"):
        daily.collect(tmp_path, date(2024, 1, 2))
    assert list(tmp_path.iterdir()) == [saved]


def test_before_close_uses_new_york_date_and_one_cutoff(monkeypatch, tmp_path, quotes):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime.fromisoformat("2025-07-07T19:59:59+00:00")

    monkeypatch.setattr(daily, "datetime", Clock)
    _, report = daily.collect(tmp_path)
    assert report["session"] == "2025-07-03"
    assert report["calendar_notes"][-1] == "2025-07-07 session not yet complete"
    assert report["cutoff_utc"] == "2025-07-07T19:59:59+00:00"
