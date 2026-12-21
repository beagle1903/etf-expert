"""Acquire two September 2026 N-PORT originals for #83. No portfolio writes."""

import argparse
from datetime import UTC, datetime
import getpass
import gzip
import hashlib
from html import unescape
from http.client import HTTPSConnection, HTTPException
import io
import json
import os
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET
import zlib


HOST = "archive.sec-api.io"
CIK = "0001100663"
PERIOD = "2026-09-30"
FUNDS = {
    "IVV": ("0002071691-26-029094", "S000004310", "C000012040"),
    "IVE": ("0000940400-26-047639", "S000004312", "C000012042"),
}
LIMIT = 4_000_000
TIMEOUT = 30
RUNS = Path("data/runs")


def now():
    return datetime.now(UTC).isoformat()


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def plan():
    requests = []
    for ticker, (acc, series, share) in FUNDS.items():
        folder = f"/{int(CIK)}/{acc.replace('-', '')}/"
        for name in (acc + "-index.htm", acc + ".txt", "primary_doc.xml"):
            requests.append(dict(ticker=ticker, series=series, share=share,
                                 accession=acc, file=f"{ticker}-{name}",
                                 source="https://www.sec.gov/Archives/edgar/data" + folder + name,
                                 url="https://" + HOST + folder + name))
    return dict(period=PERIOD, cik=CIK, form="NPORT-P", ivv_xml_bytes=514823,
                ivv_submission_bytes=516380,
                requests=requests, max_gets=6, timeout_seconds=TIMEOUT,
                max_bytes_per_body=LIMIT, max_total_bytes=6 * LIMIT,
                spacing_seconds=2, redirects=0, retries=0,
                change="Keyed original file archive. No direct SEC requests.",
                terms="https://sec-api.io/policies/terms-of-service",
                pricing="https://sec-api.io/pricing",
                scope="Personal research, free trial only. Keep all responses local.",
                stop="First HTTP, transport, budget, format or verification failure.")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_index(raw, ticker):
    acc, series, share = FUNDS[ticker]
    html = raw.decode("utf-8", errors="replace")
    text = " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())
    require(re.findall(r"SEC Accession No\.\s*([\d-]+)", text) == [acc], "index accession")
    require(re.findall(r"Period of Report\s*([\d-]+)", text) == [PERIOD], "index period")
    require(re.search(r"\bForm NPORT-P\b(?!/)", text), "index form")
    require(re.search(rf"\bCIK\s+{CIK}\b", text), "index CIK")
    require(re.findall(r"\bSeries\s+(S\d+)", text) == [series], "index series")
    require(re.findall(r"\bClass/Contract\s+(C\d+)", text) == [share], "index class")
    rows = [" ".join(unescape(re.sub(r"<[^>]+>", " ", row)).split())
            for row in re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", html, flags=re.I | re.S)]
    require(any(re.search(rf"\b{share}\b.*\b{ticker}$", row) for row in rows),
            "index ticker")

    def listed_size(pattern):
        matches = [m.group(1) for row in rows
                   if (m := re.search(pattern + r"\s+(\d+|\d{1,3}(?:,\d{3})+)$", row))]
        require(len(matches) == 1, "missing or ambiguous index size")
        size = int(matches[0].replace(",", ""))
        require(0 < size < LIMIT, "index length outside budget")
        return size

    size = listed_size(r"\bprimary_doc\.xml\s+NPORT-P")
    submission_size = listed_size(rf"\bComplete submission text file\s+{re.escape(acc)}\.txt")
    if ticker == "IVV":
        require(size == 514823 and submission_size == 516380, "IVV index length conflict")
    filed = re.findall(r"Filing Date\s+([\d-]+)", text)
    accepted = re.findall(r"Accepted\s+([\d-]+ [\d:]+)", text)
    require(len(filed) == len(accepted) == 1, "missing or ambiguous index dates")
    datetime.strptime(filed[0], "%Y-%m-%d")
    datetime.strptime(accepted[0], "%Y-%m-%d %H:%M:%S")
    return dict(index_xml_bytes=size, index_submission_bytes=submission_size,
                filed=filed[0], accepted=accepted[0])


def check_submission(raw, ticker, index):
    acc, series, share = FUNDS[ticker]
    require(len(raw) == index["index_submission_bytes"], "submission byte count differs from index")
    require(raw.rstrip().endswith(b"</SEC-DOCUMENT>"), "missing submission closing tag")
    head, end, documents = raw.partition(b"</SEC-HEADER>")
    require(end and b"<SEC-HEADER>" in head, "missing SEC header")
    fields = {
        "ACCESSION NUMBER:": acc, "CONFORMED SUBMISSION TYPE:": "NPORT-P",
        "CENTRAL INDEX KEY:": CIK, "CONFORMED PERIOD OF REPORT:": PERIOD.replace("-", ""),
        "FILED AS OF DATE:": index["filed"].replace("-", ""),
        "<ACCEPTANCE-DATETIME>": re.sub(r"\D", "", index["accepted"]),
        "<SERIES-ID>": series, "<CLASS-CONTRACT-ID>": share,
        "<CLASS-CONTRACT-TICKER-SYMBOL>": ticker,
    }
    header = head.decode("utf-8", errors="replace")
    for label, expected in fields.items():
        values = re.findall(r"(?m)^\s*" + re.escape(label) + r"[ \t]*(\S+)", header)
        require(values == [expected], "header mismatch " + label)
    matches = []
    for doc in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>", documents, re.S):
        if re.search(rb"(?m)^<TYPE>NPORT-P\s*$", doc) and re.search(
                rb"(?m)^<FILENAME>primary_doc\.xml\s*$", doc):
            matches.extend(re.findall(rb"<XML>(.*?)</XML>", doc, re.S))
    require(len(matches) == 1, "missing or ambiguous embedded XML")
    return matches[0]


def check_xml(raw, ticker, size, embedded):
    require(len(raw) == size, "XML byte count differs from index")
    require(b"<!DOCTYPE" not in raw.upper(), "unexpected XML doctype")
    tree = ET.fromstring(raw)
    require(tree.tag.rsplit("}", 1)[-1] == "edgarSubmission", "XML root")
    _, series, share = FUNDS[ticker]
    for section, field, expected in (
        ("headerData", "submissionType", "NPORT-P"), ("headerData", "cik", CIK),
        ("headerData", "seriesId", series), ("headerData", "classId", share),
        ("formData/{*}genInfo", "regCik", CIK), ("formData/{*}genInfo", "seriesId", series),
        ("formData/{*}genInfo", "repPdDate", PERIOD),
    ):
        nodes = tree.findall(f"./{{*}}{section}//{{*}}{field}")
        require([n.text for n in nodes] == [expected], "XML mismatch " + field)
    require(tree.find("./{*}formData/{*}invstOrSecs/{*}invstOrSec") is not None,
            "missing investment records")
    require(raw.strip() == embedded.strip(), "XML disagrees with submission")


def validate(files, ticker):
    index = check_index(files[0], ticker)
    if len(files) >= 2:
        embedded = check_submission(files[1], ticker, index)
        if len(files) == 3:
            check_xml(files[2], ticker, index["index_xml_bytes"], embedded)
    return index


def download(url, key, record):
    """Never log request headers, exception messages or provider error pages."""
    conn = HTTPSConnection(HOST, timeout=TIMEOUT)
    try:
        path = url.removeprefix("https://" + HOST)
        conn.request("GET", path, headers={"Authorization": key, "Accept-Encoding": "identity"})
        with conn.getresponse() as response:
            record["status"] = response.status
            body = response.read(LIMIT)
            record["received"] = len(body)
            require(response.status == 200, f"HTTP {response.status}")
            require(len(body) < LIMIT, "response size limit")
            length = response.getheader("Content-Length")
            require(length is None or length == str(len(body)), "incomplete response")
            encoding = response.getheader("Content-Encoding", "identity").lower()
            if encoding == "gzip":
                with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                    body = stream.read(LIMIT)
            require(encoding in ("identity", "gzip"), "unsupported content encoding")
            require(0 < len(body) < LIMIT, "decoded size limit")
            require(key.encode() not in body, "credential reflected in response")
            return body
    finally:
        conn.close()


def verify_record(folder, item, record):
    raw = (folder / item["file"]).read_bytes()
    require(record["bytes"] == len(raw) and
            record["sha256"] == hashlib.sha256(raw).hexdigest(), "changed file")
    return raw


def process(folder, key=None):
    """Recompute verification from pinned originals in both modes."""
    live = key is not None
    pins = plan()
    if live:
        folder.mkdir(parents=True, exist_ok=False)
        save(folder / "plan.json", pins)
        records = [dict(file=item["file"], state="pending") for item in pins["requests"]]
    else:
        require(json.loads((folder / "plan.json").read_bytes()) == pins, "changed plan")
        records = json.loads((folder / "requests.json").read_bytes())
    results = {t: dict(verified=False, reason="skipped after earlier failure") for t in FUNDS}
    stopped = False
    for i, (item, rec) in enumerate(zip(pins["requests"], records, strict=True)):
        ticker = item["ticker"]
        outcome = results[ticker]
        if i % 3 == 0:
            files = []
        require(rec["file"] == item["file"], "request order")
        if stopped:
            if live:
                rec.update(state="skipped", reason="stopped after earlier failure")
            require(rec["state"] == "skipped", "unexpected request after failure")
            continue
        if live:
            if i:
                time.sleep(pins["spacing_seconds"])
            rec.update(start=now(), state="started", status=None, received=None)
            save(folder / "requests.json", records)
            try:
                raw = download(item["url"], key, rec)
            except (OSError, HTTPException, ValueError, EOFError, zlib.error) as exc:
                error = str(exc) if type(exc) is ValueError else type(exc).__name__
                rec.update(state="failed", error=error,
                           errno=getattr(exc, "errno", None))
            else:
                (folder / item["file"]).write_bytes(raw)
                rec.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), state="saved")
            rec["end"] = now()
            save(folder / "requests.json", records)
        if rec["state"] == "failed":
            outcome.update(reason=rec["error"], status=rec.get("status"), errno=rec.get("errno"))
            stopped = True
            continue
        require(rec["state"] == "saved" and rec["status"] == 200, "incomplete request")
        files.append(verify_record(folder, item, rec))
        try:
            outcome.update(validate(files, ticker))
        except (ValueError, ET.ParseError, LookupError) as exc:
            outcome["reason"] = str(exc)
            stopped = True
        else:
            if len(files) == 3:
                outcome.update(verified=True, reason=None)
    report = dict(funds=results, amendments=None, public_by_20261206=None, handoff=False,
                  requests=sum(r["state"] != "skipped" for r in records))
    if live:
        save(folder / "requests.json", records)
        save(folder / "report.json", report)
    else:
        require(json.loads((folder / "report.json").read_bytes()) == report, "replay mismatch")
    return report


def local_key():
    value = os.getenv("SEC_API_KEY", "").strip()
    env = Path(".env")
    if not value and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, val = line.partition("=")
            if name.strip() == "SEC_API_KEY":
                value = val.strip().strip("\"'")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--collect", action="store_true")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(plan(), indent=2))
        return 0
    folder = args.replay
    if args.collect:
        key = local_key() or getpass.getpass("Free SEC-API key (hidden): ").strip()
        if not key or not key.isascii() or not key.isprintable():
            parser.error("Missing or invalid SEC-API key")
        folder = RUNS / datetime.now(UTC).strftime("nport-83-%Y%m%dT%H%M%S%fZ")
        print(folder, flush=True)
        process(folder, key)
    report = process(folder)
    print(json.dumps(report, indent=2))
    return 0 if all(f["verified"] for f in report["funds"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
