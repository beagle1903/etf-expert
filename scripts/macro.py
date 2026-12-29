"""Collect a small US macro snapshot or verify one offline."""

import argparse
from datetime import UTC, date, datetime, time
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re

from .collect_risk_prices import fetch_chart
from .daily_prices import encode
from .risk_prices import cached_response
from .us_sessions import NEW_YORK


BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
URLS = {
    "rates": "https://www.federalreserve.gov/releases/h15/",
    "inflation": BLS + "CUUR0000SA0",
    "activity": BLS + "LNS14000000",
}
UNITS = {"rates": "% per year", "inflation": "index (1982-84 = 100)", "activity": "% of labor force"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def number(text):
    if text in ("-", "n.a.", "ND", ""):
        return None
    if not re.fullmatch(r"-?\d{1,8}(?:\.\d{1,8})?", text):
        raise ValueError("unexpected numeric field")
    return float(text)


def bls(raw, key):
    payload = json.loads(raw)
    if payload["status"] != "REQUEST_SUCCEEDED":
        raise ValueError(f"BLS request failed {payload.get('message')}")
    series, = payload["Results"]["series"]
    if BLS + series["seriesID"] != URLS[key]:
        raise ValueError("wrong BLS series")
    observations = {}
    for row in series["data"]:
        if row["period"] == "M13":  # annual average
            continue
        if not re.fullmatch(r"M(0[1-9]|1[0-2])", row["period"]):
            raise ValueError("expected monthly BLS data")
        month = str(date(int(row["year"]), int(row["period"][1:]), 1))[:7]
        if month in observations:
            raise ValueError("duplicate BLS month")
        value = number(row["value"])
        if value is not None and (value <= 0 if key == "inflation" else not 0 <= value <= 100):
            raise ValueError("invalid BLS value")
        observations[month] = dict(value=value, notes=[n for n in row.get("footnotes", []) if n])
    if not observations:
        raise ValueError("no BLS observations")
    return observations, None


def h15(raw, *, version=2):
    """Match the nominal row by its header relationship, never by row order."""
    page = raw.decode()
    month, day, year = re.search(r"Release date:\s+(\w+) (\d+), (\d{4})", page).groups()
    released = date(int(year), MONTHS.index(month[:3]) + 1, int(day))
    if "4:15pm" not in page or "Yields in percent per annum" not in page:
        raise ValueError("unrecognized H.15 schedule or units")
    # Scheduled time only. Availability also requires actual receipt.
    scheduled = datetime.combine(released, time(16, 15), NEW_YORK)
    table = page.split('id="h15table"', 1)[1].split("</table>", 1)[0]
    columns = re.findall(r'id="(col\d+)"[^>]*>(\d{4})<br>(\w+)<br>(\d+)(\*?)</th>', table)
    if version == 1:
        # Old runs counted only unmarked dates. Reproduce their original failure.
        columns = [column for column in columns if not column[-1]]
    nominal, = re.findall(r'<th [^>]*id="([^"]+)"[^>]*>\s*Nominal\b', table)
    cells, = [body for headers, body in re.findall(
        r'<th [^>]*headers="([^"]+)"[^>]*>10-year</th>(.*?)</tr>', table, re.S)
              if nominal in headers.split()]
    values = re.findall(r'<td [^>]*headers="([^"]+)"[^>]*>(.*?)</td>', cells, re.S)
    observations = {}
    if len(columns) != 5:
        raise ValueError("expected five H.15 dates")
    for (col, year, month, day, marker), (headers, cell) in zip(columns, values, strict=True):
        observed = date(int(year), MONTHS.index(month[:3]) + 1, int(day))
        if col not in headers.split() or observed > released or str(observed) <= max(observations, default=""):
            raise ValueError("misaligned H.15 observations")
        value = number(unescape(cell).strip())
        point = observations[str(observed)] = dict(value=value)
        if marker:
            if not re.search(r'<td\b[^>]*>\s*\*\s*</td>\s*<td\b[^>]*>\s*Markets closed\.\s*</td>', page):
                raise ValueError("unconfirmed H.15 closure marker")
            if value is not None:
                raise ValueError("unexpected H.15 yield on a market closure")
            point["market_closed"] = True
    return observations, scheduled.astimezone(UTC).isoformat()


def replay(folder):
    raw = (folder / "requests.json").read_bytes()
    manifest = json.loads(raw)
    version = manifest.get("h15_version", 1)
    if version not in (1, 2):
        raise ValueError("unsupported H.15 parser version")
    if list(manifest["requests"]) != list(URLS):
        raise ValueError("incomplete macro manifest")
    rows = {}
    for key, url in URLS.items():
        request = manifest["requests"][key]
        if request["url"] != url:
            raise ValueError("unexpected macro source")
        body = cached_response(folder, request["sha256"]) if "sha256" in request else None
        item = rows[key] = dict(source=request, unit=UNITS[key], scheduled_release_utc=None,
                                observations={}, error=request.get("error"), compared=0, revisions=[])
        if item["error"]:
            continue
        collected = datetime.fromisoformat(request["collected_at_utc"])
        if collected.utcoffset() is None or body is None:
            raise ValueError("invalid macro collection metadata")
        if request["http_status"] != 200:
            item["error"] = f"unexpected HTTP {request['http_status']}"
            continue
        try:
            observations, release = h15(body, version=version) if key == "rates" else bls(body, key)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
            item["error"] = f"unusable {key} release ({exc})"
            continue
        item.update(observations=observations, scheduled_release_utc=release)
        prior = manifest["baseline"].get(key)
        if prior:
            if datetime.fromisoformat(prior["collected_at_utc"]) >= collected:
                raise ValueError("expected an earlier macro snapshot")
            old = prior["observations"]
            common = sorted(old.keys() & observations.keys())
            item["compared"] = len(common)
            item["revisions"] = [dict(period=p, before=old[p], after=observations[p])
                                 for p in common if old[p] != observations[p]]
    return dict(policy="us-macro-v1", requests_sha256=sha256(raw).hexdigest(),
                previous_sha256=manifest["previous_sha256"], series=rows)


def verified_replay(folder):
    report = replay(folder)
    if encode(report) != (folder / "macro.json").read_bytes():
        raise ValueError("macro snapshot does not replay from saved evidence")
    return report


def collect(folder, previous=None):
    manifest = dict(h15_version=2, previous_sha256=None, baseline={}, requests={})
    if previous:
        prior = verified_replay(previous)
        manifest["previous_sha256"] = sha256(encode(prior)).hexdigest()
        for key, row in prior["series"].items():
            if not row["error"]:
                manifest["baseline"][key] = dict(collected_at_utc=row["source"]["collected_at_utc"],
                                                 observations=row["observations"])
    folder.mkdir(parents=True, exist_ok=False)
    stop = None
    for key, url in URLS.items():
        if stop and url.startswith(BLS):
            entry = dict(url=url, error=stop)
        else:
            entry = fetch_chart(url, folder)
            # Use completion, rather than the start of the HTTP request, for vintage checks.
            entry["collected_at_utc"] = datetime.now(UTC).isoformat()
            if url.startswith(BLS) and entry.get("http_status") in (403, 429):
                stop = f"skipped after BLS HTTP {entry['http_status']}"
        manifest["requests"][key] = entry
        (folder / "requests.json").write_bytes(encode(manifest))
    report = replay(folder)
    (folder / "macro.json").write_bytes(encode(report))
    return report


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    live = commands.add_parser("collect", help="Fetch a new H.15 and BLS snapshot")
    live.add_argument("--previous", type=Path, help="Prior snapshot to compare for revisions")
    for command in (live, commands.add_parser("replay", help="Verify saved bodies and report offline")):
        command.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        result = collect(args.folder, args.previous) if args.action == "collect" else verified_replay(args.folder)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))
    print(encode(result).decode())
    return int(any(row["error"] for row in result["series"].values()))
