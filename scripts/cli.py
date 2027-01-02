"""One entry point for the existing local JSON research workflow."""

import argparse
from importlib import import_module


COMMANDS = {
    "news": ("fund_news", "Brief reviewed ETF notices and replay a dated fund watchlist offline"),
    "distributions": ("distributions", "Collect ETF announcements and compare estimates with brokerage credits"),
    "radar": ("radar", "Check a saved ETF watchlist for pullbacks with evidence of a rebound"),
    "macro": ("macro", "Collect or replay dated US interest rates, inflation and labor data"),
    "signals": ("signals", "Measure ETF trends and relative returns offline from saved daily prices"),
    "daily": ("daily", "Brief the last completed US ETF session or replay a saved briefing"),
    "import-portfolio": ("portfolio_import", "Validate a brokerage transcription and save private account snapshots"),
    "review-portfolio": ("portfolio_review", "Review positions, compare replacements or model new cash"),
    "rebalance": ("rebalance", "Compare holding, waiting for a deposit and trading now offline"),
    "monitor": ("monitor", "Compare a saved review with a later account or verified closing prices offline"),
    "performance": ("performance", "Reconcile actual account performance and replay a saved report offline"),
    "thesis": ("thesis", "Save, reassess or replay investment theses for tracked positions"),
    "recommendations": ("recommendations", "Inspect tracked reviews, record fills or measure forward outcomes"),
    "diagnose": ("portfolio_diagnostics", "Compare an investor account snapshot with a dated personal policy"),
    "policy": ("investment_policy", "Save personal review preferences or show the policy effective on a date"),
    "daily-prices": ("daily_prices", "Collect or replay completed US ETF sessions for explicit symbols"),
    "collect-risk-prices": ("collect_risk_prices", "Cache Yahoo adjusted-price evidence for a saved allocation"),
    "risk-report": ("risk_report", "Measure a saved portfolio against controls and frozen price and holdings evidence"),
    "holdings": ("holdings_evidence", "Collect an explicit holdings cohort or replay saved issuer evidence"),
    "expand": ("expand", "Review and publish bounded US research batches"),
    "issuer-pilot": ("issuer_pilot", "Collect a pinned issuer sample and replay into a manual review worksheet"),
    "compare": ("compare_runs", "Compare two saved runs and their allocation decisions"),
    "collect-issuers": ("issuer_registry", "Collect bounded candidate PDFs or audit saved response hashes"),
    "discover": ("check_broader_coverage", "Discover a pinned US cohort; save raw inputs, collection.json, pilot-universe.json and coverage.json"),
    "discover-us": ("discover_us", "Discover all US directory ETFs across issuers without quotas"),
    "discover-tickers": ("discover_tickers", "Resolve pinned US tickers against a saved directory; save cohort JSON"),
    "review": ("review_worksheet", "Initialize or export a worksheet; issuer fact review remains manual"),
    "prepare-snapshot": ("prepare_snapshot", "Assemble cohort and explicitly reviewed issuer JSON into snapshot JSON"),
    "refresh": ("refresh_evidence", "Report evidence freshness and prepare/apply a targeted review worksheet"),
    "screen": ("screen_etfs", "Screen a saved snapshot; print or save a Markdown report"),
    "allocate": ("build_portfolio", "Select using dated holdings overlap and sector concentration; save decisions and evidence blockers"),
}

EXAMPLES = """Local workflow (paths are examples; supply your own evidence and profile):
  etf-expert discover data/runs/my-research --fetch nasdaq --per-group 10
  etf-expert discover data/runs/my-research
  etf-expert discover-tickers tickers.json nasdaq.raw venue-source.json --output cohort.json
  etf-expert review init cohort.json --output worksheet.json
  # Manually enter dated, source-backed issuer claims in worksheet.json.
  etf-expert review export worksheet.json --as-of 2026-11-20 --output reviewed.json
  etf-expert prepare-snapshot worksheet.json reviewed.json --output snapshot.json
  etf-expert screen snapshot.json --as-of 2026-11-20 --output comparison.md
  etf-expert refresh report snapshot.json --as-of 2026-12-05 --output refresh.json --worksheet refresh-worksheet.json
  etf-expert allocate snapshot.json profile.json --output portfolio.json

Issuer review is explicit. Discovery never establishes portfolio eligibility.
Missing evidence, errors, dates and exclusions stay in the local handoffs.
Run etf-expert COMMAND --help for required inputs and output options.
"""


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="etf-expert", description=__doc__, epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, description) in COMMANDS.items():
        # Let each existing handler own its arguments, validation and --help.
        commands.add_parser(name, help=description, add_help=False)
    args, remaining = parser.parse_known_args(argv)
    module_name = COMMANDS[args.command][0]
    handler = import_module(f".{module_name}", __package__)
    return handler.main(remaining, prog=f"{parser.prog} {args.command}")
