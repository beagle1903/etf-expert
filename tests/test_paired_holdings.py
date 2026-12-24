"""Synthetic checks for the paired audit and conservative two-batch replay."""

import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from etf_expert import holdings_evidence as h, paired_holdings as paired
from etf_expert.diversification import holdings_inputs, sector_input
from etf_expert.expand import digest

CODE = "US0378331005"


def test_same_label_and_weight_do_not_establish_same_balance():
    row = dict(kind="EQUITY", weight_pct=Decimal("1.00"), row=1,
               raw={"Currency": "USD", "Market Value": "101.00", "Quantity": "10",
                    "Sector": "Example", "Asset Class": "Equity"})
    filing = dict(rows=[dict(kind="equity", identity=CODE, row=1, reconciled=True, errors=[],
                             weight_pct="1.00", raw={"valUSD": "100"})])
    result = paired.compare_rows(filing, [row], [CODE])
    matches = result["matches"]
    xml = f"""<root><invstOrSec><units>NS</units><balance>9</balance>
              <identifiers><isin value="{CODE}"/></identifiers></invstOrSec></root>"""
    paired.check_quantities(xml, [row], matches)
    assert matches[CODE]["share_difference"] == matches[CODE]["usd_difference"] == 1
    with pytest.raises(ValueError, match="filing row"):
        paired.check_quantities(xml.replace("NS", "PA"), [row], matches)
    assert paired.compare_labels(matches, matches) == dict(shared=1, missing=[], conflicts=[])
    assert paired.compare_labels(matches, {CODE: dict(label=None)})["missing"] == [CODE]
    assert paired.compare_labels(matches, {CODE: dict(label="Other")})["conflicts"] == [CODE]
    duplicate = paired.compare_rows(filing, [row, dict(row, row=2)], [CODE, CODE])
    assert duplicate["duplicates"] == [CODE] and duplicate["unmatched_issuer"][CODE] == [1, 2]
    assert not duplicate["matches"] and duplicate["unmatched_filing"] == [1]
    assert not paired.compare_rows(filing, [row], ["bad"])["matches"]
    with pytest.raises(ValueError):
        paired.compare_rows(filing, [row], [])


def test_unpinned_run_stops_before_reading_sources(tmp_path):
    (tmp_path / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed manifest"):
        paired.replay(tmp_path)


def cohort(path, count, requests):
    funds = [f"X{i}" for i in range(count)]
    items = [dict(id=f"r{i}", fund=funds[i % count], adapter="dated-csv",
                  requested_date=paired.PERIOD, url=f"https://example.org/{i}") for i in range(requests)]
    path.write_text(json.dumps(dict(funds=funds, requests=items, comparison_date="2026-12-06",
                                    max_age_days=180)), encoding="utf-8")
    return items


def test_cache_limits_and_duplicate_ids(tmp_path):
    path = tmp_path / "cohort.json"
    cohort(path, 20, 40)
    h.load_cohort(path)
    for funds, requests in [(21, 21), (20, 41)]:
        cohort(path, funds, requests)
        with pytest.raises(ValueError):
            h.load_cohort(path)
    cohort(path, 1, 2)
    path.write_text(path.read_text().replace('"r1"', '"R0"'), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        h.load_cohort(path)


@pytest.mark.parametrize("second", ["2026-09-30", "2026-11-30", "2026-01-01"])
def test_multiple_parsed_sources_do_not_promote_one_good_row(tmp_path, second):
    filters = SimpleNamespace(as_of=date(2026, 12, 6), max_age_days=180)
    requests = cohort(tmp_path / "cohort.json", 1, 2)
    for req, stamp in zip(requests, [paired.PERIOD, second], strict=True):
        body = (f"Observation Date,{stamp}\nScope,full\nWeight Unit,percent\nWeight Basis,NAV\n"
                f"ISIN,Type,Weight,Sector\n{CODE},EQUITY,100,Example\n").encode()
        raw = tmp_path / (req["id"] + ".raw")
        raw.write_bytes(body)
        record = dict(request=req, status=200, error=None, bytes=len(body), sha256=digest(body),
                      started="2026-12-24T10:00:00Z", finished="2026-12-24T10:00:01Z")
        raw.with_suffix(".json").write_text(json.dumps(record), encoding="utf-8")
    report = h.report(tmp_path)
    assert report["requests"][0]["bounds_usable"]
    assert sector_input(report["requests"][0], None)[0] is None
    assert bool(report["requests"][1]["date_errors"]) == (second != paired.PERIOD)
    assert report["funds"]["X0"]["status"] == "conflicting"
    usable, details = holdings_inputs(tmp_path, filters)
    assert not usable and len(details["funds"]["X0"]["requests"]) == 2
