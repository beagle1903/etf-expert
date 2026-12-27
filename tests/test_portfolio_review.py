"""Offline screenshot-to-decision acceptance and safeguards."""

from copy import deepcopy
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import pytest

from etf_expert import daily_prices
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.portfolio_import import import_portfolio
from etf_expert.portfolio_review import UNKNOWN, prepare, validate, worksheet
from etf_expert.review_markdown import markdown
from test_cli import invoke, write
from test_portfolio_diagnostics import DAY, HOLDINGS, account, fund, prices


FIXTURE = Path(__file__).parent / "fixtures" / "portfolio-review"


def policy(**changes):
    return read_json(FIXTURE / "policy.json") | changes


def run(tmp_path, data, **kwargs):
    return prepare(write(tmp_path / "account.json", data), DAY, tmp_path / "history", **kwargs)


def unknown_review(evidence):
    notes = worksheet(evidence)
    notes["priorities"] = "Resolve gaps first."
    for entry in notes["decisions"]:
        entry.update(action=UNKNOWN, conviction="low", reason="Policy evidence missing.",
                     conviction_reason="Cannot assess drift.", counterargument="Weights can be observed.",
                     reassess_when="A current policy and reconciled account are available.")
    validate(evidence, notes)
    return dict(evidence=evidence, recorded_at_utc="2026-12-11T22:00:00Z", **notes)


def test_installed_nine_positions(tmp_path):
    invoke(tmp_path, "import-portfolio", FIXTURE / "screenshot.json", "--output", "import")
    invoke(tmp_path, "policy", "save", FIXTURE / "policy.json", "--history", "history")
    args = ["review-portfolio", "import/snapshot.json", "--section", 1, "--as-of", DAY,
            "--history", "history", "--holdings-run", HOLDINGS]
    invoke(tmp_path, *args, "--output", "prep")
    notes = read_json(tmp_path / "prep/worksheet.json")
    assert notes["evidence_sha256"] == sha256((tmp_path / "prep/evidence.json").read_bytes()).hexdigest()
    assert len(notes["decisions"]) == 9
    assert all(item["action"] is None for item in notes["decisions"])
    notes.update(read_json(FIXTURE / "explanations.json"))
    write(tmp_path / "notes.json", notes)
    args += ["--decisions", "notes.json", "--output", "result"]
    invoke(tmp_path, *args)
    record = read_json(tmp_path / "result/review.json")
    proof = record["evidence"]
    assert proof == read_json(tmp_path / "prep/evidence.json")
    assert proof["source"]["input_sha256"] == sha256((FIXTURE / "screenshot.json").read_bytes()).hexdigest()
    assert proof["source"]["source"] == "screenshot"
    assert proof["policy"]["version"].startswith("2026-12-01-")
    assert [entry["action"] for entry in record["decisions"]] == ["Reduce"] + ["Hold"] * 5 + ["Add"] + [UNKNOWN] * 2
    assert proof["snapshot"]["positions"][1]["reported_gain_pct"] == "-18.4"
    assert proof["checks"][1]["allowed"] == ["Hold", UNKNOWN]
    assert Decimal(proof["comparison"]["classes"]["bond"]["deviation_pp"]) == -5
    assert proof["holdings"]["pairs_with_bounds"] == 1
    assert len(proof["holdings"]["pairs"]) == 36
    report = (tmp_path / "result/review.md").read_text(encoding="utf-8")
    assert report.index("valuation") < report.index("Policy") < report.index("Overlap dates") < report.index("Reduce")
    assert report.count("Reassess when") == report.count("Strongest counterargument") == 9
    assert "possible shared mandate" in report and "50% on 2026-12-10" in report
    assert "Security overlap unknown" in report and "2026-12-11 account weight 20%" in report
    invoke(tmp_path, *args, status=2)
    save_policy(tmp_path / "history", dict(policy(), effective_from=DAY))
    assert "Evidence changed" in invoke(tmp_path, *args[:-1], "changed", status=2).stderr
    assert not (tmp_path / "changed").exists()


def test_unresolved_import_keeps_ambiguous_row_and_corrections(tmp_path):
    data = read_json(FIXTURE / "screenshot.json")
    section = data["sections"][0]
    section["account_total"] = "$12,000.00"
    section["positions"][2]["ambiguous_fields"] = ["symbol"]
    folder, _ = import_portfolio(write(tmp_path / "input.json", data), tmp_path / "import")
    assert not (folder / "account-1.json").exists()
    history = tmp_path / "history"
    save_policy(history, policy())
    evidence = prepare(folder / "snapshot.json", DAY, history, section=1)
    assert len(evidence["checks"]) == 9 and evidence["checks"][2]["symbol"] is None
    assert all(item["allowed"] == [UNKNOWN] for item in evidence["checks"])
    report = markdown(unknown_review(evidence))
    assert "ambiguous symbol" in report and "inconsistent reported totals" in report
    assert report.count("— Insufficient Evidence") == 9
    with pytest.raises(ValueError, match="one-based"):
        prepare(folder / "snapshot.json", DAY, history, section=0)


