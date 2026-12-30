"""Synthetic tracked positions, issuer observations and offline thesis replay."""

import json

import pytest

from etf_expert import thesis
from etf_expert.cli import main
from etf_expert.investment_policy import read_json
from etf_expert.monitor import monitor
from etf_expert.portfolio_review import prepare
from etf_expert.thesis_checks import measure
from test_cli import invoke, write
from test_monitor import FIRST, NEXT, replay, reviewed, statement
from test_portfolio_review import unknown_review


LATER = "2025-07-04"
POSITION = dict(account="US funds", symbol="IVV", market="US", venue="P", currency="USD")
RULE = dict(kind="numeric", metric="annual expense bp", source="Synthetic issuer", operator=">=",
            threshold="5", window_days=1)


def observation(day, value="5", **extra):
    return dict(dict(metric=RULE["metric"], source=RULE["source"], value=value,
                     as_of=day, collected_at_utc=day + "T18:00Z"), **extra)


def evidence(day, stance="for"):
    return dict(stance=stance, note="Synthetic mandate" if stance == "for" else "Unexpected index change",
                source="Synthetic supplement", as_of=day, collected_at_utc=day + "T20:00Z")


@pytest.fixture
def draft(tmp_path, reviewed):
    review = next((tmp_path / "ledger/reviews").glob("*.json")).stem
    return dict(review=review, position=POSITION, effective_from=FIRST, role="Equity core",
                horizon="10 years", rationale="Low costs", invalidation="Mandate or fee change",
                evidence=[evidence(FIRST)], triggers=dict(fee=RULE))


def record(root, kind, data):
    return thesis.append(root / "ledger", kind, write(root / "input.json", data))


def assessment(draft, day, **samples):
    return dict(position=POSITION, version=thesis.digest(draft), as_of=day, observations=samples)


@pytest.mark.parametrize("op,value,expected", [
    (">=", "4.9999999999", False), (">=", "5.0", True), (">", 5, False), (">", "5.01", True),
    ("<", "4.99", True), ("<", 5, False), ("<=", "5", True), ("<=", 6, False),
])
def test_exact_threshold(op, value, expected):
    assert measure(dict(RULE, operator=op), [observation(FIRST, value)], thesis.observation_date(FIRST)) == (
        expected, None)


@pytest.mark.parametrize("samples,gap", [
    ([], "missing"), ([observation(FIRST)], "stale"), ([observation(LATER)], "future"),
    ([observation(NEXT, collected_at_utc=LATER + "T02:00Z")], "future"),
    ([observation(NEXT, collected_at_utc=None)], "missing"),
    ([observation(NEXT, None)], "missing"), ([observation(NEXT, True)], "invalid"),
    ([observation(NEXT, source="other")], "wrong source"), ([observation(NEXT, error="HTTP 403")], "403"),
    ([observation(NEXT)] * 2, "duplicate"),
])
def test_unassessed_preserves_evidence_and_monitor_gaps(tmp_path, draft, reviewed, samples, gap):
    record(tmp_path, "version", draft)
    record(tmp_path, "assessment", assessment(draft, NEXT, fee=samples))
    result = monitor(reviewed, NEXT, account=write(tmp_path / "later.json", statement()), theses=tmp_path / "ledger")
    check = result["theses"]["tracked"]["IVV"]["assessment"]
    assert result["status"] == "incomplete" and any(gap in g for g in result["gaps"])
    assert check["input"]["observations"]["fee"] == samples
    assert check["result"]["checks"]["fee"]["status"] == "unassessed"
    assert check["result"]["incomplete"]


def test_full_window_and_inclusive_freshness():
    day = thesis.observation_date(LATER)
    rule = dict(RULE, window_days=2, max_age_days=1)
    assert measure(rule, [observation(FIRST), observation(NEXT)], day) == (True, None)
    assert measure(rule, [observation(NEXT), observation(FIRST, 4)], day) == (False, None)
    for samples in ([observation(FIRST), observation(LATER)], [observation(NEXT)]):
        assert "consecutive" in measure(rule, samples, day)[1]


