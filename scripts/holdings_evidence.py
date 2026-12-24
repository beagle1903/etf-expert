"""Collect and replay bounded holdings evidence."""
import argparse
import csv
import hashlib
import io
import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from itertools import combinations
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

if __package__:
    from .holdings import valid_isin
    from . import vanguard_holdings
else:
    from holdings import valid_isin
    import vanguard_holdings


def dump(value):
    return json.dumps(value, indent=2, default=str) + "\n"


def load_cohort(path):
    cohort = json.loads(Path(path).read_text(encoding="utf-8"))
    date.fromisoformat(cohort["comparison_date"])
    if not isinstance(cohort["max_age_days"], int) or cohort["max_age_days"] < 0:
        raise ValueError("max_age_days must be a nonnegative integer")
    funds = cohort["funds"]
    requests = cohort["requests"]
    if not 1 <= len(funds) <= 20 or len(set(funds)) != len(funds):
        raise ValueError("require 1..20 distinct funds")
    if not 1 <= len(requests) <= 40:
        raise ValueError("require 1..40 explicit source requests")
    ids = set()
    for request in requests:
        rid = request["id"]
        key = rid.casefold()
        if (not re.fullmatch(r"[A-Za-z0-9_-]+", rid) or key in ids
                or key in {"cohort", "holdings-report"}):
            raise ValueError("invalid, duplicate or reserved request id")
        ids.add(key)
        if request["fund"] not in funds or not request["url"].startswith("https://"):
            raise ValueError("unknown fund or non-HTTPS issuer URL")
        if request["adapter"] == "ishares-csv" and not request.get("title"):
            raise ValueError("ishares-csv requires exact fund title")
        if request["adapter"] == "vanguard-json":
            vanguard_holdings.check_source(request)
        if request.get("requested_date"):
            date.fromisoformat(request["requested_date"])
    return cohort


def collect(cohort_path, root):
    """One attempt per candidate; exclusive directory, 5 MiB/response, no retries."""
    cohort = load_cohort(cohort_path)
    if any(r["adapter"] == "nport-research" for r in cohort["requests"]):
        raise ValueError("N-PORT research inputs are frozen replay only")
    root.mkdir(parents=True, exist_ok=False)
    (root / "cohort.json").write_text(dump(cohort), encoding="utf-8")
    stopped = None
    for request in cohort["requests"]:
        record = dict(request=request, started=datetime.now(UTC).isoformat(), error=stopped)
        if not stopped:
            try:
                try:
                    response = urlopen(request["url"], timeout=25)
                except HTTPError as exc:
                    response = exc
                with response:
                    record.update(status=response.status, final_url=response.url,
                                  content_type=response.headers.get("Content-Type"))
                    raw = response.read(5 * 1024 * 1024 + 1)
                (root / (request["id"] + ".raw")).write_bytes(raw)
                record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                if len(raw) > 5 * 1024 * 1024:
                    record["error"] = "response limit exceeded; saved prefix only"
                elif record["status"] != 200:
                    record["error"] = f"HTTP {record['status']}"
                if record["status"] in (403, 429):
                    stopped = "not attempted after HTTP 403/429"
            except Exception as exc:
                record["error"] = repr(exc)
                stopped = "not attempted after transport failure"
        record["finished"] = datetime.now(UTC).isoformat()
        (root / (request["id"] + ".json")).write_text(dump(record), encoding="utf-8")


def number(value, unit):
    if unit not in ("percent", "fraction"):
        raise ValueError("unverified weight unit")
    try:
        value = Decimal(value.replace(",", ""))
        value *= 100 if unit == "fraction" else 1
        if not value.is_finite() or not 0 <= value <= 100:
            raise InvalidOperation
    except (InvalidOperation, AttributeError, TypeError):
        raise ValueError("missing or invalid weight") from None
    return value