def test_missing_policy_and_stale_or_inexact_account(tmp_path):
    evidence = run(tmp_path, account())
    assert "no effective personal policy" in markdown(unknown_review(evidence))
    save_policy(tmp_path / "history", policy())
    for data in [dict(account(), as_of="2026-12-10"), dict(account(), account_total="1000.01"),
                 dict(account(), currency="TRY"), dict(account(), as_of=None)]:
        proof = run(tmp_path, data)
        assert proof["gaps"] and all(row["allowed"] == [UNKNOWN] for row in proof["checks"])
    data = account()
    data["positions"][0].pop("classification")
    assert all(item["allowed"] == [UNKNOWN] for item in run(tmp_path, data)["checks"])


def test_verified_close_stale_missing_and_conflicting(tmp_path, monkeypatch):
    folder = prices(tmp_path, monkeypatch)
    history = tmp_path / "history"
    save_policy(history, dict(policy(max_fund_weight_bps=6000), effective_from="2025-01-01"))
    row = dict(fund("IVV", "495"), quantity=5, quantity_basis_date="2025-07-03")
    data = dict(account(), positions=[row], cash=505, as_of="2025-07-03")
    path = tmp_path / "account.json"

    def review(day, source=folder):
        return prepare(write(path, data), day, history, prices=source)

    stale = review("2025-07-06")
    assert "stale" in str(stale["gaps"]) and stale["checks"][0]["allowed"] == [UNKNOWN]
    assert "does not match review date" in str(review(data["as_of"])["gaps"])
    # Collect for the matching session using the same mocked source.
    same = tmp_path / "same"
    daily_prices.collect(same, ["IVV"], date(2025, 7, 2), date(2025, 7, 3))
    proof = review(data["as_of"], same)
    assert "Verified against saved closes" in markdown(unknown_review(proof))
    assert proof["prices"]["invested_value"] == 495 and proof["checks"][0]["allowed"] == ["Add", UNKNOWN]
    row["quantity"] = 4
    conflict = review(data["as_of"], same)
    assert "Verified against saved closes" not in markdown(unknown_review(conflict))
    assert "conflicts" in str(conflict["gaps"]) and conflict["checks"][0]["allowed"] == [UNKNOWN]
    row.pop("quantity")
    assert "no exact quantity" in str(review(data["as_of"], same)["gaps"])
    assert "replay failed" in str(review(data["as_of"], tmp_path / "absent")["gaps"])


def test_action_boundaries_and_conflicting_signals(tmp_path):
    history = tmp_path / "history"
    save_policy(history, policy(max_fund_weight_bps=5000))
    data = dict(account(), cash=200, positions=[fund("A", 500), fund("B", 100), fund("C", 200, "bond")])
    proposed = write(tmp_path / "new.json", dict(symbol="NEW", market="US",
                     classification=fund("NEW", 1, "bond")["classification"]))
    evidence = run(tmp_path, data, candidate=proposed)
    assert evidence["checks"][-1]["allowed"] == ["Buy", UNKNOWN]
    assert evidence["checks"][2]["allowed"] == ["Add", UNKNOWN]
    assert evidence["comparison"]["position_count"] == 3
    assert "Proposed listing" in markdown(unknown_review(evidence))
    write(proposed, dict(symbol="a"))
    with pytest.raises(ValueError, match="already held"):
        run(tmp_path, data, candidate=proposed)
    save_policy(history, policy(effective_from="2026-12-02", max_fund_weight_bps=1500))
    check = run(tmp_path, data)["checks"][2]
    assert "conflicts" in check["basis"] and check["allowed"] == [UNKNOWN]
    save_policy(history, policy(effective_from=DAY, targets_bps=dict(equity=0, bond=9000, cash=1000)))
    assert run(tmp_path, data)["checks"][0]["allowed"] == ["Sell", UNKNOWN]


def test_worksheet_rejects_unsupported_or_incomplete_notes(tmp_path):
    evidence = run(tmp_path, account())
    notes = worksheet(evidence) | dict(priorities="Review gaps.", decisions=unknown_review(evidence)["decisions"])
    for changes in [dict(row=2), dict(symbol="bad"), dict(action="Hold"), dict(action="Sell"),
                    dict(reason=" "), dict(conviction="high"), dict(dollars=20), dict(reason="Add $20.")]:
        altered = deepcopy(notes)
        altered["decisions"][0].update(changes)
        with pytest.raises(ValueError):
            validate(evidence, altered)
    for changes in [dict(decisions=[]), dict(evidence_sha256="wrong"), dict(priorities="")]:
        with pytest.raises(ValueError):
            validate(evidence, notes | changes)


def test_import_conflicting_unit_price(tmp_path):
    data = read_json(FIXTURE / "screenshot.json")
    data["sections"][0]["positions"][0].update(unit_price="$100.00", quantity=25)
    folder, _ = import_portfolio(write(tmp_path / "input.json", data), tmp_path / "import")
    history = tmp_path / "history"
    save_policy(history, policy())
    proof = prepare(folder / "snapshot.json", DAY, history, section=1)
    assert "unit price and quantity conflict" in str(proof["gaps"])
    assert all(row["allowed"] == [UNKNOWN] for row in proof["checks"])
