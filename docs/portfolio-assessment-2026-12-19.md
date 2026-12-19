# Saved portfolio reassessment · 19 December 2026

**Allocation withheld (`unknown_evidence`).** The saved profile requires three
US equity funds. None of the 168 eligible listings had usable dated holdings
in the supplied cache. The separate assessment leaves USD 1,000.01 initial
and USD 99.99 recurring fully unallocated. The saved fee-based simulation
still holds ITOT (33.34%), IVV (33.33%) and MLRG (33.33%).

## What changed

The December 16 pool was active at execution. The comparison below uses
the **same** snapshot and December 6 profile on both sides. The profile
specifies 100% equity, three positions, USD and a 25 bp expense ratio cap.
The assessment applies the [holdings policy](portfolio-rules.md) with a
50% pairwise overlap limit and a 40% sector limit within equities.

| Stage | Saved simulation | Holdings assessment |
| --- | ---: | ---: |
| Requested | 5,856 | 5,856 |
| Researched | 354 | 354 |
| Comparison-ready | 336 | 336 |
| Screen-eligible | 168 | 168 |
| Supported by holdings | Not evaluated | 0 |
| Selected | 3 | 0 |

All 5,856 listing keys, screening decisions and reasons matched. Of these,
168 passed, 157 failed and 5,531 remained unknown. Among the 168 passes,
162 had no source in this cache and six had partial evidence. The allocator
stopped before testing combinations. Neither limit has a demonstrated breach.

The [December 15 pilot](https://github.com/beagle1903/etf-expert/issues/62)
had 244 researched, 226 comparison-ready and 158 eligible. The increases
of 110, 110 and 10 came from the intervening pool revisions. This offline
assessment made no issuer requests, expanded no listings and published no pool.

## Evidence available for the comparison

These are earlier issuer observations. All dates are in 2026. Collection
dates are UTC. The cache uses the December 17 review date and a 31-day
window. Allocation separately checks observations against **December 6**.
Later collection cannot establish what was available on that date.

| Fund | Observed | Collected | Rows | Missing or invalid weights | Days relative to profile |
| --- | --- | --- | ---: | ---: | ---: |
| VB | Nov 30 | Dec 17 | 1,304 | 5 | −6 |
| VEA | Nov 30 | Dec 17 | 4,214 | 8 | −6 |
| IVV | Dec 16 | Dec 17 | 512 | 6 | +10 |
| IVE | Dec 16 | Dec 17 | 439 | 4 | +10 |
| ITOT | Dec 11 | Dec 13 | 2,424 | 0 | +5 |
| MLRG | Dec 11 | Dec 13 | 496 | 2 | +5 |

- [Vanguard](vanguard-replay-60.md) included equities, reserves and
  derivatives. VB and VEA pass the observation date check. Publication
  timing, scope, instrument treatment and the NAV denominator remain
  unverified. Both resolved NAV weights are null.
- [iShares](ishares-holdings-2026-12-17.md) supplied later observations
  for IVV and IVE. The reviewed JSON provides identifiers, but the
  weights disagree with same-day net assets. The CSVs remain the replay
  inputs. Both postdate the profile.
- The [December 13 cache](holdings-selection-2026-12-13.md) supplied
  ITOT and MLRG to cover the other saved positions. Both observations
  also postdate the profile. All four CSVs lack an explicit NAV basis
  and security ISINs. The parser resolved no CSV positions, so actual
  NAV coverage remains unknown. No weights were normalized.

All 15 pairs among the six funds have null lower, upper and exact overlap
values. This includes all three pairs in the saved simulation. No fund
supplies usable weights with a compatible, versioned sector taxonomy.
The saved portfolio's full equity weight (10,000 bp) remains unclassified.
The new assessment has no selected pairs or invested sleeve to measure.

## Repeat the offline comparison

The ignored local directory `data/runs/assessment-62-20261219/` contains
the frozen inputs, raw cache, source hashes and full reports. A fresh
checkout alone lacks the private run files. The cache combines copies of
the two #60 requests, the two #61 CSVs with original request metadata and
the two older requests above. Each fund uses its latest reviewed export
from these runs. Earlier IVV exports remain in their original runs. Request times, raw
bytes, lengths and hashes were preserved. No issuer files were edited.

At execution, `expand.load` verified the sealed pointer and
`expand.baseline` verified the publication chain, rebuilt the snapshot
and reproduced the saved simulation. The pointer and all 30 active file
hashes matched before and after replay, including profile, snapshot and
simulation. To repeat against this revision after the pool changes, use
the frozen copies below. For a new assessment, resolve and validate the
active revision again and use a new output directory.

Run in PowerShell from the repository root with the installed CLI. The
manifest pins the saved pointer, profile, snapshot, simulation, cohort
and six request records with raw responses. Only the withheld allocation
expects exit code 1. The two risk reports replay their respective modes
without a price refresh. `changes.md` compares all candidate decisions.

```powershell
$run = 'data/runs/assessment-62-20261219'
$cli = '.venv/Scripts/etf-expert.exe'
$manifest = "$run/inputs.json"
if ((Get-FileHash $manifest).Hash -ne '9ab1f3d447299cb60255f0a206a2afa27282697fc3dfdd6a344612ee5a07c85e') {
    throw 'Unexpected input manifest'
}
$hashes = Get-Content $manifest -Raw | ConvertFrom-Json
$out = "$run/replay-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path "$out/cache" -ErrorAction Stop | Out-Null
foreach ($file in $hashes.PSObject.Properties) {
    $path = Join-Path $run $file.Name
    if ((Get-FileHash $path -ErrorAction Stop).Hash -ne $file.Value) { throw $path }
    if ($file.Name -like 'cache\*') { Copy-Item $path "$out/cache" -ErrorAction Stop }
}
$s = "$run/inputs/snapshot.json"
$p = "$run/inputs/profile.json"
$old = "$run/inputs/simulation.json"
$new = "$out/assessment.json"
& $cli holdings replay "$out/cache"
if ($LASTEXITCODE -ne 0) { throw 'Holdings replay failed' }
& $cli allocate $s $p --selection-mode holdings --holdings-run "$out/cache" --output $new
if ($LASTEXITCODE -ne 1 -or (Get-Content $new -Raw | ConvertFrom-Json).status -ne 'unknown_evidence') {
    throw 'Unexpected assessment result'
}
& $cli risk-report $s $p $old --holdings-run "$out/cache" --output "$out/saved-risk.json"
if ($LASTEXITCODE -ne 0) { throw 'Saved simulation replay failed' }
& $cli risk-report $s $p $new --holdings-run "$out/cache" --output "$out/risk.json"
if ($LASTEXITCODE -ne 0) { throw 'Assessment replay failed' }
& $cli compare --before $s $old $p --after $s $new $p --output "$out/changes.md"
if ($LASTEXITCODE -ne 0) { throw 'Comparison failed' }
foreach ($name in 'cache/holdings-report.json','assessment.json','saved-risk.json','risk.json','changes.md') {
    $actual = (Get-FileHash "$out/$name" -ErrorAction Stop).Hash
    if ($actual -ne (Get-FileHash "$run/$name" -ErrorAction Stop).Hash) { throw $name }
    Write-Output "$name $actual"
}
```

Repeated Windows runs reproduced all five files byte for byte.
The assessment SHA-256 was
`29c1f087e11aa09dc49b70f3b5fc768a767ad6fa85cb92a68ef4270fffd4abdc`.
The comparison SHA-256 was
`d9ca044293db4c098e758d2b44cd04f48700bb7117de395e373f1041ebc49a50`.
