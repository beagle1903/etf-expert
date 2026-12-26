from datetime import date, datetime, UTC
from http.client import IncompleteRead
from io import BytesIO
import json
from urllib.error import HTTPError

import pytest

from etf_expert import collect_risk_prices, daily_prices
from etf_expert.cli import main
from etf_expert.us_sessions import sessions


START = date(2025, 7, 2)
END = date(2025, 7, 6)


def stamp(day):
    return int(datetime(2025, 7, day, 13, 30, tzinfo=UTC).timestamp())


def chart():
    return dict(meta=dict(symbol="IVV", instrumentType="ETF", exchangeName="PCX", currency="USD",
                          dataGranularity="1d", exchangeTimezoneName="America/New_York"),
                timestamp=[stamp(2), stamp(3)],
                indicators=dict(quote=[dict(close=[100, 99])], adjclose=[dict(adjclose=[99, 99])]),
                events=dict(dividends={"ex": dict(date=stamp(3), amount=1)}))


class Response(BytesIO):
    status = 200


def serve(monkeypatch, result):
    data = json.dumps(dict(chart=dict(result=[result], error=None))).encode()
    monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: Response(data))
    return data


def test_distribution_and_independent_cli_replay(monkeypatch, tmp_path, capsys):
    raw = serve(monkeypatch, chart())
    run = tmp_path / "watch"
    assert main(["daily-prices", "collect", str(run), "--symbols", "ivv",
                 "--as-of", str(END), "--start", str(START)]) == 0
    saved = capsys.readouterr().out
    report = json.loads(saved)
    assert report["expected_sessions"] == ["2025-07-02", "2025-07-03"]
    fund = report["funds"]["IVV"]
    assert fund["listing"] == dict(symbol="IVV", venue="P", market="US", currency="USD")
    assert fund["observations"] == {
        "2025-07-02": {"market_close": 100, "adjusted_close": 99},
        "2025-07-03": {"market_close": 99, "adjusted_close": 99},
    }
    path = run / (fund["source"]["sha256"] + ".raw")
    assert path.read_bytes() == raw
    monkeypatch.setattr(collect_risk_prices, "urlopen", lambda *a, **kw: pytest.fail("network"))
    assert main(["daily-prices", "replay", str(run)]) == 0
    assert capsys.readouterr().out == saved
    with pytest.raises(FileExistsError):
        daily_prices.collect(run, ["IVV"], START, END)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="does not replay"):
        daily_prices.verified_replay(run)


@pytest.mark.parametrize("at, final", [
    ("2025-07-03T16:59:59Z", "2025-07-02"), ("2025-07-03T17:00:00Z", "2025-07-03"),
    ("2025-07-07T19:59:59Z", "2025-07-03"), ("2025-07-07T20:00:00Z", "2025-07-07"),
    ("2025-01-09T23:00:00Z", "2025-01-08"), ("2026-12-25T18:00:00Z", "2026-12-24"),
])
def test_calendar_and_completion(at, final):
    now = datetime.fromisoformat(at)
    assert sessions(date(2025, 1, 1), now.date(), now)[-1] == final


@pytest.mark.parametrize("symbols", [[], ["ivv", "IVV:P"], ["IVV:X"], ["../IVV"]])
def test_bad_requests_rejected_before_collection(tmp_path, symbols):
    with pytest.raises(ValueError):
        daily_prices.collect(tmp_path / "watch", symbols, START, END)
    assert not list(tmp_path.iterdir())


def test_same_day_confirmation_and_calendar_limits():
    now = datetime.fromisoformat("2025-07-03T18:00Z")
    with pytest.raises(ValueError, match="unconfirmed"):
        daily_prices.check_last_trade({}, "2025-07-03", now)
    daily_prices.check_last_trade(dict(regularMarketTime=int(now.timestamp()) - 3600), "2025-07-03", now)
    with pytest.raises(ValueError, match="calendar"):
        sessions(date(2023, 12, 31), START, now)
    with pytest.raises(ValueError, match="no completed"):
        sessions(now.date(), now.date(), now.replace(hour=16))
    with pytest.raises(ValueError, match="collection date"):
        sessions(START, END, now)


def test_absent_adjusted_prices_never_substitute_closes(tmp_path, monkeypatch):
    result = chart()
    del result["indicators"]["adjclose"]
    serve(monkeypatch, result)
    folder = tmp_path / "watch"
    fund = daily_prices.collect(folder, ["IVV"], START, END)["funds"]["IVV"]
    assert fund["status"] == "partial"
    assert fund["observations"]["2025-07-02"] == dict(market_close=100, adjusted_close=None)
    requests = folder / "requests.json"
    manifest = json.loads(requests.read_bytes())
    manifest["requests"]["IVV"]["url"] += "changed"
    requests.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="mismatched chart"):
        daily_prices.verified_replay(folder)


