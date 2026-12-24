# Can September issuer exports complete the filings?

**Stop after IVV and IVE.** The two issuer exports per fund matched every
direct equity security in the filings. Share counts differed on 932 of
939 matched rows. Neither fund supplied a defensible upper bound or a
verified sector version. Expanding this route would add documents without
demonstrated support for either cap.

This first phase of [#81](https://github.com/beagle1903/etf-expert/issues/81)
is a **qualified retrospective simulation only** under
[#84](https://github.com/beagle1903/etf-expert/issues/84). Later-collected
files may differ from those public on December 6, 2026. Exact historical
availability and versions remain unknown. Strict handoff and backtests
remain disabled. No purchase, publication or fee fallback.

## Offline baseline and inventory

Rebuilding the active December 16 revision and its parent chain reproduced
the snapshot and saved simulation. The [#78 pilot](aligned-holdings-2026-12-24.md)
and [#79 assessment](five-position-assessment-2026-12-24.md) reproduced
byte for byte, including the cache and five-position risk report.
The December 6 profile still calls for three positions. The private
variant changes only that count to five. Both use 100% US-listed equity,
25 bp maximum expense ratio, a 180-day window, 50% maximum pairwise
overlap and 40% maximum sector weight within equities in holdings mode.

All **5,856** listings remained in both assessments. Of 354 researched,
336 were comparison-ready. Screening passed 168, failed 157 and left
5,531 unknown. The private inventory records every pass by listing key,
class identity, issuer source, observation, errors and disposition.

| Issuer | Eligible | Sep 30 original | Sep 30 export only | Nov 30 only | No cache entry |
| --- | ---: | ---: | ---: | ---: | ---: |
| iShares | 100 | 2 | 6 | 0 | 92 |
| Vanguard | 64 | 0 | 0 | 2 | 62 |
| Strive | 4 | 0 | 0 | 0 | 4 |
| Total | 168 | 2 | 6 | 2 | 158 |

The saved iShares search yielded September ticker leads for 32 of the
92 missing listings. They lack verified original and class links here.
No new candidate research. All 166 listings outside this batch were
deferred. The two November observations remain off target.

## Live batch on December 24

Only [IVV](https://www.ishares.com/us/products/239726/ishares-core-s-p-500-etf)
and [IVE](https://www.ishares.com/us/products/239728/ishares-s-p-500-value-etf)
had verified September 30 originals and pre-cutoff indexing. This made it
possible to test the issuer's **same-date** balances and labels against
filings for the first time in this pilot. The earlier December exports
and the six other September products could not supply that test.

The 09:12:50 UTC plan limited collection to one historical holdings CSV
and one All table per product via the public product download paths
documented in the [issuer review](ishares-holdings-2026-12-17.md).
Four GETs maximum, 25 seconds each, 120 seconds total, two seconds
between calls, 1 MiB plus one detection byte per body, 4,194,308 bytes
total, USD 0. Stop on error, denial, redirect, truncation, bad identity
or date. No retries, paid API, filing downloads or replacement funds.

All four returned HTTP 200 from 09:12:58 to 09:13:09 UTC. **597,223
bytes**, zero errors or skips. Each pair agreed on all 16 shared
formatted columns in source order. The raw files, notices, headers,
times, hashes and per-row comparisons stay private. The CSV notices
describe vendor pricing which may differ from NAV valuation and may
use a different price date. Publication dates and permission to reuse
the labels as a historical classification dataset remain unverified.

## Offline reconciliation of the new evidence

The audit matched only unique checksum-valid ISINs on explicit equity
rows to reconciled long USD common shares. It compared issuer quantity
to XML share balance and market value to filed USD value. Differences
below are issuer minus filing. No name, ticker, price or sector inference.

| September 30, 2026 | IVV | IVE |
| --- | ---: | ---: |
| Issuer rows / filing rows | 508 / 508 | 441 / 439 |
| Matched / filed direct equities | 503 / 503 | 436 / 436 |
| Different shares / different USD values | 500 / 500 | 432 / 432 |
| Net matched USD difference | −1,411,925,511.52 | +56,777,481.15 |
| Readable matched weights | 503 | 435 |
| Missing weights across export | 2 | 3 |
| Printed sum / residual, percentage points | 100.05 / −0.05 | 99.90 / +0.10 |
| Labelled / verified classifications | 503 / 0 | 436 / 0 |
| Verified lower and upper bounds together | No | No |

All 938 readable matched percentages were within 0.005 percentage
points of the filed percentages. That apparent precision hides the
quantity differences. IVV's differing quantities were all smaller,
IVE's all larger. The source of the difference is unresolved. IVV had
one extra issuer equity identifier. Neither that row nor cash, margins,
money market or futures were matched as direct equities. The IVE export
shows two futures versus one in the filing.

**NAV.** Both CSVs lack a verified NAV denominator. Missing weights and
IVV's sum above 100% independently block use. The
[filings](nport-overlap-2026-12-23.md) have signed sums of 100.102203253534%
and 100.043847165606%, liabilities, collateral, fund positions, derivatives
and unexplained balances. The negative IVE future remains signed. No
rescaling, netting, look-through or substitution of residual for gross
exposure. The filing-only lower bound remains 58.028009972196%, above
50%. It is conditional on those originals. The unresolved discrepancies
block combined use, and neither an upper bound nor an exact overlap follows.

**Sectors.** All 435 shared ISINs have matching nonempty labels. Across
504 distinct ISINs the approved classification count remains zero. The
holdings date and identical strings cannot establish a common taxonomy,
version, effective security mapping or usage rights. No licensed
classification was applied. The [#77 result](nport-sectors-2026-12-23.md)
stands. Both sector bounds and the 40% decision remain unknown.

**Filing history.** IVV `0002071691-26-029094` was filed and indexed
November 27, IVE `0000940400-26-047639` November 25. Both originals
were collected December 22. Separate #84 checks replayed the NPORT-P
and NPORT-P/A search from September 30 00:00 through December 22
02:53:30 Eastern, 171 trust filings, 90 September reports, zero applicable
amendments observed. No inference about later amendments, complete
corrections, withdrawals or first dissemination. The original history
decisions are preserved separately from the new cross-source conflict.

## Coverage and decision

| Scope | Funds attempted / retrieved | Aligned | Two-sided NAV | Sector-compatible | Comparable pairs / pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen #78 cache | 10 / 10 | 8 | 0 | 0 | 0 / 45 |
| New matched batch | 2 / 2 | 2 | 0 | 0 | 0 / 1 |
| Cumulative unique | 10 / 10 | 8 | 0 | 0 | 0 / 45 |

The original cache and two additional CSV records fit within the
20-fund and 40-request limits at 10 funds and 12 requests. All tables
remain separate checks. Before combining, synthetic tests exercised both
limits, ID collisions, conflicting sources, stale and wrong-date records.
Replay checked pinned inputs, unique IDs and URLs, requested date, policy,
class links, bytes and digests. Both parsed alternatives for each repeated
fund remain visible. This validates withholding on this frozen batch only.

All 5,856 candidate decisions stayed unchanged. Of 168 eligible, 158
lacked a cache entry, eight lacked usable dated NAV evidence and two
required explicit multiple-source review. **Zero supported, zero
selection pairs, zero sets tested, zero selected.** The allocator stopped
at `unknown_evidence` before the search limit. Risk replay left both caps
unknown. USD 1,000.01 initial and USD 99.99 recurring remain unallocated.
Feasibility of five positions is unknown.

The smallest useful next check is a single **IVE** accounting bridge
for September 30. Obtain a permitted explanation of the quantity cutoffs,
the second future and the signed balances, together with a documented
gross exposure bound. Require a permitted classification release with an
effective date, version and security links on that same sample. Repeat
on a second fund before expanding. Further identical exports or a new
search budget cannot supply those missing facts.

## Private replay

Use the installed Windows checkout and the original sibling runs for
#76 through #79, #83 and #84. The input manifest SHA-256 is
`153a5f5393d608aa4e8378fa1b76904aa02239f49fdd5f2af529e94945105f98`.
No collection step is needed. The combined cache preserves the original
request records. Use an unused output directory.

```powershell
$r = 'D:/cdx-dev/etf-expert/data/runs/feasibility-93-20261224'
$a = "$r/../assessment-79-20261224"
$check = "$r/check-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory $check -ErrorAction Stop | Out-Null
.venv/Scripts/python -B -m etf_expert.paired_holdings $r "$check/report.json"
if ($LASTEXITCODE -ne 0) { throw 'Paired audit failed' }
Copy-Item "$r/combined/cache" "$check/cache" -Recurse -ErrorAction Stop
$cli = '.venv/Scripts/etf-expert.exe'
& $cli holdings replay "$check/cache"
if ($LASTEXITCODE -ne 0) { throw 'Cache replay failed' }
$inputs = @("$a/baseline/snapshot.json", "$a/profile-five.json")
& $cli allocate @inputs --selection-mode holdings --holdings-run "$check/cache" --output "$check/assessment.json"
if ($LASTEXITCODE -ne 1) { throw 'Unexpected allocation result' }
& $cli risk-report @inputs "$check/assessment.json" --holdings-run "$check/cache" --output "$check/risk.json"
if ($LASTEXITCODE -ne 0) { throw 'Risk replay failed' }
foreach ($name in 'report.json','cache/holdings-report.json','assessment.json','risk.json') {
    if ((Get-FileHash "$check/$name").Hash -ne (Get-FileHash "$r/combined/$name").Hash) { throw $name }
}
```

Two independent offline builds matched all 32 deterministic files.
All 10,608 prior run files matched the pre-run SHA-256 inventory,
including the pointer, 30 active files and allocation history.

| Output | SHA-256 |
| --- | --- |
| Paired audit | `127bcdf09eb1e67cfd31b9707dd5aecd221e5587cc3f52a29e7154196233f264` |
| Combined assessment | `bc2906a4beef45795cc0eb8ad1349dd438be3262573364f23defaea36ebcf427` |
| Risk | `cb0e98d674c0ba2c848f03e219885895a58dfd0f654f1a99712794e59a2f634c` |
