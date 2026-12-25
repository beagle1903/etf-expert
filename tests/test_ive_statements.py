"""Offline synthetic checks for the September IVE statement diagnostic."""

from decimal import Decimal as D

import pytest

from etf_expert import ive_statements as statements


def test_numeric_comparison_keeps_rounding_signs_and_missing_exceptions():
    result = statements.schedule_check([(10, 3), (20, 6), (30, 8)],
                                       [(20, D("5.49")), (10, D("2.50")), (30, D("8.71"))],
                                       [30, 40])
    assert result["total"] == 17
    assert result["printed_minus_rounded"] == {0: 1, 1: 1, -1: 1}
    assert result["max_absolute_gap"] == D("0.71")
    assert result["unchanged_quantities_present"] == [30]


@pytest.mark.parametrize("quantities", [[], [10], [10, 10], [10, 30]])
def test_missing_duplicate_or_different_quantities_fail(quantities):
    rows = [(q, D(1)) for q in quantities]
    with pytest.raises(ValueError, match="quantities"):
        statements.schedule_check(rows, rows if quantities == [10, 10] else [(10, D(1)), (20, D(1))], [])


def test_share_value_and_receivable_are_distinct_diagnostics():
    result = statements.bridge(D(1000), 100, D("1020.25"), 102, D("18.94"), D(1))
    assert result["share_change"] == 2 and result["at_filed_price"] == 20
    assert result["beyond_share_change"] == D("0.25")
    assert result["after_matched_change"] == D("1.06")
    assert result["after_matched_and_receivable"] == D("0.31")
    with pytest.raises(ValueError, match="basis"):
        statements.bridge(D(1), 0, D(1), 10, 1, 1)


def test_four_fund_layout_keeps_margin_and_lending_separate():
    header = "S&P 500 Growth\nETF\niShares\nS&P 500 Value ETF\niShares\nS&P Small-Cap\n"
    rows = [
        ("Investments, at value — unaffiliated", "1,000"), ("Investments, at value — affiliated", 100),
        ("Cash", 2), ("Collateral — OTC", "—"), ("Futures contracts", 8), ("Securities lending income", 1),
        ("Capital shares sold", 6), ("Dividends — unaffiliated", 3), ("Dividends — affiliated", "—"),
        ("Total assets", 1120), ("Collateral on securities loaned", 100), ("Swaps", "—"),
        ("Capital shares redeemed", "—"), ("Investment advisory fees", 5), ("Variation margin", 15),
        ("Unrealized depreciation", "—"), ("Total liabilities", 120), ("NET ASSETS", 1000),
        ("NET ASSETS", 1000), ("Shares outstanding", 100), ("Net asset value", "10.00"),
        ("(b) Securities loaned", 95)]
    text = header + "".join(f"{label} .... $ 2 $ 3 $ {value} $ 4\n" for label, value in rows)
    result = statements.balance_column(text)
    assert result["nav"] == 1000
    assert result["assets"]["Futures contracts"] == 8
    assert result["liabilities"]["Variation margin"] == 15
    assert result["securities_on_loan"] == 95
    for broken in (text.replace("Growth", "Value"), text.replace("1120", "1110"),
                   text.replace("15 $ 4", "15"), text.replace("10.00", "9.99")):
        with pytest.raises(ValueError):
            statements.balance_column(broken)


def test_unpinned_manifest_fails_before_prior_replay(tmp_path):
    (tmp_path / "manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="changed manifest"):
        statements.replay(tmp_path)


def test_filing_categories_remain_separate_from_issuer_label(tmp_path):
    code = "US436CVR0216"
    row = (f'<invstOrSec><identifiers><isin value="{code}"/></identifiers>'
           '<lei>N/A</lei><title>Test CVR</title>{}</invstOrSec>')
    (tmp_path / "ive.raw").write_text("<root>" + row.format("<assetCat>EC</assetCat>") + "</root>")
    ivv = row.format('<assetConditional assetCat="OTHER" desc="Right"/>')
    (tmp_path / "ivv.raw").write_text("<root>" + ivv + "</root>")
    result = statements.filing_check(tmp_path, {code: {"label": "Example"}})
    assert result["ive_category"] == "EC" and result["ivv_category"]["desc"] == "Right"
    assert result["export_label"] == "Example"
    assert result["lei_shaped"] == 0 and result["unavailable"] == 1
    with pytest.raises(ValueError, match="population"):
        statements.filing_check(tmp_path, {})