@pytest.mark.parametrize("fault, reason", [
    ("gap", "missing"), ("stale", "stale"), ("null", "adjusted_close"),
    ("duplicate", "duplicate"), ("holiday", "unexpected"), ("short", "partial"),
    ("symbol", "mismatched"), ("exchangeName", "mismatched"), ("currency", "currency"),
    ("instrumentType", "mismatched"), ("regularMarketTime", "stale"),
    ("dataGranularity", "mismatched"), ("exchangeTimezoneName", "mismatched"),
])
def test_unusable_or_partial_chart(tmp_path, monkeypatch, fault, reason):
    result = chart()
    if fault in result["meta"]:
        result["meta"][fault] = "wrong"
    elif fault == "regularMarketTime":
        result["meta"][fault] = stamp(3)
    elif fault in ("gap", "stale"):
        index = 0 if fault == "gap" else 1
        result["timestamp"].pop(index)
        result["indicators"]["quote"][0]["close"].pop(index)
        result["indicators"]["adjclose"][0]["adjclose"].pop(index)
    elif fault == "null":
        result["indicators"]["adjclose"][0]["adjclose"][0] = None
    elif fault == "short":
        result["indicators"]["quote"][0]["close"].pop()
    else:
        result["timestamp"][1] = stamp(2 if fault == "duplicate" else 4)
    serve(monkeypatch, result)
    folder = tmp_path / "watch"
    fund = daily_prices.collect(folder, ["IVV:P"], START, END)["funds"]["IVV"]
    assert fund["status"] != "complete" and reason in str(fund["errors"])
    if fault == "gap":
        assert fund["missing_sessions"] == ["2025-07-02"]
        assert "2025-07-02" not in fund["observations"]
    assert daily_prices.verified_replay(folder)["funds"]["IVV"] == fund


def test_revisions_and_no_fallback_after_rate_limit(tmp_path, monkeypatch):
    result = chart()
    serve(monkeypatch, result)
    first = tmp_path / "first"
    original = daily_prices.collect(first, ["IVV"], START, END)
    result["indicators"]["adjclose"][0]["adjclose"][0] = 98
    serve(monkeypatch, result)
    second = tmp_path / "second"
    updated = daily_prices.collect(second, ["IVV"], START, END, first)
    assert updated["funds"]["IVV"]["revisions"] == [
        dict(session="2025-07-02", field="adjusted_close", before=99, after=98)]
    assert daily_prices.verified_replay(first) == original
    assert daily_prices.verified_replay(second) == updated
    result["meta"]["exchangeName"] = "NMS"
    serve(monkeypatch, result)
    changed = daily_prices.collect(tmp_path / "changed", ["IVV"], START, END, second)
    assert "listing differs" in str(changed["funds"]["IVV"]["errors"])

    def limited(req, timeout):
        assert "/IVV?" in req.full_url
        raise HTTPError(req.full_url, 429, "limited", {}, BytesIO(b"limit"))

    monkeypatch.setattr(collect_risk_prices, "urlopen", limited)
    failed = tmp_path / "failed"
    assert main(["daily-prices", "collect", str(failed), "--symbols", "IVV", "VB",
                 "--as-of", str(END), "--previous", str(second)]) == 1
    funds = daily_prices.verified_replay(failed)["funds"]
    assert funds["IVV"]["source"]["http_status"] == 429
    assert "skipped" in funds["VB"]["source"]["error"]
    assert all(f["status"] == "failed" and not f["observations"] for f in funds.values())
    assert next(failed.glob("*.raw")).read_bytes() == b"limit"


def test_mixed_responses_and_transport_errors(tmp_path, monkeypatch):
    def fetch(req, timeout):
        if "/VB?" in req.full_url:
            raise IncompleteRead(b"partial", 12)
        if "/VEA?" in req.full_url:
            raise TimeoutError("timeout")
        if "/SPY?" in req.full_url:
            return Response(b'{"chart":{"error":{"description":"unavailable"}}}')
        return Response(json.dumps(dict(chart=dict(result=[chart()]))).encode())

    monkeypatch.setattr(collect_risk_prices, "urlopen", fetch)
    folder = tmp_path / "watch"
    funds = daily_prices.collect(folder, ["VB", "VEA", "SPY", "IVV"], START, END)["funds"]
    assert (folder / (funds["VB"]["source"]["sha256"] + ".raw")).read_bytes() == b"partial"
    assert "timeout" in funds["VEA"]["errors"]
    assert "unavailable" in str(funds["SPY"]["errors"])
    assert [f["status"] for f in funds.values()] == ["failed"] * 3 + ["complete"]
    assert daily_prices.verified_replay(folder)["funds"] == funds
