# IVE accounting and sector evidence · December 24, 2026

**Keep IVE out of holdings selection.** A single proportional adjustment
fits all 432 changed equity quantities. It fails on the four unchanged
positions and does not explain the futures. The sources do not establish
the accounting cutoff, a conservative upper bound or an effective sector
release for the 436 securities. No wider collection followed.

This [#95](https://github.com/beagle1903/etf-expert/issues/95) follow-up to
the [paired audit](paired-holdings-2026-12-24.md) is a qualified retrospective
simulation only under [#84](https://github.com/beagle1903/etf-expert/issues/84).
Later-collected files may differ from those public on December 6, 2026.
Exact historical availability remains unknown. Strict backtests and
historical handoff remain disabled.

## What the frozen records establish

The September 30 [IVE fact sheet](https://www.ishares.com/us/literature/fact-sheet/ive-ishares-s-p-500-value-etf-fund-fact-sheet-en-us.pdf)
saved December 13 and the September export collected December 24 both
show 211,250,000 fund shares. The fact sheet reports 436 holdings and
USD 48,203.21 million in net assets, consistent at display precision
with the filed USD 48,203,207,616.27. The
[product page](https://www.ishares.com/us/products/239728/ishares-s-p-500-value-etf)
saved December 17 distinguishes its investment records from the
accounting records used for net assets. The export also warns that
vendor prices and price dates can differ from NAV valuation. Neither
disclosure gives the two September cutoff times. Public links can roll
forward. Replay uses pinned copies.

IVE is iShares Trust series `S000004312`, class `C000012042`, product
239728. N-PORT `0000940400-26-047639` was accepted November 25 at
15:37:46 Eastern, indexed that day by the provider and collected
December 22. Replaying the original and history checks found no applicable
amendment in 171 trust records for both forms from September 30 at
00:00 through December 22 at 02:53:30 Eastern. No search beyond that
window. First dissemination, complete corrections and withdrawals remain
unknown. Filing history checks do not clear cross-source conflicts.

### Share quantities

The [#93 comparison](paired-holdings-2026-12-24.md) matched all 436
direct equities by unique ISIN. Cross-multiplying USD value and shares
gave equal implied unit prices on **all 436**. The USD 56,777,481.15
increase in matched equity value is explained by quantity differences.

All 432 nonzero increases have a greatest common divisor of five shares.
Using the observed share count, the following diagnostic predicts every
changed row, with ties rounded to even.

```text
predicted increase = 5 × round(filed shares × 250,000 / (211,250,000 × 5))
```

This is an after-the-fact fit. Intersecting the half-step intervals on
the changed rows gives an implied fund-share change between approximately
249,999.81 and 250,001.05. Both 250,000 and 250,001 fit. The four
unchanged rows would have required increases of 95, 100, 450 and 495.
They remain exceptions. The calculation establishes neither the size
nor the existence of a creation, redemption or settlement event. No
quantities or weights were corrected.

### Futures and cash

The December Russell 1000 Value comparison uses the issuer price of
2,455.20 and the USD 50 multiplier in [CME Chapter 385](https://www.cmegroup.com/rulebook/CME/IV/350/385.pdf).
The filing shows a long contract position with a signed loss. Its
notional plus the unrealized result equals the value implied by the
issuer price for the **filed** count.

| Russell comparison | USD |
| --- | ---: |
| Filed notional | 84,561,938.71 |
| Filed unrealized result | −1,821,698.71 |
| Sum, also 674 × 2,455.20 × 50 | 82,740,240.00 |
| Issuer notional, 749 × 2,455.20 × 50 | 91,947,240.00 |
| Unexplained 75 contracts at that price | 9,207,000.00 |

The issuer also shows three Nasdaq 100 futures with USD 1,841,925
notional and no corresponding filed position. Both issuer futures have
zero printed market value. Neither their notionals nor the filed loss
were used to fill a NAV gap. The signed loss appears once in the sum below.

| September 30 component | Filing USD | Export USD |
| --- | ---: | ---: |
| Matched direct equities | 48,108,648,288.35 | 48,165,425,769.50 |
| Other fund / money market | 58,330,054.07 | 43,929,522.05 |
| Lending collateral fund / futures margin | 59,186,712.93 | 6,237,360.00 |
| Futures, signed carrying value / printed market value | −1,821,698.71 | 0.00 |
| Separate cash / cash row | 6,245,360.00 | 43,757,289.22 |
| Sum including cash | 48,230,588,716.64 | 48,259,349,940.77 |
| Sum less filed NAV | 27,381,100.37 | 56,142,324.50 |

Non-equity rows describe each source separately. Lending collateral
and futures margin cannot be paired or netted. The 19 loan disclosures
total USD 57,124,272.68 and were not added to positions a second time.
Filed assets less USD 66,791,506.46 of liabilities reconcile to NAV.
The position sum and separate cash still exceed NAV. Neither residual
caps gross exposure. The [two-sided model](holdings-evidence.md)
therefore remains unsupported.

## Sector evidence

The export labels cover all 436 matched rows. Testing the ten explicitly
named fact-sheet sectors at two decimal places gave the following results.
The 3.17% Other bucket remains separate. No label was inferred from it.

| Labelled values | Denominator | Named percentages matched |
| --- | --- | ---: |
| Filed direct equities | Filed NAV | 10 / 10 |
| Export direct equities | Filed NAV | 3 / 10 |
| Export direct equities | Export market value sum | 10 / 10 |
| Export direct equities | Indexed shareholder report lead | 10 / 10 |

The last two rows show why agreement at display precision cannot identify
the denominator. The available records establish neither permission to
reuse a historical classification file nor a common taxonomy, release
and effective security mapping. **Zero of 436 sector links were verified.**
The 40% sector decision and both sector bounds remain unknown.

## Live checks, separate from replay

The December 24 plan at 09:27:55 UTC allowed 20 minutes and USD 0.
Two issuer links were pinned within a ceiling of four GETs, 25 seconds
each, 120 seconds overall, 3 MiB plus one detection byte per response,
12,582,916 bytes total. The shareholder report request at 09:28:45
returned HTTP 302 with zero body bytes. The direct batch stopped.
The financial statements request was skipped. No retry or paid call.

Six free web calls from 09:28:53 to 09:29:22 used all twelve query or
page checks. Limits were five results, 2,800 tokens, 60 seconds and
48,000 retained text bytes per call, 288,000 total. The provider
controlled transport. The private log retains query parameters, links,
times and findings. No new original or classification file was obtained.

- An indexed [IVE shareholder report](https://www.ishares.com/us/library/stream-document?documentId=926190~2410979~926348~2379254~2306174~2258134~2251619~2177670~2128796&iframeUrlOverride=%2Fus%2F%2Fliterature%2Fsemi-annual-report%2Fsar-ive-en.pdf&product=I-SP5VAL-J&shareClass=NA&stream=reg)
  excerpt shows USD 48,260,260,039 in the September fund statistics,
  USD 57,052,422.73 above filed NAV. The flattened excerpt and the
  group statements wrapper do not verify the table layout or balances.
  This remains a sensitivity check only.
- [CME contract specifications](https://www.cmegroup.com/markets/equities/russell/e-mini-russell-1000-value-index/specs)
  corroborate the multiplier. They cannot establish the fund's contract
  count or its transaction times.
- [MSCI's methodology](https://www.msci.com/indexes/documents/methodology/1_MSCI_Global_Industry_Classification_Standard_GICS_Methodology_20250220.pdf)
  and its [September 1](https://app2.msci.com/webapp/index_ann/DocGet?format=html&lang=en&pub_key=Gr1B5woQLJM%3D)
  and [September 16](https://app2.msci.com/webapp/index_ann/DocGet?format=html&lang=en&pub_key=I%2Fb4bOKly0k%3D)
  announcements describe classification rules and changes. The first
  notice lists a US industry change at the September 30 close. It
  supplies no complete release linked to the 436 ISINs. No security
  was matched by company name.

## Decision and replay

One fund investigated, zero new NAV-supported or sector-compatible
funds and zero new comparable pairs. The full [#93 cache](paired-holdings-2026-12-24.md)
still has zero comparable pairs among 45. With the unchanged five-position
profile, 5,856 requested listings yielded 354 researched, 336 comparison-ready
and 168 eligible. Of those, 158 lacked a source, eight lacked usable dated
NAV evidence and two required multiple-source review. Zero supported,
zero pairs or sets tested in selection, zero selected. Both budgets
remained unallocated. No fee fallback, purchase or publication.

The smallest useful next evidence is the September 30 IVE schedule
and balance sheet with the accounting cutoff and pending share activity.
Check the 75-contract difference, the Nasdaq position and the four
quantity exceptions against that record. Sector use separately needs
a permitted effective-dated file with version and security links.

The offline command rechecks the pinned private inputs and the paired
audit. It writes a new diagnostic only. Use the original sibling runs
and the installed Windows checkout.

```powershell
$run = 'D:/cdx-dev/etf-expert/data/runs/ive-95-20261224'
$out = "$run/check-$([guid]::NewGuid().ToString('N')).json"
.venv/Scripts/python -B -m etf_expert.ive_reconciliation $run $out
if ($LASTEXITCODE -ne 0) { throw 'IVE replay failed' }
if ((Get-FileHash $out).Hash -ne 'fc0466a0203c128f0a4b28a51eb313e2d3518a9a8ba3c982877fc52172d029bd') {
    throw 'IVE report changed'
}
```

The separate full-snapshot assessment and risk replay reproduced the
two [#93 hashes](paired-holdings-2026-12-24.md#private-replay).
All 10,788 pre-existing run files matched the prior SHA-256 inventory,
including the active pointer, saved profile and allocation history.
