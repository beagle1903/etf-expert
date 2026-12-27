# ETF trends and relative returns

For a daily briefing, use [daily collect](daily.md). For an account, use
[review-portfolio with saved prices](portfolio-review.md). Both show the
same calculations. To inspect a price folder on its own, run the following
commands. Only the first command contacts Yahoo.

```powershell
etf-expert daily-prices collect data/runs/trends-1 --symbols IVV:P VB VEA SPY --start 2026-11-01 --as-of 2026-12-25
etf-expert signals data/runs/trends-1
etf-expert signals data/runs/trends-1 --session 2026-12-23 --benchmark VB:P
```

The offline command prints JSON. It also accepts the `prices/` directory
of a saved briefing. Preserve that directory. Each calculation verifies
the raw responses and `daily.json`, records its SHA-256, the collection
cutoff, requests and observation dates, and uses only the selected completed
session and earlier sessions. The default is the last session in that
snapshot. Select an exact scheduled session with `--session`. A weekend
or a date outside the snapshot is invalid. The source metadata describes
the entire saved run, including any errors outside the calculation window.

The [daily price calendar and checks](daily-prices.md) apply. Historical
results use the provider's version at collection time, which may include
later revisions. Keep using the same snapshot to reproduce a historical
result. A new download can restate prices.

## Reading the measures

All values use Yahoo adjusted closes in USD on the same New York sessions.
No additional split or distribution factor is applied. An adjusted average
can differ from reported market prices. Use market closes for valuation.

| Measure | Calculation through session t | Minimum consecutive closes |
| --- | --- | ---: |
| SMA5, SMA20 | Arithmetic mean of the last 5 or 20 closes including t | 5, 20 |
| 5- and 20-session return | 100 × (close at t − close at t−n) / close at t−n | 6, 21 |
| RSI14 | 100 × sum of positive changes / sum of absolute changes across the last 14 changes | 15 |
| 20-session excess | Fund return minus benchmark return, in percentage points (pp) | 21 for each |

RSI uses simple sums (Cutler's RSI). All gains give 100, all losses give
0 and a completely flat window gives 50. RSI measures the direction and
size of a fund's own moves. A positive excess return means the fund
outperformed its benchmark, even when both lost value.

The table shows RSI and excess changes since the immediately preceding
session. Both observations use the same snapshot, so 22 closes cover all
comparisons. The JSON includes both sets of values. Crossings flag RSI
reaching or passing 30 or 70, excess reaching or passing zero, and a close
moving strictly above or below its simultaneous SMA20 from the opposite
side or equality. Crossings use unrounded values and require both readings.
These are prompts to investigate. They establish neither a cause nor an
action. The review's policy and valuation checks stay independent.

## Benchmark, coverage and exclusions

IVV:P is the default US large-cap reference already included in the daily
briefing. It gives a common comparison across the requested list. Differences
in geography, asset class or size can explain a gap. For a different
comparison, specify one saved US ETF with `--benchmark SYMBOL[:VENUE]`.
A plain symbol uses its verified venue. No substitute is selected if the
reference fails. Valid standalone observations remain available.

The price command and briefing keep all requested symbols. The review
uses all account rows and any proposed candidate, excluding unrelated
price requests from its ranking. It requires the same review, valuation
and final session date, currency, market and venue. Duplicate account
symbols stay visible and unranked.

Ranks run from highest to lowest 20-session excess. The denominator counts
all requested rows, including the reference when present. The reference
cannot compete against itself. Ties at six decimal places share a rank
and skip the corresponding places (1, 1, 3). Markdown displays two decimals.
Every unranked row has a reason. Read the benchmark limitation as well.

A gap breaks the consecutive history. No dates are skipped or filled, and
a stale quote never replaces the final close. Shorter windows may still
be usable. A missing previous value leaves the change unknown. The
`signals` command exits 0 for full history, 1 for a partial report and
2 for invalid inputs or failed replay. Daily and review retain their own
exit codes.

## Bounded live check

On December 27, 2026 at 13:03 UTC, a daily briefing with SPY returned
22 completed sessions through December 24 for all four Yahoo requests.
IVV served as reference. SPY, VB and VEA ranked first through third.
VEA crossed above SMA20. Offline replay verified `briefing.json` with
SHA-256 `be79ab8369ddcef90ce21e800c55b843c70ab6022dd47f8d5a584ac8c2a2b84f`.
Selecting December 23 and VB:P offline still ranked three rows, with a
partial history because only 21 closes remained for that comparison.
