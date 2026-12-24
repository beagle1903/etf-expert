"""Synthetic accounting checks. No issuer or filing downloads."""

from decimal import Decimal as D
from fractions import Fraction

import pytest

from etf_expert import ive_reconciliation as ive


def test_lattice_fit_retains_unchanged_exception_and_does_not_identify_a_flow():
    pairs = {"one": (1000, 1010), "two": (500, 505), "three": (1000, 1000)}
    result = ive.quantity_test(pairs, 10000, 100)
    assert result["step"] == 5
    assert result["changed"] == result["positive"] == 2
    assert result["exceptions"] == ["three"]
    assert result["rows"]["three"]["expected"] == 10
    assert result["changed_lower"] == Fraction(75)
    assert result["changed_upper"] == Fraction(125)
    assert ive.quantity_test(pairs, 10000, 101)["exceptions"] == ["three"]


def test_incompatible_quantities_and_signed_differences_are_visible():
    result = ive.quantity_test({"a": (500, 505), "b": (500, 495)}, 1000, 10)
    assert result["positive"] == 1 and result["changed"] == 2
    assert result["changed_lower"] > result["changed_upper"]
    assert result["exceptions"] == ["b"]


@pytest.mark.parametrize("pairs", [{}, {"a": (2, 2)}, {"a": (0, 10)}, {"a": (1, D("1.1"))}])
def test_unsupported_quantity_basis(pairs):
    with pytest.raises(ValueError):
        ive.quantity_test(pairs, 1000, 10)


def test_contract_mark_is_separate_from_unrealized_and_contract_count():
    result = ive.russell_test(2, D("1002.50"), D("-2.50"), 3, 10, 1500)
    assert result["marked"] == 1000
    assert result["difference"] == 0
    assert result["additional_contracts"] == 1
    assert result["exposure_difference"] == 500
    assert ive.russell_test(2, 1002, -3, 3, 10, 1500)["difference"] == -1
    with pytest.raises(ValueError):
        ive.russell_test(2, 1002, -2, 3, 10, 1499)
    with pytest.raises(ValueError):
        ive.russell_test(D("2.5"), 1002, -2, 3, 10, 1500)


def test_share_basis_must_match_the_export_header():
    ive.check_shares(b'Shares Outstanding,"1,000.00"\nTicker,Name\n', 1000)
    with pytest.raises(ValueError, match="mismatch"):
        ive.check_shares(b'Shares Outstanding,1001\n', 1000)
    with pytest.raises(ValueError, match="missing"):
        ive.check_shares(b'Ticker,Name\nShares Outstanding,1000\n', 1000)


def test_display_precision_cannot_verify_denominator_or_missing_bucket():
    values = {"A": D("500")}
    printed = {"A": D("10"), "B": D("2")}
    first = ive.sector_check(values, D("5000"), printed)
    second = ive.sector_check(values, D("5001"), printed)
    assert first == second
    assert first["B"]["calculated"] is None
    with pytest.raises(ValueError):
        ive.sector_check(values, D("5000"), {"Other": 90})


def test_wrong_manifest_stops_replay_before_interpreting_a_filing(tmp_path):
    (tmp_path / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed manifest"):
        ive.replay(tmp_path)


def test_fact_sheet_keeps_other_separate(tmp_path):
    folder = tmp_path / "pool/equity25-20261213-070757"
    folder.mkdir(parents=True)
    path = folder / "IVE-14a281644b114ab9bb63b00911848b99.txt"
    text = ("September 30, 2026\n464287408\nShares Outstanding : 1,000\n"
            "Net Assets of Fund (M) : $1,001.00\nTOP SECTORS (%)\n"
            + "".join(f"{letter} 9.00\n" for letter in "ABCDEFGHIJ")
            + "Other 10.00\nAllocations are subject")
    path.write_text(text, encoding="utf-8")
    facts = ive.read_facts(tmp_path)
    assert facts["outstanding"] == 1000 and facts["millions"] == 1001
    assert facts["other"] == 10 and "Other" not in facts["named"]
    path.write_text(text.replace("September", "August"), encoding="utf-8")
    with pytest.raises(ValueError):
        ive.read_facts(tmp_path)
