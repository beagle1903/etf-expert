"""Exercise the installed command from outside the repository, without live data."""

import json
from pathlib import Path
import subprocess
import sys
import sysconfig

import pytest

from test_broader_coverage import NASDAQ, XETRA, save_response
from test_build_portfolio import fund, profile


ROOT = Path(__file__).parents[1]
CLI = Path(sysconfig.get_path("scripts")) / ("etf-expert.exe" if sys.platform == "win32" else "etf-expert")


def invoke(cwd, *args, script=None, status=0):
    command = [sys.executable, str(ROOT / "scripts" / f"{script}.py")] if script else [str(CLI)]
    result = subprocess.run([*command, *map(str, args)], cwd=cwd, capture_output=True, text=True)
    assert result.returncode == status, result.stdout + result.stderr
    return result


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("command", [None, "import-portfolio", "review-portfolio", "diagnose", "policy", "discover", "discover-tickers", "review", "prepare-snapshot", "screen", "refresh", "allocate", "compare"])
def test_installed_help(tmp_path, command):
    args = [command, "--help"] if command else ["--help"]
    help_text = invoke(tmp_path, *args).stdout
    assert "etf-expert" in help_text
    assert "Example" in help_text or command is None
    if command is None:
        assert "Issuer review is explicit" in help_text
        assert "prepare-snapshot" in help_text
    elif command != "review":
        assert "Output" in help_text


def test_installed_discovery_matches_scripts_and_keeps_missing_tickers(tmp_path):
    for label in ("old", "new"):
        folder = tmp_path / label
        folder.mkdir()
        attempts = [save_response(folder, "nasdaq", NASDAQ, 0), save_response(folder, "xetra", XETRA, 1)]
        write(folder / "collection.json", attempts)
        invoke(tmp_path, *([folder, "--per-group", 2] if label == "old" else ["discover", folder, "--per-group", 2]),
               script="check_broader_coverage" if label == "old" else None)
    for name in ("pilot-universe.json", "coverage.json"):
        assert (tmp_path / "old" / name).read_bytes() == (tmp_path / "new" / name).read_bytes()
    request = write(tmp_path / "tickers.json", {"tickers": ["AAXJ", "MISSING"]})
    metadata = write(tmp_path / "source.json", attempts[0])
    for script, command, label in (("discover_tickers", [], "old"), (None, ["discover-tickers"], "new")):
        invoke(tmp_path, *command, request, tmp_path / "old/nasdaq-0.raw", metadata,
               "--output", tmp_path / f"{label}.json", script=script)
    assert (tmp_path / "old.json").read_bytes() == (tmp_path / "new.json").read_bytes()
    cohort = json.loads((tmp_path / "new.json").read_text(encoding="utf-8"))
    assert [r["status"] for r in cohort["resolution"]] == ["resolved", "not found"]
    worksheet = tmp_path / "worksheet.json"
    invoke(tmp_path, "review", "init", tmp_path / "new.json", "--output", worksheet)
    reviewed = tmp_path / "reviewed.json"
    invoke(tmp_path, "review", "export", worksheet, "--as-of", "2026-11-18", "--output", reviewed)
    assert json.loads(reviewed.read_text(encoding="utf-8"))["records"] == []


@pytest.mark.parametrize("infeasible", [False, True])
def test_snapshot_screen_and_allocation_match_existing_scripts(tmp_path, infeasible):
    records = [fund(s, 10) for s in "ABC"]
    missing = {**records[0]["listing"], "symbol": "MISSING"}
    cohort = write(tmp_path / "cohort.json", {"listings": [r["listing"] for r in records] + [missing]})
    attempts = [{"error": "HTTP 403", "collected_at_utc": "2026-11-18T08:00:00Z"}]
    reviewed = write(tmp_path / "reviewed.json", {"records": records, "attempts": attempts})
    settings = profile()
    if infeasible:
        settings["allocations"][0]["positions"] = 4
    profile_path = write(tmp_path / "profile.json", settings)
    for label in ("old", "new"):
        snapshot = tmp_path / f"{label}-snapshot.json"
        invoke(tmp_path, *(["prepare-snapshot"] if label == "new" else []), cohort, reviewed, "--output", snapshot,
               script="prepare_snapshot" if label == "old" else None)
        invoke(tmp_path, *(["screen"] if label == "new" else []), snapshot, "--as-of", "2026-11-18",
               "--fee-cap", "ter=25", "--output", tmp_path / f"{label}-screen.md",
               script="screen_etfs" if label == "old" else None)
        invoke(tmp_path, *(["allocate"] if label == "new" else []), snapshot, profile_path,
               "--output", tmp_path / f"{label}-portfolio.json", status=int(infeasible),
               script="build_portfolio" if label == "old" else None)
    for name in ("snapshot.json", "screen.md", "portfolio.json"):
        assert (tmp_path / f"old-{name}").read_bytes() == (tmp_path / f"new-{name}").read_bytes()
    result = json.loads((tmp_path / "new-portfolio.json").read_text(encoding="utf-8"))
    assert result["counts"]["requested"] == 4
    assert bool(result["blockers"]) == infeasible
    assert result["status"] == ("infeasible" if infeasible else "allocated")
    if infeasible:
        assert result["positions"] == [] and result["cash"]["initial_unallocated_cents"] == 100001


def test_invalid_command_and_missing_inputs_keep_usage_exit_status(tmp_path):
    invoke(tmp_path, "unknown", status=2)
    invoke(tmp_path, "prepare-snapshot", status=2)
    invoke(tmp_path, "allocate", "missing.json", "missing-profile.json", status=2)


def test_preference_conflict_is_saved_with_exit_one(tmp_path):
    snapshot = write(tmp_path / "snapshot.json", {"records": [fund(s, 10) for s in "ABC"]})
    settings = write(tmp_path / "profile.json", {**profile(), "risk_tolerance": "low"})
    output = tmp_path / "portfolio.json"
    invoke(tmp_path, "allocate", snapshot, settings, "--output", output, status=1)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["preference_policy"]["weight_check"] == "failed"
    assert result["cash"]["initial_unallocated_cents"] == 100001
    assert len(result["candidates"]) == 3
    write(settings, {**profile(), "investment_horizon_months": False})
    invoke(tmp_path, "allocate", snapshot, settings, status=2)
