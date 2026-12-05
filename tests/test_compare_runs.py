from copy import deepcopy
import json

import pytest

from etf_expert.compare_runs import compare, load_run, main
from test_build_portfolio import build, fund, profile


def inputs(symbols="ABCD", **settings):
    records = [fund(s, i) for i, s in enumerate(symbols, 1)]
    rules = dict(profile(), **settings)
    return {"records": records}, build(records, rules), rules


def test_identical_and_reordered():
    a = inputs()
    b = deepcopy(a)
    b[0]["records"].reverse()
    b[1]["candidates"].reverse()
    assert "No changes." in compare(load_run(*a), load_run(*b))


def test_field_and_metadata():
    a = inputs()
    b = deepcopy(a)
    b[0]["records"][0]["listing_source"]["bytes"] = 0
    result = compare(load_run(*a), load_run(*b))
    assert "listing_source.bytes: <missing> -> 0" in result
    assert result.count("### Changed") == 1
    b[0]["attempts"] = [{"error": "timeout"}]
    assert "timeout" in compare(load_run(*a), load_run(*b))


def test_context_before_outcomes():
    result = compare(load_run(*inputs()), load_run(*inputs("ABZ", as_of="2026-12-01", max_age_days=1)))
    for name in ("Profile", "Cohort", "as_of", "max_age_days"):
        assert result.index(name + " CHANGED") < result.index("## Allocation")
    assert "Added EU / XETR / Z" in result and "Removed EU / XETR / D" in result
    assert 'status: "allocated" -> "infeasible"' in result
    assert "cash.initial_unallocated_cents: 0 -> 100001" in result
    assert "position.weight_bps: 3334 -> <missing>" in result
    assert "allocation.blockers" in result


def test_changed_selection():
    result = compare(load_run(*inputs()), load_run(*inputs(excluded_symbols=["A"])))
    assert "selected: true -> false" in result and "selected: false -> true" in result
    assert "decision.reasons" in result and "decision.screen_status" in result
    assert "position.weight_bps: 3333 -> 3334" in result


def test_input_checks():
    snapshot, report, rules = inputs()
    with pytest.raises(ValueError, match="profile"):
        load_run(snapshot, report, dict(rules, max_age_days=12))
    snapshot["records"].append(snapshot["records"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        load_run(snapshot, report, rules)


def test_cli_preserves_inputs(tmp_path):
    files = [tmp_path / str(i) for i in range(3)]
    for path, data in zip(files, inputs()):
        path.write_text(json.dumps(data))
    original = [p.read_bytes() for p in files]
    paths = list(map(str, files))
    args = ["--before", *paths, "--after", *paths, "--output"]
    main([*args, str(tmp_path / "report.md")])
    assert "No changes." in (tmp_path / "report.md").read_text()
    with pytest.raises(SystemExit):
        main([*args, paths[0]])
    assert original == [p.read_bytes() for p in files]
