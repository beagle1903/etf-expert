"""Forward tracking with synthetic reviews, an early close, a holiday and frozen daily responses."""

from datetime import date, datetime, UTC
import json
import shutil

import pytest

from etf_expert import daily_prices, portfolio_review, recommendations
from etf_expert.cli import main
from etf_expert.forward_outcomes import measure
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.portfolio_import import import_portfolio
from etf_expert.portfolio_review import UNKNOWN, prepare, worksheet
from test_cli import invoke, write
from test_daily_prices import chart, serve, stamp
from test_portfolio_diagnostics import account, fund
from test_portfolio_review import FIXTURE, policy, unknown_review


DAY = "2025-06-30"
LISTING = dict(symbol="IVV", market="US", venue="P", currency="USD")


def review(root, monkeypatch, label, at, action="Reduce", venue="P"):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime.fromisoformat(at).astimezone(tz)

    monkeypatch.setattr(portfolio_review, "datetime", Clock)
    history = root / "policy"
    if not history.exists():
        save_policy(history, policy(effective_from=DAY))
    position = dict(fund("IVV", 600), venue=venue)
    data = dict(account(), as_of=DAY, positions=[position, fund("BND", 300, "bond")])
    snapshot = write(root / "account.json", data)
    notes = worksheet(prepare(snapshot, DAY, history))
    notes["priorities"] = label
    for item in notes["decisions"]:
        item.update(action=action if item["row"] == 1 else UNKNOWN, reason=label, conviction="low",
                    conviction_reason="Limited data", counterargument="Drift", reassess_when="New facts")
    path = write(root / "notes.json", notes)
    main(["review-portfolio", str(snapshot), "--as-of", DAY, "--history", str(history),
          "--decisions", str(path), "--output", str(root / label), "--ledger", str(root / "ledger")])
    return root / label / "review.json"


def collect(root, monkeypatch, label="prices", *, first=100, last=110, previous=None):
    result = chart()
    # The first day is the recording day. The 3rd is an early close, the 4th a holiday.
    result["timestamp"] = [stamp(n) for n in (1, 2, 3, 7, 8, 9, 10)]
    result["indicators"] = dict(quote=[dict(close=[10, 98, 98, 99, 102, 105, 106])],
                                adjclose=[dict(adjclose=[10, first, 98, 99, 102, 105, last])])
    serve(monkeypatch, result)
    folder = root / label
    daily_prices.collect(folder, ["IVV"], date(2025, 7, 1), date(2025, 7, 10), previous)
    return folder


def test_repeated_and_changed_reviews_and_independent_replay(tmp_path, monkeypatch):
    first = review(tmp_path, monkeypatch, "original", "2025-07-01T15:00Z")
    original = first.read_bytes()
    review(tmp_path, monkeypatch, "again", "2025-07-01T16:00Z")
    ledger = tmp_path / "ledger"
    prices = collect(tmp_path, monkeypatch)
    run = tmp_path / "evaluation"
    saved = invoke(tmp_path, "recommendations", "evaluate", ledger, "--prices", prices, "--output", run).stdout
    report = json.loads(saved)
    assert report["review_count"] == 2 and report["decision_count"] == 4
    assert report["counts_by_sessions"]["5"] == dict(measured=2, revised=0, missing=0, pending=0, unevaluable=2)
    assert report["counts_by_sessions"]["20"]["pending"] == 2
    row = report["hypothetical_outcomes"][0]
    assert row["hypothetical"] == "cash" and row["alternative"] == "hold original"
    short = row["horizons"]["5"]
    assert (short["entry"], short["exit"]) == ("2025-07-02", "2025-07-10")
    assert short["hypothetical_pct"] == 0 and short["alternative_pct"] == 10 and short["difference_pp"] == -10
    assert report["realized_investor_results"] is None
    summary = (run / "outcomes.md").read_text(encoding="utf-8")
    assert f"(reviews/{row['review']}.json)" in summary
    assert "-10.00 (measured) | pending | pending" in summary
    assert not (ledger / "transactions").exists()
    # Replace the policy used for the next review. Earlier decisions must stay intact.
    new_policy = tmp_path / "new"
    save_policy(new_policy, policy(effective_from=DAY, max_fund_weight_bps=7000))
    (new_policy / f"{DAY}.json").replace(tmp_path / "policy" / f"{DAY}.json")
    review(tmp_path, monkeypatch, "changed", "2025-07-10T21:00Z", "Hold")
    history = json.loads(invoke(tmp_path, "recommendations", "show", ledger).stdout)
    a, b, c = history["decisions"][::2]
    assert a["supersedes"] is None and b["supersedes"]["review"] == a["review"]
    assert c["supersedes"] == dict(review=b["review"], row=1, action="Reduce")
    assert c["decision"]["action"] == "Hold" and c["policy_version"] != a["policy_version"]
    assert a["decision"]["reason"] == "original"
    assert (ledger / "reviews" / (a["review"] + ".json")).read_bytes() == original
    later = json.loads(recommendations.evaluate(ledger, prices, tmp_path / "later"))
    assert later["hypothetical_outcomes"][:4] == report["hypothetical_outcomes"]
    assert later["hypothetical_outcomes"][4]["horizons"]["5"]["status"] == "pending"
    shutil.rmtree(ledger)
    shutil.rmtree(prices)
    shutil.rmtree(tmp_path / "policy")
    first.unlink()
    assert invoke(tmp_path, "recommendations", "replay", run).stdout == saved
    (run / "outcomes.json").write_text("{}")
    with pytest.raises(SystemExit):
        main(["recommendations", "replay", str(run)])
    next((run / "prices").glob("*.raw")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="does not replay"):
        recommendations.build(run)


