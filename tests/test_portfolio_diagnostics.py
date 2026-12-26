"""Offline account diagnostics, including replay of synthetic issuer and price evidence."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from etf_expert import daily_prices
from etf_expert.diagnostic_markdown import markdown
from etf_expert.investment_policy import save_policy
from etf_expert.portfolio_diagnostics import diagnose
from test_cli import invoke, write
from test_daily_prices import chart, serve, START, END
from test_investment_policy import policy


DAY = "2026-12-11"
HOLDINGS = Path(__file__).parent / "fixtures" / "holdings-evidence"


def fund(symbol, value, kind="equity"):
    return dict(symbol=symbol, market="US", venue="P", value=value,
                classification=dict(asset_class=kind, as_of="2025-01-01", source="Synthetic issuer",
                                    mandate="Large cap" if kind == "equity" else "Treasury"))


def account():
    return dict(schema_version=1, account="US funds", currency="USD", as_of=DAY,
                account_total="1000.00", cash="100.00",
                positions=[dict(fund("SYNTH_A", 500), reported_gain_loss="-1.23", reported_gain_pct="0"),
                           fund("SYNTH_B", 150), fund("BND", 250, "bond")])


def plan(**changes):
    return policy(**(dict(cash_treatment="include", risk_tolerance="medium", max_positions=2,
                          max_fund_weight_bps=6000, rebalance_threshold_bps=500,
                          targets_bps=dict(equity=dict(min=5000, max=6000), bond=3000, cash=1000)) | changes))


def run(tmp_path, data, **options):
    return diagnose(write(tmp_path / "account.json", data), DAY, tmp_path / "history", **options)


def test_installed_mixed_account_and_replay(tmp_path):
    saved = save_policy(tmp_path / "history", plan())
    path = write(tmp_path / "account.json", account())
    args = ["diagnose", path, "--as-of", DAY, "--history", tmp_path / "history", "--holdings-run", HOLDINGS]
    invoke(tmp_path, *args, "--output", "first")
    content = (tmp_path / "first/diagnostics.json").read_bytes()
    report = json.loads(content)
    assert report["policy"] == saved | {"as_of": DAY}
    snapshot = report["snapshot"]
    assert snapshot["gaps"] == [] and Decimal(snapshot["unreconciled"]) == 0
    first = snapshot["positions"][0]
    assert first["reported_gain_loss"] == "-1.23" and first["reported_gain_pct"] == "0"
    assert first["quantity"] is None and Decimal(first["weight_pct"]) == 50
    result = report["comparison"]
    assert result["largest_positions"] == ["SYNTH_A", "BND", "SYNTH_B"]
    assert result["position_limit"]["status"] == result["equity_limit_bps"]["status"] == "breach"
    assert result["bond_limits"]["max_duration_years"]["status"] == "unknown"
    assert first["fund_limit_bps"]["status"] == "within"
    classes = result["classes"]
    assert Decimal(classes["equity"]["deviation_pp"]) == 5
    assert Decimal(classes["bond"]["deviation_pp"]) == -5
    assert classes["bond"]["review_threshold_reached"] is True
    assert classes["cash"]["review_threshold_reached"] is False
    evidence = report["holdings"]
    assert evidence["verified_funds"] == 2 and evidence["pairs_with_bounds"] == 1
    assert evidence["pairs"][0]["exact_pct"] == "50"
    assert evidence["pairs"][0]["possible_shared_mandate"] == "large cap"
    assert evidence["sectors"]["basis"] == [["2026-12-10", "GICS", "2023"]]
    assert Decimal(evidence["sectors"]["sectors"]["technology"]["lower_bps_of_portfolio"]) == 5750
    summary = (tmp_path / "first/diagnostics.md").read_text(encoding="utf-8")
    for label in ("-1.23", "breach", "5 pp", "2026-12-10", saved["version"], "possible shared mandate"):
        assert label in summary
    save_policy(tmp_path / "history", policy(DAY, max_positions=5))
    invoke(tmp_path, *args, "--version", saved["version"], "--output", "second")
    assert (tmp_path / "second/diagnostics.json").read_bytes() == content
    invoke(tmp_path, *args, "--output", "first", status=2)
    assert (tmp_path / "first/diagnostics.json").read_bytes() == content


def test_no_targets_or_holdings_still_reports_all_positions(tmp_path):
    data = account()
    data["positions"][2].pop("classification")
    report = run(tmp_path, data)
    assert report["policy"]["version"] == "none"
    assert report["comparison"]["classes"]["unknown"]["weight_pct"] == 25
    assert report["comparison"]["classes"]["equity"]["deviation_pp"] is None
    assert report["holdings"]["verified_funds"] == 0
    assert report["holdings"]["pairs"][0]["possible_shared_mandate"] == "large cap"
    assert all(p["lower_pct"] is None for p in report["holdings"]["pairs"])
    assert "0/3 funds" in markdown(report)
    assert "no target" in markdown(report)


def test_excluding_cash_does_not_renormalize_known_classes(tmp_path):
    save_policy(tmp_path / "history", policy(cash_treatment="exclude", max_fund_weight_bps=5500,
                                            targets_bps={"equity": 7000, "bond": 3000}))
    data = account()
    data["positions"][1]["classification"]["as_of"] = "2027-01-01"
    report = run(tmp_path, data)
    result = report["comparison"]
    assert result["denominator"] == 900
    assert report["snapshot"]["positions"][0]["fund_limit_bps"]["status"] == "breach"
    assert result["classes"]["unknown"]["value"] == 150
    assert result["classes"]["equity"]["policy_weight_pct"] == Decimal(50000) / 900
    assert result["classes"]["equity"]["deviation_pp"] is None
    assert result["classes"]["cash"]["policy_weight_pct"] is None
    data["cash"] = None
    assert run(tmp_path, data)["comparison"]["denominator"] is None
    data["invested_total"] = 900
    assert run(tmp_path, data)["comparison"]["denominator"] == 900


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown cash", "unreconciled", "undated"])
def test_gaps_withhold_dependent_checks(tmp_path, change):
    save_policy(tmp_path / "history", plan())
    data = account()
    if change == "missing":
        data["positions"][2]["value"] = None
    elif change == "duplicate":
        data["positions"][2]["symbol"] = "synth_a"
    elif change == "unknown cash":
        del data["cash"]
    elif change == "undated":
        del data["as_of"]
    else:
        data["account_total"] = "1000.01"
    report = run(tmp_path, data, holdings_run=HOLDINGS)
    snapshot = report["snapshot"]
    assert len(snapshot["positions"]) == 3 and snapshot["gaps"]
    assert report["comparison"]["classes"]["equity"]["deviation_pp"] is None
    assert report["comparison"]["equity_limit_bps"]["status"] == "unknown"
    assert "sectors" not in report["holdings"]["sectors"]
    if change == "unknown cash":
        assert snapshot["unreconciled"] == 100 and snapshot["cash"] is None
    if change == "unreconciled":
        assert snapshot["unreconciled"] == Decimal(".01")


def test_holdings_date_taxonomy_and_cache_gates(tmp_path):
    data = account()
    data["positions"][1]["symbol"] = "SYNTH_PARTIAL"
    report = run(tmp_path, data, holdings_run=HOLDINGS)
    assert "incompatible" in report["holdings"]["sectors"]["reason"]
    assert report["holdings"]["pairs"][0]["exact_pct"] is None
    assert report["holdings"]["pairs"][0]["lower_pct"] == 60
    data["as_of"] = "2026-12-09"
    assert run(tmp_path, data, holdings_run=HOLDINGS)["holdings"]["verified_funds"] == 0
    folder = shutil.copytree(HOLDINGS, tmp_path / "holdings")
    (folder / "synthetic0.raw").write_bytes(b"altered")
    report = run(tmp_path, account(), holdings_run=folder)
    assert report["holdings"]["pairs_with_bounds"] == 0
    assert "digest" in str(report["holdings"]["evidence"]["funds"]["SYNTH_A"])


@pytest.mark.parametrize("replacement, reason", [
    (b"2026-12-09", "observation dates differ"),
    (b"unverified", "no verified constituent weight"),
])
def test_mismatched_dates_or_zero_verified_weight(tmp_path, replacement, reason):
    folder = shutil.copytree(HOLDINGS, tmp_path / "holdings")
    path = folder / "synthetic1.raw"
    raw = path.read_bytes()
    if replacement == b"unverified":
        raw = raw.replace(b"US0378331005", replacement).replace(b"US02079K3059", replacement)
    else:
        raw = raw.replace(b"2026-12-10", replacement)
    path.write_bytes(raw)
    metadata = folder / "synthetic1.json"
    write(metadata, dict(json.loads(metadata.read_bytes()), bytes=len(raw), sha256=sha256(raw).hexdigest()))
    result = run(tmp_path, account(), holdings_run=folder)["holdings"]
    assert result["pairs_with_bounds"] == 0 and "sectors" not in result["sectors"]
    assert reason in str([result["pairs"][0]["reason"], result["missing"]])


def test_independent_checks_with_unknown_exposure_and_partial_policy(tmp_path):
    save_policy(tmp_path / "history", plan(rebalance_threshold_bps=200))
    data = account()
    data["positions"][1].pop("classification")
    result = run(tmp_path, data)["comparison"]
    assert result["equity_limit_bps"]["status"] == "unknown"
    assert result["classes"]["cash"]["deviation_pp"] == 0
    assert result["classes"]["equity"]["deviation_pp"] is None
    save_policy(tmp_path / "history", policy(DAY, cash_treatment="exclude",
                                           targets_bps=dict(equity=7000, bond=3000)))
    result = run(tmp_path, account())["comparison"]
    assert result["classes"]["equity"]["deviation_pp"] > 0
    assert result["classes"]["equity"]["review_threshold_reached"] is None


def prices(tmp_path, monkeypatch):
    result = chart()
    result["indicators"]["adjclose"][0]["adjclose"] = [99, 96]
    serve(monkeypatch, result)
    folder = tmp_path / "prices"
    daily_prices.collect(folder, ["IVV"], START, END)
    return folder


def test_prices_partial_and_complete_are_separate_from_snapshot(tmp_path, monkeypatch):
    folder = prices(tmp_path, monkeypatch)
    ivv = dict(fund("IVV", 500), quantity="2.5", quantity_basis_date="2025-07-03")
    data = dict(account(), as_of="2025-07-02", positions=[ivv, fund("BND", 400, "bond")])
    path = tmp_path / "input.json"
    report = diagnose(write(path, data), str(END), tmp_path / "policy", prices=folder)
    later = report["revaluation"]
    assert later["valued_count"] == 1 and later["invested_value"] is None
    assert later["positions"][0]["value"] == Decimal("247.5")
    assert "no exact quantity" in later["positions"][1]["errors"]
    assert report["snapshot"]["positions"][0]["value"] == 500
    assert "247.5" in markdown(report)
    data.update(positions=[ivv], cash=500)
    complete = diagnose(write(path, data), str(END), tmp_path / "policy", prices=folder)
    assert complete["revaluation"]["invested_value"] == Decimal("247.5")
    assert run(tmp_path, data, prices=folder)["revaluation"]["valued_count"] == 0
    for field, value in (("venue", "Q"), ("quantity_basis_date", None), ("quantity", None)):
        changed = dict(data, positions=[dict(ivv, **{field: value})])
        report = diagnose(write(path, changed), str(END), tmp_path / "policy", prices=folder)
        assert report["revaluation"]["invested_value"] is None
    (folder / "daily.json").write_text("{}")
    assert "replay failed" in run(tmp_path, data, prices=folder)["revaluation"]["reason"]


@pytest.mark.parametrize("invalid", [dict(account_total=0), dict(cash=-1), dict(as_of="2030-01-01"),
                                     dict(positions=[dict(symbol="X", value="NaN")]), dict(currency="usd")])
def test_bad_input(tmp_path, invalid):
    with pytest.raises(ValueError):
        run(tmp_path, dict(account(), **invalid))
