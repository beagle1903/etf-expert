# Daily ETF briefing

Ask `$etf-expert:daily` for the last completed US session. The plugin returns
a short chat summary and links the full local reports. The same briefing
works from the installed CLI in a fresh checkout. It needs no account,
policy, research pool, holdings, previous run or allocation.

```powershell
etf-expert daily collect
etf-expert daily collect --symbols VTI SPY
etf-expert daily collect --watchlist my-list.txt --as-of 2026-12-25
```

For [optional US macro context](macro.md), supply a saved snapshot with
`--macro FOLDER`. The briefing freezes that input for offline replay. A
historical run excludes later macro vintages and later-collected adjusted
prices from the regime assessment. Check its coverage separately from the
regular close and trend tables.

With `--news FOLDER`, a verified [fund news report](fund-news.md) for the
same as-of date is frozen into the briefing. It shows notices published
or effective after the previous session, including pending changes. A
missing or unverified listing stays outside news coverage. Check search
gaps separately from price alerts. Daily replay needs no news folder.

## Which funds are covered?

Every run requests three US-listed equity ETFs as reference points. These
are market proxies with distinct exposures.

| Benchmark | Exposure |
| --- | --- |
| [IVV](https://www.ishares.com/us/products/239726/ivv) | Large US companies |
| [VB](https://advisors.vanguard.com/investments/products/vb/vanguard-morningstar-small-cap-etf) | Small US companies |
| [VEA](https://advisors.vanguard.com/investments/products/vea/vanguard-ftse-developed-markets-et) | Developed markets outside the US |

For a saved watchlist, put whitespace-separated symbols such as
`VTI SPY IVV:P` in `data/runs/daily/watchlist.txt` (UTF-8). Without that file
the default is benchmarks only. An explicit list or file replaces the saved
list for one run. Neither changes the saved file. Use the [daily prices
syntax](daily-prices.md) to pin a venue. Empty, malformed and duplicate
entries within a supplied list fail before collection. A benchmark on the
list appears once with both roles and retains the requested venue pin.

## Reading the briefing

The default date is today in New York. The [session calendar](daily-prices.md#calendar-and-completion)
covers 2024 through 2028 and must contain two completed sessions. Weekends,
holidays and pre-close runs use the most recent completed pair. The as-of
date limits observations. Historical queries use the version of the data
available at collection time.

New briefings request up to 22 completed sessions in the same call per
symbol. The [trend table](signals.md) shows adjusted averages, returns,
RSI changes and crossings, with excess returns ranked against IVV on
NYSE Arca. Check its separate coverage before interpreting a rank.
An older gap can prevent a trend comparison even when the latest pair
is complete. Earlier two-session briefings still replay as originally saved.

For a separate [watchlist radar](radar.md), pass the saved briefing
folder to `etf-expert radar`. It checks for a rebound after a pullback,
using a compatible proxy for each listing. It keeps the original
watchlist separate from benchmarks added for context.

- **Price** compares USD market closes. **Adjusted** compares Yahoo adjusted
  closes for the same dates. For both, the percentage is 100 times the
  difference divided by the earlier value. A distribution can make these
  measures differ. The three largest nonzero absolute adjusted changes
  lead the research list, with ties in request order.
- **Rise** and **drop** flag an absolute adjusted change of at least 2%.
  This fixed attention threshold is independent of any investor policy.
  A flag invites investigation. It does not establish a cause or imply a trade.
- **Data gap** means the pair failed validation or a close was missing.
  The row retains available prices, errors and the source outcome.
  It contributes no return or movement alert. HTTP 403 or 429 stops the
  batch and leaves explicit skips. A partial ranking only covers verified pairs.
- **Alert changes** compare the latest verified briefing in this history
  with an as-of date no later than the requested date, breaking ties by UTC
  cutoff. This can be another run for the same session. A first run labels
  current alerts new. Previously flagged moves that cannot be assessed,
  removed symbols and changed venues remain unassessed for that comparison.
  A resolved data gap means the new pair is complete. No earlier quote is reused.

## Local evidence and offline replay

Each collection writes a new folder under `data/runs/daily/` named by
as-of date and UTC cutoff. Use `--history PATH` to isolate a separate list
and comparison history. The last line of output gives the run folder.
Replay with that folder, for example in PowerShell after a default run.

```powershell
$latest = Get-ChildItem data/runs/daily -Directory | Sort-Object Name | Select-Object -Last 1
etf-expert daily replay $latest.FullName
```

- `briefing.md` and `briefing.json` contain the result, per-symbol sources
  and UTC request times. Skips have no collection timestamp.
- `inputs.json` freezes watchlist membership and the prior report digest,
  session, cutoff, venues and alerts. `prices/` holds the underlying
  [daily snapshot](daily-prices.md#reading-a-snapshot), including raw bodies.
- Replay rebuilds the snapshot and briefing offline and checks the saved
  outputs byte for byte. The run folder is sufficient. If the latest
  comparison run fails verification, collection stops before requesting
  data. Restore the evidence or start a separate history.

Exit 0 means complete coverage of the last pair, 1 means partial or
failed pair data, and 2 indicates an input, file or verification error.
Check `signals.status` in new reports for longer-window coverage.

## Live check on December 26, 2026

With `--symbols SPY`, the CLI requested IVV, VB, VEA and SPY from Yahoo
between 15:55:58 and 15:56:01 UTC. All four returned both closes for
December 23 and 24. The first briefing identified the December 25 holiday
and December 26 weekend. No adjusted move crossed 2%. The saved report
replayed offline with SHA-256
`9ac01e758277096889261551d439d74f4b278943430b903eaae0b2a9831d001f`
for `briefing.json`. This checks one session pair and four listings only.
