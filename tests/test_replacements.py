"""Frozen issuer claims and replayed synthetic closes for account comparisons."""

from copy import deepcopy
from decimal import Decimal
import shutil

import pytest

from etf_expert import replacements
from etf_expert.investment_policy import read_json, save_policy
from etf_expert.portfolio_review import prepare
from test_build_portfolio import fund as issuer
from test_cli import invoke, write
from test_portfolio_diagnostics import DAY, HOLDINGS, account, fund
from test_portfolio_review import policy
from test_signals import collect, DAYS, quotes


def record(symbol, fee, benchmark="Index A"):
    data = issuer(symbol, fee, exposure=benchmark)
    data["listing"].update(market="US", venue="P")
    data.update(trading_currency="USD", identifier=dict(type="CUSIP", value=symbol.ljust(9, "0")))
    data["annual_fees"][0].update(metric="expense_ratio")
    return data


@pytest.fixture
def example(tmp_path, quotes):
    folder = tmp_path / "prices"
    collect(folder, quotes)
    held = dict(fund("IVV", 6000), quantity=60, quantity_basis_date=DAY)
    data = dict(account(), account_total=10000, cash=4000, positions=[held])
    source = write(tmp_path / "account.json", data)
    history = tmp_path / "history"
    save_policy(history, policy(max_fund_weight_bps=6000, investment_horizon_months=120,
                                targets_bps=dict(equity=6000, bond=0, cash=4000)))
    common = dict(source="Synthetic factsheet", mandate="Large cap", benchmark="Index A", as_of=DAY,
                  collected_at_utc=DAY + "T23:00:00Z")
    scope = dict(held="IVV:P", role="large cap", fee_metric="expense_ratio",
                 alternatives=["VB:P", "VEA:P", "NONE:Q"],
                 facts={"IVV:P": common,
                        "VB:P": dict(common, spread=dict(source="Quote", as_of=DAY, bps="2.5"),
                                     switch=dict(source="Estimate", as_of=DAY, trading_usd=2, taxes_usd=1)),
                        "VEA:P": dict(common, mandate="Small cap", benchmark="Index B")})
    records = [record("IVV", 15), record("VB", 5), record("VEA", 1, "Index B"), record("OTHER", 0)]
    return source, history, folder, scope, records


def run(tmp_path, example, holdings=None):
    source, history, folder, scope, records = example
    targets = replacements.listings(scope)
    evidence = prepare(source, DAY, history, prices=folder, holdings_run=holdings, replacement_targets=targets)
    original = deepcopy(evidence)
    result = replacements.compare(evidence, scope, targets,
                                  write(tmp_path / "snapshot.json", dict(records=records)))
    assert original == evidence
    replacements.markdown(result)
    return result


def test_installed_offline_scope_and_payback(tmp_path, example):
    source, history, folder, scope, records = example
    pool = tmp_path / "data/runs/pool"
    pool.mkdir(parents=True)
    write(pool / "current.json", {"sentinel": True})
    snapshot = write(pool / "snapshot.json", dict(records=records))
    request = write(tmp_path / "scope.json", scope)
    original = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    args = ["review-portfolio", source, "--as-of", DAY, "--history", history, "--prices", folder,
            "--replacements", request, "--issuer-snapshot", snapshot, "--output"]
    invoke(tmp_path, *args, "one")
    result = read_json(tmp_path / "one/replacements.json")
    assert result["counts"] == dict(requested=3, researched=2, comparable=2, eligible=1, excluded=2)
    assert result["positive_fee_cases"] == ["VB:P"]
    assert result["keep"]["prices"]["return_pct"] == "0"
    same, different, absent = result["alternatives"]
    assert same["share_class"] == "different" and same["exposure_changes"] == []
    assert same["prices"]["sessions"] == DAYS[-21:]
    assert Decimal(same["prices"]["return_pct"]) == 3
    assert Decimal(same["prices"]["drawdown_pct"]) == -1
    assert same["spread_bps"] == "2.5" and same["overlap"]["IVV"]["upper_pct"] is None
    assert same["economics"] == dict(annual_saving_usd="6", trading_usd="2", taxes_usd="1",
                                      payback_months="6", horizon_net_usd="57")
    assert not different["eligible"] and different["exposure_changes"] == ["mandate", "benchmark"]
    assert not absent["researched"] and "missing listing" in str(absent["reasons"])
    summary = (tmp_path / "one/replacements.md").read_text(encoding="utf-8")
    assert "Keep IVV:P" in summary and "payback 6 months" in summary and "excluded 2" in summary
    invoke(tmp_path, *args, "two")
    for name in ["replacements.json", "replacements.md"]:
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()
    invoke(tmp_path, *args, "one", status=2)
    assert {f.name for f in pool.iterdir()} == {"current.json", "snapshot.json"}
    assert all(path.read_bytes() == raw for path, raw in original.items())


