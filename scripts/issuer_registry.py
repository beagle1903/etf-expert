"""Collect candidate factsheets for an explicit local request or audit a saved run."""
import argparse
import hashlib
import json
from pathlib import Path

from .check_issuers import collect, now


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def plan(registry, manifest):
    requests = registry["requests"]
    if (not isinstance(requests, list) or not 1 <= len(requests) <= 20
            or any(not isinstance(s, str) or not s.strip() for s in requests)):
        raise ValueError("Supply 1-20 nonblank listing names")
    rows = []
    for name in requests:
        matches = [c for c in registry["candidates"] if name in c["aliases"]]
        row = dict(request=name, candidates=matches, attempts=[], identity="unreviewed",
                   document_date=None, reviewed_fields=[])
        rows.append(row)
        if len(matches) != 1:
            row["mapping"] = "ambiguous" if matches else "missing"
            continue
        candidate = matches[0]
        urls = [s["url"] for s in manifest if s["kind"] == "factsheet"
                and s["symbol"] == candidate["manifest_symbol"]]
        for alternate in candidate.get("alternates", []):
            if not alternate["source"].strip():
                raise ValueError("Document alternate route provenance")
            urls.append(alternate["url"])
        if len(urls) > 3 or any(not u.startswith("https://") for u in urls):
            raise ValueError("At most three HTTPS routes per listing")
        row.update(mapping="candidate" if urls else "no_route", urls=urls)
    return rows


def run(registry, manifest, folder):
    rows = plan(registry, manifest)
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(mode="live", started_at_utc=now(), source=registry["source"], rows=rows)
    for index, row in enumerate(rows):
        for route, url in enumerate(row.get("urls", [])):
            source = dict(symbol=f"listing-{index}", kind="factsheet", url=url)
            attempt = collect(source, folder, route)
            row["attempts"].append(attempt)
            if not attempt["error"]:
                break
        (folder / "collection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def audit(folder):
    report = read(folder / "collection.json")
    report.update(mode="offline", checked_at_utc=now())
    for row in report["rows"]:
        for attempt in row["attempts"]:
            attempt["cache"] = "no response"
            if name := attempt.get("raw_file"):
                path = folder / name
                if path.resolve().parent != folder.resolve():
                    raise ValueError("Invalid cache path")
                try:
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    attempt["cache"] = "verified" if digest == attempt.get("sha256") else "hash mismatch"
                except OSError as exc:
                    attempt["cache"] = str(exc)
    return report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--registry", type=Path)
    mode.add_argument("--audit", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.audit:
            report = audit(args.folder)
        else:
            report = run(read(args.registry), read(args.registry.with_name("issuer_sources.json")), args.folder)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
