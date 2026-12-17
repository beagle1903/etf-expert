"""Synthetic Vanguard-shaped responses. No live issuer data or network calls."""
import json
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

import pytest

from etf_expert import holdings_evidence as h
from etf_expert.diversification import holdings_inputs


def request(fund):
    fid = {"VB": "0969", "VEA": "0936"}[fund]
    return dict(fund=fund, id=fund.lower(), adapter="vanguard-json",
                url=f"https://investor.vanguard.com/irr/funds/profile/{fid}-AdditionalFundData")


def feed(ticker="VB", stamp="11/30/2026"):
    return dict(historicalPrice=dict(ticker=ticker), holdingDetails=dict(
        asOfDate=stamp, equityHoldings=[dict(securityType="EQ.STOCK", isin="US0378331005",
                                             marketValuePercentage="100.00%")],
        shortTermReservesHoldings=[], derivativeHoldings=[],
        portfolioCompositionFile=dict(usageCode="CRRD")))


def collect(tmp_path, monkeypatch, feeds, status=200, redirect=False, requested_date=None):
    requests = [request("VB"), request("VEA")]
    if requested_date:
        requests[0]["requested_date"] = requested_date
    cohort = dict(funds=["VB", "VEA"], comparison_date="2026-12-17", max_age_days=31,
                  requests=requests)
    path = tmp_path / "input.json"
    path.write_text(h.dump(cohort))
    responses = {r["url"]: h.dump(f).encode() for r, f in zip(requests, feeds, strict=True)}

    def fetch(url, timeout):
        response = BytesIO(responses[url])
        response.url = "https://example.org/" if redirect else url
        response.status = status
        response.headers = {"Content-Type": "application/json"}
        return response

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 17, 12, tzinfo=tz)

    monkeypatch.setattr(h, "datetime", Clock)
    monkeypatch.setattr(h, "urlopen", fetch)
    root = tmp_path / "run"
    h.collect(path, root)
    return root


def test_diagnostics_retain_signed_values_and_all_instruments():
    payload = feed()
    details = payload["holdingDetails"]
    stock = details["equityHoldings"][0]
    details["equityHoldings"] += [
        dict(isin=stock["isin"], securityType="EQ.RIGHT", extra="retained"),
        dict(isin="US0378331006", marketValuePercentage="1.00"),
        dict(isin="us0378331005", marketValuePercentage="101.00%"),
    ]
    details["shortTermReservesHoldings"] = [dict(securityType="MM.CASH", marketValuePercentage="1.50%")]
    details["derivativeHoldings"] = [
        dict(securityType="DE.IND", isin="US5949181045", marketValuePercentage="-0.25%",
             marketValueBaseCurrency="-$500", shareQuantity="-1", faceAmount="-$1"),
        dict(securityType="CT.SPOT", marketValuePercentage="-0.00%"),
    ]
    result = h.parse(h.dump(payload).encode(), request("VB"))
    rows = result["rows"]
    assert len(rows) == 7
    for row in rows:
        assert row["raw"] == details[row["array"]][row["row"] - 1]
        assert row["identity"] is None
    assert [r["isin_status"] for r in rows] == ["valid", "valid", "invalid", "invalid",
                                               "missing", "valid", "missing"]
    assert result["duplicate_rows"] == [dict(isin=stock["isin"], occurrences=[
        dict(array="equityHoldings", row=1), dict(array="equityHoldings", row=2)])]
    assert result["invalid_weight_rows"] == 3
    assert [r["weight_status"] for r in rows] == [
        "printed", "missing", "invalid", "invalid", "printed", "negative", "negative_zero"]
    assert rows[-1]["weight_pct"].is_signed()
    assert rows[-2]["negative_fields"] == ["shareQuantity", "marketValueBaseCurrency", "faceAmount"]
    assert result["arrays"]["derivativeHoldings"]["printed_sum_pct"] == Decimal("-0.25")
    assert result["printed_residual_pct"] == Decimal("-1.25")
    assert result["unexplained_residual_pct"] is None
    assert not result["positions"] and not result["bounds_usable"]
    del stock["marketValuePercentage"]
    details["shortTermReservesHoldings"] = details["derivativeHoldings"] = []
    missing = h.parse(h.dump(payload).encode(), request("VB"))
    assert missing["printed_sum_pct"] is missing["printed_residual_pct"] is None


