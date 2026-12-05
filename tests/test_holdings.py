from etf_expert.holdings import DATE, FUNDS, assess, overlap, parse, report

A, B, C = "US0378331005", "US5949181045", "US02079K3059"


def sample(*items, date=DATE, full=True):
    return assess([{"ISIN": code, "Type": "EQUITY", "Asset Class": "Equity",
                    "Market Weight": str(weight)} for code, weight in items], date, full,
                  weight_bases=["% of NAV"])


def test_duplicate_aggregation_and_disjoint():
    a = sample((A, 20), (A, 40), (B, 40))
    assert a["duplicate_rows"] == 1
    assert overlap(a, sample((A, 50), (C, 50))) == 50
    assert overlap(a, sample((C, 100))) == 0


def test_blocked_pairs():
    a = sample((A, 100))
    for b in (sample(("", 100)), sample((A, 80)), sample((A, 100), full=False),
              sample((A, 100), date="20261203"), sample((A, "-")),
              sample((A, 100), ("US0378331006", 0))):
        assert overlap(a, b) is None
    assert sample((A, 80))["disclosed"] == 80


def test_export_and_cash():
    raw = b'iShares Core S&P 500 ETF\nFund Holdings as of,"Nov 30, 2026"\n'
    raw += b'Ticker,Type,Asset Class,ISIN,Market Weight\nA,EQUITY,Equity,US0378331005,99.7\n'
    raw += b'USD,CASH,Cash,,0.3\n\nThe content contained herein\n'
    basis = b"Market Weight Basis,% of NAV\n"
    for declaration in (b"", b"Market Weight Basis,% of assets\n",
                        basis + b"Market Weight Basis,% of assets\n"):
        excluded = parse(raw.replace(b"Ticker,", declaration + b"Ticker,"), "IVV", True)
        assert excluded["errors"] == ["unverified Market Weight NAV percentage basis"]
        assert excluded["disclosed"] == 100
        assert overlap(excluded, excluded) is None
    raw = raw.replace(b"Ticker,", basis + b"Ticker,")
    a = parse(raw, "IVV", True)
    assert str(overlap(a, a)) == "99.7"
    assert parse(raw.replace(b"CASH,Cash", b"INDEX,Futures"), "IVV", True)["errors"]
    assert parse(raw, "IVV", False)["errors"]
    assert parse(b"<html>", "IVV", True)["errors"]


def test_missing_files_keep_denominator(tmp_path):
    result = report(tmp_path)
    assert list(result["funds"]) == list(result["diagnostic"]) == list(FUNDS)
    assert list(result["overlap_pct"].values()) == [None] * 3