def normalize(rows, metadata):
    """Retain every row. ISIN is security identity; tickers/names are not substitutes."""
    positions, sectors, retained, errors = {}, {}, [], []
    total = Decimal(0)
    invalid = valid_weights = 0
    duplicates = []
    unknown_sector = Decimal(0)
    for index, row in enumerate(rows):
        code = (row.get("ISIN") or "").strip().upper()
        kind = (row.get("Type") or "unknown").strip().upper()
        item = dict(raw=row, row=index + 1, identity=None, weight_pct=None, kind=kind)
        try:
            weight = number(row.get("Weight"), metadata.get("weight_unit"))
            item["weight_pct"] = weight
            total += weight
            valid_weights += 1
        except ValueError as exc:
            invalid += 1
            errors.append(str(exc))
            weight = None
        if kind == "EQUITY" and valid_isin(code):
            item["identity"] = code
            if code in positions:
                duplicates.append(dict(identity=code, row=index + 1))
            if weight is not None:
                positions[code] = positions.get(code, Decimal(0)) + weight
        elif kind == "EQUITY":
            item["limitation"] = "unmatched security identifier"
        elif kind == "CASH":
            item["limitation"] = "cash excluded from security overlap"
        else:
            item["limitation"] = "unsupported instrument or fund look-through"
        sector = (row.get("Sector") or "").strip()
        if weight is not None:
            if sector in ("", "-", "Unknown", "Unclassified"):
                unknown_sector += weight
            else:
                sectors[sector] = sectors.get(sector, Decimal(0)) + weight
        retained.append(item)
    resolved = sum(positions.values(), Decimal(0))
    basis_ok = metadata.get("weight_basis") == "NAV"
    if not basis_ok:
        errors.append("unverified NAV weight basis")
    if total > 100 or any(x > 100 for x in positions.values()):
        errors.append("disclosed weight exceeds 100; conflicting evidence")
    if invalid:
        errors.append("invalid weights retained")
    complete = (metadata.get("scope") == "full" and not errors and resolved == 100)
    return dict(metadata=metadata, rows=retained, positions=positions,
                disclosed_weight_pct=total if valid_weights else None, resolved_weight_pct=resolved,
                unexplained_residual_pct=100 - total if valid_weights else None,
                unresolved_or_nonsecurity_weight_pct=total - resolved if valid_weights else None,
                duplicate_rows=duplicates, invalid_weight_rows=invalid,
                sectors=dict(weights_pct=sectors, unknown_weight_pct=unknown_sector,
                             taxonomy=metadata.get("taxonomy"), version=metadata.get("taxonomy_version")),
                bounds_usable=bool(rows) and basis_ok and not errors,
                status="conflicting" if total > 100 else "complete" if complete else "partial",
                errors=sorted(set(errors)))


