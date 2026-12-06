"""Offline exercises of the local publication boundary."""
import pytest

from etf_expert import expand as e
from test_build_portfolio import profile


@pytest.fixture
def run(tmp_path, monkeypatch):
    root, base = tmp_path / "pool", tmp_path / "base"
    base.mkdir()
    cohort = dict(listings=[dict(market="US", symbol=s, venue="P", strategy=None) for s in "ABC"])
    legacy = dict(profile(), market="US", currency="USD")
    legacy["allocations"][0].update(positions=1, fee_metric="expense_ratio")
    reviewed = dict(records=[], attempts=[])
    snapshot = e.prepare_snapshot(cohort, reviewed)
    for name, value in dict(cohort=cohort, reviewed=reviewed, snapshot=snapshot,
                            profile=legacy, portfolio=e.build(snapshot["records"], legacy)).items():
        e.save(base / f"{name}.json", value)
    e.execute(root, "init", base)
    routes = tmp_path / "routes.json"
    e.save(routes, dict(sampling_rule="test", requests=[
        dict(symbol=s, issuer="Issuer", intent="bond" if s == "B" else "equity",
             sources=[dict(kind="product", url="https://issuer.example/" + s)])
        for s in "BAC"]))
    calls = []

    def fetch(source, folder, index):
        s = source["symbol"]
        calls.append(s)
        if s == "C" and calls.count(s) == 1:
            return dict(source, error="403")
        raw = f"<p>{s} issuer</p>".encode()
        (folder / index).write_bytes(raw)
        return dict(source, raw_file=index, sha256=e.digest(raw), error=None,
                    collected_at_utc="2026-11-12T00:00:00+00:00")

    monkeypatch.setattr(e, "collect", fetch)
    return root, base, routes, calls


def approved(batch, fee="0.12"):
    work = e.read(batch / "worksheet.json")
    attempt = e.load(batch / "state.json")["attempts"][0]
    src = {k: attempt[k] for k in ("url", "sha256", "collected_at_utc")}
    work["rows"][0].update(review_note="Verified class and index on product page", review=dict(
        listing_source=src, fee_and_exposure_source=src, reviewed_strategy="equity",
        identifier=dict(type="CUSIP", value="464287200"), trading_currency="USD",
        exposure="US index", annual_fees=[dict(metric="expense_ratio", raw_percent=fee,
                                                as_of="2026-11-01")]))
    for row in work["rows"][1:]:
        row["review_note"] = "Insufficient evidence"
    e.save(batch / "worksheet.json", work)
    return work


def test_resume_publish_and_recover(run, monkeypatch):
    root, base, routes, calls = run
    batch = root / "one"
    pointer = root / "current.json"
    original = pointer.read_bytes()
    e.execute(root, "plan", batch, routes, 2)
    e.execute(root, "collect", batch)
    e.execute(root, "collect", batch)
    assert calls == ["A", "C"]
    e.execute(root, "collect", batch, retry=True)
    assert calls == ["A", "C", "C"]
    assert e.load(batch / "state.json")["attempts"][-1]["retry"]
    approved(batch)
    e.execute(root, "check", batch)
    assert pointer.read_bytes() == original
    replace = e.os.replace

    def interrupt(src, dest):
        if dest == pointer:
            raise OSError("power loss")
        replace(src, dest)

    monkeypatch.setattr(e.os, "replace", interrupt)
    with pytest.raises(OSError, match="power loss"):
        e.execute(root, "publish", batch)
    assert pointer.read_bytes() == original
    monkeypatch.setattr(e.os, "replace", replace)
    e.execute(root, "publish", batch)
    folder = e.Path(e.load(pointer)["active"]["folder"])
    changes = e.read(folder / "changes.json")
    assert changes["after"]["eligible"] == 1
    assert changes["after"]["unresolved"] == 2
    assert e.read(folder / "profile.json") == e.read(base / "profile.json")
    assert not (folder / "portfolio.json").exists()
    e.execute(root, "restore")
    assert e.load(pointer)["active"]["folder"] == str(base.resolve())
    with pytest.raises(ValueError, match="Stale"):
        e.execute(root, "publish", batch)
    assert calls == ["A", "C", "C"]


