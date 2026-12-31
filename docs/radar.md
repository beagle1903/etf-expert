# Watchlist rebound radar

Use a saved [daily briefing](daily.md) to ask which ETFs warrant a closer
look after a decline. Only the first command below makes live requests.

```powershell
etf-expert daily collect --symbols SPY IWM SCHF
$run = Get-ChildItem data/runs/daily -Directory | Sort-Object Name | Select-Object -Last 1
etf-expert radar $run.FullName
etf-expert radar $run.FullName --json
```

The radar verifies the briefing and its [price evidence](daily-prices.md)
offline. It uses the saved watchlist in request order, including failures
and any explicitly requested benchmark. The three automatic references
do not increase the requested count. A benchmarks-only briefing has zero
watchlist entries. No account, policy or research pool is read or written.

For a standalone daily-prices folder, every requested listing is in scope
by default. Use `--symbols` on that folder to distinguish targets from
reference-only prices, including any missing targets. The following command
uses a snapshot covering the specified date and the preceding 21 sessions.

```powershell
etf-expert radar data/runs/watch-1 --symbols SPY VOO --benchmark IVV:P --session 2026-12-23
```

## What generates a flag?

The fixed `watchlist-rebound-v1` screen uses [adjusted USD closes](signals.md)
on completed New York sessions. Let t be the selected session, by default
the last in the snapshot. A flag requires **all four** observations below.
The thresholds are research heuristics with no claim of predictive accuracy.

| Test | Rule |
| --- | --- |
| Pullback | The close at t is at least 3% below the highest close from t−20 through t inclusive. This measures current drawdown from that high. |
| Reversal | The return from t−10 to t−5 was negative and the return from t−5 to t is positive. |
| Size of rebound | The latest one-session gain divided by the sample standard deviation of the 20 daily returns ending at t−1 is at least 1. The latest move is excluded from that baseline. |
| Relative performance | Five-session fund return minus the same-window proxy return is at least zero percentage points. |

Returns use 100 × (end / start − 1). Comparisons precede rounding. Also
check the 20-session return and excess, both measured from t−20 to t.
A bounce can coincide with a wider market recovery, leave the ETF below
its peak and still trail its proxy over 20 sessions. The explanations
surface these cautions alongside supporting observations. Prices alone
cannot establish fair value, holdings overlap or portfolio fit. Personal
decisions belong in [portfolio review](portfolio-review.md).

## Choosing a comparison

The first listing in each row is the [daily proxy](daily.md). Other
members use it. When the first listing is itself requested, it requires
the second listing as its proxy. Include that peer in the snapshot.
An explicit `--benchmark SYMBOL:VENUE` applies to every target and must
be a different verified listing in the same row. There is no fallback.

| Broad exposure | Pinned listings | Scope of comparison |
| --- | --- | --- |
| US large cap | IVV:P, SPY:P, VOO:P | [IVV and VOO](cross-venue-coverage-2026-11-22.md) and [SPY](issuer-coverage-2026-11-17.md) track the S&P 500. Small tracking differences can change the sign of excess. |
| US small cap | VB:P, IWM:P, IJR:P | [IWM](https://www.ishares.com/us/products/239710/ishares-russell-2000-etf) and [IJR](https://www.ishares.com/us/products/239774/ishares-core-sp-smallcap-etf) use different small-cap indexes. Constituents and size boundaries differ. |
| Developed ex-US | VEA:P, SCHF:P, IEFA:Z | [SCHF](https://www.schwabassetmanagement.com/products/schf) covers large and mid caps. [IEFA](https://www.ishares.com/us/products/244049/ishares-core-msci-eafe-etf) excludes Canada. Country and size differences can drive excess. |

These fixed research comparisons provide no historical holdings evidence.
Unknown exposures, venue mismatches, self-comparisons and unavailable
references stay unresolved. The radar retains any usable standalone
measures and never derives economic similarity from a name.

## Coverage and replay

Requested equals assessed plus unresolved. Flagged is a subset of assessed
and can be zero. A complete test needs 22 consecutive adjusted closes for
the fund, 21 for its proxy and nonzero prior volatility for the fund.
A gap breaks the series. No earlier price fills a missing session.
Exit 0 means full coverage, 1 means unresolved rows and 2 means invalid
inputs or failed verification.

Keep the folder and command options for replay. JSON includes the price
digest, source requests, collection times, errors, selected dates and
per-row measures. The snapshot metadata covers the entire run, including
later errors. Only observations through the selected session enter the
screen. A later download can contain revisions to earlier observations.
Selecting a historical session cannot reconstruct the provider's original
vintage or a different watchlist.

## Bounded live check

On December 31, 2026 from 11:21:23 to 11:21:29 UTC, a separate daily
collection obtained 22 sessions through December 30 for seven requested
ETFs and three references. Offline radar replay assessed SPY, VOO, IWM,
IJR, SCHF and IEFA. None qualified. VTI remained unresolved because the
screen has no total-US-market group. IWM and IJR were both more than 4%
below their recent highs, but both fell over five sessions and trailed VB.
This checks coverage and interpretation on one snapshot only.
