# Five-position holdings assessment · December 24, 2026

**Allocation withheld (`unknown_evidence`).** None of the 168 eligible
listings had enough holdings evidence for selection. The allocator filled
zero of five positions and assigned zero weight. Both budgets remained
fully unallocated at **USD 1,000.01 initial** and **USD 99.99 recurring**. The evidence cannot establish
whether five funds could meet both caps.

This is a **qualified retrospective simulation only** under
[#84](https://github.com/beagle1903/etf-expert/issues/84). Later-collected
files may differ from those public on December 6, 2026. Exact historical
availability remains unknown. Strict backtests and historical handoff
remain disabled. [#87](https://github.com/beagle1903/etf-expert/issues/87)
is independent. Research and replay made zero network calls. No data was refreshed,
no purchases were made and no allocation was published.

## From the full universe to the search

| Stage | US listings |
| --- | ---: |
| Requested | 5,856 |
| Researched | 354 |
| Comparison-ready | 336 |
| Unresolved for comparison | 5,520 |
| Screen-eligible | 168 |
| Holdings-supported search subset | 0 |
| Compatible sector evidence | 0 |
| Selected | 0 |

The 5,520 unresolved listings include 5,502 unresearched and 18 researched
without comparison-ready evidence. Screening is a separate decision.
168 passed, 157 failed and 5,531 were unknown. All listing keys, identities,
screening decisions, reasons and supporting evidence matched the saved
simulation. The snapshot retained all 772 historical attempts, including
66 with errors.

Of the 168 passes, 158 had no source in the supplied cache. The other
ten had no usable dated NAV evidence. Selection stopped before comparing
pairs or testing combinations. The allocator reported the following blocker.

> Insufficient usable dated NAV holdings for the requested positions. Supply --holdings-run evidence; candidate exclusions and missing sources are reported.

Risk replay confirmed the withheld result. Both cap checks remain unknown.
Volatility and drawdown are unavailable without an invested portfolio.

## What changed

Verification covered the sealed December 16 pool and its parent evidence
chain. Rebuilding the snapshot and saved simulation reproduced both. The pointer, snapshot, original profile and
simulation matched both the [aligned pilot](aligned-holdings-2026-12-24.md)
and the December 20 five-position baseline. No drift was detected. All
runs use December 6, USD, the same two budgets, 100% equity and the 25 bp
`expense_ratio` cap. The run-local copy changed only the equity position
count from three to five. It matched the prior five-position profile byte
for byte. Holdings mode applied the same 180-day profile window, 50%
pairwise overlap cap and 40% sector cap within equities throughout.

| Comparison | Positions requested | Cache | Selected | Unallocated cents, initial / recurring |
| --- | ---: | --- | ---: | ---: |
| Saved fee-first simulation | 3 | Unused | 3 | 0 / 0 |
| #78 holdings | 3 | Ten files | 0 | 100,001 / 9,999 |
| December 20 holdings | 5 | Six files | 0 | 100,001 / 9,999 |
| #79 holdings | 5 | Ten files | 0 | 100,001 / 9,999 |

- **Selection mode.** The original fee-first simulation assigned 33.34%
  to ITOT and 33.33% each to IVV and MLRG. It did not test holdings
  support. At the same three positions, normal selection with the #78
  cache already withheld allocation. No fallback was used.
- **Position count.** With the same ten sources and holdings policy,
  moving from three to five left all candidate decisions, diagnostics,
  blockers and unallocated cash unchanged.
- **Evidence.** At five positions the cache grew from six to ten. Missing
  sources fell from 162 to 158. Usable coverage remained zero. The prior
  five-position assessment and risk report reproduced on the current
  code, as did the original three-position #78 assessment.

## Which evidence changed

The earlier cache used December 17 and a 31-day window. The new cache
uses December 6 and 180 days, requesting September 30 observations.
All dates below are in 2026. Collection dates are UTC.

| Funds | Change from December 20 run | Observed / collected | Evidence gap |
| --- | --- | --- | --- |
| IVV, IVE | Replaced December 16 CSVs with N-PORT originals | Sep 30 / Dec 22 | Liabilities, derivatives, collateral and unresolved balances prevent safe upper bounds. |
| ITOT | Replaced December 11 CSV | Sep 30 / Dec 24 | All weights readable. NAV basis unverified. |
| IJH, IVW | Added | Sep 30 / Dec 24 | Invalid weights and unverified NAV basis. |
| IGRO, IJR, IWM | Added | Sep 30 / Dec 24 | Printed totals exceed 100%. NAV basis unverified. |
| VB, VEA | Same raw bytes | Nov 30 / Dec 17 | Within the profile window but off the requested date. Scope, NAV basis and instrument treatment unresolved. |
| MLRG | Absent from #78 | Dec 11 / Dec 13 in prior cache | Prior observation was after the profile date. Listing retained in the full screen. |

Five requests were partial and five conflicting. No fund supplied both
usable NAV weights and compatible dated sector classifications. All 45
normal cache pairs had unknown overlap bounds and unknown sector comparisons.
The separate [#78 diagnostic](aligned-holdings-2026-12-24.md) could reject
56 of 252 sets using IVV/IVE’s 58.0280% direct-equity lower bound alone.
The remaining 196 were unknown. **The allocator evaluated zero sets.**

## Verification and private records

The Windows replay reproduced two cache reports, the three holdings
assessments, both five-position risk reports, four comparisons and the
scope record byte for byte. All 10,437 pre-existing run files matched
their SHA-256 inventory, including the active pointer and 30 active files.

| File | SHA-256 |
| --- | --- |
| Frozen input manifest | `2a8bb733ae355dec6d248ae6230b1a7f44b8aa15663111d090c1de5d1894d204` |
| Five-position profile | `b7e7888999b78bd7749c02a15aab89c5bf65f297a3f6e6806e2bdad804a420b9` |
| Assessment | `19404fcc665b01d323a31c492f77f3e4ef5208ad1d26ccb7f5d15b2d63a11064` |
| Risk report | `d7c8d7f6259e70eea8842c3c0894932a6dc76786ec42143fb44ad68957697c23` |

The private run keeps the unmodified CLI outputs for risk replay.
`assessment.scope.json` binds the retrospective qualification to both
output hashes. `assessment.json` keeps every screen and eligible exclusion,
and `cache/holdings-report.json` preserves the detailed source errors.
`changes.md` compares the saved simulation with this run. `mode.md`,
`positions.md` and `evidence.md` isolate the three comparisons above.
`run.json` records the commands, exit codes, verification and hashes.

## Reproducing the result

Use the installed Windows checkout with the private run and the CLI at
`743a949`. The frozen copies suffice for selection, risk and comparison.
The [pilot replay](aligned-holdings-2026-12-24.md#offline-replay)
separately checks the original filing and acquisition evidence. A future
pool revision need not point at this run.

```powershell
$ErrorActionPreference = 'Stop'
$run = 'data/runs/assessment-79-20261224'
$base = "$run/baseline"
$cli = '.venv/Scripts/etf-expert.exe'
$check = "$run/check-$([guid]::NewGuid().ToString('N'))"
$inputs = "$run/inputs.json"
if ((Get-FileHash $inputs).Hash -ne '2a8bb733ae355dec6d248ae6230b1a7f44b8aa15663111d090c1de5d1894d204') { throw 'Manifest changed' }
foreach ($item in (Get-Content $inputs -Raw | ConvertFrom-Json).PSObject.Properties) {
    if ((Get-FileHash (Join-Path $run $item.Name)).Hash -ne $item.Value) { throw $item.Name }
}
New-Item -ItemType Directory "$check/cache" | Out-Null
Get-ChildItem "$run/cache" -File | Where-Object Name -ne 'holdings-report.json' |
    Copy-Item -Destination "$check/cache"
& $cli holdings replay "$check/cache"
if ($LASTEXITCODE -ne 0) { throw 'Cache replay failed' }
$args79 = @("$base/snapshot.json", "$run/profile-five.json")
& $cli allocate @args79 --selection-mode holdings --holdings-run "$check/cache" --output "$check/assessment.json"
if ($LASTEXITCODE -ne 1 -or (Get-Content "$check/assessment.json" -Raw | ConvertFrom-Json).status -ne 'unknown_evidence') {
    throw 'Unexpected selection result'
}
& $cli risk-report @args79 "$check/assessment.json" --holdings-run "$check/cache" --output "$check/risk.json"
if ($LASTEXITCODE -ne 0) { throw 'Risk replay failed' }
foreach ($file in 'cache/holdings-report.json','assessment.json','risk.json') {
    $hash = (Get-FileHash "$check/$file").Hash
    if ($hash -ne (Get-FileHash "$run/$file").Hash) { throw $file }
    Write-Output "$file $hash"
}
```
