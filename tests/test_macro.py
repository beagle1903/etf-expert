"""Synthetic primary releases and price snapshots, entirely offline."""

from datetime import datetime
from io import BytesIO
import json
from urllib.error import HTTPError

import pytest

from etf_expert import collect_risk_prices, daily, macro, regime
from etf_expert.cli import main
from etf_expert.investment_policy import save_policy
from etf_expert.portfolio_review import validate, worksheet
from test_cli import invoke, write
from test_daily_prices import Response
from test_portfolio_diagnostics import DAY, account
from test_portfolio_review import policy, run, unknown_review
from test_signals import END, quotes


class Clock(datetime):
    now_utc = "2026-12-11T15:00:00Z"

    @classmethod
    def now(cls, tz):
        return datetime.fromisoformat(cls.now_utc).astimezone(tz)


def treasury(days=(3, 4, 7, 8, 9), yields=(4, 4.01, 4.08, 4.04, 4.05)):
    days = "".join(f'<th id="col{i}">2026<br>Dec<br>{day}</th>'
                   for i, day in enumerate(days, 1))
    cells = "".join(f'<td headers="nom col{i}">&nbsp;{v}&nbsp;</td>'
                    for i, v in enumerate(yields, 1))
    return (f'4:15pm Release date: December 10, 2026 Yields in percent per annum'
            f'<table id="h15table">{days}<tr><th headers="real">10-year</th><td>2</td></tr>'
            f'<th id="nom">Nominal 9</th><tr><th headers="a nom">10-year</th>{cells}</tr></table>').encode()


def monthly(key, values):
    data = [dict(year=y, period="M" + m, value=v, footnotes=[{}]) for y, m, v in values]
    series = dict(seriesID=macro.URLS[key].split("/")[-1], data=data)
    return json.dumps(dict(status="REQUEST_SUCCEEDED", Results=dict(series=[series]))).encode()


@pytest.fixture
def releases(monkeypatch):
    bodies = dict(rates=treasury(),
                  inflation=monthly("inflation", [("2025", "11", "100"), ("2025", "13", "104"),
                                                  ("2026", "11", "103")]),
                  activity=monthly("activity", [("2026", "11", "4.0"), ("2026", "10", "4.1")]))
    monkeypatch.setattr(macro, "datetime", Clock)
    monkeypatch.setattr(Clock, "now_utc", "2026-12-11T15:00:00Z")

    def fetch(request, timeout):
        key, = [k for k, url in macro.URLS.items() if request.full_url == url]
        body = bodies[key]
        if isinstance(body, Exception):
            raise body
        return Response(body)

    monkeypatch.setattr(collect_risk_prices, "urlopen", fetch)
    return bodies


@pytest.fixture
def snapshot(tmp_path, releases):
    return macro.collect(tmp_path / "snapshot")


def assess(snapshot, day=DAY, cutoff=None):
    return regime.build(snapshot, day, None, [("BND", "bond"), ("X", "unknown")], cutoff_utc=cutoff)


CLOSURE = b'<td width="1%" align="right">*</td><td>Markets closed.</td>'


def test_christmas_closure_and_legacy_replay(tmp_path, releases):
    Clock.now_utc = "2026-12-29T07:31:34Z"
    page = treasury([21, 22, 23, 24, "25*"], [5.02, 5.02, 5.03, 5.04, ""])
    releases["rates"] = page.replace(b"December 10", b"December 28") + CLOSURE
    folder = tmp_path / "christmas"
    snapshot = macro.collect(folder)
    assert macro.verified_replay(folder) == snapshot
    series = snapshot["series"]["rates"]
    assert series["scheduled_release_utc"] == "2026-12-28T21:15:00+00:00"
    assert series["observations"]["2026-12-25"] == dict(value=None, market_closed=True)
    report = assess(snapshot, "2026-12-29")
    row = report["observations"]["rates"]
    assert (row["start"], row["end"], row["value"]) == ("2026-12-21", "2026-12-24", 2)
    assert "rates" in report["assessment"]["neutral"]
    assert "Markets closed 2026-12-25" in "\n".join(regime.markdown(report))
    assert "stale through 2026-12-24" in assess(snapshot, "2027-01-01")["observations"]["rates"]["error"]
    assert "vintage unavailable" in assess(snapshot, "2026-12-28")["observations"]["rates"]["error"]

    # Pre-fix manifests had no parser version and recorded a partial release.
    manifest = json.loads((folder / "requests.json").read_bytes())
    del manifest["h15_version"]
    write(folder / "requests.json", manifest)
    old = macro.replay(folder)
    assert old["series"]["rates"]["error"] == "unusable rates release (expected five H.15 dates)"
    (folder / "macro.json").write_bytes(macro.encode(old))
    assert macro.verified_replay(folder) == old


