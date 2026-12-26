# Personal review policy

Save preferences once for portfolio reviews. The policy commands work offline
and do not read research profiles, allocations, prices or the research pool.
A simulation's budget, target mix and position count never become account facts.

## Save and inspect

Create a private input file such as `data/runs/my-policy.json` outside the
history folder. Keep both input and history out of Git. The following values
are synthetic. Only `schema_version` and `effective_from` are required.

```json
{
  "schema_version": 1,
  "effective_from": "2026-01-01",
  "base_currency": "USD",
  "investment_horizon_months": 120,
  "risk_tolerance": "medium",
  "objective": "growth_and_income",
  "cash_treatment": "include",
  "targets_bps": {
    "equity": {"min": 5000, "max": 6000},
    "bond": {"min": 3000, "max": 4000},
    "cash": 1000
  },
  "max_positions": 6,
  "max_fund_weight_bps": 2500,
  "defaults": {"rebalance_threshold_bps": 200}
}
```

```powershell
etf-expert policy save data/runs/my-policy.json
$review = etf-expert policy show --as-of 2026-03-31 | ConvertFrom-Json
$review.rules
$review.missing_for
# Reproduce this choice even if a backdated policy is added later.
etf-expert policy show --as-of 2026-03-31 --version $review.version
```

Both commands print JSON. Top-level rules have source `user`. Put a rule
under `defaults` only to state a fallback explicitly. It has source `default`
and receives the same validation. Supplying both sources for one field is
an error. Omit unknown fields. They appear as `null` with source `unknown`.

For example, a policy containing just the date, schema and `max_positions`
allows a position count check. Account values and observed weights need no
preferences. Target drift waits for targets, and a rebalancing conclusion
also needs a threshold. `missing_for` lists missing policy inputs for each
check. An empty list says nothing about the quality of portfolio evidence.
The command resolves preferences only. It does not value assets or trade.

## Rules in schema 1

- `base_currency` uses three uppercase letters. Only the format is checked.
  No trading currency or exchange rate is inferred.
- `objective` accepts `growth`, `income` or `growth_and_income`.
- `risk_tolerance` accepts `low`, `medium` or `high`. The horizon is 1–1200
  whole months. Each independently activates the shared
  [illustrative limits](portfolio-rules.md#optional-preference-policy).
  `preference_limits` reports the strictest equity, bond duration and
  below-investment-grade caps and explains their sources. They do not
  measure risk or set targets. An equity target or upper bound above a
  preference cap requires an explicit revision.
- All weights and drift thresholds use integer basis points (100 bp = one
  percentage point). With `cash_treatment: "include"`, use total account
  value and declare equity, bond and cash targets, even for zero weights.
  With `"exclude"`, use invested value and supply only equity and bond,
  e.g. `"targets_bps": {"equity": 6000, "bond": 4000}`. Missing cash evidence
  never implies a zero balance. Omit the entire target set when undecided.
- Each target is a weight or inclusive min/max range from 0 to 10000.
  Exact weights must total 10000. Ranges must admit a combination totaling
  10000. No midpoint, residual or rescaling is applied.
- `max_positions` limits the number of funds to a positive integer.
  `max_fund_weight_bps` limits each fund to 1–10000 bp using the same
  cash treatment. Cash consumes no fund position. Feasibility assumes each
  fund occupies one asset class. For example, 60/40 with a 50% fund limit
  needs at least three positions. A feasible policy says nothing about
  which funds are available or how actual holdings are classified.
- `rebalance_threshold_bps` is an absolute deviation of 1–10000 bp from a
  target or the nearest breached range boundary. Reaching the threshold
  calls for review. Drift inside a range is zero.

## History and replay

Use the same working directory or pass `--history PATH` to both commands.
The default is `data/runs/policies`. Reserve a separate directory per
policy history. Each save creates one new `YYYY-MM-DD.json` file exclusively.
Use a new effective date for changes and include every rule still intended.
There is no inheritance. Invalid or conflicting input fails before saving.

For a new review use `policy_as_of(folder, as_of)` from
`etf_expert.investment_policy` or `policy show`. The latest effective date
on or before the review date wins. The selection is by effective date,
so a backdated addition can change a fresh lookup. Preserve the returned
JSON with the review, including the source file, date and version (effective
date plus SHA-256 of the sorted policy JSON). For replay supply that version
as the third argument or via `--version`. The saved file must match and
cannot postdate the review. An absent policy has version `none`, which
can also be replayed. A damaged selected file raises an error without
falling back to older preferences.
