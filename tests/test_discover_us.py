import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from discover_us import full_cohort
from test_broader_coverage import NASDAQ


def test_all_issuers_unclassified_and_prior_missing_retained():
    raw = NASDAQ.replace("iShares MSCI Asia ETF", "Other Issuer Exotic ETF").encode()
    source = {"sha256": hashlib.sha256(raw).hexdigest(), "error": None}
    result = full_cohort(raw, source, {"listings": [{"symbol": "MISSING", "market": "US"}]})
    assert len(result["listings"]) == 4
    assert all(r["strategy"] is None for r in result["listings"])
    assert result["scope"]["prior_symbols_absent_from_directory"] == ["MISSING"]
    assert result["resolution"][-1]["status"] == "not found"
    assert result["venue_source"]["source_date"] == "2026-11-18T03:04"


def test_hash_mismatch_and_non_us_scope_rejected():
    import pytest
    raw = NASDAQ.encode()
    with pytest.raises(ValueError, match="hash"):
        full_cohort(raw, {"sha256": "wrong"})
    with pytest.raises(ValueError, match="US listings only"):
        full_cohort(raw, {}, {"listings": [{"symbol": "SXR8", "market": "EU"}]})
