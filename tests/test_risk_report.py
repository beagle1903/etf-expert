from datetime import date, datetime, time, timedelta, UTC
from hashlib import sha256
from io import BytesIO
import json
from math import sqrt
from urllib.error import HTTPError

import pytest

from etf_expert import collect_risk_prices
from etf_expert.build_portfolio import build
from etf_expert.risk_prices import history, month_ends, path_statistics
from etf_expert.risk_report import report
from test_build_portfolio import fund, profile, diversification_profile, synthetic_fund, synthetic_holdings


def test_weighted_rebalanced_path_and_initial_peak():
    # First fund halves, then doubles. The flat fund dampens each month's move.
    measured = path_statistics({"A": 5000, "B": 5000},
                               {"A": {"a": 100, "b": 50, "c": 100}, "B": {"a": 100, "b": 100, "c": 100}})
    assert measured["monthly_returns"] == [-.25, .5]
    assert measured["maximum_month_end_drawdown_pct"] == 25
    assert measured["annualized_volatility_pct"] == pytest.approx(100 * .75 / sqrt(2) * sqrt(12))
    with pytest.raises(ValueError, match="dates differ"):
        path_statistics({"A": 5000, "B": 5000}, {"A": {"a": 1}, "B": {"b": 1}})


def test_legacy_replay_missing_evidence_and_mismatched_inputs():
    p = profile()
    records = [fund(s, 10) for s in "ABC"]
    saved = build(records, p)
    r = report(records, p, saved)
    assert r["requested_preferences"]["risk_tolerance"] == "unspecified"
    assert r["historical_risk"]["status"] == "insufficient_evidence"
    assert r["asset_weights_bps"] == {"equity": 10000, "bond": 0}
    assert r["diversification"]["pairs_with_bounds"] == 0
    assert r["diversification"]["sectors"]["unknown_bps_of_portfolio"] == "10000"
    saved["positions"][0]["weight_bps"] -= 1
    with pytest.raises(ValueError, match="does not replay"):
        report(records, p, saved)


def test_withheld_profile_reports_known_conflict():
    p = dict(profile(), risk_tolerance="low")
    records = [fund(s, 10) for s in "ABC"]
    r = report(records, p, build(records, p))
    assert r["allocation_status"] == "infeasible"
    assert {c["control"]: c["status"] for c in r["compliance"]}["max_equity_weight_bps"] == "fail"
    assert r["largest_fund_weight_bps"] is None


def position(symbol="ABC"):
    return dict(symbol=symbol, market="US", venue="P", currency="USD", weight_bps=10000)


def raw_prices():
    dates = []
    for end in month_ends(date(2026, 12, 11)):
        last = end - timedelta(days=max(0, end.weekday() - 4))
        dates.append(int(datetime.combine(last, time(16), UTC).timestamp()))
    return {"chart": {"result": [{
        "meta": dict(symbol="ABC", instrumentType="ETF", exchangeName="PCX", dataGranularity="1d",
                     exchangeTimezoneName="America/New_York", currency="USD"),
        "timestamp": dates, "indicators": {"adjclose": [{"adjclose": [100] * len(dates)}]},
    }]}}


@pytest.mark.parametrize("fault", ["none", "currency", "month", "null", "hash", "exchange", "duplicate"])
def test_cache_evidence_checks(tmp_path, fault):
    chart = raw_prices()
    r = chart["chart"]["result"][0]
    if fault == "currency":
        r["meta"]["currency"] = "EUR"
    if fault == "exchange":
        r["meta"]["exchangeName"] = "NYQ"
    if fault == "month":
        r["timestamp"].pop()
        r["indicators"]["adjclose"][0]["adjclose"].pop()
    if fault == "null":
        r["indicators"]["adjclose"][0]["adjclose"][4] = None
    if fault == "duplicate":
        r["timestamp"][4] = r["timestamp"][3]
    raw = json.dumps(chart).encode()
    digest = sha256(raw).hexdigest()
    (tmp_path / (digest + ".raw")).write_bytes(raw if fault != "hash" else raw + b" ")
    manifest = tmp_path / "prices.json"
    manifest.write_text(json.dumps({"ABC": dict(sha256=digest, collected_at_utc="2026-12-01T18:00:00Z",
                                                url="https://query1.finance.yahoo.com/v8/finance/chart/ABC")}))
    h = history([position()], dict(as_of="2026-12-11", currency="USD"), manifest)
    if fault == "none":
        assert h["months"] == 12 and h["annualized_volatility_pct"] == h["maximum_month_end_drawdown_pct"] == 0
    else:
        assert h["status"] == "insufficient_evidence" and h["funds"]["ABC"]["reason"]


def test_rate_limit_accounts_for_all_selected_funds(tmp_path, monkeypatch):
    calls = []
    def limited(req, timeout):
        calls.append(req.full_url)
        raise HTTPError(req.full_url, 429, "limited", {}, BytesIO(b"limit"))

    monkeypatch.setattr(collect_risk_prices, "urlopen", limited)
    saved = dict(status="allocated", profile={"as_of": "2026-12-11"}, positions=[position(), position("DEF")])
    entries = collect_risk_prices.collect(saved, tmp_path / "cache")
    assert len(calls) == 1
    assert entries["ABC"]["http_status"] == 429 and "skipped" in entries["DEF"]["error"]
    with pytest.raises(FileExistsError):
        collect_risk_prices.collect(saved, tmp_path / "cache")

def test_saved_holdings_controls_and_measured_overlap():
    records = [synthetic_fund("SYNTH_A", 1), synthetic_fund("SYNTH_B", 2)]
    p = diversification_profile(max_pairwise_overlap_bps=5000, max_sector_weight_bps=7500)
    p["market"] = "US"
    for record in records:
        record["listing"]["market"] = "US"
    cache = synthetic_holdings()
    saved = json.loads(json.dumps(build(records, p, holdings_run=cache)))
    r = report(records, p, saved, holdings_run=cache)
    assert r["allocation_status"] == "allocated"
    assert r["diversification"]["pairs_with_bounds"] == 1
    assert r["diversification"]["pairs"][0]["exact_pct"] == 50
    assert r["diversification"]["sectors"]["largest_sector_lower_bps_of_equity"] == "7500"
    assert all(c["status"] == "pass" for c in r["compliance"])
