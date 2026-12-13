"""Synthetic issuer fixtures: no ignored historical evidence or network needed."""

from copy import deepcopy
from dataclasses import replace
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import sysconfig

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from build_portfolio import build
from normalize_records import issuer_claim
from prepare_snapshot import prepare_snapshot
from refresh_evidence import diagnose
from review_worksheet import check_worksheet, make_worksheet
import screen_etfs
from screen_etfs import FEE_METRICS, Filters, assess, fee_evidence, report, compare


METRIC = "ongoing_charges_figure"
DAY = "2026-11-22"
FILTERS = Filters(date.fromisoformat(DAY), fee_caps={METRIC: Decimal(7)})
SOURCE = {"url": "https://issuer.example/factsheet.pdf", "collected_at_utc": "2026-11-22T08:00:00Z"}


def record(symbol="AAA", percent="0.07", strategy="equity"):
    return {
        "listing": {"market": "EU", "venue": "XETR", "symbol": symbol, "strategy": strategy},
        "identifier": {"type": "ISIN", "value": f"IE000000{ord(symbol[0]):03d}0"},
        "trading_currency": "EUR", "listing_source": deepcopy(SOURCE),
        "fee_and_exposure_source": deepcopy(SOURCE), "exposure": f"Synthetic index {symbol}",
        "annual_fees": [{"metric": METRIC, "issuer_label": "Ongoing charges figure",
                         "raw_percent": percent, "as_of": "2026-10-31", "source": deepcopy(SOURCE)}],
    }


def assemble(records):
    return prepare_snapshot({"listings": [r["listing"] for r in records]}, {"records": records})


def profile(metric=METRIC):
    return {"as_of": DAY, "market": "EU", "currency": "EUR", "initial_cash": "1000", "selection_mode": "legacy_fee",
            "recurring_cash": "0", "allocations": [{"strategy": "equity", "positions": 1,
            "weight_bps": 10000, "fee_metric": metric, "fee_cap_bps": 7}]}


@pytest.mark.parametrize("percent,bps", [("0.07", "7.00"), ("0", "0"), ("0.0945", "9.4500")])
def test_normalization_and_worksheet_preserve_original_claim(percent, bps, capsys):
    raw = record(percent=percent)
    before = deepcopy(raw)
    fact = {"value": percent, "unit": "percent per year; Ongoing charges figure",
            "as_of": "2026-10-31", "raw_text": f"Ongoing charges figure {percent}%"}
    normalized = issuer_claim("issuer:0", "fee", fact)
    assert normalized["metric"] == METRIC
    assert normalized["field"] == "Ongoing charges figure"
    assert normalized["raw_value"] == percent
    assert normalized["raw_unit"] == fact["unit"]
    assert normalized["raw_text"] == fact["raw_text"]
    assert normalized["annual_basis_points"] == bps
    worksheet = make_worksheet({"listings": [raw["listing"]]})
    worksheet["rows"][0]["review"] = {k: v for k, v in raw.items() if k != "listing"}
    reviewed = check_worksheet(worksheet, Filters(date.fromisoformat(DAY)))
    assert "unsupported fee metric" not in capsys.readouterr().out
    snapshot = prepare_snapshot(worksheet, reviewed)
    fee = snapshot["records"][0]["annual_fees"][0]
    assert fee == {**before["annual_fees"][0], "annual_basis_points": bps}
    assert raw == before
    assert fee_evidence(snapshot["records"][0], METRIC, FILTERS) == (Decimal(bps), None)
    assert diagnose(snapshot["records"][0], FILTERS)["fields"][f"annual_fees.{METRIC}"]["usable"]


@pytest.mark.parametrize("cap,status", [("7", "passed"), ("6.999", "failed"), ("7.001", "passed")])
def test_caps_are_inclusive_and_do_not_supply_other_metrics(cap, status):
    row = assemble([record()])["records"][0]
    assert assess(row, replace(FILTERS, fee_caps={METRIC: Decimal(cap)}))["status"] == status
    assert assess(row, replace(FILTERS, fee_caps={"ter": Decimal(100)}))["status"] == "unknown"
    row["annual_fees"][0].update(raw_percent="0", annual_basis_points="0")
    assert assess(row, replace(FILTERS, fee_caps={METRIC: Decimal(0)}))["status"] == "passed"


