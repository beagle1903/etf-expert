"""Synthetic source fixtures; never evidence of live issuer coverage."""
import hashlib
import json
from pathlib import Path

import pytest

from etf_expert import holdings_evidence as h

A, B, C = "US0378331005", "US5949181045", "US02079K3059"


def meta(**kw):
    return dict(observation_date="2026-12-10", scope="full", weight_unit="percent",
                weight_basis="NAV", taxonomy="GICS", taxonomy_version="2023", **kw)


def normalized(items, **changes):
    metadata = meta()
    metadata.update(changes)
    return h.normalize([dict(ISIN=k, Weight=str(v), Type="EQUITY", Sector="Technology")
                        for k, v in items], metadata)


def cohort():
    return dict(comparison_date="2026-12-11", max_age_days=31, funds=["A", "B", "C"],
                requests=[dict(id="a", fund="A", url="https://issuer.example/a", adapter="dated-csv")])


def csv_raw():
    return ("Observation Date,2026-12-10\nScope,full\nWeight Unit,percent\nWeight Basis,NAV\n"
            "Sector Taxonomy,GICS\nTaxonomy Version,2023\n"
            f"ISIN,Type,Weight,Sector\n{A},EQUITY,100,Technology\n").encode()


def cache(root, raw=None, request=None, error=None, status=200):
    c = cohort()
    request = request or c["requests"][0]
    c["requests"] = [request]
    (root / "cohort.json").write_text(h.dump(c))
    raw = csv_raw() if raw is None else raw
    (root / "a.raw").write_bytes(raw)
    record = dict(request=request, error=error, status=status, bytes=len(raw),
                  sha256=hashlib.sha256(raw).hexdigest(), started="2026-12-11T10:00:00+00:00",
                  finished="2026-12-11T10:00:01+00:00")
    (root / "a.json").write_text(h.dump(record))
    return c


def test_overlap_exact_partial_and_bounds():
    a = normalized([(A, 20), (A, 40), (B, 40)])
    b = normalized([(A, 50), (C, 50)])
    assert a["duplicate_rows"] == [dict(identity=A, row=2)]
    assert h.pair(a, b)["exact_pct"] == 50
    assert h.pair(a, normalized([(C, 100)]))["exact_pct"] == 0
    partial = normalized([(A, 60), ("UNMATCHED", 20)], scope="top-ten")
    p = h.pair(a, partial)
    assert p["lower_pct"] == 60 and p["upper_pct"] == 100 and p["exact_pct"] is None
    assert partial["unexplained_residual_pct"] == 20
    assert partial["unresolved_or_nonsecurity_weight_pct"] == 20
    assert h.pair(None, b)["lower_pct"] is None
    shifted = normalized([(A, 100)], observation_date="2026-12-09")
    assert "dates differ" in h.pair(a, shifted)["reason"]
    assert h.pair(a, normalized([(A, 101)]))["upper_pct"] is None


def test_weights_and_retained_instruments():
    a = normalized([(A, ".6"), (B, ".4")], weight_unit="fraction")
    assert a["resolved_weight_pct"] == 100
    for bad in ("NaN", "Infinity", "-1", "101", "-", None):
        assert not normalized([(A, bad)])["bounds_usable"]
    assert not normalized([(A, 100)], weight_unit="bps")["bounds_usable"]
    assert not normalized([(A, 100)], weight_basis="assets")["bounds_usable"]
    rows = [dict(ISIN=A, Weight="70", Type="EQUITY", Sector="Technology")]
    rows += [dict(ISIN="", Weight="10", Type=k, Sector="-") for k in ("CASH", "FUTURE", "FUND")]
    result = h.normalize(rows, meta())
    assert result["disclosed_weight_pct"] == 100
    assert result["resolved_weight_pct"] == 70
    assert result["sectors"]["unknown_weight_pct"] == 30
    assert len(result["rows"]) == 4
    assert not h.normalize([], meta())["bounds_usable"]
    missing = normalized([(A, "-")])
    assert missing["disclosed_weight_pct"] is None
    assert missing["unexplained_residual_pct"] is None


def test_sector_taxonomy_and_dates():
    a = normalized([(A, 100)])
    assert h.sector_comparison(a, a)["status"] == "comparable"
    for changes in ({"taxonomy": None}, {"taxonomy_version": None}, {"taxonomy": "ICB"},
                    {"taxonomy_version": "2025"}):
        assert h.sector_comparison(a, normalized([(A, 100)], **changes))["status"] == "incompatible"
    assert h.sector_comparison(None, a)["status"] == "unknown"
    assert h.sector_comparison(a, normalized([(A, 100)], observation_date="2026-12-09"))["status"] == "unknown"


