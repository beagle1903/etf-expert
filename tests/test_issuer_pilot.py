"""Offline preservation, extraction and review-boundary checks for the pilot."""
from datetime import date
import hashlib
import json

import pytest

from etf_expert.issuer_pilot import cached_text, replay, run, sample


def fixture(tmp_path):
    plan = dict(sampling_rule="Pinned diagnostic pair", expansion_threshold="Both ready within time budget",
                requests=[dict(issuer="A", symbol=s, intent="research", sources=[dict(kind="product", url=f"https://issuer.test/{s}")])
                          for s in ("ONE", "TWO")])
    cohort = dict(listings=[dict(market="US", venue="P", symbol=s, strategy=None) for s in ("ONE", "TWO", "THREE")])
    return plan, cohort


def test_sample_preserves_subset_and_rejects_missing_or_ambiguous(tmp_path):
    plan, cohort = fixture(tmp_path)
    result = sample(plan, cohort)
    assert len(cohort["listings"]) == 3
    assert result["parent_request_count"] == 3
    assert [l["symbol"] for l in result["listings"]] == ["ONE", "TWO"]
    with pytest.raises(ValueError):
        sample(plan, dict(listings=cohort["listings"][:1]))
    with pytest.raises(ValueError):
        sample(plan, dict(listings=cohort["listings"] + cohort["listings"][:1]))


def test_collection_replay_keeps_failure_and_never_approves(monkeypatch, tmp_path):
    plan, cohort = fixture(tmp_path)
    calls = []

    def collect(source, folder, index):
        calls.append(source)
        if index == 1:
            return dict(**source, error="HTTP 403", status=403)
        raw = b'<html><script>Expense ratio 99%</script><p>CUSIP 123456789</p><p>Expense ratio 0.00%</p></html>'
        (folder / "one.html").write_bytes(raw)
        return dict(**source, error=None, raw_file="one.html", sha256=hashlib.sha256(raw).hexdigest())

    monkeypatch.setattr("etf_expert.issuer_pilot.collect", collect)
    folder, output = tmp_path / "live", tmp_path / "replay"
    run(plan, cohort, folder)
    counts = replay(folder, output, date(2026, 12, 6))
    assert counts == dict(discovered=2, attempted=2, collected=1, identity_matched=0,
                          reviewed=0, comparison_ready=0, unresolved=2)
    worksheet = json.loads((output / "worksheet.json").read_text())
    assert all(row["review"] is None for row in worksheet["rows"])
    extraction = json.loads((output / "extraction.json").read_text())
    assert extraction[0]["observation_date"] is None
    assert "0.00%" in str(extraction[0]["snippets"])
    assert "99%" not in str(extraction[0]["snippets"])
    assert extraction[1]["error"] == "HTTP 403"
    assert len(calls) == 2  # Replay made no network calls.
    source = extraction[0]["attempt"]
    worksheet["rows"][0].update(review=dict(
        identifier=dict(type="CUSIP", value="123456789"), trading_currency="USD",
        reviewed_strategy="equity", exposure="Reviewed equity index",
        listing_source=source, fee_and_exposure_source=source,
        annual_fees=[dict(metric="expense_ratio", raw_percent="0", as_of="2026-09-30", source=source)]),
        pilot_review=dict(identity_note="Ticker/CUSIP/exchange checked", minutes=0))
    manual = tmp_path / "manual.json"
    manual.write_text(json.dumps(worksheet))
    approved = replay(folder, tmp_path / "approved", date(2026, 12, 6), manual)
    assert approved["comparison_ready"] == 1
    assert approved["identity_matched"] == 1
    issuer = json.loads((tmp_path / "approved/coverage.json").read_text())["issuers"]["A"]
    assert not issuer["expand"]
    worksheet["rows"][0]["review"]["annual_fees"].append(
        dict(metric="expense_ratio", raw_percent="1", as_of="2026-09-30", source=source))
    manual.write_text(json.dumps(worksheet))
    assert replay(folder, tmp_path / "conflict", date(2026, 12, 6), manual)["comparison_ready"] == 0
    with pytest.raises(FileExistsError):
        run(plan, cohort, folder)
    with pytest.raises(FileExistsError):
        replay(folder, output, date(2026, 12, 6))
    (folder / "one.html").write_bytes(b"corrupted")
    replay(folder, tmp_path / "corrupt", date(2026, 12, 6))
    bad = json.loads((tmp_path / "corrupt/extraction.json").read_text())
    assert "hash mismatch" in bad[0]["error"]
    with pytest.raises(ValueError, match="verified saved pilot response"):
        replay(folder, tmp_path / "corrupt-reviewed", date(2026, 12, 6), manual)
    with pytest.raises(ValueError, match="Invalid cache path"):
        cached_text(folder, dict(raw_file="../outside", sha256="bad"))

