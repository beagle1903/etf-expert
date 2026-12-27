"""Inspect tracked decisions, keep supplied fills separately and replay hypothetical outcomes offline."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from shutil import copyfile

from .daily_prices import verified_replay
from .forward_outcomes import METHOD, markdown, outcomes
from .investment_policy import read_json
from .portfolio_diagnostics import amount, text
from .portfolio_review import encode, validate
from .risk_prices import cached_response


def load_reviews(folder):
    reviews = {}
    for path in (folder / "reviews").iterdir():
        record = read_json(path)
        if path.name != sha256(encode(record).encode()).hexdigest() + ".json":
            raise ValueError(f"Review digest mismatch: {path.name}")
        if record["tracking"]["schema_version"] != 1 or record["tracking"]["method"] != METHOD["version"]:
            raise ValueError("Unsupported tracking version")
        if datetime.fromisoformat(record["recorded_at_utc"]).utcoffset() is None:
            raise ValueError("Missing review timezone")
        validate(record["evidence"], {k: record[k] for k in ("evidence_sha256", "decisions", "priorities")})
        reviews[path.stem] = record
    if not reviews:
        raise ValueError("No tracked reviews")
    return dict(sorted(reviews.items(), key=lambda pair: (pair[1]["recorded_at_utc"], pair[0])))


def timeline(reviews):
    previous = {}
    rows = []
    for key, record in reviews.items():
        proof = record["evidence"]
        account = proof["snapshot"]
        positions = list(account["positions"])
        if proof["candidate"]:
            positions.append(proof["candidate"])
        occurrences = Counter(position["symbol"] for position in positions)
        for decision, position in zip(record["decisions"], positions, strict=True):
            symbol = position["symbol"]
            listing = dict(symbol=symbol, market=position.get("market"), venue=position.get("venue"),
                           currency=account["currency"])
            identity = (account["account"], symbol, listing["market"], listing["venue"], listing["currency"])
            linkable = all(identity) and occurrences[symbol] == 1
            rows.append(dict(review=key, recorded_at_utc=record["recorded_at_utc"], as_of=proof["as_of"],
                             account=account["account"], listing=listing, decision=decision,
                             policy_version=proof["policy"]["version"], evidence_sha256=record["evidence_sha256"],
                             price_basis=record["tracking"]["price_basis"] if position.get("value") is not None
                             else "no reported position value",
                             supersedes=previous.get(identity) if linkable else None))
            if linkable:
                previous[identity] = dict(review=key, row=decision["row"], action=decision["action"])
    return rows


def check_fill(fill, rows, recorded):
    fields = {"id", "review", "row", "symbol", "side", "executed_at", "quantity", "unit_price", "fees"}
    if set(fill) != fields or not text(fill["id"]) or fill["side"] not in ("buy", "sell"):
        raise ValueError("Expected a unique fill ID, buy/sell side and complete transaction fields")
    matched = next((r for r in rows if r["review"] == fill["review"] and r["decision"]["row"] == fill["row"]), None)
    if (not matched or type(fill["row"]) is not int or not text(fill["symbol"])
            or fill["symbol"] != matched["listing"]["symbol"]):
        raise ValueError("Fill must identify a tracked review, row and symbol")
    executed = datetime.fromisoformat(fill["executed_at"])
    if executed.utcoffset() is None or not datetime.fromisoformat(matched["recorded_at_utc"]) < executed <= recorded:
        raise ValueError("Supply a dated execution after the review and no later than recording")
    if not amount(fill["quantity"], "quantity") or not amount(fill["unit_price"], "unit_price"):
        raise ValueError("Expected positive quantity and unit price")
    amount(fill["fees"], "fees")


def transactions(folder, rows):
    fills = {}
    for path in (folder / "transactions").glob("*.json"):
        record = read_json(path)
        if path.stem != sha256(encode(record).encode()).hexdigest():
            raise ValueError("Transaction digest mismatch")
        fill = record["fill"]
        check_fill(fill, rows, datetime.fromisoformat(record["recorded_at_utc"]))
        if fill["id"] in fills:
            raise ValueError("Duplicate transaction ID")
        fills[fill["id"]] = record
    return fills


def record_fill(folder, rows, path):
    fill = read_json(path)
    now = datetime.now(UTC)
    check_fill(fill, rows, now)
    if fill["id"] in transactions(folder, rows):
        raise ValueError("Duplicate transaction ID")
    raw = encode(dict(schema_version=1, recorded_at_utc=now.isoformat(), fill=fill)).encode()
    target = folder / "transactions" / (sha256(raw).hexdigest() + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as output:
        output.write(raw)
    return target


def build(folder):
    reviews = load_reviews(folder)
    daily = verified_replay(folder / "prices")
    report = outcomes(reviews, timeline(reviews), daily)
    return {"outcomes.json": encode(report).encode(), "outcomes.md": markdown(report).encode()}


def evaluate(folder, prices, output):
    reviews = load_reviews(folder)
    daily = verified_replay(prices)
    output.mkdir(parents=True, exist_ok=False)
    (output / "reviews").mkdir()
    for key, record in reviews.items():
        (output / "reviews" / (key + ".json")).write_bytes(encode(record).encode())
    frozen = output / "prices"
    frozen.mkdir()
    for name in ("requests.json", "daily.json"):
        copyfile(prices / name, frozen / name)
    for fund in daily["funds"].values():
        digest = fund["source"].get("sha256")
        if digest:
            raw = cached_response(prices, digest)
            (frozen / (digest + ".raw")).write_bytes(raw)
    files = build(output)
    for name, content in files.items():
        (output / name).write_bytes(content)
    return files["outcomes.json"]


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Example:
  etf-expert recommendations evaluate data/runs/ledger --prices data/runs/watch --output data/runs/check
Output: JSON history or hypothetical outcomes, or the saved transaction path.""")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("show", "Show history and separately supplied transactions"),
                            ("trade", "Record one actual transaction from JSON"),
                            ("evaluate", "Freeze reviews and verified prices in a new directory"),
                            ("replay", "Rebuild and verify a frozen evaluation")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("folder", type=Path, help="Evaluation directory" if name == "replay" else "Ledger")
        if name == "trade":
            command.add_argument("fill", type=Path)
        elif name == "evaluate":
            command.add_argument("--prices", type=Path, required=True)
            command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "evaluate":
            report = evaluate(args.folder, args.prices, args.output)
        elif args.command == "replay":
            files = build(args.folder)
            if any(content != (args.folder / name).read_bytes() for name, content in files.items()):
                raise ValueError("Outcomes do not replay from frozen inputs")
            report = files["outcomes.json"]
        else:
            rows = timeline(load_reviews(args.folder))
            if args.command == "trade":
                print(record_fill(args.folder, rows, args.fill))
                return
            report = encode(dict(decisions=rows, transactions=transactions(args.folder, rows))).encode()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))
    print(report.decode(), end="")
