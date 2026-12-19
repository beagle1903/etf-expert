---
name: expand
description: Research a bounded batch of ETFs in the local ETF Expert project, explicitly review official evidence, and publish a validated research snapshot with a change report. Use for ETF Expert expand requests, /expand N, or research N more ETFs. N counts candidates researched, not guaranteed eligibility gains.
---

# Expand ETF research

## Invocation and scope

Use `$etf-expert:run` for a separate assessment of the existing pool or a
scoped refresh. Expansion simulates the batch in the saved baseline's
selection mode. Report that mode from `selection_policy.mode` (historical
reports without a marker use `legacy_fee`). A fee-first simulation provides
no holdings-based diversification verdict.

Interpret the number following expand as a positive integer candidate batch size.
Default to 3 when omitted. A specific ticker list overrides automatic candidate
choice and must fit the requested bound. Interpret /expand 3 as this workflow
when ETF Expert is the context. Plugin skill selection is also supported by the
host; do not claim a literal slash alias has been registered by this document.

An expansion request authorizes the bounded collection, explicit assistant
review of saved official evidence, check and local publication described here.
If the user asks only for planning, checking, or a dry run, stop at that requested
stage. Creating this plugin is not an instruction to run a live batch.
Do not schedule collection, place trades, change policy, replace saved
allocations, or implement unrelated issues. Work directly without subagents.

## Locate the project and baseline

Use the user's specified ETF Expert checkout, otherwise use
D:/cdx-dev/etf-expert. Read its current AGENTS.md, README.md and
docs/expansion.md. Run the installed .venv/Scripts/etf-expert.exe with this
checkout as the working directory. If that environment is missing, follow the
repository installation instructions. Keep this CLI-only.

Use data/runs/pool as the default persistent research pool, or the user's
specified pool. Reuse current.json and verify its active baseline with the
existing expansion code. Never initialize over an existing or damaged pool.
On first use only, initialize from the complete saved run
 data/runs/us-expanded-2026-12-06-090647
if present and internally valid, unless the user supplied another baseline.
If it is unavailable, locate saved complete runs and establish which one the
user intends before publishing against a different baseline. Do not silently
switch to the pilot or an implementation-worktree demonstration. Explain the
baseline's date and profile in the report. Expansion preserves its comparison
date, even when today's collection date differs. Date/policy changes require
a separately validated baseline, never an edited saved file.

## Select and collect

Start a UTC wall clock before selection. Inspect the active cohort, snapshot,
profile and saved history offline. Use a unique batch folder under the pool.
N limits distinct funds investigated from the first fund-specific lookup,
including route searches, fee checks, denied access and failed attempts.
Never look up extra funds to rank them or replace failures. Keep this count
across retries and replans. For a plan-only request do no live research.

Build the automatic shortlist from unresolved, profile-relevant US listings
with plausible official routes. Use existing evidence or supplied discovery
data only. Avoid repeating denied routes without a new approach. Do not add
already eligible funds to fill the batch. Save routes JSON beside the batch
following data/issue-43-vym.json. Explain the candidate set and input order
in sampling_rule. Record all available competing fee leads in each request's
optional fee_hints as described in docs/expansion.md. Preserve exact basis,
source URL, observation and collection dates. Never infer fees from labels,
substitute TER, net or waived figures, or invent dates.

Run expand plan POOL BATCH --routes ROUTES --size N. Within relevant
unresolved listings the CLI prefers compatible, fresh, sourced fees at or
below the saved cap, then unknowns, then over-cap leads. Ties retain file
order. Respect the saved gross fallback setting. Inspect state.json under
value.screening for planned and deferred reasons and shortfall. A lead
only sets priority. Never copy hints into the review as verified claims.

For an explicit list append --tickers SYMBOL1 SYMBOL2 ... in user order.
Never pad or truncate it. If official routes require new fund-specific
research, first fix the roster offline under the same ranking and N limit.
Record all attempted symbols and failed lookups in effort.json. Pin only
the routable members in that order with --tickers and explain any shortfall.
If none have routes, report the blocker without collecting or publishing.

Run expand collect POOL BATCH only for the planned subset. Resume the same
batch after interruption. Use --retry for a deliberate retry of failed
collection or extraction when warranted,
retaining the attempt history. Respect access denials and source terms. Keep
unreadable responses and exclusions. No unattended collection loops.

## Review and publish

Inspect extraction.json and the original saved documents. Extraction alone
approves no claims. Fill worksheet.json using the repository review format.
For each row add review_note, including null-review exclusions. New sources
must include the matching attempt's url, sha256 and collected_at_utc. Verify
class identity, listing/trading currency, economic exposure, exact fee basis
and observation date, plus applicable bond claims. Never infer trading currency
from fund base currency, US venue, performance currency, or a dollar price.
For existing records retain all prior facts, fees, conflicts and source
attribution as required by the expansion validator. Historical Yahoo claims
remain attributed to Yahoo. Preserve uncertainty instead of manufacturing gains.

Save effort.json beside worksheet.json with started_at_utc,
review_completed_at_utc, collection_review_elapsed_seconds, per-fund review
notes, errors, exclusions and any timing limitation. Include selection, route
research, collection, inspection and worksheet entry in the elapsed total.
Stop the review clock after saving the worksheet. Measure subsequent validation
and publication separately. Missing timing must be disclosed.

Run expand check POOL BATCH. Inspect the printed candidate's changes.json
(decision changes and evidence_changes), extraction_errors.json,
simulation.json and snapshot.json. Explain legitimate losses and investigate
unexpected regressions. Keep the full cohort and unaffected facts. Never relax
profile, fee, freshness or conflict rules to increase the eligible count.
On failed validation leave current.json intact and report the blocker. Empty
reviews cannot publish. Otherwise publish with expand publish POOL BATCH and
verify with expand replay POOL BATCH. Keep all prior folders and allocations.
If a stale baseline is detected, replan against the active reference without
overwriting the competing work. Use expand restore POOL only when restoration
is requested or required to recover this invocation's failed publication.

## Report

Name the chosen funds, selection reasons and material deferrals. Report N,
planned, attempted (including failures) and any shortfall separately from
the full pool counts. Show before/after requested,
researched, comparison-ready, unresolved, eligible and selected counts. Name
eligibility gains and losses with reasons and distinguish live observations
from offline checks. State zero gain plainly. Include complete review effort,
validation outcome, profile/date limitations and absolute links to the batch,
change report and active snapshot. Do not create a code commit or PR for an
ordinary research batch consisting only of ignored local run artifacts.
