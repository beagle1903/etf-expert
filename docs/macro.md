# Optional US macro and market context

The question is whether recent US financing, price, labor and equity
readings point in the same direction. This is a small descriptive pilot.
It cannot date a business cycle, attribute yesterday's return to a release
or determine an investor's action.

## Collect once and reuse locally

Run from an installed checkout. Use a new folder for each collection.
Only `macro collect` and `daily collect` below make network requests.

```powershell
etf-expert macro collect data/runs/macro-1
etf-expert macro replay data/runs/macro-1
etf-expert daily collect --macro data/runs/macro-1
etf-expert macro collect data/runs/macro-2 --previous data/runs/macro-1
```

For an offline [account review](portfolio-review.md), pass the same
`--macro data/runs/macro-1` on the preparation and decision commands.
Use the account's review date. Add a matching `--prices FOLDER` with IVV:P
and the account listings for market comparisons. The usual account price
checks still apply. Changes to the snapshot require a new worksheet.
Both workflows work without macro data.

Each collection makes at most three requests and stops further BLS
requests on BLS HTTP 403 or 429. The run stores response bodies by SHA-256,
`requests.json` and `macro.json`. Replay checks hashes and reproduces the
parsed report byte for byte. Exit 1 indicates a failed or skipped series.
Exit 2 indicates invalid inputs, file errors or failed verification.
Exit 0 indicates successful parsing. Check the separate assessment coverage
for usable endpoints and freshness. Daily exit status still refers to the
close pair.

## Sources, units and rules

| Reading | Comparison | Pressure | Support |
| --- | --- | ---: | ---: |
| [Federal Reserve H.15](https://www.federalreserve.gov/releases/h15/) nominal 10-year Treasury constant maturity yield, percent per year | Last minus first open date in the five displayed columns, multiplied by 100 for basis points | ≥ +5 bp | ≤ −5 bp |
| [BLS CPI-U CUUR0000SA0](https://data.bls.gov/timeseries/CUUR0000SA0), US city average, all items, unadjusted, 1982–84 = 100 | 100 × (latest index / same month a year earlier − 1) | ≥ 3% | ≤ 2% |
| [BLS LNS14000000](https://data.bls.gov/timeseries/LNS14000000), seasonally adjusted US unemployment rate, percent of labor force | Latest minus previous calendar month, in percentage points | ≥ +0.1 pp | ≤ −0.1 pp |
| [IVV:P](daily-prices.md) adjusted closes in USD from Yahoo | [20-session return](signals.md) ending on the last completed session, requiring 21 consecutive closes | ≤ −1% | ≥ +1% |

These are illustrative thresholds for conditions facing US equities.
They have no fitted predictive accuracy. The inflation bands are pilot
choices and do not represent a central bank's target. Unemployment proxies
labor conditions only. IVV represents US large caps. Rates and monthly
statistics use four decimal places for threshold comparisons and IVV uses
the trend table's six. Values between cutoffs are neutral.

Two directional readings are required. Agreement without an opposing
reading gives **supportive** or **pressured**. Any opposition gives
**mixed**, even with a majority. Otherwise the result is **unknown**.
Review both lists, the missing readings and the condition for a change.
Missing evidence never casts a vote. Confidence stays low even with four
readings because their windows differ and observations can be revised.

Read the implications as scenarios. For example, higher rates may weigh
on [fixed-rate bond prices](https://www.investor.gov/sites/default/files/ib_interestraterisk.pdf).
A bond classification alone cannot quantify duration. Daily uses the
[documented benchmark roles](daily.md) only for verified NYSE Arca
listings. Other watchlist exposures remain unknown. Review uses the
account's sourced and dated class checks, including the proposed candidate
if supplied. A class does not establish geographic exposure or exact holdings.
No regime reading changes rankings, portfolio checks or allowed actions.

## Dates and revisions

- Daily caps macro evidence at the earlier of the briefing cutoff and
  end of the as-of day in New York. Review uses the end of that New York
  day. For both, a snapshot received after the cutoff is unavailable even
  if its observation period ended earlier. Supply an actual earlier snapshot
  for a historical assessment. There is no automatic backfill.
- H.15 reports the release date and a scheduled 4:15 pm posting, interpreted
  in New York time. The collector records that schedule in UTC and requires
  receipt at or after that time. The BLS v1 responses give observation
  months without publication timestamps. Their release times remain null.
  UTC receipt bounds availability for each response.
- Keep all five H.15 dates. A starred date with the Fed's “Markets closed.”
  footnote and no yield stays null and is excluded from the comparison.
  Require two distinct open dates. An unmarked missing endpoint blocks
  the reading. For example, with December 25 closed, December 21–24
  yields of 5.02% and 5.04% at the endpoints give +2 bp. Age the reading
  from December 24. Snapshots collected before this change replay with
  their original parsing rules, including any holiday errors.
- Exclude a Treasury endpoint older than seven calendar days and a monthly
  endpoint more than 50 days past month-end. These tolerances allow for
  holidays and publication lag. Require closed months and exact endpoints.
  Retain missing values and BLS footnotes. Ignore annual averages (M13).
- Use `--previous` for changes in overlapping values or notes. The new run
  freezes the prior observations and digest. Compare before and after by
  period in `macro.json`. Without overlap, revisions are unknown. This
  detects changes between local captures only.
- For the market reading, exclude adjusted data collected after the as-of
  day. The standard historical trend table still describes the price version
  at collection. Daily freezes the parsed macro snapshot in `inputs.json`
  for standalone replay. Keep the original macro run for raw-body verification.

## Live pilot on December 28, 2026

Two local captures at 15:33:02–15:33:04 and 15:45:25–15:45:27 UTC each
returned HTTP 200 for all three primary requests. The second capture
found zero differences across five yield dates and 35 monthly periods
per BLS series. The short interval cannot establish long-term stability.
During source selection, both BLS news-release HTML requests returned
HTTP 403. The public series API worked without credentials. No release
timestamp was available from either API series.

| Usable reading | Period | Observation |
| --- | --- | --- |
| Treasury | Dec 16–22, scheduled release Dec 23 at 21:15 UTC | 4.90% to 5.02%, +12 bp |
| CPI-U | Nov 2025 to Nov 2026 | 324.122 to 336.040, +3.677% |
| Unemployment | Oct–Nov 2026 | 4.1% to 4.0%, −0.1 pp |
| IVV:P | Nov 25–Dec 24, 2026 | +3.58431% adjusted |

The daily run at 15:45:31 UTC had three complete benchmark histories.
All four readings were usable. Rates and inflation indicated pressure,
while activity and the market indicated support, yielding **mixed**.
The December 28 session was still open. Both local replays passed.

## Offline checks

[The synthetic tests](../tests/test_macro.py) cover stale endpoints,
missing values, same-day cutoffs, later releases, unavailable adjusted
price vintages, changed observations, HTTP failures, conflicting signals,
tamper detection, replay, exposure gaps and unchanged action choices.
They make no claims about live coverage.
