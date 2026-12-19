# US equity issuer coverage pilot | December 19, 2026

[Issue #65](https://github.com/beagle1903/etf-expert/issues/65) tested one
unresolved listing per priority issuer. **BBUS and FLIN became comparison-ready
in the offline candidate. No fund gained or lost eligibility.** Neither had
a dated `expense_ratio` claim. Reuse the JPMorgan and Franklin PDF routes
for research. Require separate evidence of the requested fee before counting
either route as a way to grow eligibility.

## Correcting the coverage estimate

Start with the 354 researched rows of the December 16 simulation. For each
blank `evidence.fee_and_exposure_source.issuer`, compare the document host
with the fund brand in the pinned listing name. All 42 agreed. The table
attributes the source for this analysis only. A brand match cannot prove
share-class identity or economic exposure.

| Source brand | Label present | Added by host and name | Researched |
| --- | ---: | ---: | ---: |
| iShares | 235 | 23 from www.ishares.com | 258 |
| Vanguard | 58 | 10 from fund-docs.vanguard.com | 68 |
| State Street | 12 | 4 from www.ssga.com | 16 |
| Strive | 5 | 0 | 5 |
| Schwab | 1 | 2 from www.schwabassetmanagement.com | 3 |
| Invesco | 0 | 2 from www.invesco.com | 2 |
| ProShares | 0 | 1 from www.proshares.com | 1 |
| Franklin Templeton | 1 | 0 | 1 |
| Fidelity and JPMorgan | 0 | 0 | 0 |
| **Total** | **312** | **42** | **354** |

iShares and Vanguard account for 326/354 (92.1%) after attribution, up
from 293/354 (82.8%) on explicit labels alone. The three Schwab records
were SCHD, SCHG and SCHR, all unresolved. Franklin's FLJP was already
comparison-ready. The denominator includes bonds.

## Live collection and review

At 18:52:33 UTC, before fund-specific searches, I fixed the four-fund roster
shown in the [route file](../data/issue-65.json) in issue order.
All four were unique, unresearched US listings
with unknown fees in the saved pool. Broad US index funds test Schwab
and JPMorgan, a US sector fund tests Fidelity, and an India fund tests
Franklin's country series. This is a route test with one example per
issuer. It cannot estimate issuer-wide success rates.

All four were planned and attempted, with zero shortfall, retries or
substitutions. The table lists request starts on December 19 in route order.
Eleven requests returned HTTP 200. The Fidelity PDF request failed before
an HTTP response.
Quote headers explicitly showed USD for the named listing on December 18.
The pinned US directory supplied venue codes P (NYSE Arca) and Z (Cboe BZX).
Stock Analysis supplied secondary quote checks only. These later checks
cannot establish historical trading conditions on December 6.

| Listing | Requests started at 18:54 UTC (seconds) |
| --- | --- |
| SCHB · NYSE Arca | 08.107 catalogue, 10.082 filing, 10.619 quote |
| FDIS · NYSE Arca | 11.120 PDF, 11.628 quote |
| BBUS · Cboe BZX | 12.012 PDF, 13.031 exchange, 14.603 quote |
| FLIN · NYSE Arca | 15.007 sheet, 16.535 prospectus, 18.365 product, 18.912 quote |

**SCHB**. The [Schwab catalogue](https://www.schwab.com/etfs/invest-in-etfs) ties SCHB to the Dow Jones U.S. Broad Stock Market Index. September 30 operating expense ratio (OER) was 3 bp. The [SEC filing](https://www.sec.gov/Archives/edgar/data/1454889/000110465926020685/tm266454-1_497k.htm) shows 3 bp total annual fund operating expenses on February 27, 282 days old. Neither document established CUSIP or ISIN.

**FDIS**. The [Fidelity sheet](https://institutional.fidelity.com/app/proxy/content?literatureURL=%2F9585926.PDF) was visible through web search. September 30 showed CUSIP 316092204, MSCI USA IMI Consumer Discretionary 25/50 strategy and 8.4 bp each gross and net. Local certificate validation failed (unable to get local issuer certificate). No saved issuer bytes, so the entire review stayed null.

**BBUS**. [JPMorgan's sheet](https://am.jpmorgan.com/content/dam/jpm-am-aem/americas/us/en/literature/fact-sheet/etfs/FS-BBUS.PDF) dated November 30 showed CUSIP 46641Q399, Morningstar US Target Market Exposure Index and 2 bp each gross and net. The [Cboe redirect](https://www.cboe.com/markets/us/equities/market-statistics/listings/symbols/BBUS/) confirmed the fund and index. The quote showed BATS in the header and Cboe BZX in its exchange field.

**FLIN**. [Franklin's September 30 sheet](https://www.franklintempleton.com/forms-literature/download/FLIN-FF) showed CUSIP 35473P769, ISIN US35473P7693 and FTSE India RIC Capped Index. Its 19 bp TER refers to the [August 1 prospectus](https://www.franklintempleton.com/forms-literature/download-preview/FLIN-PSUM), which showed 19 bp total annual operating expenses. Both labels were retained separately with August 1 observations.

The monthly BBUS file differed in date from the indexed search result.
Use the saved document date. The FLIN product HTML returned only a loading
page, so web-only gross and net figures were excluded. For SCHB the public
catalogue and filing avoided repeating the earlier [403 on the product
route](expansion.md#december-6-2026-observations). No direct Schwab Bynder
sheet was located. Use this catalogue for discovery only and obtain a
class identifier and compatible dated fee elsewhere. For FDIS, verify
the certificate chain or use an official filing in a future batch.
Keep TLS verification enabled.

## Offline candidate and replay

The fixed US/USD profile uses December 6, 2026, a 180-day limit, a 25 bp
`expense_ratio` cap and no gross fallback. The unsupported SCHB OER is
preserved separately in `other_fee_evidence`. A low number on a different
basis cannot pass this screen.

| Full cohort | Saved | Candidate |
| --- | ---: | ---: |
| Requested | 5,856 | 5,856 |
| Researched | 354 | 357 |
| Comparison-ready | 336 | 338 |
| Unresolved | 5,520 | 5,518 |
| Eligible | 168 | 168 |
| Selected | 3 | 3 |

| Issuer | Researched | Comparison-ready | Unresolved change | Eligible gains / losses | Selected change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Schwab | 3 → 4 | 0 → 0 | 0 | 0 / 0 | 0 |
| Fidelity | 0 → 0 | 0 → 0 | 0 | 0 / 0 | 0 |
| JPMorgan | 0 → 1 | 0 → 1 | −1 | 0 / 0 | 0 |
| Franklin Templeton | 1 → 2 | 1 → 2 | −1 | 0 / 0 | 0 |

Of four attempted, three met the tool's researched definition, two became
comparison-ready, two remained unresolved and none qualified or were selected.
Both decision and evidence changes covered only SCHB, BBUS and FLIN. All
772 prior attempts plus the 12 new attempts survived. No extraction errors
occurred. The Fidelity transport failure is in the attempt log.
Historical `legacy_fee` selection retained ITOT, IVV and MLRG with identical
position records and cash budgets. This replay makes no holdings assessment.

## Verification and effort

Selection through worksheet save took 270.36 seconds (18:51:28.564 to
18:55:58.923 UTC), including baseline checks, discovery, inspection and
manual review. The 12 CLI requests took 11.20 seconds summed, including
local extraction. Web search time is included only in the overall clock.
Check took 41.45 seconds and offline replay 35.58 seconds. Replay verified
the saved bytes. No publication was performed.

The local batch is `data/runs/pool/issuer65-20261219`. Its adjacent
`.roster.json` records the pre-search cutoff and `.audit.json` contains the
attributions. The batch retains raw responses, timestamps, hashes, errors,
worksheet, effort and validation logs. Input snapshot SHA-256 was
`52515f504997a69914c5362cb6cd6c7299e25fd0af416661b1d70604606acc4b`.
With the original local cache, replay from the repository root using

```powershell
.venv/Scripts/etf-expert.exe expand replay data/runs/pool data/runs/pool/issuer65-20261219
```

The [routes](../data/issue-65.json) document the live requests. Downloading
them again can yield different editions. Keep the reviewed candidate
separate from the active pool and saved allocations.
