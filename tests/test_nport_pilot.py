"""All files and responses here are synthetic. No SEC or archive traffic."""

import gzip
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import nport_pilot as pilot


def package(ticker):
    acc, series, share = pilot.FUNDS[ticker]
    xml = f"""<edgarSubmission xmlns="urn:fixture">
    <headerData><submissionType>NPORT-P</submissionType><filerInfo>
    <cik>0001100663</cik><seriesId>{series}</seriesId><classId>{share}</classId>
    </filerInfo></headerData>
    <formData><genInfo><regCik>0001100663</regCik><seriesId>{series}</seriesId>
    <repPdDate>2026-09-30</repPdDate></genInfo>
    <invstOrSecs><invstOrSec/></invstOrSecs></formData></edgarSubmission>""".encode()
    if ticker == "IVV":
        xml = xml.ljust(514823)
    txt = f"""<SEC-DOCUMENT>
<SEC-HEADER>
<ACCEPTANCE-DATETIME>20261127134313
FILED AS OF DATE: 20261127
ACCESSION NUMBER: {acc}
CONFORMED SUBMISSION TYPE: NPORT-P
CONFORMED PERIOD OF REPORT: 20260930
CENTRAL INDEX KEY: 0001100663
<SERIES-ID>{series}
<CLASS-CONTRACT-ID>{share}
<CLASS-CONTRACT-TICKER-SYMBOL>{ticker}
</SEC-HEADER>
<DOCUMENT>
<TYPE>NPORT-P
<FILENAME>primary_doc.xml
<TEXT><XML>
""".encode() + xml + b"\n</XML></TEXT></DOCUMENT></SEC-DOCUMENT>"
    if ticker == "IVV":
        txt = txt.replace(b"<SEC-HEADER>", b"<SEC-HEADER>" + b" " * (516380 - len(txt)))
    index = f"""<h1>Form NPORT-P</h1>SEC Accession No. {acc}
    <div>Filing Date</div><div>2026-11-27</div>
    <div>Accepted</div><div>2026-11-27 13:43:13</div>
    <div>Period of Report</div><div>2026-09-30</div>
    <tr><td>primary_doc.xml</td><td>NPORT-P</td><td>{len(xml)}</td></tr>
    <tr><td>Complete submission text file</td><td>{acc}.txt</td>
    <td>&nbsp;</td><td>{len(txt):,}</td></tr> CIK 0001100663 Series {series}
    <tr><td>Class/Contract {share}</td><td>Test Fund</td><td>{ticker}</td></tr>""".encode()
    return [index, txt, xml]


@pytest.fixture
def collect(monkeypatch, tmp_path):
    monkeypatch.setattr(pilot.time, "sleep", lambda _: None)
    folder = tmp_path / "run"

    def run(bodies, status=200):
        calls = []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, cap):
                return gzip.compress(bodies[len(calls) - 1])[:cap]

            def getheader(self, name, default=None):
                return "gzip" if name == "Content-Encoding" else default

        class Connection:
            def __init__(self, host, timeout):
                assert host == "archive.sec-api.io" and timeout == 30

            def request(self, method, path, headers):
                plan = json.loads((folder / "plan.json").read_bytes())
                assert method == "GET" and headers["Authorization"] == "fake-secret"
                assert plan["requests"][len(calls)]["url"] == "https://archive.sec-api.io" + path
                calls.append(path)

            def getresponse(self):
                response = Response()
                response.status = status
                return response

            def close(self):
                pass

        monkeypatch.setattr(pilot, "HTTPSConnection", Connection)
        report = pilot.process(folder, "fake-secret")
        monkeypatch.setattr(pilot, "HTTPSConnection", lambda *a, **kw: pytest.fail("network"))
        assert pilot.process(folder) == report
        assert report["requests"] == len(calls)
        assert all(b"fake-secret" not in p.read_bytes() for p in folder.iterdir())
        return folder, report
    return run


def test_replay_and_same_length_tampering(collect):
    folder, report = collect(package("IVV") + package("IVE"))
    assert report["requests"] == 6 and all(x["verified"] for x in report["funds"].values())
    assert not report["handoff"] and report["public_by_20261206"] is None
    path = folder / "IVV-primary_doc.xml"
    path.write_bytes(path.read_bytes()[:-1] + b"\n")
    with pytest.raises(ValueError, match="changed file"):
        pilot.process(folder)


@pytest.mark.parametrize("status", [302, 403, 429])
def test_denial_stops_before_next_request(collect, status):
    folder, report = collect([b"fake-secret"], status)
    assert report["requests"] == 1 and report["funds"]["IVV"]["status"] == status
    assert [x["state"] for x in json.loads((folder / "requests.json").read_bytes())] == (
        ["failed"] + ["skipped"] * 5)


@pytest.mark.parametrize("slot,old,new", [
    (0, b"Form NPORT-P", b"Form NPORT-P/A"),
    (0, b"516,380", b"516,379"),
    (0, b"516,380", b""),
    (0, b"514823", b"514824"),
    (0, b"IVV", b"IVE"),
    (1, b"C000012040", b"C000012042"),
    (1, b"20261127134313", b"20261127134719"),
    (1, b"20260930", b"20250930"),
    (2, b"2026-09-30", b"2026-06-30"),
    (2, b"C000012040", b"C000012042"),
    (2, b"invstOrSec/", b"invstOrSec "),
    (2, b"urn:fixture", b"urn:changed"),
])
def test_conflicts_preserved_and_ive_skipped(collect, slot, old, new):
    bodies = package("IVV")
    bodies[slot] = bodies[slot].replace(old, new)
    folder, report = collect(bodies)
    assert report["requests"] == slot + 1
    assert all(not x["verified"] for x in report["funds"].values())
    assert any(p.read_bytes() == bodies[slot] for p in folder.iterdir())


@pytest.mark.parametrize("body", [b"<html>Denied</html>", b"<edgarSubmission>", b""])
def test_reject_invalid_xml(body):
    with pytest.raises((ValueError, pilot.ET.ParseError)):
        pilot.check_xml(body, "IVE", len(body), body)


@pytest.mark.parametrize("ticker", ["IVV", "IVE"])
@pytest.mark.parametrize("suffix,reason", [
    (b"", "submission byte count differs from index"),
    (b" " * len(b"</SEC-DOCUMENT>"), "missing submission closing tag"),
    (b"</SEC-DOCUMENT>extra", "submission byte count differs from index"),
])
def test_reject_incomplete_submission_before_xml(collect, ticker, suffix, reason):
    index, txt, _ = package(ticker)
    damaged = txt.removesuffix(b"</SEC-DOCUMENT>") + suffix
    prior = [] if ticker == "IVV" else package("IVV")
    folder, report = collect(prior + [index, damaged])
    assert report["requests"] == len(prior) + 2
    assert not report["funds"][ticker]["verified"]
    assert report["funds"][ticker]["reason"] == reason
    assert not (folder / f"{ticker}-primary_doc.xml").exists()


def test_ive_needs_independent_header(collect):
    index, txt, _ = package("IVE")
    folder, report = collect(package("IVV") + [index, txt.replace(b"C000012042", b"C000012040")])
    assert report["funds"]["IVE"]["reason"] == "header mismatch <CLASS-CONTRACT-ID>"
    assert report["requests"] == 5 and report["funds"]["IVV"]["verified"]
    assert not report["funds"]["IVE"]["verified"]
    assert not (folder / "IVE-primary_doc.xml").exists()