@pytest.mark.parametrize("case,problem", [
    ("missing", "requested fee metric missing"),
    ("undated", "no fee observation dated on or before"),
    ("future", "no fee observation dated on or before"),
    ("stale", "181 days old"),
    ("same_date", "conflicting fee amounts"),
    ("undated_conflict", "conflicting or invalid undated"),
    ("flag", "conflicting fee evidence"),
    ("global_flag", "conflicting fee evidence"),
    ("unsourced", "fee source missing"),
    ("conversion", "invalid fee amount or unit conversion"),
])
def test_evidence_gaps_remain_unknown(case, problem):
    row = assemble([record()])["records"][0]
    fee = row["annual_fees"][0]
    if case == "missing":
        row["annual_fees"] = []
    elif case in ("undated", "future", "stale"):
        fee["as_of"] = {"undated": None, "future": "2026-11-23", "stale": "2026-05-25"}[case]
    elif case in ("same_date", "undated_conflict"):
        row["annual_fees"].append({**fee, "raw_percent": "0.08", "annual_basis_points": "8",
                                   "as_of": fee["as_of"] if case == "same_date" else None})
    elif case in ("flag", "global_flag"):
        row["conflicts"] = [METRIC if case == "flag" else "fee"]
    elif case == "unsourced":
        fee["source"] = {"url": "invalid"}
    else:
        fee["annual_basis_points"] = "8"
    assert problem in fee_evidence(row, METRIC, FILTERS)[1]
    assert assess(row, FILTERS)["status"] == "unknown"


def test_latest_history_age_boundary_and_unrelated_requirements():
    row = assemble([record()])["records"][0]
    fee = row["annual_fees"][0]
    row["annual_fees"] = [fee, {**fee, "as_of": "2026-11-23", "raw_percent": "0.09", "annual_basis_points": "9"},
                          {**fee, "as_of": "2026-09-30", "raw_percent": "0.08", "annual_basis_points": "8"}]
    assert assess(row, FILTERS)["status"] == "passed"
    fee["as_of"] = "2026-05-26"  # exactly 180 days
    row["annual_fees"] = [fee]
    assert assess(row, FILTERS)["status"] == "passed"
    row["identifier"] = None
    assert not assess(row, FILTERS)["comparison_ready"]
    bond = assemble([record(strategy="bond")])["records"][0]
    bond["bond_risk"] = {"duration_method": "average", "duration_years": "6", "source": SOURCE}
    result = assess(bond, FILTERS)
    assert not result["comparison_ready"]
    assert "effective duration missing or invalid" in result["reasons"]
    assert "credit weights missing or invalid" in result["reasons"]


def test_profile_ranks_only_explicit_metric_and_preserves_evidence():
    a, b, c = record("AAA"), record("BBB", "0.06"), record("CCC", "0.08")
    for row, ter in ((a, "1"), (b, "2"), (c, "0")):
        row["annual_fees"].append({"metric": "ter", "annual_basis_points": ter, "as_of": "2026-10-31"})
    rows = assemble([a, b, c])["records"]
    result = build(rows, profile())
    assert [p["symbol"] for p in result["positions"]] == ["BBB"]
    assert result["counts"]["requested"] == 3
    assert result["counts"]["eligible"] == 2
    assert result["positions"][0]["evidence"] == rows[1]
    assert [p["symbol"] for p in build(rows, profile("ter"))["positions"]] == ["CCC"]
    for row in rows:
        row["annual_fees"] = [f for f in row["annual_fees"] if f["metric"] == "ter"]
    assert build(rows, profile())["positions"] == []


@pytest.mark.parametrize("metric", [m for m in FEE_METRICS if m != METRIC])
def test_existing_metrics_outputs_unchanged(metric, monkeypatch):
    row = record()
    row["annual_fees"][0]["metric"] = metric
    rows = assemble([row])["records"]
    filters = replace(FILTERS, fee_caps={metric: Decimal(7)})
    before_report = report(compare(rows, filters), filters)
    before_allocation = build(rows, profile(metric))
    monkeypatch.setattr(screen_etfs, "FEE_METRICS", tuple(m for m in FEE_METRICS if m != METRIC))
    assert before_report == report(compare(rows, filters), filters)
    assert before_allocation == build(rows, profile(metric))


def test_cli_accepts_named_cap_and_profile(tmp_path):
    snapshot = tmp_path / "snapshot.json"
    config = tmp_path / "profile.json"
    snapshot.write_text(json.dumps(assemble([record()])), encoding="utf-8")
    config.write_text(json.dumps(profile()), encoding="utf-8")
    root = Path(__file__).parents[1]
    for command in (["screen", str(snapshot), "--as-of", DAY, "--fee-cap", f"{METRIC}=7"],
                    ["allocate", str(snapshot), str(config)]):
        output = tmp_path / (command[0] + ".txt")
        cli = Path(sysconfig.get_path("scripts")) / ("etf-expert.exe" if sys.platform == "win32" else "etf-expert")
        run = subprocess.run([str(cli), *command, "--output", str(output)],
                             cwd=root, capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        assert METRIC in output.read_text(encoding="utf-8")
