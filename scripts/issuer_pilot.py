"""Collect a pinned issuer pilot and replay evidence into a manual worksheet."""
import argparse
from datetime import date
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

if __package__:
    from .check_issuers import collect, now, pdf_text
    from .check_broader_coverage import save_json
    from .review_worksheet import make_worksheet, check_worksheet
    from .prepare_snapshot import prepare_snapshot
    from .screen_etfs import FEE_METRICS, Filters, assess, compare, fee_evidence, report
else:
    from check_issuers import collect, now, pdf_text
    from check_broader_coverage import save_json
    from review_worksheet import make_worksheet, check_worksheet
    from prepare_snapshot import prepare_snapshot
    from screen_etfs import FEE_METRICS, Filters, assess, compare, fee_evidence, report


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def sample(plan, cohort):
    symbols = [r["symbol"] for r in plan["requests"]]
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("Supply unique nonempty sample symbols")
    listings = []
    for symbol in symbols:
        matches = [r for r in cohort["listings"] if r["market"] == "US" and r["symbol"] == symbol]
        if len(matches) != 1:
            raise ValueError(f"Expected one US cohort listing for {symbol}")
        listings.append(matches[0])
    return dict(scope="explicit_research_subset", listings=listings,
                parent_request_count=len(cohort["listings"]), sampling_rule=plan["sampling_rule"])


def run(plan, cohort, folder):
    subset = sample(plan, cohort)
    routes = [dict(issuer=r["issuer"], symbol=r["symbol"], **s)
              for r in plan["requests"] for s in r["sources"]]
    routes += [dict(symbol="catalogue", **s) for s in plan.get("catalogues", [])]
    if any(not s["url"].startswith("https://") for s in routes):
        raise ValueError("Use HTTPS source routes")
    folder.mkdir(parents=True, exist_ok=False)
    save_json(folder / "plan.json", plan)
    save_json(folder / "cohort.json", subset)
    result = dict(started_at_utc=now(), attempts=[])
    save_json(folder / "collection.json", result)
    for index, source in enumerate(routes):
        attempt = collect(source, folder, index)
        result["attempts"].append(attempt)
        save_json(folder / "collection.json", result)
        print(source["issuer"], source["symbol"], attempt.get("status"), attempt["error"] or "saved", flush=True)
    result["completed_at_utc"] = now()
    save_json(folder / "collection.json", result)


def cached_text(folder, attempt):
    if not attempt.get("raw_file"):
        raise ValueError(attempt.get("error") or "No saved response")
    path = folder / attempt["raw_file"]
    if path.resolve().parent != folder.resolve():
        raise ValueError("Invalid cache path")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != attempt.get("sha256"):
        raise ValueError("Raw response hash mismatch")
    if attempt.get("error"):
        raise ValueError(attempt["error"])
    if raw.startswith(b"%PDF-"):
        return pdf_text(raw)
    parser = Text()
    parser.feed(raw.decode("utf-8-sig"))
    return "\n".join(parser.parts)


