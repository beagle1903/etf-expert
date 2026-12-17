# Vanguard holdings review · 17 December 2026

**Limit to research** for [#59](https://github.com/beagle1903/etf-expert/issues/59).
Both feeds now pass the 31-day observation test. Neither establishes full
coverage or NAV weights. The VB–VEA overlap bounds and comparable sector
weights remain unknown under the [evidence rules](holdings-evidence.md).
No allocation, eligibility or adapter change.

## Live evidence

The [six response records and aggregate diagnostics](vanguard-holdings-2026-12-17.json)
include URLs, UTC times, byte counts and SHA-256 hashes. The plan fixed two
US product pages, two feeds and the linked [portfolio component](https://funds-web-components.cdn.web.vanguard.com/portfolio-composition.js)
and [common module](https://funds-web-components.cdn.web.vanguard.com/common-CBxxiw7Y.js)
before collection. One GET each, 25-second socket timeout, 5 MiB limit
plus one detection byte, no redirects or retries. All six returned HTTP 200
between 10:41:24 and 10:41:42 UTC. Separate web-reader opens of the two
pages returned titles only.

| US product | ETF ID and feed | Class CUSIP | Dec 15 pilot · Oct 31 rows | Dec 17 · Nov 30 rows |
|---|---|---|---:|---:|
| [VB · Vanguard Morningstar Small-Cap ETF](https://investor.vanguard.com/investment-products/etfs/profile/vb) | [0969](https://investor.vanguard.com/irr/funds/profile/0969-AdditionalFundData) | 922908751 | 1,301 | 1,289 |
| [VEA · Vanguard FTSE Developed Markets ETF](https://investor.vanguard.com/investment-products/etfs/profile/vea) | [0936](https://investor.vanguard.com/irr/funds/profile/0936-AdditionalFundData) | 921943858 | 3,890 | 3,881 |

Each name and ticker matches one US listing in the saved universe. In
`data-vgn-funds-profile`, the dashboard's `associatedFundIds.etfFundId`
matches the dashboard and overview fund IDs. Both are ETF classes of
multi-class funds. The component requests `{fundId}-AdditionalFundData`
and reads `holdingDetails`. Each response's sibling `historicalPrice.ticker`
matches the page's portfolio ticker. Keep the URL and profile with the
response because the holdings block alone lacks class identity.

**Dates.** Both `holdingDetails.asOfDate` values advanced from October 31
(45 days old on December 15, 36 on December 6, 47 on December 17) to
November 30 (17 days old on December 17, six on December 6). The new
observations align and were accessible by December 17. First publication
is unknown. The pages describe a general 15-calendar-day index fund delay
with ETF exceptions and possible daily disclosures. Neither that schedule
nor HTTP dates establish availability for the saved December 6 profile.
Do not backfill that decision.

**Scope.** Equity row counts match each page's November 30
`numberOfStocks`. These are detailed lists, but `disclaimer_holding_details`
allows omissions including temporary cash and equity index products.
Neither full portfolio coverage nor a reconciliation of liabilities is
established. The separate `portfolioCompositionFile` contains a basket ID
and `CRRD` code. Vanguard describes expected creation/redemption transfers
for authorized participants. Exclude the basket from holdings evidence.
No basket was downloaded.

**Weight definition.** The component labels `marketValuePercentage` as
“% of fund”. The disclosure discusses total assets for individual top-ten
positions and net assets for an aggregate top-ten statistic. Neither
defines this detailed field. No reviewed source specifies its denominator.

**Sectors.** Both profiles carry an ICB footnote with an Other exception.
Only VB exposes a November 30 `weightedExposures.sectorExposure` table.
VEA marks it unavailable. Weighted equity summaries exclude temporary
cash and equity index futures. Neither response supplies row sectors or
a verified taxonomy version. No sector comparison or crosswalk.

## Offline checks on saved responses

| Array | Rows | Printed sum (%) | Absent weights | Valid ISIN rows / distinct | Absent ISINs |
|---|---:|---:|---:|---:|---:|
| VB equity | 1,289 | 98.78 | 4 | 1,288 / 1,288 | 1 |
| VB reserves | 8 | 1.15 | 1 | 0 / 0 | 8 |
| VB derivatives | 7 | 0.09 | 0 | 0 / 0 | 7 |
| VEA equity | 3,881 | 95.18 | 8 | 3,877 / 3,873 | 4 |
| VEA reserves | 18 | 1.59 | 0 | 0 / 0 | 18 |
| VEA derivatives | 315 | 0.72 | 0 | 3 / 3 | 312 |

All present ISINs passed syntax and checksum. Four VEA equity codes each
occur twice. Retain both rows per group. All present weights were numeric
percentages. Sums omit missing fields and retain printed zeros, including
2,067 VEA equity zeros. They measure neither resolved NAV nor residual cash.

Both equity arrays include REITs and rights. VEA also includes preferred
shares, depositary receipts and warrants. Reserves include cash and currency.
Neither equity nor reserve array shows negative quantities, values or weights.
Both derivative arrays include index contracts and portfolio swaps.
VEA has 154 negative quantity and value rows (136 FX, 18 spot), including
78 negative weights and 76 printed as `-0.00%`. No explicit short flag
establishes economic direction. Do not infer a long-only portfolio or net
derivatives against stocks.

### Test of the NAV hypothesis

For every equity row with a printed weight, compare the interval for
`100 × marketValueBaseCurrency / net assets` with the printed percentage.
Assume nearest rounding, allowing ±$0.50 per position, ±$0.05 billion
on each November 30 asset figure and ±0.005 percentage points on each
weight. Count disjoint intervals even after allowing all three tolerances.

| Fund | Tested | Fund net assets · misses | ETF class net assets · misses |
|---|---:|---:|---:|
| VB | 1,285 | $175.9B · 133 | $78.1B · 1,262 |
| VEA | 3,873 | $301.8B · 143 | $223.5B · 1,280 |

Intersecting the same per-row constraints on a hypothetical common
denominator gives roughly $178.012–178.028B for VB. VEA's required minimum
($306.863B) exceeds its maximum ($306.742B). Neither NAV series fits under
these assumptions. The calculation cannot establish an alternative basis
or Vanguard's actual rounding method.

For [#60](https://github.com/beagle1903/etf-expert/issues/60), retain the
linked identity, observation and collection dates, array, row index,
`securityType`, raw `isin`, `shareQuantity`, `marketValueBaseCurrency` and
`marketValuePercentage` for diagnostics. Keep missing values, duplicates
and signed entries. Require explicit scope and denominator evidence,
reconciled weights and instrument treatment before using overlap. Sector
use also needs row classifications and a compatible version. No normalization.

### Local replay

Raw responses, metadata, plan, one-based exception indexes and scripts
stay local under the ignored run directory. The tracked JSON contains
aggregates only. Keep the December 15 pilot for the historical check.

```powershell
$run = 'data/runs/vanguard-59-20261217'
.venv/Scripts/python -B "$run/replay.py"
.venv/Scripts/python -B "$run/check.py"
```

Replay checked lengths and hashes and reproduced both JSON outputs byte
for byte. Integer and rational checks independently reproduced the weight
sums and denominator tests. A one-byte change in a scratch copy failed
verification. At review time `replay.py --preservation` verified the active
pointer, all active file hashes including the profile, snapshot and
simulation, all 5,856 records and the recorded pilot files. That optional
check depends on the pool remaining at this revision.