def test_replay_never_promotes_vanguard_to_nav_even_at_100_percent(tmp_path, monkeypatch):
    first = feed()
    first["holdingDetails"].update(weightBasis="NAV", scope="full", sectorTaxonomy="GICS")
    root = collect(tmp_path, monkeypatch, [first, feed("VEA")])
    monkeypatch.setattr(h, "urlopen", lambda *a, **kw: pytest.fail("network in replay"))
    h.main(["replay", str(root)])
    path = root / "holdings-report.json"
    original = path.read_bytes()
    h.main(["replay", str(root)])
    assert path.read_bytes() == original
    report = json.loads(original)
    assert report["request_coverage"]["partial"] == 2
    for r in report["requests"]:
        assert not r["bounds_usable"] and r["date_errors"] == [] and r["age_days"] == 17
        assert r["metadata"]["scope"] == "unverified"
        assert r["metadata"]["weight_basis"] is r["sectors"]["taxonomy"] is r["sectors"]["version"] is None
        assert r["metadata"]["observation_date"] == "2026-11-30"
    pair = report["pairs"]["VB/VEA"]
    assert all(pair["holdings"][k] is None for k in ("lower_pct", "upper_pct", "exact_pct"))
    assert pair["sectors"]["status"] == "unknown"
    usable, _ = holdings_inputs(root, SimpleNamespace(as_of=date(2026, 12, 17), max_age_days=31))
    assert usable == {}
    (root / "vb.raw").write_bytes(b"x" + (root / "vb.raw").read_bytes()[1:])
    assert "digest" in h.report(root)["requests"][0]["errors"][0]


@pytest.mark.parametrize("stamp,requested,errors", [
    ("10/31/2026", None, ["future or stale observation"]),
    ("12/18/2026", None, ["observation after collection", "future or stale observation"]),
    ("11/29/2026", None, []),
    ("11/29/2026", "2026-11-30", ["requested observation date mismatch"]),
])
def test_date_checks_and_misalignment(tmp_path, monkeypatch, stamp, requested, errors):
    root = collect(tmp_path, monkeypatch, [feed(stamp=stamp), feed("VEA")], requested_date=requested)
    report = h.report(root)
    a, b = report["requests"]
    assert a["metadata"]["observation_date"] != b["metadata"]["observation_date"]
    assert a["date_errors"] == errors
    assert report["pairs"]["VB/VEA"]["holdings"]["upper_pct"] is None


def test_wrong_identity_and_invalid_layout(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="URL"):
        h.parse(b"{}", dict(request("VB"), url=request("VEA")["url"]))
    with pytest.raises(ValueError, match="unreviewed"):
        h.parse(b"{}", dict(request("VB"), fund="OTHER"))
    with pytest.raises(ValueError, match="duplicate"):
        h.parse(b'{"holdingDetails":{}, "holdingDetails":{}}', request("VB"))
    with pytest.raises(ValueError, match="JSON number"):
        h.parse(b'{"holdingDetails":NaN}', request("VB"))
    broken = feed("VEA")
    broken["holdingDetails"]["equityHoldings"] = {}
    root = collect(tmp_path, monkeypatch, [feed("VEA"), broken])
    a, b = h.report(root)["requests"]
    assert "ticker mismatch" in a["errors"][0] and "array" in b["errors"][0]
    assert a["status"] == b["status"] == "unsupported"


@pytest.mark.parametrize("changes", [dict(asOfDate=None), dict(equityHoldings=[None]),
                                     dict(otherHoldings=[]), dict(asOfDate="11/31/2026")])
def test_malformed_source_keeps_raw_and_other_fund(tmp_path, monkeypatch, changes):
    payload = feed()
    payload["holdingDetails"].update(changes)
    root = collect(tmp_path, monkeypatch, [payload, feed("VEA")])
    a, b = h.report(root)["requests"]
    assert a["status"] == "unsupported" and a["errors"]
    assert b["status"] == "partial"
    assert (root / "vb.raw").read_bytes() == h.dump(payload).encode()


def test_redirect(tmp_path, monkeypatch):
    root = collect(tmp_path, monkeypatch, [feed(), feed("VEA")], redirect=True)
    assert "final URL" in h.report(root)["requests"][0]["errors"][0]


def test_failed_requests(tmp_path, monkeypatch):
    feeds = [feed(), feed("VEA")]
    root = collect(tmp_path, monkeypatch, feeds, status=403)
    a, b = h.report(root)["requests"]
    assert a["errors"] == ["HTTP 403"] and "not attempted" in b["errors"][0]
    assert (root / "vb.raw").read_bytes() == h.dump(feeds[0]).encode()
    (root / "vb.raw").write_bytes(b"tamper")
    assert "digest" in h.report(root)["requests"][0]["errors"][0]