def test_installed_history_revisions_and_monitor(tmp_path, draft, reviewed):
    ledger = tmp_path / "ledger"
    draft["triggers"]["mandate"] = dict(kind="manual", check="Read mandate", review_on=NEXT)
    original = reviewed.read_bytes()
    saved = json.loads(invoke(tmp_path, "thesis", "save", ledger, write(tmp_path / "draft.json", draft)).stdout)
    assert saved["result"]["review"]["reassess_when"] == "Above fund cap"
    assert saved["result"]["version"] == thesis.digest(draft)
    first = assessment(draft, FIRST, fee=[observation(FIRST, 4)])
    record(tmp_path, "assessment", first)
    second = dict(assessment(draft, NEXT, fee=[observation(NEXT)]), evidence=[evidence(NEXT, "against")])
    result = json.loads(invoke(tmp_path, "thesis", "assess", ledger, write(tmp_path / "next.json", second)).stdout)
    checks = result["result"]["checks"]
    assert checks["fee"]["previous_status"] == "not met" and checks["fee"]["status"] == "fired"
    assert checks["mandate"]["review_due"] and checks["mandate"]["status"] == "manual"
    assert result["result"]["review_required"]
    earlier = invoke(tmp_path, "thesis", "replay", ledger, "--as-of", NEXT).stdout
    assert json.loads(earlier)[0]["assessment"] == result

    revised = dict(draft, effective_from=LATER, horizon="12 years",
                   triggers=dict(fee=dict(RULE, operator=">")))
    new = record(tmp_path, "version", revised)
    assert new["result"]["supersedes"] == thesis.digest(draft)
    with pytest.raises(ValueError, match="version effective"):
        record(tmp_path, "assessment", assessment(draft, LATER))
    latest = record(tmp_path, "assessment", assessment(revised, LATER, fee=[observation(LATER)]))
    fee = latest["result"]["checks"]["fee"]
    assert fee["status"] == "not met" and fee["definition"] == "revised"
    assert latest["result"]["previous_version"] == thesis.digest(draft)
    assert latest["result"]["thesis_changes"]["horizon"] == dict(before="10 years", after="12 years")
    assert fee["previous_rule"] == RULE
    assert latest["result"]["removed"] == ["mandate"]
    latest_report = monitor(reviewed, LATER, account=write(tmp_path / "later.json", statement(LATER)), theses=ledger)
    assert "revised" in latest_report["attention"][0]["reason"]
    assert invoke(tmp_path, "thesis", "replay", ledger, "--as-of", NEXT).stdout == earlier
    update = write(tmp_path / "later.json", statement())
    report = replay(tmp_path, reviewed, "--account", update, "--theses", ledger)
    assert report["status"] == "attention" and report["attention"][0]["priority"] == 1
    assert report["positions"][0]["prior_decision"]["action"] == "Hold"
    summary = (tmp_path / "output/monitor.md").read_text(encoding="utf-8")
    for phrase in ("Equity core", "evidence against", "Unexpected index change", "Read mandate",
                   "fired", "review due", "Synthetic supplement", "10 years"):
        assert phrase in summary
    assert "12 years" not in summary
    assert reviewed.read_bytes() == original and not (ledger / "transactions").exists()
    with pytest.raises(ValueError, match="date order"):
        record(tmp_path, "version", revised)
    with pytest.raises(ValueError, match="date order"):
        record(tmp_path, "assessment", first)


def test_clear_continuing_and_history_integrity(tmp_path, draft, reviewed):
    ledger = tmp_path / "ledger"
    record(tmp_path, "version", draft)
    for day, value, status in [(FIRST, 5, "fired"), (NEXT, 6, "still fired"), (LATER, 4, "cleared")]:
        result = record(tmp_path, "assessment", assessment(draft, day, fee=[observation(day, value)]))
        assert result["result"]["checks"]["fee"]["status"] == status
    report = monitor(reviewed, LATER, account=write(tmp_path / "later.json", statement(LATER)), theses=ledger)
    assert "cleared" in report["attention"][0]["reason"]
    path = next((ledger / "theses").glob("*/*-assessment.json"))
    saved = read_json(path)
    saved["record"]["result"]["checks"]["fee"]["status"] = "forged"
    write(path, saved)
    with pytest.raises(ValueError, match="does not replay"):
        thesis.replay(ledger, LATER)


@pytest.mark.parametrize("change", [dict(account="Other"), dict(currency="EUR"), dict(venue=None),
                                    dict(venue="Q"), dict(symbol="VB"), dict(market="Other")])