def parse(raw, request):
    if request["adapter"] == "nport-research":
        if __package__:
            from .nport_overlap import cache_diagnostic
        else:
            from nport_overlap import cache_diagnostic
        return cache_diagnostic(raw, request)
    if request["adapter"] == "vanguard-json":
        return vanguard_holdings.parse(raw, request)
    if request["adapter"] not in ("ishares-csv", "dated-csv"):
        raise ValueError("unsupported source adapter; raw retained")
    content = raw.decode("utf-8-sig")
    if content.lstrip().startswith("<"):
        raise ValueError("HTML instead of holdings/sector CSV")
    reader = csv.reader(io.StringIO(content), strict=True)
    metadata, declarations = {}, {}
    if request["adapter"] == "ishares-csv":
        if next(reader) != [request["title"]]:
            raise ValueError("unexpected fund title")
        label, stamp = next(reader)
        if label != "Fund Holdings as of":
            raise ValueError("missing observation date")
        metadata["observation_date"] = datetime.strptime(stamp, "%b %d, %Y").date().isoformat()
    # dated-csv is a local reviewed transcription format, not an issuer API.
    labels = {"Observation Date": "observation_date", "Scope": "scope",
              "Weight Unit": "weight_unit", "Weight Basis": "weight_basis",
              "Sector Taxonomy": "taxonomy", "Taxonomy Version": "taxonomy_version",
              "Market Weight Basis": "market_weight_basis"}
    for header in reader:
        if header and header[0] in ("Ticker", "ISIN"):
            break
        if header and header[0] in labels:
            key = labels[header[0]]
            declarations.setdefault(key, []).append(header[1] if len(header) == 2 else None)
    else:
        raise ValueError("missing holdings header")
    for key, values in declarations.items():
        if len(values) != 1 or key in metadata:
            raise ValueError(f"duplicate/conflicting metadata: {key}")
        metadata[key] = values[0]
    if len(set(header)) != len(header):
        raise ValueError("duplicate columns")
    rows = []
    for row in reader:
        if not row or not any(x.strip() for x in row):
            if request["adapter"] == "dated-csv":
                continue
            break
        item = dict(zip(header, row, strict=True))
        if request["adapter"] == "ishares-csv":
            weight_fields = [k for k in ("Market Weight", "Weight (%)") if k in header]
            if len(weight_fields) != 1:
                raise ValueError("missing or ambiguous issuer weight column")
            item["Weight"] = item[weight_fields[0]]
            if "Type" not in item:
                item["Type"] = {"Equity": "EQUITY", "Cash": "CASH"}.get(item.get("Asset Class"), "unknown")
        rows.append(item)
    if request["adapter"] == "ishares-csv":
        footer = next(reader, [""])
        full_export = footer and footer[0].startswith("The content contained herein")
        metadata["scope"] = metadata.get("scope", "full") if full_export else "unverified"
        if metadata.get("weight_unit", "percent") != "percent":
            raise ValueError("conflicting issuer weight unit declarations")
        if "weight_basis" in metadata and metadata["weight_basis"] != (
                "NAV" if metadata.get("market_weight_basis") == "% of NAV" else None):
            raise ValueError("conflicting issuer weight basis declarations")
        metadata["weight_unit"] = "percent"
        metadata["weight_basis"] = "NAV" if metadata.get("market_weight_basis") == "% of NAV" else None
        metadata["weight_column"] = weight_fields[0] if rows else None
    date.fromisoformat(metadata["observation_date"])
    return normalize(rows, metadata)


def replay_request(root, request, cohort):
    result = dict(request=request, status="unsupported", errors=[])
    try:
        record = json.loads((root / (request["id"] + ".json")).read_text(encoding="utf-8"))
        result["collection"] = record
        if record["request"] != request:
            raise ValueError("cached request mismatch")
        if record.get("sha256"):
            raw = (root / (request["id"] + ".raw")).read_bytes()
            if hashlib.sha256(raw).hexdigest() != record["sha256"] or len(raw) != record["bytes"]:
                raise ValueError("raw cache digest/length mismatch")
        else:
            raise ValueError(record.get("error") or "missing raw cache")
        if record["error"] or record["status"] != 200:
            raise ValueError(record["error"] or "HTTP failure")
        if request["adapter"] == "vanguard-json" and record.get("final_url") != request["url"]:
            raise ValueError("unverified Vanguard final URL")
        result.update(parse(raw, request))
        observed = date.fromisoformat(result["metadata"]["observation_date"])
        collected = datetime.fromisoformat(record["finished"])
        started = datetime.fromisoformat(record["started"])
        if collected.tzinfo is None or started.tzinfo is None or collected < started:
            raise ValueError("invalid collection timestamps")
        age = (date.fromisoformat(cohort["comparison_date"]) - observed).days
        result.update(age_days=age, fresh=0 <= age <= cohort["max_age_days"])
        reasons = []
        if observed > collected.astimezone(UTC).date():
            reasons.append("observation after collection")
        if not result["fresh"]:
            reasons.append("future or stale observation")
        if request.get("requested_date") and request["requested_date"] != observed.isoformat():
            reasons.append("requested observation date mismatch")
        result["date_errors"] = reasons
        result["bounds_usable"] &= not reasons
    except (OSError, ValueError, KeyError, TypeError, StopIteration, UnicodeError, csv.Error) as exc:
        result.update(status="unsupported", errors=[str(exc)], bounds_usable=False)
    return result


def matched_weight(x, y):
    """Sum original NAV weights shared by two verified long equity maps."""
    return sum((min(x[k], y[k]) for k in x.keys() & y.keys()), Decimal(0))