@pytest.mark.parametrize("damage", ["profile", "raw", "duplicate", "source", "worksheet",
                                    "candidate", "note", "state", "json"])
def test_reject_damage(run, damage):
    root, base, routes, _ = run
    batch = root / "one"
    pointer = root / "current.json"
    original = pointer.read_bytes()
    e.execute(root, "plan", batch, routes, 1)
    e.execute(root, "collect", batch)
    work = approved(batch)
    e.execute(root, "check", batch)
    row = work["rows"][0]
    if damage == "profile":
        e.save(base / "profile.json", {})
    elif damage == "raw":
        (batch / e.load(batch / "state.json")["attempts"][0]["raw_file"]).write_bytes(b"bad")
    elif damage == "duplicate":
        work["rows"].append(row)
    elif damage == "source":
        row["review"]["listing_source"] = dict(url="https://other")
    elif damage == "worksheet":
        row["review"]["trading_currency"] = "EUR"
    elif damage == "candidate":
        e.save(e.Path(e.load(batch / "candidate.json")["folder"]) / "snapshot.json", {})
    elif damage == "note":
        del row["review_note"]
    elif damage == "state":
        (batch / "state.json").write_text("{")
    e.save(batch / "worksheet.json", work)
    if damage == "json":
        (batch / "worksheet.json").write_text('{"rows":[],"rows":[]}')
    with pytest.raises(ValueError):
        e.execute(root, "publish", batch)
    assert pointer.read_bytes() == original


def test_existing_record_fee_conflict_is_a_real_loss(run):
    root, _, routes, _ = run
    for name in ("first", "second"):
        batch = root / name
        if name == "second":
            data = e.read(routes)
            data["requests"] = [data["requests"][1]]
            e.save(routes, data)
        e.execute(root, "plan", batch, routes, 1)
        e.execute(root, "collect", batch)
        work = approved(batch)
        if name == "second":
            row = work["rows"][0]
            fees = row["review"]["annual_fees"]
            fees[0]["raw_percent"] = "0.30"
            e.save(batch / "worksheet.json", work)
            with pytest.raises(ValueError, match="Preserve"):
                e.execute(root, "check", batch)
            fees.append(dict(fees[0], raw_percent="0.12"))
            row["review_note"] = "Competing same-date issuer fee"
            e.save(batch / "worksheet.json", work)
        e.execute(root, "check", batch)
        e.execute(root, "publish", batch)
    folder = e.Path(e.load(root / "current.json")["active"]["folder"])
    changes = e.read(folder / "changes.json")
    assert changes["before"]["eligible"] == 1 and changes["after"]["eligible"] == 0
    assert "conflict" in str(changes["changes"])
    assert e.read(folder / "reviewed.json")["batch_history"][-1][0]["prior_record"]


def test_interrupted_collection_resumes_at_first_unfinished_route(run, monkeypatch):
    root, _, routes, calls = run
    batch = root / "partial"
    e.execute(root, "plan", batch, routes, 2)
    fetch = e.collect

    def interrupt(source, folder, index):
        if source["symbol"] == "C":
            raise KeyboardInterrupt
        return fetch(source, folder, index)

    monkeypatch.setattr(e, "collect", interrupt)
    with pytest.raises(KeyboardInterrupt):
        e.execute(root, "collect", batch)
    assert calls == ["A"]
    with pytest.raises(ValueError, match="Incomplete"):
        e.execute(root, "check", batch)
    monkeypatch.setattr(e, "collect", fetch)
    e.execute(root, "collect", batch)
    assert calls == ["A", "C"]
    approved(batch)
    e.execute(root, "check", batch)
    e.execute(root, "publish", batch)
    e.execute(root, "restore")
    e.execute(root, "replay", batch)
    assert calls == ["A", "C"]


def test_review_cannot_use_another_symbols_response(run):
    root, _, routes, _ = run
    batch = root / "mixed"
    e.execute(root, "plan", batch, routes, 2)
    e.execute(root, "collect", batch)
    work = approved(batch)
    work["rows"][1]["review"] = work["rows"][0]["review"]
    e.save(batch / "worksheet.json", work)
    with pytest.raises(ValueError, match="matching saved issuer"):
        e.execute(root, "check", batch)
