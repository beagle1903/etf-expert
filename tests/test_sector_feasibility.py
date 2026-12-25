"""Synthetic checks only. No live files, dates or classification rights inferred."""

from decimal import Decimal

import pytest

from etf_expert import sector_feasibility as audit


def test_multiple_classes_and_missing_identifier_keep_their_own_weights():
    body = ""
    matches = {}
    for index, (code, lei) in enumerate([("A", "A" * 18 + "26"), ("B", "A" * 18 + "26"), ("C", "N/A")], 1):
        body += f"""<invstOrSec><assetCat>EC</assetCat><issuerCat>CORP</issuerCat>
                   <identifiers><isin value="{code}"/></identifiers>
                   <lei>{lei}</lei><pctVal>{index}.01</pctVal></invstOrSec>"""
        matches[code] = dict(filing_row=index, filed_weight=f"{index}.01")
    xml = f"<root>{body}<invstOrSec><assetCat>DE</assetCat></invstOrSec></root>"
    result = audit.audit_fund(xml, matches, [{"row": 4}])
    assert result["by_status"]["checksum_ok"] == dict(rows=2, nav_pct=Decimal("3.02"))
    assert result["by_status"]["missing"] == dict(rows=1, nav_pct=Decimal("3.01"))
    assert result["distinct_valid_strings"] == 1
    assert result["verified_sector_rows"] == result["classified_nav_pct"] == 0
    assert result["unresolved"] == 3 and result["unclassified_direct_nav_pct"] == Decimal("6.03")
    assert result["sector_lower"] is result["sector_upper"] is None
    assert result["sector_test"] == "unknown" and not result["nav_supported"]
    with pytest.raises(ValueError, match="population"):
        audit.audit_fund(xml, matches, [])
    with pytest.raises(ValueError, match="unmatched"):
        audit.audit_fund(xml.replace('value="B"', 'value="A"'), matches, [{"row": 4}])
    with pytest.raises(ValueError, match="weight"):
        audit.audit_fund(xml.replace("1.01", "1.02"), matches, [{"row": 4}])


def test_no_imputation_from_other_fund_or_issuer():
    def fund(**codes):
        return dict(rows={k: dict(lei=v, status=audit.lei_status(v)) for k, v in codes.items()})

    x, y = "A" * 18 + "26", "B" * 18 + "77"
    left = fund(a=x, b=x, c=y, d=None, e="N/A", f="bad", g="A" * 18 + "00", h=x)
    right = fund(a=x, c=x, d=y, e=None, f=x, i=None)
    result = audit.compare(dict(one=left, two=right), "h")
    assert result["groups"] == dict(shared_agreement=["a"], single_fund=["b"], conflict=["c"],
                                    partial=["d"], missing_all=["e", "i"], invalid=["f", "g"],
                                    disputed_right=["h"])
    assert result["distinct_isins"] == result["unresolved"] == 9
    assert left["rows"]["d"]["lei"] is None
    assert result["multiple_isins"][x] == ["a", "b", "c", "f", "h"]


def test_refuse_modified_review_before_opening_holdings(tmp_path, monkeypatch):
    path = tmp_path / "manifest.json"
    path.write_bytes(b'{"1.html":"wrong"}')
    with pytest.raises(ValueError, match="changed manifest"):
        audit.replay(tmp_path, tmp_path)
    monkeypatch.setattr(audit, "SOURCES", audit.digest(path.read_bytes()))
    (tmp_path / "1.html").write_bytes(b"substitution")
    with pytest.raises(ValueError, match="changed source"):
        audit.replay(tmp_path, tmp_path)
