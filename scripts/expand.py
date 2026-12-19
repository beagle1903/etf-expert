"""Plan, collect and publish bounded US research batches."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .build_portfolio import build, ranking_metric, validate_fields, validate_profile
from .issuer_pilot import cached_text, collect, now, sample
from .prepare_snapshot import listing_key, normalize_fee, prepare_snapshot
from .refresh_evidence import dated
from .review_worksheet import check_worksheet, make_worksheet
from .screen_etfs import assess, fee_amount, fee_evidence, source_url


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key")
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, indent=2).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    data = encode(value)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, path)


def seal(path, value):
    save(path, dict(value=value, sha256=digest(encode(value))))


def load(path):
    wrapper = read(path)
    require(wrapper["sha256"] == digest(encode(wrapper["value"])), f"Corrupt {path}")
    return wrapper["value"]


@contextmanager
def writer(root):
    # OS releases the advisory lock even on process termination.
    with (root / ".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def reference(folder, files):
    return dict(folder=str(folder.resolve()), hashes={
        name: digest((folder / name).read_bytes()) for name in files})


def baseline(ref):
    folder = Path(ref["folder"])
    # Each publication keeps a hash-pinned link to its parent and original raw evidence.
    cursor = ref
    while True:
        parent = Path(cursor["folder"])
        require(reference(parent, cursor["hashes"]) == cursor, "Changed baseline or evidence")
        if "collection.json" not in cursor["hashes"]:
            break
        cursor = read(parent / "collection.json")["current"]["active"]
    cohort, reviewed, snapshot, profile = [
        read(folder / f"{name}.json") for name in ("cohort", "reviewed", "snapshot", "profile")]
    require(prepare_snapshot(cohort, reviewed) == snapshot, "Baseline assembly mismatch")
    saved = "simulation.json" if "simulation.json" in ref["hashes"] else "portfolio.json"
    saved_report = read(folder / saved)
    report = build(snapshot["records"], profile,
                   selection_mode=saved_report.get("selection_policy", {}).get("mode", "legacy_fee"))
    require(report == read(folder / saved), "Baseline screening mismatch")
    return cohort, reviewed, profile, report


def initialize(root, folder):
    files = ["cohort.json", "reviewed.json", "snapshot.json", "profile.json", "portfolio.json"]
    if (folder / "provenance.json").exists():
        files.append("provenance.json")
    files.extend(str(p.relative_to(folder)) for p in (folder / "issuer-pilot-evidence").rglob("*")
                 if p.is_file())
    ref = reference(folder, files)
    baseline(ref)
    root.mkdir(parents=True)
    seal(root / "current.json", dict(active=ref, previous=None, revision=uuid4().hex))


def fee_lead(record, hints, allocation, filters):
    """Evaluate planning claims together without lending hints a reviewed source."""
    require(isinstance(hints, list), "fee_hints must be a list of claims")
    for hint in hints:
        validate_fields(hint, "metric raw_percent annual_basis_points as_of source", "fee hint")
    saved = [dict(c, source=c.get("source") or record.get("fee_and_exposure_source"))
             for c in record.get("annual_fees") or ()]
    claims = saved + [normalize_fee(h) for h in hints]
    evidence = dict(annual_fees=claims, conflicts=record.get("conflicts"))
    metric = ranking_metric(evidence, allocation) if allocation else None
    cap = allocation.fee_cap_bps if allocation else None
    observations = []
    for i, claim in enumerate(claims):
        date_state = dated(claim.get("as_of"), filters)["state"]
        if date_state == "undated" and claim.get("as_of") is not None:
            date_state = "invalid"
        observations.append(dict(
            origin="saved" if i < len(saved) else "discovery", claim=claim,
            compatible=bool(metric and claim.get("metric") == metric),
            date_state=date_state,
            valid_amount=fee_amount(claim) is not None, sourced=bool(source_url(claim.get("source")))))
    if allocation:
        amount, problem = fee_evidence(evidence, metric, filters)
    else:
        amount, problem = None, "no matching allocation"
    if amount is None:
        tier = "unknown"
    elif cap is None:
        tier = "uncapped"
    else:
        tier = "within_cap" if amount <= cap else "over_cap"
    return dict(requested_metric=allocation.fee_metric if allocation else None,
                metric=metric, cap_bps=str(cap) if cap is not None else None,
                amount_bps=str(amount) if amount is not None else None,
                tier=tier, problem=problem, observations=observations)


def screen_requests(requests, report, profile, size, tickers):
    filters, allocations, *_ = validate_profile(profile)
    candidates = {c["symbol"]: c for c in report["candidates"] if c["market"] == "US"}
    rows = []
    for position, request in enumerate(requests):
        symbol = request["symbol"]
        candidate = candidates[symbol]
        record = candidate["evidence"]
        strategy = candidate["strategy"] or request["intent"]
        allocation = allocations.get(strategy)
        relevant = allocation is not None and not assess(record, filters)["excluded"]
        ready = candidate["comparison_ready"]
        lead = fee_lead(record, request.get("fee_hints", []), allocation, filters)
        reason = ["comparison-ready" if ready else "unresolved",
                  f"{strategy} allocation" if relevant else "outside profile or unknown strategy"]
        if relevant and not ready:
            detail = lead["problem"] or f'{lead["metric"]} {lead["amount_bps"]} bp'
            reason.append(f'{lead["tier"]} ({detail})')
        rows.append(dict(symbol=symbol, input_index=position, strategy=strategy, relevant=relevant,
                         comparison_ready=ready, fee=lead, priority_reason=", ".join(reason)))

    if tickers is not None:
        require(tickers and len(set(tickers)) == len(tickers) and len(tickers) <= size,
                "Specify unique tickers within the requested size")
        order = {symbol: i for i, symbol in enumerate(tickers)}
        require(order.keys() <= {row["symbol"] for row in rows}, "Missing route for explicit ticker")
        rows.sort(key=lambda row: order.get(row["symbol"], len(order)))
        for row in rows:
            row["priority_reason"] = ("explicit ticker order" if row["symbol"] in order
                                      else "outside explicit ticker list")
        count = len(tickers)
    else:
        def priority(row):
            tier = row["fee"]["tier"] if row["relevant"] and not row["comparison_ready"] else "unknown"
            return (row["comparison_ready"], not row["relevant"],
                    {"within_cap": 0, "uncapped": 0, "unknown": 1, "over_cap": 2}[tier])

        rows.sort(key=priority)  # Stable ties preserve route order.
        count = min(size, len(rows))
    return dict(mode="explicit" if tickers is not None else "automatic",
                as_of=filters.as_of.isoformat(), max_age_days=filters.max_age_days,
                planned=rows[:count], deferred=rows[count:], shortfall=size - count)


def plan(root, batch, routes, size, tickers=None):
    current = load(root / "current.json")
    cohort, _, profile, report = baseline(current["active"])
    requests = routes["requests"]
    sample(routes, cohort)
    require(size > 0 and routes["sampling_rule"].strip(), "Specify positive size and rule")
    for r in requests:
        require(r["sources"] and r["issuer"].strip(), "Missing issuer or sources")
        for s in r["sources"]:
            require(set(s) == {"url", "kind"} and s["url"].startswith("https://")
                    and s["kind"], "Expected HTTPS url and kind")
    screening = screen_requests(requests, report, profile, size, tickers)
    chosen = [requests[row["input_index"]] for row in screening["planned"]]
    selected = dict(requests=chosen, sampling_rule=routes["sampling_rule"])
    work = make_worksheet(sample(selected, cohort))
    batch.mkdir()
    save(batch / "worksheet.json", work)
    seal(batch / "state.json", dict(current=current, started=now(), size=size,
         priority="explicit ticker order" if tickers else
                  "unresolved first, then profile relevance, then fee tier for relevant unresolved, then input order",
         screening=screening,
         routes=routes, selected=selected, attempts=[]))
    print(json.dumps(dict(mode=screening["mode"], size=size, shortfall=screening["shortfall"],
                          planned=[dict(symbol=r["symbol"], reason=r["priority_reason"])
                                   for r in screening["planned"]],
                          deferred=len(screening["deferred"])), indent=2))


def documents(batch, state):
    texts, errors = {}, {}
    for a in state["attempts"]:
        if a.get("raw_file"):
            path = batch / a["raw_file"]
            require(path.resolve().parent == batch.resolve() and
                    digest(path.read_bytes()) == a["sha256"], "Raw evidence mismatch")
        if not a["error"]:
            try:
                texts[a["raw_file"]] = cached_text(batch, a)
            except (OSError, ValueError, UnicodeError) as exc:
                errors[a["raw_file"]] = f"{type(exc).__name__}: {exc}"
    return texts, errors


def resume(batch, state, retry=False):
    _, errors = documents(batch, state)
    for request in state["selected"]["requests"]:
        for i, route in enumerate(request["sources"]):
            source = dict(route, symbol=request["symbol"], issuer=request["issuer"], route=i)
            prior = [a for a in state["attempts"] if a["symbol"] == source["symbol"] and a["route"] == i]
            failed = prior and (prior[-1]["error"] or prior[-1].get("raw_file") in errors)
            if prior and (not retry or not failed):
                continue
            attempt = collect(source, batch, uuid4().hex)
            state["attempts"].append(dict(attempt, retry=bool(prior)))
            seal(batch / "state.json", state)
    texts, errors = documents(batch, state)
    save(batch / "extraction.json", [
        dict(attempt=a, extraction_error=errors.get(a.get("raw_file")), lines=[line for line in texts.get(a.get("raw_file"), "").splitlines()
             if re.search(r"cusip|isin|expense|fee|as of|duration|credit|exchange|ticker|benchmark|currency", line, re.I)])
        for a in state["attempts"]])


def verify_review(record, prior, attempts):
    symbol = record["listing"]["symbol"]

    def verified(source):
        require(source and any(
            not a["error"] and a["symbol"] == symbol and
            all(a[k] == source.get(k) for k in ("url", "sha256", "collected_at_utc"))
            for a in attempts), f"{symbol}: need matching saved issuer evidence")

    for field in ("annual_fees", "conflicts", "conflicting_claims"):
        require(all(x in (record.get(field) or []) for x in prior.get(field) or []),
                f"Preserve prior {field}")
    for field in ("identifier", "trading_currency", "exposure", "reviewed_strategy",
                  "bond_risk", "currency_hedge"):
        if prior.get(field) is not None:
            require(record.get(field) is not None, f"Missing prior {field}")
    for source, fields in (("listing_source", ("identifier", "trading_currency")),
                           ("fee_and_exposure_source", ("identifier", "exposure", "reviewed_strategy"))):
        if any(record.get(k) != prior.get(k) for k in (*fields, source)):
            verified(record.get(source))
    for field in ("bond_risk", "currency_hedge"):
        if record.get(field) != prior.get(field):
            verified(record[field].get("source"))
    for fee in record.get("annual_fees") or []:
        if fee not in (prior.get("annual_fees") or []):
            verified(fee.get("source") or record.get("fee_and_exposure_source"))
    require(record != prior and any(record.get(k) for k in (
        "identifier", "exposure", "trading_currency", "annual_fees", "bond_risk", "reviewed_strategy"
    )), f"{symbol}: expected a substantive reviewed record")
    require(any(not a["error"] and a["symbol"] == symbol for a in attempts),
            f"{symbol}: no successful response")


def preserve_fee_sources(record, prior):
    old_source = prior.get("fee_and_exposure_source")
    if old_source and old_source != record.get("fee_and_exposure_source"):
        # Keep inherited fee provenance when the default document changes.
        for fee in record.get("annual_fees") or []:
            if fee in (prior.get("annual_fees") or []) and not fee.get("source"):
                fee["source"] = old_source


def summary(before, after, before_records, after_records):
    def counts(report):
        c = report["counts"]
        return dict(c, unresolved=c["requested"] - c["comparison_ready"])

    def decisions(report):
        return {listing_key(r): {k: r[k] for k in (
            "researched", "comparison_ready", "screen_status", "reasons", "selected", "selection")}
            for r in report["candidates"]}

    old, new = decisions(before), decisions(after)
    require(old.keys() == new.keys(), "Changed screening universe")
    old_records = {listing_key(r["listing"]): r for r in before_records}
    new_records = {listing_key(r["listing"]): r for r in after_records}
    return dict(before=counts(before), after=counts(after), blockers=after["blockers"],
                evidence_changes=[dict(key=list(k), before=v, after=new_records[k])
                                  for k, v in old_records.items() if v != new_records[k]],
                changes=[dict(key=list(k), before=v, after=new[k])
                         for k, v in old.items() if v != new[k]])


def assemble(batch, state):
    cohort, reviewed, profile, before = baseline(state["current"]["active"])
    work = read(batch / "worksheet.json")
    expected = make_worksheet(sample(state["selected"], cohort))
    require({k: v for k, v in work.items() if k != "rows"} ==
            {k: v for k, v in expected.items() if k != "rows"}, "Changed worksheet context")
    attempts = state["attempts"]
    _, errors = documents(batch, state)
    for request in state["selected"]["requests"]:
        for i in range(len(request["sources"])):
            require(any(a["symbol"] == request["symbol"] and a["route"] == i for a in attempts),
                    "Incomplete collection")
    updates = check_worksheet(work, validate_profile(profile)[0])["records"]
    require(updates, "No reviewed claims to publish")
    records = {listing_key(r["listing"]): r for r in reviewed["records"]}
    notes = {}
    for row in work["rows"]:
        note = row.get("review_note")
        require(isinstance(note, str) and note.strip(), "Explain each review or exclusion")
        notes[listing_key(row)] = note
    history = []
    for record in updates:
        key = listing_key(record["listing"])
        prior = records.get(key, {})
        verify_review(record, prior, [a for a in attempts
                      if a.get("raw_file") not in errors])
        record = deepcopy(record)
        preserve_fee_sources(record, prior)
        history.append(dict(prior_record=prior, listing=record["listing"], reason=notes[key]))
        records[key] = record
    merged = dict(reviewed, records=list(records.values()),
                  attempts=reviewed.get("attempts", []) + attempts,
                  batch_history=reviewed.get("batch_history", []) + [history])
    snapshot = prepare_snapshot(cohort, merged)
    after = build(snapshot["records"], profile,
                  selection_mode=before.get("selection_policy", {}).get("mode", "legacy_fee"))
    return dict(cohort=cohort, profile=profile, reviewed=merged, snapshot=snapshot,
                simulation=after, changes=summary(before, after,
                    prepare_snapshot(cohort, reviewed)["records"], snapshot["records"]),
                extraction_errors=errors, worksheet=work, collection=state)


def candidate(batch, state, verify):
    outputs = assemble(batch, state)
    if verify:
        ref = load(batch / "candidate.json")
        folder = Path(ref["folder"])
        require(reference(folder, ref["hashes"]) == ref, "Damaged candidate")
        for name, value in outputs.items():
            require((folder / f"{name}.json").read_bytes() == encode(value), "Replay mismatch")
    else:
        folder = batch / uuid4().hex
        folder.mkdir()
        for name, value in outputs.items():
            save(folder / f"{name}.json", value)
        for a in state["attempts"]:
            if a.get("raw_file"):
                name = a["raw_file"]
                (folder / name).write_bytes((batch / name).read_bytes())
        documents(folder, state)
        ref = reference(folder, [p.name for p in folder.iterdir()])
        baseline(ref)
        seal(batch / "candidate.json", ref)
    print(folder)
    print(json.dumps(outputs["changes"], indent=2))
    return ref


def execute(root, action, batch=None, routes=None, size=3, retry=False, tickers=None):
    require(action in ("init", "plan", "collect", "check", "replay", "publish", "restore"), "Unknown action")
    if action == "init":
        return initialize(root, batch)
    with writer(root):
        if action == "plan":
            return plan(root, batch, read(routes), size, tickers)
        pointer = root / "current.json"
        current = load(pointer)
        if action == "restore":
            ref = current["previous"]
            require(ref, "No previous reference")
            baseline(ref)
        else:
            state = load(batch / "state.json")
            if action == "replay":
                candidate(batch, state, True)
                return
            require(state["current"] == current, "Stale batch")
            if action == "collect":
                return resume(batch, state, retry)
            ref = candidate(batch, state, action == "publish")
            if action == "check":
                return
            baseline(current["active"])
            baseline(ref)
        require(load(pointer) == current, "Current reference changed")
        seal(pointer, dict(active=ref, previous=current["active"], revision=uuid4().hex))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "plan", "collect", "check", "replay", "publish", "restore"):
        cmd = commands.add_parser(name)
        cmd.add_argument("root", type=Path)
        if name != "restore":
            cmd.add_argument("batch", type=Path, metavar="BASELINE" if name == "init" else "BATCH")
        if name == "plan":
            cmd.add_argument("--routes", type=Path, required=True)
            cmd.add_argument("--size", type=int, default=3)
            cmd.add_argument("--tickers", nargs="+", help="Only these route symbols, in this order, within --size")
        if name == "collect":
            cmd.add_argument("--retry", action="store_true")
    try:
        execute(**vars(parser.parse_args(argv)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.error(str(exc))