@pytest.mark.parametrize("first,last,missing", [(None, 110, "2025-07-02"), (100, None, "2025-07-10")])
def test_missing_endpoint_never_rolls_or_uses_market_close(tmp_path, monkeypatch, first, last, missing):
    review(tmp_path, monkeypatch, "review", "2025-07-02T01:00Z")  # Still July 1 in New York.
    prices = collect(tmp_path, monkeypatch, first=first, last=last)
    report = json.loads(recommendations.evaluate(tmp_path / "ledger", prices, tmp_path / "output"))
    row = report["hypothetical_outcomes"][0]
    item = row["horizons"]["5"]
    assert item["status"] == "missing" and missing in item["reason"] and item["difference_pp"] is None
    assert row["price_status"] == "partial" and row["price_errors"]


def test_revised_endpoint_and_listing_checks(tmp_path, monkeypatch):
    review(tmp_path, monkeypatch, "review", "2025-07-01T20:00Z")
    prior = collect(tmp_path, monkeypatch)
    prices = collect(tmp_path, monkeypatch, "updated", last=112, previous=prior)
    report = json.loads(recommendations.evaluate(tmp_path / "ledger", prices, tmp_path / "output"))
    assert report["counts_by_sessions"]["5"]["revised"] == 1
    fund = daily_prices.verified_replay(prices)
    days = fund["expected_sessions"][1:]
    for action in ("Hold", "Add", "Buy", "Sell"):
        result = measure(action, LISTING, days, 5, fund)
        assert result["revisions"][0]["before"] == 110
        assert result["difference_pp"] == (-12 if action == "Sell" else 12)
    for change in (dict(venue=None), dict(venue="Q"), dict(currency="EUR"), dict(market="CA")):
        assert measure("Buy", LISTING | change, days, 5, fund)["status"] == "unevaluable"
    assert measure("Buy", dict(LISTING, symbol="VB"), days, 5, fund)["status"] == "missing"
    assert measure("Buy", LISTING, [], 5, fund)["status"] == "unevaluable"


def test_supplied_fill_separate_and_dated(tmp_path, monkeypatch):
    review(tmp_path, monkeypatch, "review", "2025-07-01T20:00Z")
    ledger = tmp_path / "ledger"
    reviews = recommendations.load_reviews(ledger)
    rows = recommendations.timeline(reviews)
    key = rows[0]["review"]
    fill = dict(id="trade-1", review=key, row=1, symbol="IVV", side="sell", executed_at="2025-07-02T15:00Z",
                quantity="0.25", unit_price="98", fees=None)
    path = write(tmp_path / "fill.json", fill)
    main(["recommendations", "trade", str(ledger), str(path)])
    assert recommendations.transactions(ledger, rows)["trade-1"]["fill"] == fill
    assert recommendations.load_reviews(ledger) == reviews
    with pytest.raises(ValueError, match="Duplicate"):
        recommendations.record_fill(ledger, rows, path)
    for changes in (dict(executed_at="2025-06-30T15:00Z"), dict(executed_at="2025-07-02"), dict(symbol="VB"),
                    dict(row=True), dict(quantity=0), dict(fees=-1), dict(side="Reduce")):
        with pytest.raises(ValueError):
            recommendations.check_fill(fill | changes, rows, datetime.now(UTC))
    archive = ledger / "reviews" / (key + ".json")
    changed = read_json(archive)
    changed["decisions"][0]["reason"] = "hindsight"
    write(archive, changed)
    with pytest.raises(ValueError, match="digest mismatch"):
        recommendations.load_reviews(ledger)


def test_unresolved_import_retains_rows_without_false_continuity(tmp_path):
    data = read_json(FIXTURE / "screenshot.json")
    positions = data["sections"][0]["positions"]
    positions[1]["symbol"] = positions[0]["symbol"]
    positions[2]["ambiguous_fields"] = ["symbol"]
    folder, _ = import_portfolio(write(tmp_path / "input.json", data), tmp_path / "import")
    evidence = prepare(folder / "snapshot.json", "2026-12-11", tmp_path / "policy", section=1)
    record = unknown_review(evidence)
    rows = recommendations.timeline({"first": dict(record, tracking={"price_basis": "snapshot"})})
    assert len(rows) == 9 and rows[2]["listing"]["symbol"] is None
    assert all(row["supersedes"] is None for row in rows)