def pair(a, b):
    unknown = dict(lower_pct=None, upper_pct=None, exact_pct=None)
    if not a or not b or not a.get("bounds_usable") or not b.get("bounds_usable"):
        return dict(**unknown, reason="missing, conflicting, unverified or stale evidence")
    if a["metadata"]["observation_date"] != b["metadata"]["observation_date"]:
        return dict(**unknown, reason="observation dates differ; no nearest-date fallback")
    lower = matched_weight(a["positions"], b["positions"])
    # Unresolved mass on either side could match a disclosed or unknown position.
    upper = min(Decimal(100), lower + 100 - a["resolved_weight_pct"] + 100 - b["resolved_weight_pct"])
    return dict(lower_pct=lower, upper_pct=upper,
                exact_pct=lower if a["status"] == b["status"] == "complete" else None,
                reason="matched ISIN minimum weights; conservative unresolved-mass bound",
                resolved_weight_pct=[a["resolved_weight_pct"], b["resolved_weight_pct"]],
                observation_date=a["metadata"]["observation_date"])


def sector_comparison(a, b):
    if not a or not b or not a.get("bounds_usable") or not b.get("bounds_usable"):
        return dict(status="unknown", reason="unusable dated weights")
    x, y = a["sectors"], b["sectors"]
    if not x["taxonomy"] or not x["version"] or (x["taxonomy"], x["version"]) != (y["taxonomy"], y["version"]):
        return dict(status="incompatible", reason="missing or different taxonomy/version; no label-based mapping")
    if a["metadata"]["observation_date"] != b["metadata"]["observation_date"]:
        return dict(status="unknown", reason="observation dates differ")
    return dict(status="comparable", taxonomy=x["taxonomy"], version=x["version"],
                sources=[x, y], reason="disclosed sectors only; no zero fill or normalization")


def report(root):
    cohort = load_cohort(root / "cohort.json")
    requests = [replay_request(root, r, cohort) for r in cohort["requests"]]
    funds, chosen = {}, {}
    for fund in cohort["funds"]:
        candidates = [r for r in requests if r["request"]["fund"] == fund]
        parsed = [r for r in candidates if "metadata" in r and r["status"] != "unsupported"]
        # Multiple parsed candidates remain explicit disagreements; never choose a winner silently.
        status = "conflicting" if len(parsed) > 1 else parsed[0]["status"] if parsed else "unsupported"
        funds[fund] = dict(status=status, request_ids=[r["request"]["id"] for r in candidates],
                           limitation="multiple parsed candidates require explicit review" if len(parsed) > 1 else None)
        chosen[fund] = parsed[0] if len(parsed) == 1 else None
    pairs = {f"{a}/{b}": dict(holdings=pair(chosen[a], chosen[b]),
                              sectors=sector_comparison(chosen[a], chosen[b]))
             for a, b in combinations(cohort["funds"], 2)}
    return dict(comparison_date=cohort["comparison_date"], mode="offline raw-cache replay",
                cohort=cohort, request_coverage={s: sum(r["status"] == s for r in requests)
                                               for s in ("complete", "partial", "unsupported", "conflicting")},
                funds=funds, requests=requests, pairs=pairs)


def main(argv=None, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    fetch = sub.add_parser("collect")
    fetch.add_argument("cohort", type=Path)
    fetch.add_argument("directory", type=Path)
    replay = sub.add_parser("replay")
    replay.add_argument("directory", type=Path)
    nport = sub.add_parser("nport-replay", help="Research IVV/IVE from the frozen #83 and #84 runs")
    nport.add_argument("runs", type=Path)
    nport.add_argument("output", type=Path)
    sectors = sub.add_parser("nport-sectors", help="Check September IVV/IVE sector evidence for research only")
    sectors.add_argument("report", type=Path)
    sectors.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    if args.action == "collect":
        collect(args.cohort, args.directory)
    elif args.action in ("nport-replay", "nport-sectors"):
        if __package__:
            from . import nport_overlap, nport_sectors
        else:
            import nport_overlap
            import nport_sectors
        try:
            if args.action == "nport-replay":
                nport_overlap.write_report(args.runs, args.output)
            else:
                nport_sectors.write_report(args.report, args.output)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(str(exc))
    else:
        result = report(args.directory)
        (args.directory / "holdings-report.json").write_text(dump(result), encoding="utf-8")
        print(dump(result["request_coverage"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
