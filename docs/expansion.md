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
Use unique US symbols in the pinned cohort. The default limit is three funds.
For a user-specified list append `--tickers VYM SCHB` to a plan command with
both routes and a size of at least two. Only those symbols are planned, in
that order. Duplicate, unknown and over-budget lists fail before collection.

## Offline fee screening

Supply existing official routes for unresolved, profile-relevant listings.
The planner reads the pinned evidence automatically. If supplied discovery
data also identifies a fee for this listing, add an optional `fee_hints`
array to the request. For example, this fictional request shows the format.

```json
{
  "symbol": "A",
  "issuer": "Example",
  "intent": "equity",
  "sources": [{"kind": "product", "url": "https://issuer.example/a"}],
  "fee_hints": [{
    "metric": "expense_ratio",
    "raw_percent": "0.25",
    "as_of": "2026-11-18",
    "source": {
      "url": "https://issuer.example/catalogue",
      "collected_at_utc": "2026-12-01T00:00:00Z"
    }
  }]
}
```

Use `raw_percent` or `annual_basis_points` (25 here). Both must agree if
present. Preserve each competing claim separately, including its actual
metric, source URL and collection timestamp when known. A hint never inherits
a saved document's URL. Use the observation date for freshness. A later
collection date cannot make a stale observation current.

Automatic planning orders unresolved listings first, then profile matches.
A known strategy takes precedence over route intent. The planner respects
market, currency and symbol exclusions when identifying profile matches.
Only within the relevant unresolved group does the fee change priority.

1. Prefer a usable fee at or below that allocation's cap. With no cap,
   prefer a usable fee on the requested basis.
2. Keep unknowns available for discovery. Missing, incompatible, undated,
   invalid, unsourced, stale, future-only and conflicting claims give no
   positive signal.
3. Defer confirmed over-cap leads until after unknowns.

Ties retain file order, including when there are no usable fees. The
[comparison rules](comparison-rules.md) use the latest matching observation
on or before the saved comparison date, inclusive of the maximum age.
Later observations stay visible. Same-date disagreement or a relevant
conflict flag blocks a lead. Never relabel TER, net, gross or waived fees.
Only an [explicit profile fallback](portfolio-rules.md#optional-fee-fallback-and-benchmark-groups)
can use gross when the primary claim is absent. The plan records both bases.

Inspect `state.json` under `value.screening` for planned and deferred
requests, input positions, reasons, fee observations, dates and shortfall.
The complete input remains in `value.routes`. Collection follows the saved
subset. Replay uses the frozen batch, even if the routes file changes.
Hints cannot fill a worksheet, establish eligibility or change the profile.
Review issuer evidence for the actual class, venue, trading currency,
exposure and dated fee before publication.

The budget counts distinct funds from the first new fund-specific lookup,
including fee checks, route searches and failures. Rank only from existing
or supplied data. If a route search is necessary, freeze the bounded roster
first, log unsuccessful lookups and pin the remaining symbols in order.
Never replace failures or probe extra funds. Report any shortfall and its
reason, including when no usable route remains.

### Simulated comparison

The [offline test](../tests/test_expand.py) uses the same three unresolved
equity routes, in order B, A, C, with two slots and a 25 bp expense-ratio
cap. The previous order chose B and A. Fee screening chose A (25 bp) and
C (unknown), deferring B (25.01 bp). In the simulated collection C failed
and the independent review put A at 30 bp. No replacement was attempted.

| Simulated full pool | Requested | Researched | Comparison-ready | Eligible | Selected |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 3 | 0 | 0 | 0 | 0 |
| After two attempts | 3 | 1 | 1 | 0 | 0 |

Only the new order was collected in the simulation. This compares planning
decisions and demonstrates zero gain, without estimating live outcomes.

## Collection and retries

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

The [December 19 issuer pilot](issuer-coverage-2026-12-19.md) tested
alternative Schwab routes and three other issuers against a later snapshot.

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
