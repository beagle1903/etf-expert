# IVE September statements · December 24, 2026

**Keep IVE out of holdings selection. Stop this collection route.** The
[issuer statements](https://www.ishares.com/us//literature/semi-annual-financial-statements/safs-b-ishares-domestic-etfs-09-30-en.pdf)
confirm a second share count, a second NAV and both export futures counts.
A 250,000-share difference explains nearly all of the NAV gap arithmetically.
The records do not identify a particular order, reconcile the books at one
cutoff or establish usable upper bounds. No historical sector links passed.

This [#97 investigation](https://github.com/beagle1903/etf-expert/issues/97)
under [#81](https://github.com/beagle1903/etf-expert/issues/81) is a
**qualified retrospective simulation only** under
[#84](https://github.com/beagle1903/etf-expert/issues/84). Later-collected
records may differ from those public on December 6, 2026. Exact historical
versions remain unknown. Strict backtests and historical handoff stay disabled.

## Two September 30 balances

The unaudited group PDF names iShares S&P 500 Value ETF, ticker IVE, on
the cover. Printed page 77 puts IVE third, between Growth and Small-Cap
600 Value. Pages 65 and 83 independently show the same net assets.
The [#95 diagnostic](ive-reconciliation-2026-12-24.md) paired the
[filing](https://www.sec.gov/Archives/edgar/data/1100663/000094040026047639/0000940400-26-047639-index.htm)
with the [fact sheet](https://www.ishares.com/us/literature/fact-sheet/ive-ishares-s-p-500-value-etf-fund-fact-sheet-en-us.pdf)
and [September export](https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite=us-ishares&locale=en_US&portfolioId=239728&userType=individual&asOfDate=20260930&component=holdings).
The share count in the first column comes from both issuer files.

| Measure in USD except shares | N-PORT and issuer share count | Statements | Difference |
| --- | ---: | ---: | ---: |
| Assets | 48,269,999,122.73 | 48,377,771,679 | 107,772,556.27 |
| Liabilities | 66,791,506.46 | 117,511,640 | 50,720,133.54 |
| Net assets | 48,203,207,616.27 | 48,260,260,039 | 57,052,422.73 |
| Shares | 211,250,000 | 211,500,000 | 250,000 |
| Implied NAV per share | 228.18086446 | 228.18089853 | 0.00003407 |

Both quotients round to the printed USD 228.18. Using unrounded inputs
gives two related checks.

1. At the first implied price, 250,000 shares are worth **57,045,216.11**.
   That leaves **7,206.62** of the NAV increase beyond the share change.
2. The export's matched positions exceed their filed values by
   **56,777,481.15**. Subtracting that increase from the implied share
   value leaves **267,734.96**, within four cents of the **267,735**
   receivable for shares sold on page 77. Subtracting the position
   increase and printed receivable from the actual NAV change leaves
   **7,206.58**. This check mixes export cents and statement whole dollars.
   The receivable is already in assets. Neither calculation adds it again.

Page 92 records investments on execution dates for financial reporting.
[Form N-PORT, General Instruction A](https://www.sec.gov/about/forms/formn-port.pdf#page=2)
uses the period-end NAV basis, which can reflect trades on the following
business day. The [SEC discussion](https://www.sec.gov/files/rules/final/2024/ic-35308.pdf#page=130)
supports a possible timing difference. Page 93 describes exchange closing
prices for listed equities with fallbacks and settlement or trade prices
for futures. The export warns about vendor prices and dates. None gives
a timestamped reconciliation for IVE.

Pages 102–103 describe creation units, in-kind and cash settlement, and
receivables or payables for delayed delivery. IVE sold 11.60 million shares
and redeemed 20.75 million over six months, a net decrease of 9.15 million
(USD 2,087,248,534 decrease on pp. 83 and 103). N-PORT reports monthly
flows. Neither identifies a September 30 basket, pending order, settlement
or the source of the four-cent agreement.

## What the schedule confirms

Pages 60–64 contain 435 common stocks worth 48,165,421,959 and one
Level 3 right worth 3,811. The total of **48,165,425,770** exceeds the
export's equity total by 0.50. The two sets of 436 quantities are unique
within each source and identical when sorted. Comparing values in that
order after rounding the export half up to dollars gives 412 equal,
16 printed one dollar lower and eight one dollar higher. The largest
unrounded absolute difference is 0.71. This tests numeric consistency
only. The PDF lacks row ISINs. No names or quantities were used to
assign identities.

The 250,000 difference equals the [#95 trial](ive-reconciliation-2026-12-24.md#share-quantities)
that fits all 432 changed rows. All four unchanged quantities appear
in the schedule. The table keeps the earlier ISIN-based comparison
separate from the printed observations.

| #95 ISIN | Unchanged units | Trial increase | PDF page containing that quantity |
| --- | ---: | ---: | ---: |
| US04621X1081 | 81,281 | 95 | 62 |
| US12503M1080 | 84,889 | 100 | 60 |
| US436CVR0216 | 381,105 | 450 | 64 |
| US0200021014 | 420,093 | 495 | 62 |

**Instrument conflict.** Page 64 lists 381,105 TPG CVR units under Rights
and Capital Markets. Pages 65–66 confirm Level 3. For ISIN US436CVR0216,
IVE filed HOLOGIC INC- CVR under EC and the export labels it Equity and
Health Care. [IVV's filing](https://www.sec.gov/Archives/edgar/data/1100663/000207169126029094/0002071691-26-029094-index.htm)
uses TPG, Inc., CVR and OTHER / Right for that same ISIN.
[Hologic's announcement](https://www.hologic.com/about/press-release/blackstone-and-tpg-complete-acquisition-hologic)
corroborates a contingent right. The schedule cannot independently
link that row to the identifier. Treat the frozen 436 as the EC comparison
population. Do not promote the right to common stock, infer a sector or
rewrite the prior results. The other three exceptions also remain unexplained.

### Futures and margin

Page 65 shows long contracts expiring December 18, 2026. Statement
notionals are in thousands. The export gives dollars and prints zero
market value for both contracts.

| Contract | Filed count | Statement and export count | Statement USD thousands | Export USD | Statement cumulative P/L USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Russell 1000 Value E-Mini | 674 | 749 | 91,947 | 91,947,240 | −1,816,367 |
| Nasdaq 100 E-Mini | absent | 3 | 1,842 | 1,841,925 | +260 |

At the [#95 common mark](ive-reconciliation-2026-12-24.md#futures-and-cash)
the extra 75 Russell contracts represent 9,207,000. The Nasdaq position
adds 1,841,925 of reported notional. The statements support the export
counts but give no trades explaining either difference. Filed Russell
unrealized P/L was −1,821,698.71. Pages 66 and 97 distinguish cumulative
P/L (−1,816,107 across both statement contracts, included in earnings)
from the day's variation margin payable (307,818) and pledged cash
(6,237,360). Adding notional or charging cumulative losses again would
misstate NAV.

### From investments to net assets

| Statement component, pp. 65 and 77 | Signed USD |
| --- | ---: |
| Long-term investments | 48,165,425,770 |
| Institutional cash fund | 109,912,438 |
| Treasury cash fund | 58,330,054 |
| **Investments subtotal** | **48,333,668,262** |
| Cash and pledged futures cash | 303 + 6,237,360 |
| Lending income and capital shares sold receivable | 30,496 + 267,735 |
| Dividends receivable, unaffiliated and affiliated | 37,359,861 + 207,662 |
| Collateral on securities loaned | −109,870,041 |
| Advisory fees and variation margin payable | −7,333,781 − 307,818 |
| **Net assets** | **48,260,260,039** |

Other assets of 44,103,417 less liabilities give the printed −73,408,223.
There is no redemption payable in IVE's column. The Institutional fund
footnote attributes all or part to lending collateral. Its 42,397 excess
over the collateral liability does not establish a one-to-one match.
Pages 96–97 show 106,235,725 on loan against 106,203,213 cash after
capping collateral by counterparty, leaving 32,512 in that table.
The table excludes excess collateral. Loaned securities remain in investments.

The [filed balances](ive-reconciliation-2026-12-24.md#futures-and-cash)
include 57,124,272.68 on loan, 59,186,712.93 in the collateral position,
58,330,054.07 in the other fund and 6,245,360 separate cash. Signed
positions plus cash exceed filed NAV by 27,381,100.37. The export shows
43,929,522.05 in the Treasury fund, 43,757,289.22 cash and the same
6,237,360 futures margin as the statement. Its total of 48,259,349,940.77
falls **910,098.23** short of statement NAV. These are different presentations.
Neither net difference bounds gross omissions.

## Exposure and sector decision

Investments alone are **100.1521%** of statement NAV before futures.
Liabilities, collateral reinvestment, fund holdings, the right, missing
export weights and inconsistent books preclude the
[nonnegative NAV model](holdings-evidence.md). Do not normalize, net,
substitute the schedule denominator or use a net residual as unresolved
gross weight. Recomputing the minima of the two filings' printed weights
on 435 common EC identifiers gives **58.028009972196%**, above the 50%
cap. The disputed right was already outside that intersection. This
[filing-only lower bound](nport-overlap-2026-12-23.md) is conditional on
the originals. Combined overlap, a usable upper bound and both sector
bounds remain unknown.

Of 436 IVE EC rows, 425 have LEI-shaped strings, 423 distinct, and 11
show N/A. This checks format only. Two strings each recur twice.

| Free route reviewed | Missing evidence |
| --- | --- |
| [SEC SIC list](https://www.sec.gov/search-filings/standard-industrial-classification-sic-code-list) and [financial statement data](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets) | Registrant industry codes lack demonstrated September security-to-registrant links and a common sector definition. |
| [GLEIF ISIN–LEI files](https://www.gleif.org/en/lei-data/lei-mapping/download-isin-to-lei-relationship-files/) | Entity identity alone supplies no classification. No dated path through registrant IDs to sectors was verified. |
| [OSHA SIC divisions](https://www.osha.gov/data/sic-manual) and [Census concordances](https://www.census.gov/naics/concordances/concordances.html) | The 1987 SIC hierarchy and industry crosswalks do not assign these securities to a versioned sector release. |
| Issuer schedule and export | Industry headings and sector strings lack a verified common level, version, effective security mapping and reuse permission. |

**Zero of 436 sector links verified.** The 40% sector cap cannot be
decided. Resume only with a free, dated reconciliation of the share
basket, positions, lending and derivatives across the two books or a
permitted effective sector release with security links. More copies of
the same exports would leave these gaps.

## Live acquisition on December 24

The private plan opened at 18:06:38 UTC with 25 minutes and USD 0.
It allowed eight official issuer GETs over 480 seconds, two seconds
apart, 35 seconds per request, 16 MiB plus one detection byte per body,
32 MiB total and up to three counted redirects. Stop on denial, error,
truncation or oversize. From 18:07:06 to 18:07:46 the product link
returned 302 (zero bytes), the selected IVE viewer returned 200
(57,351 bytes) and its PDF returned 200 (720,703 bytes). Total 778,054
bytes. Five GETs unused. No direct failures, retries or new N-PORT calls.
The November 25 Last-Modified header cannot establish first publication.

Six free web calls at 18:08:48–18:09:20 exhausted twelve query slots.
Limits per call were six results, 3,000 tokens, 60 seconds and 48,000
saved UTF-8 bytes, 288,000 total. Logged upper bounds sum to 229,896
bytes. The provider controlled transport. The private search log records
queries, times, URLs and notes. Web excerpts were leads only. No web
originals or sector dataset were acquired. Collection closed at 18:10:24
with no paid calls, purchases or access workarounds.

## Offline verification on December 25

Replayed [#95](ive-reconciliation-2026-12-24.md) byte for byte, including
[#93](paired-holdings-2026-12-24.md) and the filing history. IVE is
product 239728, series S000004312, class C000012042. N-PORT
0000940400-26-047639 was accepted November 25 at 15:37:46 Eastern,
indexed that day and collected December 22. The saved search of 171
trust filings for both forms from September 30 at 00:00 through December
22 at 02:53:30 Eastern found no applicable amendment. First dissemination,
corrections and withdrawals remain incompletely observed. No window
extension. The fact sheet was collected December 13 and the export
December 24. Public links may change.

The private manifest pins the acquisition, PDF, extracted text and prior
diagnostic. A separate extraction reproduced all 116 saved pages.
The command below uses those pages and the original sibling runs from
the installed Windows checkout. It creates a new file exclusively.

```powershell
$run = 'D:/cdx-dev/etf-expert/data/runs/ive-97-20261224'
$out = "$run/check-$([guid]::NewGuid().ToString('N')).json"
.venv/Scripts/python -B -m etf_expert.ive_statements $run $out
if ($LASTEXITCODE -ne 0) { throw 'Statement replay failed' }
if ((Get-FileHash $out).Hash -ne 'b22ae5079720c06274d95f3c9e8f4f6c901777684667e76fa803495301845b59') {
    throw 'Statement diagnostic changed'
}
```

| Private artifact | SHA-256 |
| --- | --- |
| Manifest | `274757bdbe770abfaa1e7da305032c092342ec188e1626a98a9bd3bf64b08e2b` |
| PDF | `d392634360eb830fdfcb7657c47801f6fee15f296b0c96b63633f6e4adc77aa7` |
| Prior diagnostic | `fc0466a0203c128f0a4b28a51eb313e2d3518a9a8ba3c982877fc52172d029bd` |

The separate assessment and risk replay matched both
[#93 hashes](paired-holdings-2026-12-24.md#private-replay) with the
same five-position profile, 180-day limit, 50% overlap and 40% sector
caps. Of 5,856 requested listings, 354 were researched, 336 comparison-ready
and 168 eligible. Of those, 158 lacked a source, eight lacked usable dated
NAV evidence and two required multiple-source review. Zero supported,
zero of 45 cached pairs comparable, zero pairs or sets tested in selection,
zero selected. Status remained `unknown_evidence`. Both budgets stayed
unallocated. All 10,823 pre-existing run files matched their SHA-256
inventory, including the active pointer, profile and allocation history.
No fee fallback, publication or allocation changes.
