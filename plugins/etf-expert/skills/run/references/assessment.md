# Offline assessment commands

Use PowerShell 7 from the checkout root. Run the blocks in the same
session. Use the specified pool if supplied. The first step verifies
the sealed pointer, publication chain, full snapshot and original simulation.
Keep failed attempts separate. Never initialize or restore a pool here.

```powershell
$ErrorActionPreference = 'Stop'
$pool = 'data/runs/pool'
$run = "data/runs/assessment-$([guid]::NewGuid().ToString('N'))"
$cli = '.venv/Scripts/etf-expert.exe'
@'
from pathlib import Path
from shutil import copyfile
import sys
from etf_expert import expand as e

pool, run = map(Path, sys.argv[1:])
run.mkdir()
base = run / "baseline"
base.mkdir()
pointer = pool / "current.json"
copyfile(pointer, base / "current.json")
state = e.load(base / "current.json")
ref = state["active"]
_, _, profile, saved = e.baseline(ref)
old = "simulation.json" if "simulation.json" in ref["hashes"] else "portfolio.json"
for name in ("cohort.json", "snapshot.json", "profile.json", old):
    target = base / ("saved.json" if name == old else name)
    copyfile(Path(ref["folder"]) / name, target)
    e.require(e.digest(target.read_bytes()) == ref["hashes"][name], name)
e.require(pointer.read_bytes() == (base / "current.json").read_bytes(), "Pool changed")
print(run, state["revision"], profile, saved["counts"],
      saved.get("selection_policy", {}).get("mode", "legacy_fee"))
'@ | .venv/Scripts/python -B - $pool $run
if ($LASTEXITCODE -ne 0) { throw 'Cannot pin the active pool' }
$base = "$run/baseline"
$snapshot = "$base/snapshot.json"
$profilePath = "$base/profile.json"
$holdings = @()
```

Use the printed run path for all subsequent files. If authorized, create
a dated profile variant outside `baseline/` and set `$profilePath` to that
path. For live refresh, follow [refresh.md](refresh.md) now, then return
with the effective full `$snapshot` and any new `$run/cache`.

## Choose one holdings input

- For a new collection use its original run-local cache. For an explicitly
  supplied frozen cache copy its cohort, records and raw bytes to a new
  `$run/cache`. Verify against the supplied provenance. Preserve missing
  files as missing. Never copy derived reports in place of raw evidence.
- With no specified cache, the reviewed [#62](https://github.com/beagle1903/etf-expert/issues/62)
  cache below is available on the original machine. Check its identities
  and coverage against this snapshot. Use it only for compatible listings.
  The pinned hash comes from `docs/portfolio-assessment-2026-12-19.md`.
  Only the six frozen requests are reused. Never load its old candidate
  snapshot or profile as the active baseline.
- If the cache is absent, explicitly excluded, cannot be trusted or lacks
  a valid cohort, record why. Leave `$holdings` empty, skip both cache
  blocks and still assess the full pool. Never silently substitute a
  different cache. For an integrity failure retain the failed check and
  start the no-cache assessment in a fresh run.

Use this block only for the matching #62 cache.

```powershell
$prior = 'data/runs/assessment-62-20261219'
$manifest = "$prior/inputs.json"
if ((Get-FileHash $manifest).Hash -ne '9ab1f3d447299cb60255f0a206a2afa27282697fc3dfdd6a344612ee5a07c85e') {
    throw 'Unverified historical manifest'
}
$files = (Get-Content $manifest -Raw | ConvertFrom-Json).PSObject.Properties
New-Item -ItemType Directory "$run/cache" -ErrorAction Stop | Out-Null
foreach ($file in $files) {
    if ((Split-Path $file.Name -Parent) -ne 'cache') { continue }
    $copy = Copy-Item (Join-Path $prior $file.Name) "$run/cache" -PassThru -ErrorAction Stop
    if ((Get-FileHash $copy.FullName).Hash -ne $file.Value) { throw $file.Name }
}
```

For any chosen cache, run this on the copy. Check each request's collection
status, digest, errors, observation and collection times, date errors and
`bounds_usable`. Successful replay can still report unusable requests.
Check the cohort's date and age limit and the allocator's separate profile
date check. Preserve the original cohort unchanged.

```powershell
& $cli holdings replay "$run/cache"
if ($LASTEXITCODE -ne 0) { throw 'Holdings replay failed' }
$holdings = @('--holdings-run', "$run/cache")
```

## Record inputs and compare

Freeze the run-local inputs including any refresh files and source failures
before allocation. Write `run.json` after verification as a separate
execution record. Include the CLI revision, manifest SHA-256, effective
input paths and source limitations, even when no cache was available.

```powershell
$hashes = [ordered]@{}
Get-ChildItem -LiteralPath $run -File -Recurse -ErrorAction Stop | ForEach-Object {
    $key = [IO.Path]::GetRelativePath((Resolve-Path $run).Path, $_.FullName)
    $hashes[$key] = (Get-FileHash -LiteralPath $_.FullName -ErrorAction Stop).Hash
}
$hashes | ConvertTo-Json | Set-Content "$run/inputs.json" -Encoding utf8 -ErrorAction Stop

& $cli allocate $snapshot $profilePath --selection-mode holdings @holdings --output "$run/assessment.json"
if ($LASTEXITCODE -notin 0,1) { throw 'Allocation failed' }
& $cli risk-report $snapshot $profilePath "$run/assessment.json" @holdings --output "$run/risk.json"
if ($LASTEXITCODE -ne 0) { throw 'Assessment did not replay' }
& $cli compare --before "$base/snapshot.json" "$base/saved.json" "$base/profile.json" --after $snapshot "$run/assessment.json" $profilePath --output "$run/changes.md"
if ($LASTEXITCODE -ne 0) { throw 'Comparison failed' }
```

Exit 1 from `allocate` requires a saved withheld report with blockers.
Check its status, cash and positions. Exit 2 indicates invalid input.
`risk-report` rebuilds the allocation offline and rejects a mismatch.
`compare` verifies listing keys within each run. Require unchanged cohort,
all candidate decisions retained and only the authorized profile difference.
Use `diversification.candidate_evidence` for eligible coverage and
`cache/holdings-report.json` for cache pairs. The risk report covers the
selected portfolio. If assessing the prior positions too, use their original
construction inputs as described in `docs/portfolio-risk.md`.

Verify the pinned inputs, active pointer and all active files. Report
concurrent changes without restoring or publishing anything.

```powershell
$recorded = Get-Content "$run/inputs.json" -Raw | ConvertFrom-Json
foreach ($item in $recorded.PSObject.Properties) {
    $path = Join-Path $run $item.Name
    if ((Get-FileHash -LiteralPath $path -ErrorAction Stop).Hash -ne $item.Value) { throw $path }
}
if ((Get-FileHash "$pool/current.json" -ErrorAction Stop).Hash -ne (Get-FileHash "$base/current.json").Hash) {
    throw 'Active pool changed during assessment'
}
$ref = (Get-Content "$base/current.json" -Raw | ConvertFrom-Json).value.active
foreach ($file in $ref.hashes.PSObject.Properties) {
    $path = Join-Path $ref.folder $file.Name
    if ((Get-FileHash -LiteralPath $path -ErrorAction Stop).Hash -ne $file.Value) { throw $path }
}
```

For later reproduction, verify the recorded manifest digest and input
files first. Use the saved copies and effective paths from `run.json`.
Replay a copy of the cache and write the three outputs to a fresh folder.
Compare hashes on the same platform. Only the original preservation
check depends on the pool still pointing to that revision.
