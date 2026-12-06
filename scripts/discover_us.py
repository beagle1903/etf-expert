"""Discover every US ETF flagged in Nasdaq Trader, without issuer or strategy quotas."""

import argparse
from pathlib import Path

if __package__:
    from .broader_snapshot import parse_nasdaq
    from .check_broader_coverage import fetch_source, load_sources, read_json, save_json
    from .discover_tickers import discover
else:
    from broader_snapshot import parse_nasdaq
    from check_broader_coverage import fetch_source, load_sources, read_json, save_json
    from discover_tickers import discover


def full_cohort(raw, source, include=None):
    rows, _ = parse_nasdaq(raw.decode("utf-8-sig"))
    symbols = {r["symbol"] for r in rows}
    prior = {r["symbol"] for r in (include or {}).get("listings", [])}
    if any(r["market"] != "US" for r in (include or {}).get("listings", [])):
        raise ValueError("Included cohort must contain US listings only")
    request = {"tickers": sorted(symbols | prior)}
    result = discover(request, raw, source)
    result["scope"] = {
        "directory_etf_symbols": len(symbols),
        "prior_symbols": len(prior),
        "prior_symbols_absent_from_directory": sorted(prior - symbols),
        "issuer_filter": None, "quota": None,
        "note": "ETF flag and non-test Nasdaq-traded rows only. All issuers and exposures retained. "
                "Strategy, identity, fees, holdings and eligibility require separate evidence.",
    }
    return result


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Collect a fresh Nasdaq directory")
    parser.add_argument("--include", type=Path, help="Retain every symbol from a prior US cohort")
    args = parser.parse_args(argv)
    args.folder.mkdir(parents=True, exist_ok=True)
    output = args.folder / "cohort.json"
    if args.fetch and output.exists():
        parser.error("Use a new folder for a new live cohort")
    path = args.folder / "collection.json"
    attempts = read_json(path) if path.exists() else []
    if args.fetch:
        attempts.append(fetch_source("nasdaq", args.folder, len(attempts), 30,
                                     "ETF Expert research (https://github.com/beagle1903/etf-expert)"))
        save_json(path, attempts)
    parsed, sources, outcomes = load_sources(args.folder, attempts)
    save_json(args.folder / "parse-outcomes.json", outcomes)
    if "nasdaq" not in parsed:
        parser.error("No usable saved Nasdaq directory. See collection and parse outcomes.")
    # A failed latest live attempt must not silently reuse earlier evidence.
    if args.fetch and (attempts[-1]["error"] or outcomes[-1]["error"]):
        parser.error("Fresh collection failed. Saved attempts retained.")
    source = sources["nasdaq"]
    raw = (args.folder / source["raw_file"]).read_bytes()
    result = full_cohort(raw, source, read_json(args.include) if args.include else None)
    if output.exists() and read_json(output) != result:
        parser.error("Saved cohort differs. Replay with the original include input or use a new folder.")
    save_json(output, result)
    print(f"{len(result['listings'])} US ETF requests; issuer review still required")
    print(output)


if __name__ == "__main__":
    main()
