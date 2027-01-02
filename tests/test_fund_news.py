"""Synthetic primary-source reviews. No network or personal inputs."""

from pathlib import Path

import pytest

from etf_expert import daily, fund_news
from etf_expert.cli import main
from etf_expert.investment_policy import read_json
from test_cli import invoke, write
from test_daily import AS_OF, quotes
from test_monitor import NEXT, replay, reviewed, statement


IDENTITY = dict(fund="Example Trust Series A", share_class="ETF shares")
NOTICE = dict(**IDENTITY, listing="IVV:P", event="close-a", revision=1, kind="closure",
              published=NEXT, effective="2025-08-01", fact="Trading is scheduled to end.")


def source(*rows, **changes):
    return dict(dict(source="Synthetic bulletin", type="issuer", url="https://issuer.example/notice",
                     collected_at_utc="2025-07-08T13:00Z", status="reviewed", notices=list(rows)), **changes)


def snapshot(*sources, day=NEXT):
    return dict(as_of=day, watchlist={"IVV:P": dict(**IDENTITY, sources=list(sources))})


def save(root, *sources, day=NEXT):
    path = write(root / "watch.json", snapshot(*sources)["watchlist"])
    folder = root / day
    assert main(["news", "report", str(path), "--as-of", day, "--output", str(folder)]) == 0
    return folder


def test_publication_cutoff_duplicates_class_and_amendment(tmp_path):
    correction = dict(NOTICE, published="2025-07-05", revision=2,
                      fact="Corrected last session.", effective="2025-08-04")
    sources = [source(correction, dict(NOTICE, share_class="Admiral"), dict(NOTICE, fund="New series"),
                      dict(NOTICE, listing="IVV:Q"), NOTICE),
               source(dict(NOTICE, published="2025-07-07"), NOTICE, type="exchange",
                      url="https://exchange.example/reprint")]
    early = save(tmp_path, *sources)
    late = save(tmp_path, *sources, day="2025-07-07")
    (tmp_path / "watch.json").unlink()
    for folder in (early, late):
        invoke(tmp_path, "news", "replay", folder)
        summary = (folder / "news.md").read_text(encoding="utf-8")
        assert "(upcoming)" in summary and "Possible implication" in summary and "Reported fact" in summary
        assert "https://exchange.example/reprint" in summary
        row = read_json(folder / "news.json")["listings"]["IVV:P"]
        event, = row["events"]
        assert row["status"] == "events"
        if folder == early:
            assert "Corrected" not in summary and "2025-08-04" not in str(row)
            assert event["revision"] == 1 and len(event["references"]) == 2
            assert len(row["excluded"]) == 5
        else:
            assert event["effective"] == "2025-08-04" and "superseded" in summary
            assert len(event["earlier"][0]["references"]) == 3
            assert len(row["excluded"]) == 3


def test_search_coverage_and_tampering(tmp_path):
    failure = source(status="failed", error="HTTP 403")
    data = snapshot(failure)["watchlist"]
    data["VB:P"] = dict(**IDENTITY, sources=[source(dict(NOTICE, share_class="Retail"))])
    data["VEA:P"] = dict(**IDENTITY, sources=[source(), failure])
    data["SPY:P"] = dict(**IDENTITY, sources=[])
    path = write(tmp_path / "input.json", data)
    out = tmp_path / "out"
    invoke(tmp_path, "news", "report", path, "--as-of", NEXT, "--output", out)
    report = fund_news.verified_replay(out)
    assert [r["status"] for r in report["listings"].values()] == ["failed", "none found", "incomplete", "failed"]
    summary = (out / "news.md").read_text(encoding="utf-8")
    assert summary.count("No relevant events") == 1 and "HTTP 403" in summary
    (out / "news.md").write_text("changed")
    invoke(tmp_path, "news", "replay", out, status=2)
    invoke(tmp_path, "news", "report", path, "--as-of", NEXT, "--output", out, status=2)


@pytest.mark.parametrize("rows", [
    [NOTICE, dict(NOTICE, effective="2025-08-02")],
    [NOTICE, dict(NOTICE, revision=2, published="2025-07-01")],
    [dict(NOTICE, fund=None)], [dict(NOTICE, published=None)], [dict(NOTICE, revision=True)],
])
def test_unresolved_notices_never_pass(rows):
    row = fund_news.build(snapshot(source(*rows)))["listings"]["IVV:P"]
    assert row["status"] == "incomplete" and row["gaps"] and not row["events"]


def test_missing_date_and_stale_collection():
    row = fund_news.build(snapshot(source(dict(NOTICE, effective=None)), day="2025-07-09"))["listings"]["IVV:P"]
    assert row["events"][0]["effective"] is None and len(row["gaps"]) == 2
    with pytest.raises(ValueError):
        fund_news.build(snapshot(source(NOTICE, status="failed", error="offline")))
    with pytest.raises(ValueError):
        fund_news.build(snapshot(source(url="file:///unknown")))


def test_future_notice_title_and_url_stay_out_of_briefing():
    later = source(dict(NOTICE, published="2025-07-07"), source="Later correction",
                   url="https://issuer.example/later-correction")
    report = fund_news.build(snapshot(source(NOTICE), later))
    for content in fund_news.files(report).values():
        assert b"correction" not in content and b"after cutoff" in content


def test_public_pilot_replays_without_network():
    data = read_json(Path(__file__).parents[1] / "docs/fund-news-pilot.json")
    rows = fund_news.build(dict(as_of="2025-12-20", watchlist=data))["listings"]
    assert {r["events"][0]["kind"] for r in rows.values()} == {"fee", "closure", "merger", "benchmark"}
    assert rows["PRF:P"]["status"] == "incomplete"


def test_daily_uses_verified_context_and_freezes_it(tmp_path, quotes):
    history = tmp_path / "daily"
    news = save(tmp_path, source(NOTICE), day=str(AS_OF))
    assert main(["daily", "collect", "--history", str(history), "--news", str(news), "--as-of", str(AS_OF)]) == 0
    folder, = history.iterdir()
    news.rename(tmp_path / "moved")
    report = daily.verified_replay(folder)
    assert report["news"]["outside"] == ["VB:P", "VEA:P"]
    assert "Trading is scheduled" in (folder / "briefing.md").read_text(encoding="utf-8")
    assert report["status"] == "complete"
    with pytest.raises(ValueError, match="same as-of"):
        daily.collect(history, AS_OF, news=save(tmp_path, source(NOTICE)))


def test_monitor_reassesses_only_matching_listings(tmp_path, reviewed):
    later = write(tmp_path / "later.json", statement())
    news = save(tmp_path, source(NOTICE, dict(NOTICE, event="old", published="2025-06-01", effective="2025-07-02")))
    report = replay(tmp_path, reviewed, "--account", later, "--news", news)
    assert report["status"] == "attention" and len(report["attention"]) == 1
    assert report["news"]["listings"]["IVV:P"]["older_events"] == 1
    assert "Check closure notice" in report["attention"][0]["reason"]
    assert report["positions"][0]["prior_decision"]["action"] == "Hold"


def test_no_cross_venue_or_future_collection():
    report = fund_news.build(snapshot(source(NOTICE)))
    position = dict(symbol="IVV", market="US", venue="Q", currency="USD")
    result = fund_news.context(report, NEXT, [position], "2025-07-01")
    assert not result["listings"] and result["outside"] == ["IVV:Q"]
    with pytest.raises(ValueError, match="after briefing"):
        fund_news.context(report, NEXT, [dict(position, venue="P")], "2025-07-01", "2025-07-08T12:00Z")
