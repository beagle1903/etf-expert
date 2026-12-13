# Bounded research batches

Start with a complete saved US run containing cohort, reviewed, snapshot, profile
and portfolio JSON. Keep the run and all batch folders in place. The local
reference uses absolute paths. Initialize once per research pool.

```powershell
$r = "data/runs/pool"
$b = "$r/vym"
etf-expert expand init $r data/runs/us-expanded-2026-12-06-090647
etf-expert expand plan $r $b --routes data/issue-43-vym.json --size 1
etf-expert expand collect $r $b
# Inspect extraction.json and the original documents. Edit worksheet.json.
etf-expert expand check $r $b
# Read changes.json, simulation.json and the full snapshot in the printed folder.
etf-expert expand publish $r $b
etf-expert expand replay $r $b
# Optional rollback, swapping the current and previous research references.
etf-expert expand restore $r
```

For a new batch supply a new folder and a reviewed list of potential issuer
routes like [VYM](../data/issue-43-vym.json) or [SCHB](../data/issue-43.json).
Use unique US symbols in the pinned cohort. The default limit is three requests,
an operational review bound. The planner prioritizes unresolved listings, then
exact profile strategy hints (equity or bond), then file order. It saves the
whole input, selection rule and chosen subset. Rotate routes to cover new funds.
Intent, name and catalogue information never approve claims.

Only collect accesses the network. Respect issuer terms and stop on denied
access. Each completed route checkpoints its attempt in state.json. Run collect
again to finish unattempted routes. Add --retry to also retry failed routes
once, retaining earlier failures and skipping successes. Responses with extraction
errors are retryable too. Their original bytes and errors remain saved in
extraction.json and the candidate's extraction_errors.json. Exclude those rows
with a review_note while reviewing other usable responses. Hash mismatches
remain fatal integrity failures. An interruption before
the checkpoint can leave an unreferenced file. A fresh attempt uses a unique
filename. Treat unreadable files, unexpected redirects, login pages or missing
date context as reasons to investigate or exclude. No unattended retry runs.

## Manual handoff

Keep worksheet keys and context intact. Add a nonempty review_note to every
row explaining the evidence, change or exclusion. Leave review null for skips.
For reviewed rows use the [worksheet format](../README.md#issuer-review-worksheet).
Copy url, sha256 and collected_at_utc from the matching successful extraction
attempt into each new source object. The hashes bind the handoff to a saved
response. The reviewer must confirm issuer authority and what the document
actually says, including class, exchange, trading currency, benchmark, exact
fee basis, observation dates and applicable bond evidence. Inspect raw files
even when snippets look convincing. Omit unsupported fields. For example,
the VYM review used the same factsheet source for listing_source and
fee_and_exposure_source and left trading_currency absent.

For an existing record start with the complete prior reviewed.json entry
without listing. Keep previous fees, conflicts and competing claims verbatim.
Add new dated claims with sources. Explain replacements in review_note.
The previous record remains in batch_history. Inherited fee sources are
made explicit when changing the default document. Preserve historical source
attribution, including the three Yahoo currency observations.

## Validation and recovery

Check writes a new candidate directory and candidate.json reference. No reviews,
missing attempts, mismatched sources, altered context or baseline, duplicate
keys and integrity failures stop publication. Review changes by listing,
including collateral identity conflicts, drops, blockers and selection changes.
In changes.json, changes compares decisions and evidence_changes includes full
before/after records for every changed listing, even with identical decisions.
Inspect both arrays before publication. Candidates prepared before these fields
were added must run check again to regenerate their offline validation outputs.
Unresolved means requested minus comparison-ready. Legitimate losses can be
published after review. The recorded date, freshness rules, fee basis and
profile stay fixed. To change dates or policy, establish a separate validated
baseline. Never use a historical result as a current eligibility check.

Publish repeats assembly and screening offline and verifies the saved bytes.
A local writer lock serializes updates. An atomic replacement of current.json
changes only the research reference. Use its value.active.folder to locate
snapshot.json. Simulation is illustrative. The saved portfolio is never replaced.
Restore verifies the prior run before switching. Replay checks the original
candidate even after restoration. A stale plan cannot publish after a switch.
Replan against the active baseline. After interruption inspect current.json,
resume collection or repeat check as appropriate. Keep earlier folders and
backups. Hashes detect accidental corruption and cannot authenticate a malicious
local rewrite. Do not edit files while commands run.

## December 6, 2026 observations

Two independent one-request batches used the same saved USD equity profile
with a 25 bp expense-ratio ceiling. Wall time covers each timed run from
initialization or planning through saving the review, including collection,
document inspection and worksheet entry. It excludes route preparation,
software development and subsequent offline checks.

- SCHB, 09:22:50.933–09:23:06.633 UTC (15.7 s, including 0.857 s HTTP).
  Schwab returned 403. The saved denial was inspected and excluded. Resume
  retained that attempt. Check rejected the empty review.
- VYM, 09:23:15.433–09:23:27.239 UTC (11.8 s, including 2.283 s HTTP).
  Vanguard's September 30 sheet linked NYSE Arca, CUSIP 921946406,
  US equity exposure, FTSE High Dividend Yield Index and 0.04% expense
  ratio. Trading currency remained unresolved. The only changed fund was VYM.

| Measure | Baseline | VYM candidate |
|---|---:|---:|
| Requested | 5,856 | 5,856 |
| Researched | 49 | 50 |
| Comparison-ready | 39 | 39 |
| Unresolved | 5,817 | 5,817 |
| Eligible | 18 | 18 |
| Selected | 3 | 3 |

No eligibility gains or losses. IVV, VB and VEA remained selected.
Publication, restoration to the initial run and historical offline replay
succeeded. Raw documents stay local. These timings cannot establish throughput
or repair the earlier pilot's missing end-to-end timing.

## Saved construction policy

Research expansion replays the saved baseline's construction mode. Historical
pools retain legacy fee-first simulations for comparison and byte-identical
replay; publication does not certify diversification. New `allocate` calls use
the holdings policy by default and require a compatible frozen holdings cache.
