# Portfolio risk report

The report verifies a saved allocation by replaying its full snapshot and profile.
It reports the resulting sleeve weights, largest position, requested controls, their
effective limits and the screening evidence for the selected funds. An infeasible
allocation retains its blockers. Omitted tolerance and horizon read as unspecified.

```powershell
etf-expert collect-risk-prices portfolio.json data/runs/my-price-cache
etf-expert risk-report snapshot.json profile.json portfolio.json --prices data/runs/my-price-cache/prices.json --holdings-run data/runs/my-holdings --output risk.json
```

Use a new cache directory and a new output file. Collection returns exit code 1
if a request failed or was skipped. The report runs offline, including when either
evidence option is omitted. For a portfolio constructed with holdings caps, supply
the same evidence used for construction, including default holdings-mode caps.
The saved report identifies its mode; historical reports without a policy marker
replay explicitly with the legacy selector. If allocation replay differs, the CLI
returns exit code 2. Compare the historical allocation with its original allocator
version before interpreting differences.

## Price method

Policy `monthly-adjusted-close-v1` uses Yahoo Finance daily ETF chart responses.
The cache records the request URL, retrieval time, status and raw response hash.
The reader checks the raw hash, symbol, US listing venue, instrument type, daily
interval, exchange timezone and trading currency. It requires prices in the
profile's base currency. FX conversion and non-US price series are unsupported.
[Yahoo's adjusted close definition](https://help.yahoo.com/kb/SLN28256.html)
includes dividends and splits. Later collections can revise historical adjustments.

The window ends with the last full calendar month before the profile date. All 13
consecutive monthly closes must be available to measure 12 monthly returns. Use
the last supplied trading day in each month in New York time, within three
calendar days of month end. All funds must have the same 13 dates and positive
finite adjusted closes. Missing interior daily observations do not affect this
month-end calculation. A shared missing final trading day within the three-day
tolerance can go undetected. The report lists every observation date.

At each month end the portfolio rebalances to the saved weights, without costs,
taxes, contributions or withdrawals. Each monthly portfolio return is the sum of
the fund returns multiplied by their starting weights. Annualized volatility is
the sample standard deviation of the 12 portfolio returns times the square root
of 12. Maximum month-end drawdown is the largest percentage decline from any
previous peak in compounded portfolio wealth, including the initial value.
Losses between month ends can be larger. The short sample describes a hypothetical
historical path and provides no estimate of a future loss limit.

Issuer holdings replay supplies dated overlap bounds, sector weights, uncovered
NAV and source errors under the same evidence rules as allocation. Sector weights
use the equity sleeve denominator and also show their contribution to the full
portfolio. Unavailable evidence leaves coverage unknown. The report assigns no
overall risk grade.

## December 11, 2026 examples

Live collection retrieved daily chart responses for ITOT, IVV, VB, VEA and IUSB.
Each supplied 270 daily observations and the same 13 usable dates from November
28, 2025 through November 30, 2026. The five raw responses and retrieval metadata
are in the local `data/runs/issue42-20261211/` cache.

Offline replay produced these results from the saved allocations and cache.

| Saved allocation | Equity / bonds | Largest fund | Annualized volatility | Maximum month-end drawdown | Pairs with overlap bounds |
| --- | --- | --- | --- | --- | --- |
| December 11 ITOT / IVV / VB | 100% / 0% | 33.34% | 13.07% | 5.01% | 0 of 3 |
| December 6 IVV / VB / VEA | 100% / 0% | 33.34% | 13.62% | 6.24% | 0 of 3 |
| December 6 medium tolerance, 120 months, IUSB / IVV / VB / VEA | 60% / 40% | 40.00% | 9.27% | 4.47% | 0 of 6 |

The balanced profile met its 60% equity cap and its bond duration and credit
screens. The holdings cache left the full equity sleeve unclassified by sector
in all three examples. The latest allocation retained 5,891 candidates and each
December 6 allocation retained 5,856. The local reports are `latest.json`,
`legacy.json` and `medium-balanced.json` in the price cache directory. Each
records its input hashes, monthly returns and coverage per fund. Independent
offline reruns reproduced all three files byte for byte.
