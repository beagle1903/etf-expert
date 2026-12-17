# iShares holdings review · 17 December 2026

**Limit to research** for [#61](https://github.com/beagle1903/etf-expert/issues/61).
The public holdings table supplies an ISIN for every row typed `EQUITY`.
Both funds have missing market weights and the printed weights fail a
same-day net asset check. IVV–IVE overlap bounds remain **unknown**.
Keep sector comparisons unknown too. No production adapter or policy change.

## Live source and identity checks

The fixed sample used 16 of 16 direct GETs on December 17 from 16:53:42
to 16:56:06 UTC. Two product pages, eight linked scripts, two latest CSVs,
two detailed downloads and two table responses all returned HTTP 200.
One attempt each, no redirects, 25-second socket timeout, 5 MiB limit
plus one detection byte. No truncation or transport errors. Two separate
web-reader checks confirmed the product titles. The [evidence record](ishares-holdings-2026-12-17.json)
lists the direct URLs, timestamps, lengths, SHA-256 hashes and results.

| US fund | Product ID | Fund CUSIP | Fund ISIN | Observation |
|---|---:|---|---|---|
| [IVV · iShares Core S&P 500 ETF](https://www.ishares.com/us/products/239726/ishares-core-s-p-500-etf) | 239726 | 464287200 | US4642872000 | Dec 16 |
| [IVE · iShares S&P 500 Value ETF](https://www.ishares.com/us/products/239728/ishares-s-p-500-value-etf) | 239728 | 464287408 | US4642874089 | Dec 16 |

Each fund name and symbol matches one saved US listing. The page context,
request, JSON `productId`, `pageScopeData.portfolioId`, ticker, fund name
and internal fund ticker link the data to the product. The fund identifiers
above come from page disclosures. Security identifiers come separately
from the JSON rows.

The pages initialize `HoldingsWrapper` on the All tab for 20261216.
Following the v3 holdings component in the product bundle revealed two paths.

- The **Detailed Holdings and Analytics** button uses `productPageUrlUtils`
  and `apiHost` to request BlackRock's `v1/get-fund-document` with
  `component=holdings`. Despite the spreadsheet icon, each attachment was
  a CSV identical byte for byte to that product's `latest-holdings.csv`.
  Neither contains an ISIN column or NAV basis declaration.
- The **All** table uses `useFetchDataV2` and `ProductPageAjaxUtils` to
  request iShares' `v2/get-product-data` with `component=holdings.all`.
  Under `componentsByNameMap.holdings.containersByNameMap.all`,
  `dataPointsByNameMap.asOfDate.value` agrees with each CSV's printed date.
  The parallel row arrays add ISIN, CUSIP and SEDOL. Only the CSV has
  Market Currency. All 16 shared formatted fields matched in source order
  on all 951 rows, including missing-value markers.

This verifies the full All-tab export with its CSV footer. It does not
establish a complete accounting of assets and liabilities. The pages'
holding counts of 505 and 434 exclude cash and certain derivatives and
match the Equity asset-class counts. IVV includes a warrant in that class.
The December 15 pilot CSVs observed December 11. They were hash-checked
and excluded from the comparison. December 16 is one day before collection
and ten days after the saved profile date. Do not backfill December 6.

## Security coverage and exceptions

| December 16 observation | IVV | IVE |
|---|---:|---:|
| All rows | 512 | 439 |
| Distinct checksum-valid ISINs | 506 | 435 |
| Missing ISINs | 6 | 4 |
| Invalid / duplicate ISINs within fund | 0 / 0 | 0 / 0 |
| Explicit EQUITY rows with valid ISIN | 504 of 504 | 434 of 434 |
| Of those, rows with a printed market weight | 503 | 433 |
| Cash / collateral / money market | 1 / 4 / 1 | 1 / 2 / 1 |
| Index futures / warrants | 1 / 1 | 1 / 0 |

All missing ISINs are on cash, collateral and futures. Money market
positions and the warrant have ISINs but remain outside direct equity.
No ticker or name matching, share-class merging or look-through. Two IVV
tickers and one IVE ticker repeat across equity and collateral. An ISIN
checksum only checks the printed code. The issuer's classifications and
economic exposures have no independent security-master verification.

Both funds omit market weight on the future, one unlisted equity and
at least one collateral row. IVV also omits it on the warrant. IVE omits
it on cash, where quantity is negative and market value is zero.
The futures have zero market value and positive notional exposure.
Keep every null and signed quantity. Neither a blank nor a dash means zero.
Sector labels lack a verified taxonomy and version.

## Weight test

| December 16 diagnostic | IVV | IVE |
|---|---:|---:|
| Printed market weight sum / missing rows | 99.98 / 6 | 100.00 / 4 |
| Printed notional weight sum / missing rows | 100.02 / 5 | 99.99 / 3 |
| Sum of market values, USD millions | 808,413.102 | 47,334.530 |
| Net assets of fund, USD millions | 785,461 | 47,302 |
| Market weights inconsistent with net assets | 169 of 506 | 8 of 435 |
| Notional weights inconsistent with net assets | 172 of 507 | 25 of 436 |

Both fields behave as **percentage points**. Every numeric weight is in
range and within 0.005 points of 100 times the corresponding row value
divided by that column's sum. This tests scale without changing any weight.
Neither field explicitly declares its denominator. The CSV disclosure says
vendor prices used for these calculations can differ from NAV valuation
prices and may come from a different date.

For the NAV check, allow ±$0.005 on each printed value, ±$500,000 on the
page's rounded fund net assets and ±0.005 percentage points on the weight.
Count a mismatch only if the possible ratio and printed weight intervals
are disjoint. For example, IVV's first row gives 8.149% of net assets
against 7.92 printed. The sums near 100 therefore cannot establish NAV
coverage. No normalization, substitution of notional weights or inferred
residual cash. Reconsider only with explicit, reconciled NAV weights,
documented scope and treatment of missing weights and instruments under
the [holdings evidence rules](holdings-evidence.md).

## Offline verification

Raw bodies, response metadata, one-based row diagnostics and replay scripts
stay in the local run. The tracked record contains aggregates and provenance.
Run these commands from the repository root with the original run and
December 15 pilot present.

```powershell
$run = 'data/runs/ishares-61-20261217'
.venv/Scripts/python -B "$run/replay.py"
.venv/Scripts/python -B "$run/check.py"
```

Replay verifies the response records and reproduces the diagnostics.
The existing CSV parser rejects both funds for bounds. Independent rational
arithmetic on the CSVs confirms the weight checks. Scratch changes to a
response failed verification both with and without a rewritten local hash.
At review time `replay.py --preservation` also verified the pool pointer,
all 30 active file hashes including profile, snapshot and simulation,
and 5,856 records. This optional check depends on that pool revision.
