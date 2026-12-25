# Can free sources classify the September IVV and IVE holdings?

**Stop before expanding.** For September 30, 2026, the reviewed sources
verified **0 of 504 distinct securities** at a common sector level.
All 939 filed equity rows remain unresolved. Neither fund has usable
sector bounds. The 40% test is unknown. A free issuer identifier helps
trace a position, but supplies no economic classification.

This [#99 pilot](https://github.com/beagle1903/etf-expert/issues/99)
covers only the two existing funds in [#81](https://github.com/beagle1903/etf-expert/issues/81).
It is a **qualified retrospective simulation only** under
[#84](https://github.com/beagle1903/etf-expert/issues/84). The later
copies may differ from what was public on December 6, 2026. Strict
handoff and backtests remain disabled.

## Offline evidence from the two originals

The audit replays the [#77 sector baseline](nport-sectors-2026-12-23.md),
[#93 paired exports](paired-holdings-2026-12-24.md) and
[#97 statement comparison](ive-statements-2026-12-24.md). It checks the
filing row, ISIN and printed NAV percentage against the earlier matches.
Each fund keeps its own weights. The LEI check tests character format
and the MOD 97 checksum only. Registration, historical validity, issuer
linkage and business activity require separate evidence.

| September 30 filing measure | IVV | IVE |
| --- | ---: | ---: |
| All positions / outside the EC sample | 508 / 5 | 439 / 3 |
| EC rows with unique ISIN within fund | 503 | 436 |
| LEI checksum passes / distinct passing strings | 490 / 487 | 425 / 423 |
| LEI missing / malformed | 13 / 0 | 11 / 0 |
| NAV % on rows passing the checksum | 98.508059071650 | 97.024191588103 |
| NAV % on rows missing LEI | 1.337442801048 | 2.779640288036 |
| Verified / unresolved sector rows | 0 / 503 | 0 / 436 |
| Classified / unresolved EC NAV % | 0 / 99.845501872698 | 0 / 99.803831876139 |

All 939 EC rows show the issuer category `CORP`. This cannot separate
sectors. There is no explicit holding-level SEC registrant CIK in these
rows. The additional identifier fields contain 503 internal asset IDs
for IVV and 27 SEDOLs for IVE. The trust CIK identifies the filer.
The [#93 exports](paired-holdings-2026-12-24.md) have labels on every
matched row, including identical strings on all 435 shared ISINs, but
lack a verified taxonomy release, effective assignment and reuse grant.

| Mutually exclusive ISIN groups | Shared EC | IVV only | IVE only |
| --- | ---: | ---: | ---: |
| Same passing LEI in both filings | 423 | — | — |
| LEI in just one of the two observations | 3 | — | — |
| Passing LEI on a single-fund holding | — | 66 | 0 |
| No LEI in any EC observation, excluding the right | 9 | 2 | 0 |
| Disputed right, missing IVE LEI | — | — | 1 |
| **Total** | **435** | **68** | **1** |

No shared EC row pair had two different passing LEIs. Of the three
one-sided gaps, two are missing in IVV and one in IVE. None was filled.
In total, 492 ISINs have at least one passing string, 489 distinct
strings in all. Three strings each recur across two different ISINs.
The filings distinguish Alphabet A/C, Fox A/B and News Corp A/B in IVV.
IVE also holds the latter two class pairs. Each class retains a separate
row and weight. No issuer-level aggregation or name-based join was used.

**The right stays disputed.** IVE row 399 records the contingent right
as EC at 0.000007906216% of NAV. Its export has a sector label and no
readable weight. IVV row 222 reports the same ISIN as OTHER / Right at
0.000003226470%, with an LEI. It accounts for the extra IVV export
equity row. The [statement schedule](ive-statements-2026-12-24.md)
lacks ISINs and places a right under a different industry heading.
Keep IVE's frozen row unresolved and IVV's row outside EC. Neither the
LEI nor the label transfers. The other excluded rows comprise three
short-term investments and a future in IVV, two short-term investments
and a future in IVE. All eight exclusions remain in the private audit.

## Free routes reviewed on December 25

**Identity.** [GLEIF and ANNA](https://www.gleif.org/en/lei-data/lei-mapping/download-isin-to-lei-relationship-files/)
describe daily instrument-to-entity links with participating numbering
agencies and limits on legacy coverage. The saved page listed seven
files dated December 18–24. No September 30 entry was visible there.
This says nothing about other archives. [GLEIF's open data notice](https://www.gleif.org/en/about/open-data/)
describes CC0 access. [LEI-CDF 3.1](https://www.gleif.org/content/4_lei-data/1_access-and-use-lei-data/2_level-1-data-lei-cdf-3-1-format/lei-cdf_version_3.1-documentation.html)
describes legal entity reference data. Neither a CDF format version nor
a mapping file date establishes a sector release. No effective bridge
from these share classes to SEC registrants was verified. The
[SEC ticker associations](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
are updated periodically with explicit scope and accuracy caveats.

**Issuer industry alternative.** The [SEC financial statement files](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets)
were listed through September 2026. Their [documentation](https://www.sec.gov/files/financial-statement-data-sets.pdf)
includes EDGAR SIC information. A [registrant SIC](https://www.sec.gov/search-filings/standard-industrial-classification-sic-code-list)
describes a business type. The SEC review office is administrative.
A filing date or quarter does not establish the code's effective
interval. Even with dated identities and codes, grouping compatible
codes under the [1987 SIC divisions](https://www.osha.gov/data/sic-manual)
would measure NAV by broad business division, for example manufacturing.
It would require a reviewed SEC-code crosswalk, treatment of unmatched
codes and a separately approved threshold. No crosswalk was applied.

**Another possible grouping.** The [French 12 industry portfolios](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_12_ind_port.html)
use an annual June assignment. For September 2026 that would use the
June 2026 grouping based on prior-year Compustat SIC with June CRSP
fallback. A September EDGAR code cannot reproduce that rule. No free
permitted security-level membership file or underlying licensed inputs
were verified. This would measure concentration in those annual industry
groups. It cannot answer the existing sector question. The
[GICS History product](https://www.spglobal.com/content/dam/spglobal/mi/en/documents/general/GICS-History-Brochure.pdf)
still lacks a verified free grant for this use. No alternative was adopted.

### Collection record

The private plan at 08:13:59 UTC allowed 20 minutes and USD 0. The
review closed at 08:15:49 UTC. Only public documentation was consulted.
First publication times for the reviewed pages and any qualifying
classification release remain unknown.

- From 08:14:07 to 08:14:19, six web searches with two queries each
  and two calls opening five official references used all eight calls.
  Limits were 60 seconds, six results, 3,000 tokens and 24 KiB saved per
  call, 192 KiB saved total. The 8,873-byte log retains URLs, times and
  notes. The provider controlled transport. Excerpts are leads only.
- Two direct GETs allowed 30 seconds each, 15-second socket timeout,
  two seconds apart, 2 MiB plus one detection byte each, 4,194,306 bytes
  total. Stop the route on denial, redirect, error, oversize, time or
  terms concern. At 08:14:39 OSHA returned 403. Stopped at headers,
  no body saved. Only the earlier provider view informed the division
  review. GLEIF returned 200 at 08:14:41–44, 216,584 bytes retained.
- No retries, credentials, paid calls or access workarounds. Skipped
  previously denied direct SEC routes, off-date archives, broader
  downloads and data with unverified rights. No classification rows
  were acquired. Hashes cover saved evidence only.

## Decision and repeatability

The [filings](nport-overlap-2026-12-23.md) show 100.102203253534% and
100.043847165606% of NAV in signed positions. Liabilities, collateral,
funds, derivatives and unresolved balances prevent a conservative gross
upper bound. The exports disagree on 932 quantities, and #97 retains
the second IVE balance and futures conflict. No normalization or net
residual can fix these gaps. The filing-only common equity minimum
remains **58.028009972196%**, above 50%, excluding the right. Exact and
upper overlap and combined-source comparability remain unknown.

For each original the [#84 search](https://github.com/beagle1903/etf-expert/issues/84)
covered NPORT-P and NPORT-P/A from September 30 00:00 through December
22 02:53:30 Eastern. IVV was filed and indexed November 27 and IVE
November 25. Both were collected December 22. No applicable amendment
was seen among 171 trust filings. First dissemination, full corrections
and withdrawals, and exact historical versions remain unknown.

**Reopen on this pair first** if a free release permits local processing
and replay, identifies the sector level and version, and dates both the
security-to-issuer link and sector assignment through September 30.
Record publication, acquisition, hashes and interval conventions.
Reject stale or contradictory links and retain all unmatched weight.
A methodology change needs separate approval. Before scaling for
selection, also reconcile the books and demonstrate valid NAV bounds.
Under the [existing rule](portfolio-rules.md), test every sector and
an unseen sector against the full equity sleeve. Fail if any lower
bound exceeds 40%, pass only if every conservative upper bound is at
most 40%, otherwise retain unknown. Zero mapped NAV measures coverage.

Rebuilding the active snapshot and saved simulation preserved 5,856
requests, 354 researched, 336 comparison-ready and 168 eligible.
The saved three-position simulation is unchanged. The frozen #93
holdings assessment still records zero supported and zero selected.
All 10,859 prior run files matched across two SHA-256 inventories,
including the active pointer, profile and allocation history.

### Private offline replay

Use the installed Windows project, the original sibling runs required
by #97, and the separate ignored #99 source directory. The replay
checks the saved collection records and GLEIF listing. It cannot
reconstruct historical data from current websites. No network step.

```powershell
$runs = 'D:/cdx-dev/etf-expert/data/runs'
$source = 'D:/cdx-dev/etf-expert-99/data/runs/sector-99-20261225'
$out = "$source/check-$([guid]::NewGuid().ToString('N')).json"
.venv/Scripts/python -B -m etf_expert.sector_feasibility $runs $source $out
if ($LASTEXITCODE -ne 0) { throw 'Sector audit failed' }
if ((Get-FileHash $out).Hash -ne 'bc33047d3971f486e33ada40ac6e3538289c9d11e9aded4ce688dca98f38498c') {
    throw 'Sector audit drift'
}
.venv/Scripts/python -B -m pytest --no-cov -q tests/test_sector_feasibility.py tests/test_nport_sectors.py tests/test_paired_holdings.py tests/test_ive_statements.py
```

| Private artifact | SHA-256 |
| --- | --- |
| Plan | `f4853b3625373795678dd21bcdb89433461c474e4c5e5fe2c935f65f95981070` |
| Web notes | `f22371f1c69d5baec6050e3abdd27b303f2a5db4324319e82ebcd5d66921cc51` |
| GLEIF listing | `decbf9066cb02975bf9ae0047b068c612d52c906efa2a22d906f12839ce06d2e` |
| Manifest including both HTTP logs and skips | `708ca44bc12212402d1c59f76786b215c437a88f38a5e9aeab6a2e3ae84a33d0` |