@pytest.mark.parametrize("dates, values, expected", [
    (["3*", 4, 7, 8, 9], ["", 4.01, 4.08, 4.04, 4.05], 4),
    ([3, 4, "7*", 8, 9], [4, 4.01, "", 4.04, 4.05], 5),
    ([3, 4, 7, 8, "9*"], [4, 4.01, 4.08, "", ""], None),
    ([3, 4, 7, 8, 9], [4, 4.01, 4.08, 4.04, ""], None),
])
def test_only_exclude_confirmed_closures(tmp_path, releases, dates, values, expected):
    releases["rates"] = treasury(dates, values) + CLOSURE
    report = assess(macro.collect(tmp_path / "run"))
    row = report["observations"]["rates"]
    assert row["value"] == expected
    if expected is None:
        assert "missing endpoint" in row["error"]


def test_reject_ambiguous_holiday_or_misaligned_column():
    page = treasury([3, 4, 7, 8, "9*"])
    with pytest.raises(ValueError, match="unconfirmed"):
        macro.h15(page)
    with pytest.raises(ValueError, match="unexpected H.15 yield"):
        macro.h15(page + CLOSURE)
    with pytest.raises(ValueError, match="misaligned"):
        macro.h15(page.replace(b"nom col5", b"nom col4") + CLOSURE)


def test_calendar_units_and_conflict(snapshot, tmp_path, monkeypatch):
    monkeypatch.setattr(collect_risk_prices, "urlopen", None)
    assert json.loads(invoke(tmp_path, "macro", "replay", "snapshot").stdout) == snapshot
    report = assess(snapshot)
    observations = report["observations"]
    assert observations["rates"]["scheduled_release_utc"] == "2026-12-10T21:15:00+00:00"
    assert observations["inflation"]["scheduled_release_utc"] is None
    assert observations["inflation"]["start"] == "2025-11"
    assert [row["value"] for row in observations.values()] == [5, 3, -0.1, None]
    view = report["assessment"]
    assert view["label"] == "mixed"
    assert view["pressure"] == ["rates", "inflation"] and view["support"] == ["activity"]
    assert view["missing"] == ["market"]
    assert "fixed-rate" in report["implications"][0]["note"]
    assert "unavailable" in report["implications"][1]["note"]
    assert view["reassess"] and view["uncertainty"]
    raw = next((tmp_path / "snapshot").glob("*.raw"))
    raw.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        macro.verified_replay(tmp_path / "snapshot")


def test_revision_does_not_backfill_or_replace_original(tmp_path, releases, snapshot):
    Clock.now_utc = "2026-12-11T16:00:00Z"
    releases["activity"] = monthly("activity", [("2026", "11", "4.2"), ("2026", "10", "4.1")])
    assert main(["macro", "collect", str(tmp_path / "new"), "--previous", str(tmp_path / "snapshot")]) == 0
    current = macro.verified_replay(tmp_path / "new")
    activity = current["series"]["activity"]
    change, = activity["revisions"]
    assert activity["compared"] == 2 and change["period"] == "2026-11"
    assert (change["before"]["value"], change["after"]["value"]) == (4, 4.2)
    assert assess(current)["assessment"]["label"] == "pressured"
    assert macro.verified_replay(tmp_path / "snapshot") == snapshot
    cutoff = "2026-12-11T15:59:59Z"
    assert assess(snapshot, cutoff=cutoff)["assessment"]["label"] == "mixed"
    for result in (assess(current, cutoff=cutoff), assess(current, "2026-12-10")):
        assert result["assessment"]["label"] == "unknown"
        for key in macro.URLS:
            row = result["observations"][key]
            assert "vintage unavailable" in row["error"]
            assert row["value"] is None and "revisions" not in row


def test_stale_incomplete_and_embargoed(snapshot):
    assert assess(snapshot, "2026-12-16")["observations"]["rates"]["value"] == 5
    result = assess(snapshot, "2027-01-20")
    assert all("stale" in result["observations"][key]["error"] for key in macro.URLS)
    snapshot["series"]["rates"]["source"]["collected_at_utc"] = "2026-12-10T21:14:59Z"
    snapshot["series"]["activity"]["source"]["collected_at_utc"] = "2026-11-30T20:00:00Z"
    snapshot["series"]["inflation"]["observations"].pop("2025-11")
    rows = assess(snapshot)["observations"]
    assert "after collection" in rows["rates"]["error"]
    assert "incomplete" in rows["activity"]["error"]
    assert "missing endpoint" in rows["inflation"]["error"]


