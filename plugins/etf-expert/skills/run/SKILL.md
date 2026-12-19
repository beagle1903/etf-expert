---
name: run
description: Reassess the saved ETF Expert portfolio against the complete local research pool, or refresh explicitly scoped issuer evidence before assessment. Use for ETF Expert run and portfolio reassessment requests. Use expand for new candidate research.
---

# Run ETF Expert

Use the specified checkout or `D:/cdx-dev/etf-expert`. Read its AGENTS.md,
README installation notes, `docs/portfolio-rules.md` and
`docs/holdings-evidence.md`. Work directly with the installed Python CLI
and local files, without delegation. Keep ordinary run artifacts under
ignored `data/runs/`. No trades, schedules, pool writes or new candidates.

## Choose the operation

- **Assessment only** is the default for `$etf-expert:run`. Reuse the active
  snapshot, saved profile and verified frozen holdings. Make zero network
  requests, including when inputs are missing.
- **Live refresh** requires an explicit request. Before collecting, specify
  which existing listings, fields, official URLs, maximum attempts and
  dates are in scope. Identify what will stay cached. If the request leaves
  the target or budget ambiguous, clarify before any network call.
- `$etf-expert:expand N` researches a bounded candidate batch and simulates
  impact in the baseline's selection mode, which can be historical fee-first.
  Never invoke it as part of assessment or refresh.

## Prepare and assess

1. For a plan-only request, describe the inputs and scope without creating
   a run or collecting data. Otherwise follow [the CLI recipe](references/assessment.md) to verify and freeze
   the active pool in a new run. Stop on a missing or invalid baseline.
   State the full candidate count, saved mode, profile date, proposed date,
   source scope and request count before assessment.
2. Preserve the saved profile. Only an explicitly requested comparison-date
   change permits a separate profile copy differing solely in `as_of`.
   Record both dates and assess freshness again. New downloads retain their
   actual observation dates. Disclose later collection and unknown publication
   timing. Do not describe a historical comparison as current coverage.
3. For live requests only, follow [the refresh instructions](references/refresh.md).
   Otherwise use the frozen inputs. Track UTC times, commands, requested
   and attempted sources, errors and exclusions. Keep raw responses and
   collection records, including failures and skipped requests.
4. Finish the CLI recipe with the full snapshot. Check every cache against
   the unique US listing and share class before use. A ticker, benchmark
   label or valid security identifier alone cannot prove common exposure.
   Require verified NAV weights and compatible dates for overlap, plus
   matching sector taxonomy and version for sector comparisons.
5. Use holdings selection for the new assessment. Preserve the fee metric,
   cap, position counts, mix and diversification limits. Keep historical
   simulation results separate. Never retry with relaxed rules. Replay the
   assessment, compare against the saved result and verify preservation.
   Write `run.json` with the mode, source and timing notes, effective paths,
   revision, commands, status and hashes. On failure save the partial record
   and blocker in the new directory.

## Report the decision

State the mode and distinguish new observations from reused evidence and
offline checks. Show requested, researched, comparison-ready, unresolved
(requested minus comparison-ready), eligible, holdings-supported and selected
counts separately. Report cache coverage, failed or absent sources and
eligible exclusions. If a check never ran, say so.

Include blockers, changes from the saved simulation, effective limits,
pair bounds, resolved NAV and sector coverage where available. Unknown
bounds stay unknown. Distinguish no selected pairs from measured overlap.
For insufficient holdings expect `unknown_evidence`, zero positions and
both cash budgets fully unallocated. Preserve other statuses such as
`search_limit` or infeasibility. For an allocation, give illustrative
weights and cash, and limit claims to the supported search scope.
Link the local run, assessment, risk report and comparison.
