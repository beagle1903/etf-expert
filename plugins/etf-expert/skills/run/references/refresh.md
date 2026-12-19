# Explicit live refresh

Keep the complete pinned universe. Limit collection to the user-authorized
existing listings, evidence types and request budget. Save the exact plan,
source URLs, requested observation dates, age limits and effective profile
date before collection. Count failed attempts. Do not replace failures
with new tickers or retry outside the budget. Distinguish previously
reviewed claims from new ones. A partial refresh updates only its stated
scope. Never represent unchanged data as freshly collected. If collecting
both holdings and issuer facts, finish both sections before returning to
the shared assessment.

## Holdings

For a holdings request, prepare a separate `$run/requests.json` following
`docs/holdings-evidence.md`. Include unique US listings, official HTTPS
routes, verified class mappings, adapters, comparison date and age window.
Respect the CLI limits of 20 funds and 40 requests and any tighter user
limit. Keep dates and identifiers explicit. Do not repurpose a frozen cohort.

```powershell
& $cli holdings collect "$run/requests.json" "$run/cache"
if ($LASTEXITCODE -ne 0) { throw 'Inspect the incomplete holdings collection' }
```

Inspect attempted and skipped requests even on success. Return to the
cache replay step in [assessment.md](assessment.md). Do not fill gaps
from older collections. Vanguard diagnostic rows alone cannot support
selection. Holdings collection leaves eligibility evidence unchanged.

## Issuer facts

For a request to update dated issuer facts, first identify affected
listings **offline**. Use the effective profile's `as_of` and
`max_age_days` (default 180). This diagnostic can include thousands of
listings. The worksheet grants no permission to collect them.

```powershell
$policy = Get-Content $profilePath -Raw | ConvertFrom-Json
$age = $policy.max_age_days ?? 180
& $cli refresh report "$base/snapshot.json" --as-of $policy.as_of --max-age-days $age --output "$run/freshness.json" --worksheet "$run/worksheet.json"
if ($LASTEXITCODE -ne 0) { throw 'Refresh diagnosis failed' }
```

Restrict the plan to authorized, previously researched listings in the
affected subset. An unresearched listing belongs to expansion. The current
worksheet cannot apply changes to unaffected listings. Flag those limits
before collection and report any shortfall.

For eligible refresh targets, prepare `$run/routes.json` using the
schema of `data/issue-37.json` with only the planned requests and no
extra catalogues. Use an informational `expansion_threshold` of
`No expansion`. The pilot's subset is only a source collection aid.

```powershell
& $cli issuer-pilot collect "$run/issuer" --plan "$run/routes.json" --cohort "$base/cohort.json"
if ($LASTEXITCODE -ne 0) { throw 'Inspect the incomplete issuer collection' }
& $cli issuer-pilot replay "$run/issuer" --output "$run/extraction" --as-of $policy.as_of
if ($LASTEXITCODE -ne 0) { throw 'Issuer replay failed' }
```

Review raw documents against hashes, timestamps and extraction errors.
Verify identity, venue, explicit trading currency, economic exposure,
exact fee basis, observation dates and applicable bond fields. Keep all
rows and prior records in the **refresh** worksheet. Append attempts with
their raw file locations. Omit `listing` and `review_status` from each
`review` object. Enter full reviewed facts, sources, prior fees,
conflicts and a review note for supported updates. Leave other reviews
null. If the requested field cannot be updated through the worksheet
or collection failed, report the gap and identify any retained historical
evidence. Never silently replace an existing review or import a pilot snapshot.
If a known contradiction cannot be recorded, report the assessment as
blocked instead of presenting stale results as a successful refresh.

```powershell
& $cli refresh apply "$base/snapshot.json" "$run/worksheet.json" --output "$run/refreshed.json"
if ($LASTEXITCODE -ne 0) { throw 'Cannot validate refreshed snapshot' }
$snapshot = "$run/refreshed.json"
```

Check the complete listing keys and untouched records before assessment.
If holdings were outside the live scope, use only verified frozen evidence
or the no-cache path. Do not fetch prices or refresh the directory implicitly.
