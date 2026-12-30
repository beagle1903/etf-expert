# Why do I hold this ETF?

Ask `$etf-expert:review` to record or revisit an investment thesis for a
confirmed holding. Use `$etf-expert:monitor` for a read-only account update
with saved trigger changes. Keep all files local under ignored `data/runs/`.
The commands below use supplied observations offline. They never collect
quotes, place orders or change the saved recommendation.

## Save the reasoning

Start with the [nine-position example](portfolio-review.md#nine-position-example)
through preparation and decisions. Use the [tracked final command](recommendations.md#start-at-the-decision)
with a fresh ledger. The following PowerShell example assumes exactly one
review in that ledger. All names, evidence, values and conditions are synthetic.
For your own account use the exact review ID from `recommendations show`.

```powershell
$ledger = 'data/runs/ledger'
$review = (Get-ChildItem "$ledger/reviews/*.json").BaseName
$position = @{account='Synthetic USD account'; currency='USD'; symbol='SYNTH_B'; market='US'; venue='P'}
$thesis = @{
  review = $review
  position = $position
  effective_from = '2026-12-11'
  role = 'Large-cap equity core'
  horizon = 'Ten years'
  rationale = 'Broad large-cap exposure at a low ongoing fee'
  invalidation = 'Revisit if the mandate narrows or the ongoing fee rises'
  evidence = @(
    @{stance='for'; note='Broad large-cap mandate'; source='Synthetic B factsheet'
      as_of='2026-12-10'; collected_at_utc='2026-12-11T14:00Z'}
  )
  triggers = @{
    fee = @{kind='numeric'; metric='annual expense bp'; source='Synthetic B issuer'
            operator='>='; threshold='10'; window_days=1; max_age_days=0}
    mandate = @{kind='manual'; check='Read the updated index methodology'; review_on='2026-12-14'}
  }
}
$thesis | ConvertTo-Json -Depth 8 | Set-Content "$ledger/thesis.json" -Encoding utf8
$saved = uv run --offline --no-sync etf-expert thesis save $ledger "$ledger/thesis.json" | ConvertFrom-Json
$saved.result
```

The ledger must contain a finalized, reconciled same-day review dated on or
before the effective date. The symbol must appear once in held positions
with a positive value and no reported zero quantity. All five position fields
must match. Exclude proposals, unresolved imports and ambiguous listings.
Matching these fields establishes continuity of a listing only. Verify legal
identity and economic exposure separately. The saved version references the
original review, its reassessment note, counterargument and gaps.

## Record what changed

Supply the version returned by `save` and the same position. Record a new
assessment for each date you want to track. The example crosses the exact
threshold on the second date.

```powershell
foreach ($day in '2026-12-11', '2026-12-14') {
  $fee = if ($day -eq '2026-12-11') { '8' } else { '10' }
  $inputData = @{
    position = $position
    version = $saved.result.version
    as_of = $day
    observations = @{
      fee = @(@{metric='annual expense bp'; source='Synthetic B issuer'; value=$fee
                as_of=$day; collected_at_utc="${day}T16:00Z"})
    }
    evidence = @()
  }
  if ($day -eq '2026-12-14') {
    $inputData.evidence += @{stance='against'; note='Fee waiver ended'; source='Synthetic B notice'
                             as_of=$day; collected_at_utc="${day}T16:00Z"}
  }
  $inputData | ConvertTo-Json -Depth 8 | Set-Content "$ledger/$day.json" -Encoding utf8
  uv run --offline --no-sync etf-expert thesis assess $ledger "$ledger/$day.json"
}
uv run --offline --no-sync etf-expert thesis replay $ledger --as-of 2026-12-14
```

- Give each condition a stable ID. Include the unit in the metric. Use
  `>`, `>=`, `<` or `<=` with exact decimal values. A numeric trigger fires
  when **every** observation meets the comparison. Supply exactly one sample
  per consecutive calendar day for `window_days`. The newest may be at most
  `max_age_days` old, inclusive (default zero). For an infrequent publication,
  use one day and set an explicit maximum age. Never fill a missing day.
- Preserve each observation's date and UTC collection time. Both must be
  available by the assessment date. Missing, duplicate, stale, erroneous,
  future or mismatched evidence leaves a trigger unassessed. Include a
  source failure as `{"error":"HTTP 403"}` with any available source and dates.
  Missing measurements can be null. Use `observations: {}` for no data.
  The position applies to all samples. Check the listing, units and source
  before entering data. The tool cannot authenticate supplied measurements.
- Include at least one dated supporting note when saving. Use `for` and
  `against` for additional evidence at either step. An unmet trigger alone
  provides no positive evidence. Keep qualitative questions manual. An
  optional `review_on` prompts review on and after that date for either
  kind. Undated manual checks always need attention. Record findings in
  the notes and revise the thesis to change the next review date.
- Compare `result.checks` with the previous observations and notes.
  Only a previously breached, unchanged rule can clear. A gap, removed
  trigger or revised threshold cannot clear it. A fired trigger or due date
  prompts reassessment. Check `incomplete` separately for missing evidence.
  A trading decision requires a separate portfolio review.

## Revise and replay

Use `save` with a complete new version and a later effective date. Append
in date order per listing, at most one version followed by one assessment
on any date. No edits or backdating over a recorded assessment. Private
records in `theses/` retain the input, UTC recording time, links and result.
The effective date is investor-specified. Historical entries do not prove
what was known when a decision was made.

`replay` verifies the reviews and rebuilds each record through the requested
date, comparing the archived bytes. It returns each effective thesis, the
last assessment date and that day's assessment, if any. Preserve the ledger
and back it up. Local digests detect edits but cannot guarantee completeness.
Invalid inputs or failed verification exit 2. Add `--theses $ledger` to the
[monitor](monitor.md#include-investment-theses) command and its verification
to see the same changes alongside account activity.