def test_exact_position_required(tmp_path, draft, change):
    with pytest.raises(ValueError):
        record(tmp_path, "version", dict(draft, position=dict(POSITION, **change)))
    assert not (tmp_path / "ledger/theses").exists()


def test_ambiguous_and_unheld_candidate(tmp_path, draft):
    account = statement(FIRST)
    account["positions"] = [dict(account["positions"][0], value=450, venue=v) for v in ("P", "Q")]
    source = write(tmp_path / "duplicate.json", account)
    candidate = write(tmp_path / "candidate.json", dict(symbol="VB", market="US", venue="P"))
    proof = prepare(source, FIRST, tmp_path / "policy", candidate=candidate)
    reviews = {draft["review"]: unknown_review(proof)}
    for symbol in ("IVV", "VB"):
        with pytest.raises(ValueError, match="single confirmed"):
            thesis.confirm_position(reviews, dict(draft, position=dict(POSITION, symbol=symbol)))


def test_monitor_excludes_conflicts_and_does_not_carry_forward(tmp_path, draft, reviewed):
    ledger = tmp_path / "ledger"
    record(tmp_path, "version", draft)
    record(tmp_path, "assessment", assessment(draft, FIRST, fee=[observation(FIRST)]))
    update = statement()
    path = write(tmp_path / "later.json", update)
    report = monitor(reviewed, NEXT, account=path, theses=ledger)
    assert report["status"] == "incomplete" and report["theses"]["tracked"]["IVV"]["assessment"] is None
    assert any("no thesis assessment" in gap for gap in report["gaps"])
    update["positions"][0]["venue"] = "Q"
    report = monitor(reviewed, NEXT, account=write(path, update), theses=ledger)
    assert report["theses"] == dict(tracked={}, without_thesis=["IVV"])
    assert any("excluded" in gap for gap in report["gaps"])


@pytest.mark.parametrize("rule", [dict(RULE, window_days=True), dict(RULE, max_age_days=-1),
                                  dict(RULE, source=""), dict(RULE, operator="="), dict(RULE, threshold=None),
                                  dict(kind="manual", check=""), dict(kind="manual", check="Read", review_on="bad")])
def test_invalid_trigger(tmp_path, draft, rule):
    with pytest.raises(ValueError):
        record(tmp_path, "version", dict(draft, triggers=dict(test=rule)))


def test_no_support_or_undefined_trigger(tmp_path, draft):
    with pytest.raises(ValueError, match="supporting evidence"):
        record(tmp_path, "version", dict(draft, evidence=[]))
    with pytest.raises(ValueError, match="dated evidence"):
        record(tmp_path, "version", dict(draft, evidence=[evidence(NEXT)]))
    record(tmp_path, "version", draft)
    with pytest.raises(ValueError, match="numeric trigger"):
        record(tmp_path, "assessment", assessment(draft, NEXT, missing=[]))
    with pytest.raises(SystemExit):
        main(["thesis", "replay", str(tmp_path / "ledger"), "--as-of", "2020-01-01"])


def test_manual_only_deadline_and_missing_assessment(tmp_path, draft, reviewed):
    ledger = tmp_path / "ledger"
    draft["triggers"] = dict(index=dict(kind="manual", check="Confirm benchmark", review_on=NEXT))
    record(tmp_path, "version", draft)
    first = record(tmp_path, "assessment", assessment(draft, FIRST))
    assert not first["result"]["review_required"]
    update = write(tmp_path / "later.json", statement())
    report = monitor(reviewed, NEXT, account=update, theses=ledger)
    assert "review due" in report["attention"][0]["reason"] and report["status"] == "incomplete"
    due = record(tmp_path, "assessment", assessment(draft, NEXT))
    assert due["result"]["review_required"] and due["result"]["checks"]["index"]["breached"] is None
    assert monitor(reviewed, NEXT, account=update, theses=ledger)["status"] == "attention"


def test_reject_malformed_series_before_recording(tmp_path, draft):
    record(tmp_path, "version", draft)
    for samples in ("unknown", [observation(FIRST), 1]):
        with pytest.raises(ValueError):
            record(tmp_path, "assessment", assessment(draft, NEXT, fee=samples))
    assert not list((tmp_path / "ledger/theses").glob("*/*-assessment.json"))