def test_block_and_bad_sources_are_visible(tmp_path, releases):
    releases["rates"] = treasury().replace(b"Nominal", b"Real")
    releases["inflation"] = HTTPError(macro.URLS["inflation"], 429, "blocked", {}, BytesIO(b"busy"))
    del releases["activity"]
    assert main(["macro", "collect", str(tmp_path / "blocked")]) == 1
    result = macro.verified_replay(tmp_path / "blocked")
    assert "unusable" in result["series"]["rates"]["error"]
    assert "429" in result["series"]["inflation"]["error"]
    assert "skipped" in result["series"]["activity"]["error"]
    assert assess(result)["assessment"]["label"] == "unknown"
    assert "0/4 readings" in "\n".join(regime.markdown(assess(result)))


def test_missing_values_and_series_identity(tmp_path, releases):
    releases["activity"] = releases["inflation"]
    releases["inflation"] = monthly("inflation", [("2026", "11", "-"), ("2025", "11", "100")])
    result = macro.collect(tmp_path / "incomplete")
    assert "wrong BLS series" in result["series"]["activity"]["error"]
    assert result["series"]["inflation"]["observations"]["2026-11"]["value"] is None
    assert assess(result)["assessment"]["label"] == "unknown"


def test_daily_and_market_vintage(tmp_path, snapshot, quotes, monkeypatch):
    Clock.now_utc = "2026-12-11T22:00:00Z"
    monkeypatch.setattr(daily, "datetime", Clock)
    monkeypatch.setattr(collect_risk_prices, "datetime", Clock)
    for chart in quotes.values():
        chart["meta"]["regularMarketTime"] = chart["timestamp"][-1]
    quotes["IVV"]["indicators"]["adjclose"][0]["adjclose"][-1] = 102
    folder, report = daily.collect(tmp_path / "daily", END, ["UP"], macro_run=tmp_path / "snapshot")
    assert report["signals"]["status"] == "complete"
    trends = report["signals"]
    trends["sources"]["IVV"]["source"]["collected_at_utc"] = "2026-12-12T00:01:00Z"
    assert regime.market(trends, END)["value"] == 2
    trends["sources"]["VB"]["source"]["collected_at_utc"] = "2026-12-12T05:00:00Z"
    late = regime.build(snapshot, DAY, trends, [("VB", "US small cap")])
    assert "return unavailable" in late["implications"][0]["note"]
    trends["sources"]["IVV"]["source"]["collected_at_utc"] = "2026-12-12T05:00:00Z"
    assert "vintage unavailable" in regime.market(trends, END)["error"]
    monkeypatch.setattr(collect_risk_prices, "urlopen", None)
    (tmp_path / "snapshot").rename(tmp_path / "detached")
    replay = daily.verified_replay(folder)
    assert replay["regime"]["assessment"]["label"] == "mixed"
    assert replay["regime"]["assessment"]["support"] == ["activity", "market"]
    text = (folder / "briefing.md").read_text(encoding="utf-8")
    assert "**UP** (unknown)" in text and "Developed ex-US" in text
    assert "VB returned +1.00 pp relative to IVV" in text
    assert text.index("market observations") < text.index("### Interpretation")


def test_review_context_is_bound_but_never_changes_allowed_actions(tmp_path, snapshot):
    save_policy(tmp_path / "history", policy())
    data = account()
    plain = run(tmp_path, data)
    assert any(len(row["allowed"]) > 1 for row in plain["checks"])
    assert run(tmp_path, data, macro_run=tmp_path / "snapshot")["checks"] == plain["checks"]
    data["positions"][0].pop("classification")
    plain = run(tmp_path, data)
    result = run(tmp_path, data, macro_run=tmp_path / "snapshot")
    assert plain["checks"] == result["checks"]
    assert result["regime"]["implications"][0]["exposure"] == "unknown"
    with pytest.raises(ValueError, match="Evidence changed"):
        validate(result, worksheet(plain))
    record = unknown_review(result)
    notes = {k: record[k] for k in ("evidence_sha256", "priorities", "decisions")}
    write(tmp_path / "decisions.json", notes)
    invoke(tmp_path, "review-portfolio", tmp_path / "account.json", "--as-of", DAY,
           "--history", tmp_path / "history", "--macro", tmp_path / "snapshot",
           "--decisions", "decisions.json", "--output", "final")
    text = (tmp_path / "final/review.md").read_text(encoding="utf-8")
    assert "Interpretation · mixed" in text and "Exposure evidence unavailable" in text
    assert "**BND** (bond)" in text


@pytest.mark.parametrize("values, label", [
    ([-5, 2, 0, 1], "supportive"), ([4.99, 2.5, 0, -1], "unknown"),
    ([5, 3, None, 1], "mixed"), ([None, 2.5, 0.1, -1], "pressured"),
])
def test_thresholds(values, label):
    rows = {key: dict(value=value) for key, value in zip(regime.RULES, values, strict=True)}
    assert regime.interpret(rows)["label"] == label