def replay(folder, output, as_of, worksheet=None):
    # A new replay folder preserves previous reviews and reports.
    plan, cohort, collection = [read(folder / name) for name in ("plan.json", "cohort.json", "collection.json")]
    expected = make_worksheet(cohort)
    work = read(worksheet) if worksheet else expected
    if work["listings"] != expected["listings"] or work["discovery"] != expected["discovery"]:
        raise ValueError("Worksheet must match the saved pilot cohort")
    extracted = []
    for attempt in collection["attempts"]:
        item = dict(attempt=attempt, error=None, observation_date=None, snippets=[])
        try:
            lines = cached_text(folder, attempt).splitlines()
            pattern = r"cusip|isin|expense|fee|as of|duration|credit|exchange|ticker|investment|benchmark|currency|[A-Z]{3,}\s*[0-9.]+%"
            item["snippets"] = [dict(line=i + 1, text=line) for i, line in enumerate(lines)
                                if re.search(pattern, line, re.I)]
        except (OSError, ValueError, UnicodeError) as exc:
            item["error"] = str(exc)
        extracted.append(item)
    # Extraction never creates approved issuer claims or observation dates.
    work = {**work, "attempts": collection["attempts"]}
    reviewed = check_worksheet(work, Filters(as_of))
    for record in reviewed["records"]:
        source = record.get("fee_and_exposure_source") or {}
        if not any(not item["error"] and item["attempt"]["url"] == source.get("url")
                   and item["attempt"].get("sha256") == source.get("sha256") for item in extracted):
            raise ValueError("Reviewed fee/exposure source must match a verified saved pilot response")
    snapshot = prepare_snapshot(work, reviewed)
    assessed = [assess(r, Filters(as_of)) for r in snapshot["records"]]
    rows = []
    for request, row, result in zip(plan["requests"], work["rows"], assessed, strict=True):
        if row["symbol"] != request["symbol"]:
            raise ValueError("Keep worksheet rows in sample order")
        attempts = [a for a in extracted if a["attempt"]["symbol"] == row["symbol"]]
        evidence = row.get("pilot_review") or {}
        minutes = evidence.get("minutes")
        if minutes is not None and (isinstance(minutes, bool) or not isinstance(minutes, (float, int)) or minutes < 0):
            raise ValueError("Review minutes must be a nonnegative number or null")
        identity = bool(row["review"] and evidence.get("identity_note") and result["identity"])
        fee_conflicts = {}
        for metric in FEE_METRICS:
            _, problem = fee_evidence(result["record"], metric, Filters(as_of))
            if problem and "conflict" in problem:
                fee_conflicts[metric] = problem
        rows.append(dict(symbol=row["symbol"], issuer=request["issuer"], intent=request["intent"],
                         discovered=True, attempted=bool(attempts),
                         collected=any(not a["error"] for a in attempts), identity_matched=identity,
                         reviewed=row["review"] is not None, comparison_ready=result["comparison_ready"],
                         unresolved=not result["comparison_ready"], reasons=result["reasons"],
                         review_minutes=minutes, review_note=evidence.get("identity_note"),
                         fee_conflicts=fee_conflicts,
                         collection_errors=[a["error"] for a in attempts if a["error"]]))
    counts = {key: sum(r[key] for r in rows) for key in
              ("discovered", "attempted", "collected", "identity_matched", "reviewed", "comparison_ready", "unresolved")}
    issuers = {}
    for issuer in dict.fromkeys(r["issuer"] for r in rows):
        group = [r for r in rows if r["issuer"] == issuer]
        times = [r["review_minutes"] for r in group]
        average = sum(times) / len(times) if all(t is not None for t in times) else None
        issuers[issuer] = dict(requests=len(group), comparison_ready=sum(r["comparison_ready"] for r in group),
                              average_review_minutes=average,
                              expand=all(r["comparison_ready"] and r["identity_matched"]
                                         and not r["fee_conflicts"] for r in group)
                              and average is not None and average <= 10)
    output.mkdir(parents=True, exist_ok=False)
    for name, value in (("extraction.json", extracted), ("worksheet.json", work), ("reviewed.json", reviewed),
                        ("snapshot.json", snapshot), ("coverage.json", dict(as_of=str(as_of), counts=counts,
                         rows=rows, issuers=issuers, expansion_threshold=plan["expansion_threshold"]))):
        save_json(output / name, value)
    (output / "comparison.md").write_text(report(compare(snapshot["records"], Filters(as_of)), Filters(as_of)), encoding="utf-8")
    return counts


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("collect")
    live.add_argument("folder", type=Path)
    live.add_argument("--plan", type=Path, required=True)
    live.add_argument("--cohort", type=Path, required=True)
    offline = commands.add_parser("replay")
    offline.add_argument("folder", type=Path)
    offline.add_argument("--output", type=Path, required=True)
    offline.add_argument("--as-of", type=date.fromisoformat, required=True)
    offline.add_argument("--worksheet", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "collect":
            run(read(args.plan), read(args.cohort), args.folder)
        else:
            print(replay(args.folder, args.output, args.as_of, args.worksheet))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