def test_parse_formats_and_failures():
    r = cohort()["requests"][0]
    assert h.parse(csv_raw(), r)["status"] == "complete"
    ish = dict(adapter="ishares-csv", title="iShares Example ETF")
    raw = (b'iShares Example ETF\nFund Holdings as of,"Dec 10, 2026"\nMarket Weight Basis,% of NAV\n'
           b'Ticker,Type,ISIN,Market Weight\nA,EQUITY,US0378331005,100\n\nThe content contained herein\n')
    assert h.parse(raw, ish)["bounds_usable"]
    modern = raw.replace(b'Ticker,Type,ISIN,Market Weight', b'Ticker,Asset Class,ISIN,Weight (%)').replace(b'A,EQUITY,', b'A,Equity,')
    assert h.parse(modern, ish)["resolved_weight_pct"] == 100
    for extra in (b'Weight Unit,fraction\n', b'Weight Basis,assets\n'):
        with pytest.raises(ValueError, match='conflicting issuer'):
            h.parse(raw.replace(b'Ticker,', extra + b'Ticker,'), ish)
    assert not h.parse(raw.replace(b'Market Weight Basis,% of NAV\n', b''), ish)["bounds_usable"]
    assert h.parse(raw.replace(b'\n\nThe content contained herein\n', b'\n'), ish)["status"] == "partial"
    for content, req in [(b'<html>', r), (b'no data', r), (raw, dict(ish, title="other")),
                         (raw.replace(b'Fund Holdings as of', b'Collected'), ish),
                         (csv_raw().replace(b'Scope,full', b'Scope,full\nScope,partial'), r),
                         (csv_raw().replace(b'ISIN,Type,Weight,Sector', b'ISIN,ISIN,Weight,Sector'), r),
                         (csv_raw(), dict(adapter="unsupported"))]:
        with pytest.raises((ValueError, StopIteration)):
            h.parse(content, req)


def test_replay_cache_integrity_missing_dates_and_conflicts(tmp_path):
    c = cache(tmp_path)
    r = c["requests"][0]
    report = h.report(tmp_path)
    assert report["request_coverage"]["complete"] == 1
    assert list(report["funds"]) == ["A", "B", "C"]
    assert len(report["pairs"]) == 3
    assert all(p["holdings"]["exact_pct"] is None for p in report["pairs"].values())
    for stamp in ("2026-12-12", "2026-10-01"):
        cache(tmp_path, csv_raw().replace(b'2026-12-10', stamp.encode()))
        assert not h.replay_request(tmp_path, r, c)["bounds_usable"]
    cache(tmp_path)
    record = json.loads((tmp_path / 'a.json').read_text())
    record['started'] = record['finished'] = '2026-12-09T00:00:00+00:00'
    (tmp_path / 'a.json').write_text(h.dump(record))
    assert 'observation after collection' in h.replay_request(tmp_path, r, c)['date_errors']
    cache(tmp_path, request=dict(r, requested_date="2026-12-09"))
    requested = dict(r, requested_date="2026-12-09")
    assert h.replay_request(tmp_path, requested, c)["date_errors"]
    cache(tmp_path)
    (tmp_path / 'a.raw').write_bytes(b'changed')
    assert "digest" in h.replay_request(tmp_path, r, c)["errors"][0]
    cache(tmp_path, error="HTTP failure", status=404)
    assert h.replay_request(tmp_path, r, c)["status"] == "unsupported"
    cache(tmp_path)
    assert "request mismatch" in h.replay_request(tmp_path, dict(r, url="https://other"), c)["errors"][0]
    (tmp_path / 'a.json').unlink()
    assert h.report(tmp_path)["request_coverage"]["unsupported"] == 1
    cache(tmp_path)
    c["requests"].append(dict(r, id="b"))
    record = json.loads((tmp_path / 'a.json').read_text())
    record["request"]["id"] = "b"
    (tmp_path / 'b.json').write_text(h.dump(record))
    (tmp_path / 'b.raw').write_bytes(csv_raw())
    (tmp_path / 'cohort.json').write_text(h.dump(c))
    assert h.report(tmp_path)["funds"]["A"]["status"] == "conflicting"


