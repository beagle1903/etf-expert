# Daily prices for US ETFs

Give the command just the symbols you want to track. A single benchmark,
a watchlist and the symbols from imported positions use the same workflow.
The command never reads the allocator, research pool or candidate directory.

```powershell
etf-expert daily-prices collect data/runs/watch-1 --symbols IVV:P VB:P VEA:P --start 2026-12-14 --as-of 2026-12-25
etf-expert daily-prices replay data/runs/watch-1
etf-expert daily-prices collect data/runs/watch-2 --symbols IVV VB VEA --as-of 2026-12-25 --previous data/runs/watch-1
```

Each collection needs a new directory. Dates are inclusive. Omitting
`--start` requests 30 calendar days ending on the as-of date. Future as-of
dates and windows with no completed sessions are rejected before collection.
Symbols are case insensitive and must be unique. Optionally pin the expected
listing venue with `:P` (NYSE Arca), `:Q` (Nasdaq), `:N` (NYSE) or `:Z`
(Cboe BZX). Plain symbols resolve from the Yahoo response. The checks cover
symbol, supported exchange, US ETF type, USD, daily interval and New York
timezone. They do not establish legal fund identity or economic exposure.

## Reading a snapshot

- `requests.json` records the watchlist, cutoff, date window, Yahoo chart
  URLs, request times in UTC, HTTP outcomes, errors and raw SHA-256 digests.
  Each available body, including HTTP error or truncated content, is saved
  as `<sha256>.raw`. A timeout may have no body. HTTP 403 or 429 stops further
  requests and marks each remaining symbol skipped.
- `daily.json` lists expected New York sessions and one outcome per symbol.
  Use `market_close` (Yahoo quote close) for valuation on the provider's
  share basis and `adjusted_close` for returns. A distribution may change
  the adjusted history. Yahoo can restate historical closes for splits, so
  check share units before applying historical quantities. No additional
  split or dividend factors are applied. Raw responses retain supplied events.
- Only `complete` covers the entire requested series. A `partial` result
  exposes gaps or null values. A `failed` result has no accepted prices.
  Check `errors` and `missing_sessions` where present. No forward fills,
  stale-cache substitutions or interpolation are performed.
- `--previous` verifies the named run offline and freezes the overlapping
  symbols' complete comparison series in the request manifest. The new report
  pins the prior report hash and flags each changed field by session with
  its old and new value. A venue change fails comparison. Zero compared
  sessions means no revision check was possible. Without this option each
  snapshot stands alone. The as-of date limits observations, while the
  collection time identifies the version of history actually received.
- Both commands print the daily report. Replay verifies raw hashes, rebuilds
  the report and compares it byte for byte with the saved file. It requires
  only the run folder. Exit codes are 0 for complete coverage, 1 for any
  failed or partial symbol and 2 for input, file or replay errors.

The [monthly risk workflow](portfolio-risk.md) retains its own manifest
and month-end selection policy. Keep using `collect-risk-prices` for it.

## Calendar and completion

One cutoff taken before the first request applies to every symbol. The
calendar uses the New York core close at 16:00 or 13:00 on early closes,
with daylight saving handled by the exchange timezone. It covers 2024–2028
using the [NYSE 2024–26 calendar](https://ir.theice.com/press/news-details/2023/NYSE-Group-Announces-2024-2025-and-2026-Holiday-and-Early-Closings-Calendar/default.aspx),
[January 9, 2025 special closure](https://ir.theice.com/press/news-details/2024/The-New-York-Stock-Exchange-Will-Close-Markets-on-January-9-to-Honor-the-Passing-of-Former-President-Jimmy-Carter-on-National-Day-of-Mourning/default.aspx)
and [NYSE 2026–28 hours and holidays](https://www.nyse.com/trade/hours-calendars).
This local schedule assumes common US equity sessions across supported venues.
New exceptional closures require a calendar update. An absent scheduled close
remains a gap until resolved. For a same-day close, the provider's regular
market timestamp must reach the scheduled close. Delayed or thinly traded
funds may therefore have a withheld result.

## Bounded check on December 26, 2026

The first example was collected at 07:00 UTC. A verified copy is in the
main checkout's ignored `data/runs/issue101-20261226/watch` directory.
The SHA-256 of `daily.json` is
`03f26e83ceb6e5afb8baf9cc718849ef30d3a2d17d0dcd2142caf836e01dad84`.
December 24 was an early close and December 25 was a holiday.

| Symbol | Yahoo exchange | Currency | HTTP | Complete sessions | Last session |
| --- | --- | --- | ---: | ---: | --- |
| IVV | PCX | USD | 200 | 9/9 | 2026-12-24 |
| VB | PCX | USD | 200 | 9/9 | 2026-12-24 |
| VEA | PCX | USD | 200 | 9/9 | 2026-12-24 |

Offline replay reproduced the saved daily report. The three historical
December 11 monthly risk calculations also matched their frozen results.
Before and after collection, the same 2,030 pool files and saved
`portfolio.json` and `assessment.json` files had identical SHA-256 hashes,
including the December 24 assessment with zero of five positions selected.