@pytest.mark.parametrize("case", ["metric", "stale", "conflict", "same class", "mixed IDs", "role", "benchmark",
                                  "policy", "no prices", "missing incumbent", "already held", "missing mandate",
                                  "mandate alone", "future", "account mandate", "fund cap"])
def test_no_supported_replacement(tmp_path, example, case):
    source, history, folder, scope, records = example
    held, other = records[:2]
    fee = other["annual_fees"][0]
    if case == "metric":
        fee["metric"] = "gross_expense_ratio"
    elif case == "stale":
        fee["as_of"] = "2025-01-01"
    elif case == "conflict":
        other["conflicts"] = ["fee"]
    elif case == "same class":
        other["identifier"] = held["identifier"]
    elif case == "mixed IDs":
        other["identifier"] = dict(type="ISIN", value="US1234567890")
    elif case == "role":
        scope["role"] = "Sector"
    elif case == "benchmark":
        other["exposure"] = "Other"
    elif case == "policy":
        history = tmp_path / "absent"
    elif case == "no prices":
        folder = None
    elif case == "missing incumbent":
        records.pop(0)
    elif case == "already held":
        data = read_json(source)
        data["positions"].append(dict(fund("VB", 103), quantity=1, quantity_basis_date=DAY))
        write(source, dict(data, cash=3897))
    elif case == "missing mandate":
        del scope["facts"]["VB:P"]
    elif case == "mandate alone":
        scope["facts"]["VB:P"]["mandate"] = "Leveraged tracking"
    elif case == "future":
        scope["facts"]["VB:P"]["as_of"] = "2026-12-12"
    elif case == "account mandate":
        data = read_json(source)
        data["positions"][0]["classification"]["mandate"] = "Small cap"
        write(source, data)
    elif case == "fund cap":
        history = tmp_path / "tighter"
        save_policy(history, policy(max_fund_weight_bps=5000,
                                    targets_bps=dict(equity=6000, bond=0, cash=4000)))
    result = run(tmp_path, (source, history, folder, scope, records))
    assert result["counts"]["excluded"] == 3
    assert all(r["reasons"] for r in result["alternatives"])
    assert result["positive_fee_cases"] == []
    assert "No supported replacement" in replacements.markdown(result)


def test_gap_in_middle_never_shortens_window(tmp_path, example, quotes):
    quotes["VB"]["indicators"]["adjclose"][0]["adjclose"][7] = None
    folder = tmp_path / "gap"
    collect(folder, quotes)
    result = run(tmp_path, (*example[:2], folder, *example[3:]))
    row = result["alternatives"][0]
    assert not row["comparable"] and DAYS[7] in row["prices"]["gap"]
    assert row["prices"]["return_pct"] is row["prices"]["drawdown_pct"] is None


def test_only_verified_constituents_measure_overlap(tmp_path, example):
    folder = tmp_path / "holdings"
    shutil.copytree(HOLDINGS, folder)
    cohort = read_json(folder / "cohort.json")
    for i, symbol in enumerate(("IVV", "VB")):
        request = cohort["requests"][i]
        cohort["funds"][i] = request["fund"] = symbol
        path = folder / (request["id"] + ".json")
        write(path, dict(read_json(path), request=request))
    write(folder / "cohort.json", cohort)
    result = run(tmp_path, example, folder)
    assert result["alternatives"][0]["overlap"]["IVV"]["exact_pct"] == 50
    assert result["alternatives"][1]["overlap"]["IVV"]["upper_pct"] is None
    assert result["evidence"]["holdings"]["verified_funds"] == 1
    assert result["evidence"]["comparison"]["position_count"] == 1


@pytest.mark.parametrize("fee,net", [(15, -3), (20, -33)])
def test_no_payback_on_equal_or_higher_fee(tmp_path, example, fee, net):
    example[4][1]["annual_fees"][0]["annual_basis_points"] = fee
    result = run(tmp_path, example)
    cost = result["alternatives"][0]["economics"]
    assert cost["payback_months"] is None and cost["horizon_net_usd"] == net
    assert not result["positive_fee_cases"]


@pytest.mark.parametrize("key", ["taxes_usd", "trading_usd", "source", "as_of"])
def test_unknown_cost_is_not_free(tmp_path, example, key):
    del example[3]["facts"]["VB:P"]["switch"][key]
    result = run(tmp_path, example)
    cost = result["alternatives"][0]["economics"]
    assert result["positive_fee_cases"] == [] and cost["annual_saving_usd"] == 6
    assert cost["payback_months"] is cost["horizon_net_usd"] is None


@pytest.mark.parametrize("change", [dict(held="IVV:Q"), dict(held="VB:P"), dict(role=" "),
                                    dict(alternatives=[]), dict(alternatives=["IVV:Q"]),
                                    dict(alternatives=["VB"]), dict(fee_metric="lowest")])
def test_invalid_request(tmp_path, example, change):
    example[3].update(change)
    with pytest.raises(ValueError):
        run(tmp_path, example)