def test_committed_offline_example():
    result = h.report(Path(__file__).parent / 'fixtures' / 'holdings-evidence')
    exact = result['pairs']['SYNTH_A/SYNTH_B']['holdings']
    assert exact['exact_pct'] == 50
    partial = result['pairs']['SYNTH_A/SYNTH_PARTIAL']
    assert partial['holdings']['lower_pct'] == 60
    assert partial['holdings']['upper_pct'] == 100
    assert partial['holdings']['exact_pct'] is None
    assert partial['sectors']['status'] == 'incompatible'


@pytest.mark.parametrize('change', [dict(max_age_days=-1), dict(funds=['A','A']), dict(requests=[]),
                                     dict(requests=[dict(id='../a', fund='A', url='https://x', adapter='x')]),
                                     dict(requests=[dict(id='a', fund='Z', url='https://x', adapter='x')]),
                                     dict(requests=[dict(id='a', fund='A', url='https://x', adapter='ishares-csv')])])
def test_invalid_cohort(tmp_path, change):
    c = cohort()
    c.update(change)
    p = tmp_path / 'cohort.json'
    p.write_text(h.dump(c))
    with pytest.raises(ValueError):
        h.load_cohort(p)


@pytest.mark.parametrize('rid', ['cohort', 'COHORT', 'holdings-report', 'Holdings-Report'])
def test_metadata_request_ids_rejected_before_collection(tmp_path, monkeypatch, rid):
    c = cohort()
    c['requests'][0]['id'] = rid
    source = tmp_path / 'input.json'
    source.write_text(h.dump(c))
    original = source.read_bytes()
    root = tmp_path / 'run'
    def unexpected_request(*args, **kwargs):
        pytest.fail('invalid cohort must not make network requests')
    monkeypatch.setattr(h, 'urlopen', unexpected_request)
    with pytest.raises(ValueError, match='request id'):
        h.collect(source, root)
    assert not root.exists()
    assert source.read_bytes() == original


def test_case_colliding_request_ids(tmp_path):
    c = cohort()
    c['requests'].append(dict(c['requests'][0], id='A', fund='B'))
    source = tmp_path / 'input.json'
    source.write_text(h.dump(c))
    with pytest.raises(ValueError, match='request id'):
        h.load_cohort(source)


@pytest.mark.parametrize('weight,status', [('-', 'partial'), ('10', 'conflicting')])
def test_dated_csv_retains_holdings_after_blank_lines(tmp_path, weight, status):
    raw = csv_raw() + f'\n\n{B},EQUITY,{weight},Technology\n'.encode()
    cache(tmp_path, raw)
    r = h.report(tmp_path)['requests'][0]
    assert len(r['rows']) == 2
    assert r['rows'][1]['raw']['Weight'] == weight
    assert r['status'] == status
    assert not r['bounds_usable']
    assert r['invalid_weight_rows'] == (1 if weight == '-' else 0)
    assert h.pair(r, r)['exact_pct'] is None


def test_collect_and_cli(tmp_path, monkeypatch):
    class Response:
        status, url, headers = 200, 'https://issuer.example/final', {'Content-Type': 'text/csv'}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit): return csv_raw()
    c = tmp_path / 'input.json'
    c.write_text(h.dump(cohort()))
    monkeypatch.setattr(h, 'urlopen', lambda *a, **kw: Response())
    root = tmp_path / 'run'
    assert h.main(['collect', str(c), str(root)]) == 0
    assert h.main(['replay', str(root)]) == 0
    first = (root / 'holdings-report.json').read_bytes()
    h.main(['replay', str(root)])
    assert (root / 'holdings-report.json').read_bytes() == first
    with pytest.raises(FileExistsError):
        h.collect(c, root)
    Response.status = 403
    cc = cohort()
    cc['requests'].append(dict(cc['requests'][0], id='b', fund='B'))
    c.write_text(h.dump(cc))
    h.collect(c, tmp_path / 'blocked')
    result = h.report(tmp_path / 'blocked')
    assert 'not attempted' in result['requests'][1]['collection']['error']
    def fail(*a, **kw): raise OSError('transport')
    monkeypatch.setattr(h, 'urlopen', fail)
    h.collect(c, tmp_path / 'failed')
    assert h.report(tmp_path / 'failed')['request_coverage']['unsupported'] == 2
