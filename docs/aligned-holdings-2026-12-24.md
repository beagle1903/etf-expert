# Aligned holdings pilot · December 24, 2026

**None of the 252 five-fund combinations can be fully evaluated.**
IVV and IVE share at least 58.028009972196% of NAV in direct equity.
That alone eliminates the 56 sets containing both funds under the 50%
limit. The other 196 sets remain unknown. No set has comparable evidence
for the 40% equity-sector limit. Missing evidence cannot prove infeasibility
or support an allocation.

## Feasibility and predeclared scope

Before collection, the [#76 replay](nport-overlap-2026-12-23.md) confirmed
the two originals and the one-sided breach. Signed disclosed positions
above 100%, liabilities, derivatives, collateral and unresolved balances
prevent a conservative upper bound for either fund. [#77](nport-sectors-2026-12-23.md)
found no verified licensed September mapping for 504 distinct equity ISINs.
Even perfect classification would leave the accounting problem open.

The sealed December 16 active revision and parent evidence chain passed
`expand.load` and `expand.baseline`. Rebuilding the full snapshot and the
saved simulation reproduced both. The original December 6 USD profile
requires three equity positions, 10,000 bp total and a 25 bp expense ratio
limit. September 30 is 67 days earlier, inside the default 180 days.
Five equal 2,000 bp positions are a separate feasibility calculation.
No profile, pool or published allocation changed.

| Frozen input | SHA-256 |
| --- | --- |
| Active pointer | `35656e5d346bcd11115f364b3f0f6368517d8330328d490fe3f67426ea8f6759` |
| Snapshot | `52515f504997a69914c5362cb6cd6c7299e25fd0af416661b1d70604606acc4b` |
| Profile | `5116b45f118429d9ad085003efbfad0f0dada6d78ca37f5f9f2b55f40842d248` |
| Saved simulation | `5d60863904e8f1caa8b1f0d671df31e26d589c9358afdd89f3415c2c6648fdb3` |
| Precollection plan at 06:07:40 UTC | `03aea996d1f62d8fdb2a4ad962ae2428d82bc942d4260085131324d875affdf8` |

Ten eligible US listings total. The first eight belong to iShares Trust
(CIK 0001100663) and have September metadata in the saved #84 search.
They cover the two anchors, growth, mid and small caps, total market,
a second small-cap index and international dividends. Vanguard adds
another issuer and developed ex-US exposure with previously reviewed
[product links](vanguard-holdings-2026-12-17.md). Exposure labels describe
the sample only. VB uses CIK 0000036405 and VEA uses 0000923202.

| US symbol / venue | Product | SEC series | ETF class | September accession | Indexed in November |
| --- | --- | --- | --- | --- | ---: |
| IVV / P | 239726 | S000004310 | C000012040 | 0002071691-26-029094 | 27 |
| IVE / P | 239728 | S000004312 | C000012042 | 0000940400-26-047639 | 25 |
| IVW / P | 239725 | S000004311 | C000012041 | 0000940400-26-047657 | 25 |
| IJH / P | 239763 | S000004307 | C000012037 | 0000940400-26-047659 | 25 |
| IJR / P | 239774 | S000004313 | C000012043 | 0000940400-26-047638 | 25 |
| ITOT / P | 239724 | S000004317 | C000012047 | 0002071691-26-029118 | 27 |
| IWM / P | 239710 | S000004344 | C000012074 | 0002071691-26-029078 | 27 |
| IGRO / Z | 283737 | S000053600 | C000168437 | 0001004726-26-011084 | 23 |
| VB / P | 0969 | S000002845 | C000007798 | 0000036405-26-000662 | 27 |
| VEA / P | 0936 | S000004386 | C000051262 | 0000923202-26-000212 | 27 |

All ten symbols occur once across **5,856** US listings, including
failed and unknown screens. Each matches the pinned venue, currency,
strategy, exposure and unique known class identifier. The 354 populated
identities were checked for collisions. The other 5,502 have no class
identifier, so undetected aliases cannot be ruled out. The private plan
keeps exact identifiers, source URLs and class links. Vanguard accessions
came from the subsequent search. The [June indexes](sec-nport-2026-12-13.md)
had established both classes before collection.

## Live findings

From 06:08:04 to 06:08:39 UTC on December 24, all 12 GETs returned
HTTP 200, totaling 3,520,732 bytes. Each of the six new iShares products
used the [reviewed BlackRock CSV and iShares All table routes](ishares-holdings-2026-12-17.md)
with `asOfDate=20260930`. Limits were one GET per URL, 25 seconds per
socket operation, 5 MiB plus one detection byte each, 62,914,572 bytes
total, two seconds between attempts, no retries or redirects. Stop the
affected host for denial, rate limiting, redirect, transport failure or
oversize. No skips or substitutions. No paid service or API credits used.

| Fund | CSV rows | Invalid or missing weights | Sum of readable printed % | Valid ISIN rows in table |
| --- | ---: | ---: | ---: | ---: |
| IVW | 155 | 1 | 99.97 | 152 |
| IJH | 416 | 13 | 99.97 | 409 |
| IJR | 652 | 42 | 100.06 | 644 |
| ITOT | 2,463 | 0 | 98.48 | 2,450 |
| IWM | 1,992 | 1 | 100.11 | 1,984 |
| IGRO | 578 | 1 | 100.08 | 546 |

The titles, product IDs, table tickers and September dates match.
IWM's directory name ends in “Index Fund” and the issuer title ends
in “ETF”. The 14 or 16 shared columns agree in source order except
for 22 whitespace-only name differences, retained by row. The 6,185
checksum-valid ISIN rows among 6,256 include non-equities and repeats.
No export establishes NAV basis, taxonomy and version, or first publication
by December 6. Three printed totals exceed 100%. ITOT's complete weight
column still leaves the denominator unverified. No rescaling, name joins
or sector inference.

Four queries in two bounded web searches (up to six results per call,
provider-managed transport, no file downloads) surfaced SEC index excerpts
for [VB](https://www.sec.gov/Archives/edgar/data/36405/000003640526000662/0000036405-26-000662-index.htm)
and [VEA](https://www.sec.gov/Archives/edgar/data/923202/000092320226000212/0000923202-26-000212-index.htm).
The VEA excerpt shows November 27 filing and 14:16:03 acceptance.
VB's filing date remains unverified in the excerpt. No applicable amendment
surfaced. This search cannot reconcile Vanguard filing histories.
Previously denied direct SEC routes were left alone. No new originals
were downloaded.

## Offline evidence and exclusions

The December 22 [#84 search](https://github.com/beagle1903/etf-expert/issues/84)
covered both forms for iShares from September 30 at midnight through
December 22 at 02:53:30 Eastern. It reconciled 171 filings, 90 for
September, with no applicable amendments observed. All eight iShares
links match by series, class and ticker. The saved November 27 ingestion
log also matches both Vanguard accessions as NPORT-P, accepted at 14:15:52
and 14:16:03 Eastern respectively. It supplies no Vanguard amendment search.

Only IVV and IVE pass the independent original, identity, date, integrity,
indexing and amendment gates. The other eight lack verified originals.
Complete corrections, withdrawals, first dissemination, exact historical
versions and latest confirmed versions remain unknown for all ten.
Strict handoff and backtest use stay false. [#87](https://github.com/beagle1903/etf-expert/issues/87)
is independent.

| Coverage stage | Listings |
| --- | ---: |
| Pinned / retrieved / parsed, including off-date files | 10 / 10 / 10 |
| Retrieved and parsed for September 30 | 8 |
| Verified original and direct equity lower bound | 2 |
| Supported by two-sided NAV bounds | 0 |
| Compatible sector basis | 0 |

| Fund | Observation | Source rows | Disclosed NAV % | Resolved direct NAV % | Classified NAV % | Unknown noncash NAV % |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| IVV | Sep 30 | 508 | 100.102203253534 | 99.845501872698 | 0 | 100 |
| IVE | Sep 30 | 439 | 100.043847165606 | 99.803831876139 | 0 | 99.987043683795 |
| IVW | Sep 30 | 155 | ? | ? | ? | ? |
| IJH | Sep 30 | 416 | ? | ? | ? | ? |
| IJR | Sep 30 | 652 | ? | ? | ? | ? |
| ITOT | Sep 30 | 2,463 | ? | ? | ? | ? |
| IWM | Sep 30 | 1,992 | ? | ? | ? | ? |
| IGRO | Sep 30 | 578 | ? | ? | ? | ? |
| VB | Nov 30 | 1,304 | ? | ? | ? | ? |
| VEA | Nov 30 | 4,214 | ? | ? | ? | ? |

Here `?` means unknown. IVV and IVE have zero verified classification
coverage. Their separate cash shares are 0% and 0.012956316205%. Neither
accounting remainder bounds gross exposure. Both sector bounds are
unknown for every fund. VB and VEA retain the [December 17 feeds](vanguard-replay-60.md)
with five and eight missing or invalid weights. They miss September 30
and lack verified scope and NAV basis. No November comparison was substituted.

**All 45 pairs.** IVV/IVE has a 58.028009972196% lower bound from 435
shared equity ISINs, unknown upper and unknown exact overlap. Every
other pair has unknown lower, upper and exact overlap. All sector
comparisons remain unknown. The private report lists each pair with
blockers and each five-fund set with failed and unknown pairs. Normal
selection uses only two-sided evidence. The separate research report
can reject a pair from a verified lower bound alone.

Normal selection returned `unknown_evidence` with 5,856 requested,
354 researched, 336 comparison-ready, 168 eligible, zero supported
and zero selected. The ten cache entries are unusable for selection
and 158 eligible symbols have no source in the cache. All candidate
screens and reasons matched the saved simulation. Both budgets remained
unallocated in this assessment. All 10,337 prior run files matched
their SHA-256 inventory, including the pointer and 30 active files.

## Offline replay

Use the installed project in a checkout with the private run and the
four sibling #83, #84, #76 and #77 directories documented in the earlier
reviews. In another worktree set `$run` to the absolute private run path.
The 66-file manifest pins the precollection plan, search notes, collector,
inputs, original responses, request logs and normal cache. The new
`nport-research` adapter accepts only the two exact XML digests and
reviewed URLs for offline diagnostics. It always withholds bounds from
selection. The normal cache uses unedited CSV bytes for the six new
funds and keeps the All tables alongside it for cross-checking. The
two retained November feeds keep their original request records with
the September date requirement applied separately on replay.

The pilot rechecks #76 and #77 against the originals and history evidence
and refuses changed inputs. Only this replay can add the independent
lower-bound rejection to the normal cache results. On Windows all three
outputs reproduced byte for byte. The research report SHA-256 is
`a30dc564ead6a404c1048afbdf9cbd32fef6ee2e6641c943c3b06a1ce2c0b007`.

```powershell
$run = 'data/runs/aligned-78-20261224'
$check = "$run/check-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $check -ErrorAction Stop | Out-Null
$cli = '.venv/Scripts/etf-expert.exe'
.venv/Scripts/python -B -m etf_expert.aligned_holdings $run "$check/report.json"
if ($LASTEXITCODE -ne 0) { throw 'Pilot verification failed' }
Copy-Item "$run/cache" "$check/cache" -Recurse -ErrorAction Stop
& $cli holdings replay "$check/cache"
if ($LASTEXITCODE -ne 0) { throw 'Cache verification failed' }
& $cli allocate "$run/inputs/snapshot.json" "$run/inputs/profile.json" --holdings-run "$check/cache" --output "$check/assessment.json"
if ($LASTEXITCODE -ne 1 -or (Get-Content "$check/assessment.json" -Raw | ConvertFrom-Json).status -ne 'unknown_evidence') {
    throw 'Unexpected selection result'
}
foreach ($file in 'report.json','assessment.json','cache/holdings-report.json') {
    $hash = (Get-FileHash "$check/$file" -ErrorAction Stop).Hash
    if ($hash -ne (Get-FileHash "$run/$file" -ErrorAction Stop).Hash) { throw $file }
    Write-Output "$file $hash"
}
```

The synthetic checks in `tests/test_aligned_holdings.py` cover collisions,
input substitution, product and date errors, simultaneous unknowns and
breaches, and the equity-sleeve denominator. They do not claim additional
live coverage. To improve the result, obtain permitted complete originals
with individual history checks, establish defensible upper bounds and
verify a licensed common historical classification. The issuer files
alone do not meet those requirements.
