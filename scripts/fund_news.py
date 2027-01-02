"""Brief manually reviewed primary ETF notices by publication date and replay offline."""

import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from .account_returns import collection_date
from .build_portfolio import validate_fields
from .daily_prices import encode, watchlist
from .diagnostic_evidence import CACHE_ERRORS
from .investment_policy import read_json
from .portfolio_diagnostics import text
from .screen_etfs import observation_date
from .us_sessions import NEW_YORK


IMPLICATIONS = {
    "fee": "Ongoing costs may change. Recheck the expense assumption used to compare funds.",
    "benchmark": "Holdings and risk may shift. Recheck exposure and comparisons across the index change.",
    "methodology": "New selection or weighting rules may change concentration and turnover.",
    "mandate": "Check whether the revised strategy still fits the intended role.",
    "merger": "Verify the surviving fund, share terms and exposure before linking performance histories.",
    "closure": "Trading may end before proceeds arrive. Check the last session and the broker's timetable.",
}


def exclusion(row, identity, as_of, collected):
    published = row.get("published")
    if not observation_date(published):
        return "missing or invalid publication date"
    if published > as_of:
        return "after cutoff"
    if published > collected:
        return "publication after collection"
    if not all(text(row.get(k)) for k in identity):
        return "missing identity"
    if any(row[k] != v for k, v in identity.items()):
        return "different fund, share class or listing"
    validate_fields(row, "listing fund share_class published effective event revision kind fact", "notice")
    if (not text(row.get("event")) or not text(row.get("fact")) or row.get("kind") not in IMPLICATIONS
            or type(row.get("revision")) is not int or row["revision"] < 1
            or "effective" not in row or (row["effective"] is not None and not observation_date(row["effective"]))):
        return "invalid notice"


def consolidate(rows, gaps):
    # A later republication of an old version must never undo a correction.
    groups = {}
    for row, source in rows:
        versions = groups.setdefault(row["event"], {})
        terms = row["kind"], row["effective"], row["fact"]
        copies = versions.setdefault(row["revision"], {}).setdefault(terms, [])
        copies.append(dict(source=source, published=row["published"]))
    events = []
    for event, versions in groups.items():
        history = []
        for revision, variants in sorted(versions.items()):
            if len(variants) != 1:
                gaps.append(f"{event} has conflicting notices for revision {revision}")
                break
            (kind, effective, fact), refs = next(iter(variants.items()))
            published = min(ref["published"] for ref in refs)
            if history and (published < history[-1]["published"] or kind != history[-1]["kind"]):
                gaps.append(f"{event} has inconsistent amendment history")
                break
            if revision != len(history) + 1:
                gaps.append(f"{event} has missing earlier revisions")
            history.append(dict(revision=revision, kind=kind, effective=effective, fact=fact,
                                published=published, references=refs))
        else:
            current = history.pop()
            if not current["effective"]:
                gaps.append(f"{event} effective date unknown")
            events.append(dict(event=event, **current, earlier=history, possible=IMPLICATIONS[current["kind"]]))
    return sorted(events, key=lambda e: e["published"], reverse=True)


def review_listing(token, entry, as_of):
    validate_fields(entry, "fund share_class sources", "watchlist entry")
    listing, = watchlist([token]).values()
    if (not listing["venue"] or token != token.upper() or not text(entry["fund"])
            or not text(entry["share_class"]) or not isinstance(entry["sources"], list)):
        raise ValueError("Pin a US SYMBOL:VENUE, fund, share class and source list")
    identity = dict(listing=token, fund=entry["fund"], share_class=entry["share_class"])
    gaps, excluded, sources, rows = [], [], [], []
    if not entry["sources"]:
        gaps.append("No sources supplied")
    for number, source in enumerate(entry["sources"], 1):
        validate_fields(source, "source type url collected_at_utc status error notices", "source")
        collection_date(source)
        collected = str(datetime.fromisoformat(source["collected_at_utc"]).astimezone(NEW_YORK).date())
        url = urlsplit(source["url"])
        status = source["status"]
        if (url.scheme != "https" or not url.hostname or any(c.isspace() for c in source["url"])
                or source["type"] not in ("issuer", "exchange", "regulator")
                or status not in ("reviewed", "partial", "failed")
                or not isinstance(source["notices"], list)
                or (status == "failed" and source["notices"])
                or (status == "reviewed" and source.get("error"))
                or (status != "reviewed" and not text(source.get("error")))):
            raise ValueError(f"Invalid source {number} for {token}")
        metadata = {k: v for k, v in source.items() if k != "notices"}
        sources.append(metadata)
        if status != "reviewed":
            gaps.append(f"Source {number} {status} - {source['error']}")
        elif collected < as_of:
            gaps.append(f"Source {number} last checked before cutoff on {collected}")
        future_only = bool(source["notices"])
        for index, row in enumerate(source["notices"], 1):
            reason = exclusion(row, identity, as_of, collected)
            future_only &= reason == "after cutoff"
            if reason:
                excluded.append(dict(source=number, row=index, reason=reason))
                if reason not in ("after cutoff", "different fund, share class or listing"):
                    gaps.append(f"Source {number} notice {index} - {reason}")
            else:
                rows.append((row, number))
        if future_only:
            # A document title or URL can itself disclose the later announcement.
            metadata.pop("url")
            metadata["source"] = "Withheld after cutoff"
    events = consolidate(rows, gaps)
    failed = all(s["status"] == "failed" for s in sources)
    status = "failed" if failed else "incomplete" if gaps else "events" if events else "none found"
    return dict(**identity, status=status, sources=sources, events=events, excluded=excluded, gaps=gaps)


