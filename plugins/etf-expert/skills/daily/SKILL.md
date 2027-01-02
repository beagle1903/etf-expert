---
name: daily
description: Give an on-demand ETF Expert market and watchlist briefing for the last completed US session or replay a saved briefing offline. Use for daily ETF moves, alerts and research questions without a portfolio. Personal trading decisions, portfolio assessment and pool expansion are separate.
---

# Daily ETF briefing

Work directly in the specified ETF Expert checkout or `D:/cdx-dev/etf-expert`.
Read its AGENTS.md and `docs/daily.md`. No portfolio, policy, holdings or
active pool is required.
Leave those files untouched. Do not run allocation, expand research, schedule
jobs, delegate or trade.

- For `$etf-expert:daily`, run `uv run --offline --no-sync etf-expert daily collect`
  once from the checkout. The CLI itself makes live Yahoo requests for IVV,
  VB, VEA and the saved watchlist, once per distinct symbol at most.
  Append `--symbols VTI SPY` with the user's explicit symbols instead of the
  saved list, or `--watchlist PATH` for a supplied text list. Never overwrite
  a saved list. Pass a requested historical date via `--as-of YYYY-MM-DD`.
- For requested US macro context, read `docs/macro.md` and add `--macro FOLDER`
  with the supplied snapshot. For current live context without a snapshot,
  first run `uv run --offline --no-sync etf-expert macro collect FOLDER`
  once in a new dated folder under `data/runs/`. Keep partial results.
  Never reconstruct a historical vintage from today's release.
  Separate dated observations from interpretation. Explain conflicts,
  uncertainty, reassessment conditions and exposure limits.
- For requested fund news, read `docs/fund-news.md`. Add `--news FOLDER`
  with the supplied same-date report. For a requested fresh check, review
  the bounded public watchlist and primary sources as documented there
  and save a new news report first. Keep failed searches and amendments.
  Identify publication and effective dates and separate facts from possible
  implications. Never present the historical pilot as current coverage.
- For offline use, run `uv run --offline --no-sync etf-expert daily replay FOLDER`
  on the requested briefing. If no folder was given, use the latest dated
  briefing under `data/runs/daily/`. Report absent or unverifiable evidence
  without fetching replacements. Identify replay and historical runs.
- Exit 1 still provides a partial briefing. Read the saved results and preserve
  failures and skips. Exit 2 means no verified result. Explain the error.

Answer in chat with the two session dates, calendar caveats, benchmark moves,
watchlist coverage, largest adjusted moves, alert reasons and what changed
since the prior briefing. Identify first runs, missing benchmarks, stale quotes
and unresolved comparisons. When present, summarize the trend table's
ranking coverage, ties, gaps and crossings between sessions. Distinguish
RSI from 20-session excess return versus the named benchmark.
Account for each requested symbol, using the linked
table for longer lists. Include a concrete research question and risk grounded
in the evidence. Distinguish market observations from personal decisions.
Avoid inferring causes or trade recommendations. Give the Yahoo collection
time range in UTC and link the local `briefing.md` and `briefing.json`.