def build(evidence):
    as_of, entries = evidence["as_of"], evidence["watchlist"]
    if not observation_date(as_of) or not isinstance(entries, dict) or not entries:
        raise ValueError("Expected an ISO cutoff date and nonempty watchlist")
    listings = {key: review_listing(key, entry, as_of) for key, entry in entries.items()}
    return dict(as_of=as_of, evidence_sha256=sha256(encode(evidence)).hexdigest(), listings=listings)


def context(report, as_of, listings, since, cutoff_utc=None):
    if report["as_of"] != as_of:
        raise ValueError("Fund news must use the same as-of date")
    matched, outside = {}, []
    for item in listings:
        token = f"{item['symbol']}:{item['venue'] or '?'}"
        row = report["listings"].get(token)
        if not row or item["market"] != "US" or item["currency"] != "USD":
            outside.append(token)
            continue
        if cutoff_utc and any(datetime.fromisoformat(s["collected_at_utc"]) > datetime.fromisoformat(cutoff_utc)
                              for s in row["sources"]):
            raise ValueError("News collected after briefing cutoff")
        active = [e for e in row["events"] if e["published"] > since or not e["effective"]
                  or e["effective"] > since]
        matched[token] = dict(row, events=active, older_events=len(row["events"]) - len(active))
    return dict(as_of=as_of, since=since, evidence_sha256=report["evidence_sha256"],
                listings=matched, outside=outside)


def markdown(report):
    lines = ["", f"## Fund notices through {report['as_of']}", "",
             "Manually reviewed sources only. Announced dates do not prove completion."]
    if "since" in report:
        lines.extend([f"Published or effective after {report['since']}, including upcoming and undated changes.",
                      "Verify the fund and share class before reassessing a thesis. Listing matches are provisional."])
        if report["outside"]:
            lines.append("Outside news coverage or unmatched listing - " + ", ".join(report["outside"]))
    for token, row in report["listings"].items():
        lines.extend(["", f"### {token} - {row['fund']} ({row['share_class']})", ""])
        if row["gaps"]:
            lines.append(f"**Search {row['status']}** " + " / ".join(row["gaps"]))
        elif not row["events"]:
            lines.append("No relevant events found in the reviewed scope.")
        if row.get("older_events"):
            lines.append(f"Older events outside this window - {row['older_events']}")
        for event in row["events"]:
            effective = event["effective"]
            upcoming = " (upcoming)" if effective and effective > report["as_of"] else ""
            lines.extend(["", f"**{event['kind'].title()}** published {event['published']}, "
                          f"effective {effective or 'unknown'}{upcoming}",
                          "", f"**Reported fact** {event['fact']}", "",
                          f"**Possible implication** {event['possible']}", ""])
            for version in [event, *reversed(event["earlier"])]:
                refs = ", ".join(f"{r['source']} ({r['published']})" for r in version["references"])
                detail = "" if version is event else (
                    f" - superseded, effective {version['effective'] or 'unknown'}. {version['fact']}")
                lines.append(f"- Revision {version['revision']} sources {refs}{detail}")
        lines.append("")
        for i, source in enumerate(row["sources"], 1):
            link = f"[{source['source']}]({source['url']})" if "url" in source else source["source"]
            lines.append(f"- Source {i} {link} checked {source['collected_at_utc']}")
        for skip in row["excluded"]:
            lines.append(f"- Excluded source {skip['source']} row {skip['row']} - {skip['reason']}")
    return lines


def files(report):
    return {"news.json": encode(report), "news.md": ("\n".join(markdown(report)).strip() + "\n").encode()}


def verified_replay(folder):
    report = build(read_json(folder / "evidence.json"))
    if any((folder / name).read_bytes() != content for name, content in files(report).items()):
        raise ValueError("Fund news does not replay from saved evidence")
    return report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__,
                                     epilog="Example: etf-expert news report notices.json --as-of 2025-04-05 "
                                            "--output data/runs/news-1. Output includes news.json and news.md.")
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("report", help="Freeze a reviewed watchlist and its primary sources")
    create.add_argument("watchlist", type=Path)
    create.add_argument("--as-of", required=True)
    create.add_argument("--output", type=Path, required=True)
    commands.add_parser("replay", help="Rebuild and verify offline").add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "report":
            folder = args.output
            evidence = dict(as_of=args.as_of, watchlist=read_json(args.watchlist))
            report = build(evidence)
            outputs = files(report)
            folder.mkdir(parents=True, exist_ok=False)
            (folder / "evidence.json").write_bytes(encode(evidence))
            for name, content in outputs.items():
                (folder / name).write_bytes(content)
        else:
            folder = args.folder
            report = verified_replay(folder)
    except CACHE_ERRORS as exc:
        parser.error(str(exc))
    for token, row in report["listings"].items():
        print(f"{token}  {row['status']}  |  notices after deduplication {len(row['events'])}")
    print(folder / "news.md")
    return 0
