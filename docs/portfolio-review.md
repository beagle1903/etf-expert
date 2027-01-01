# Review brokerage positions

Use the local ETF Expert plugin with one of these prompts.

- Attach a screenshot and ask `$etf-expert:review Review all visible accounts and flag any gaps.`
- Ask `$etf-expert:review data/runs/import-1/snapshot.json section 1 as of 2026-12-11`
  or give a normalized `account-1.json` file.
- Ask `$etf-expert:review In data/runs/review-demo/result/review.json, why Hold SYNTH_B despite the loss? What would change it?`

The review uses the [brokerage import](portfolio-import.md),
[personal policy](investment-policy.md) and [account diagnostics](portfolio-diagnostics.md).
It runs offline without a successful allocation, active pool or daily briefing.
The issuer worksheet still uses `etf-expert review init` and `review export`.
Keep account inputs and results private under Git-ignored `data/runs/`.

For [optional US macro context](macro.md), add the same `--macro FOLDER`
to preparation and finalization. This reads a local snapshot offline and
binds the assessment to the worksheet. Class-level implications require
dated classifications. Without aligned `--prices`, IVV remains unavailable.
Use this option separately from contribution and replacement scenarios.

## Nine-position example

Run from the repository root in PowerShell after the locked installation.
The [fixture](../tests/fixtures/portfolio-review/screenshot.json) is a synthetic
screenshot transcription. It includes dated synthetic classifications.
Use a new demo directory on every run. This example keeps a separate policy
history. All inputs and prices here are synthetic.

```powershell
$demo = 'data/runs/review-demo'
$fixture = 'tests/fixtures/portfolio-review'
$reviewArgs = @("$demo/import/snapshot.json", '--section', '1', '--as-of', '2026-12-11', '--history', "$demo/history", '--holdings-run', 'tests/fixtures/holdings-evidence')
uv run --offline --no-sync etf-expert import-portfolio "$fixture/screenshot.json" --output "$demo/import"
uv run --offline --no-sync etf-expert policy save "$fixture/policy.json" --history "$demo/history"
uv run --offline --no-sync etf-expert review-portfolio @reviewArgs --output "$demo/prep"
```

Inspect `prep/evidence.json` before writing decisions. The example below
uses [explanations written for this fixture](../tests/fixtures/portfolio-review/explanations.json)
only. In an actual review Codex fills in a copy of `prep/worksheet.json`
from the account evidence. Preserve the evidence hash, row numbers, symbols
and order. Include all visible positions even when a symbol is unreadable.

```powershell
$notes = Get-Content "$fixture/explanations.json" -Raw | ConvertFrom-Json
$sheet = Get-Content "$demo/prep/worksheet.json" -Raw | ConvertFrom-Json
$sheet.priorities = $notes.priorities
$sheet.decisions = $notes.decisions
$sheet | ConvertTo-Json -Depth 5 | Set-Content "$demo/decisions.json" -Encoding utf8
uv run --offline --no-sync etf-expert review-portfolio @reviewArgs --decisions "$demo/decisions.json" --output "$demo/result"
Get-Content "$demo/result/review.md"
```

The account reconciles to 60% equity, 25% bonds and 15% cash. SYNTH_A is
two percentage points over its fund limit. SYNTH_B has a reported loss
and remains within its limit. Their December 10 holdings measure 50% overlap.
The other 35 pairs are unknown. The example considers G for the bond shortfall
and leaves H and I unresolved. These are separate decisions about a shared
five-point gap. Recheck the account after any change.

## Inputs and freshness

- Use `--section N` with an importer's `snapshot.json` to retain the input
  hash, import time, corrections and reconciliation. Section numbers start
  at one. Run each account separately. When a displayed unit price and exact
  quantity are both present, the cross-check allows half a cent per unit plus
  half a cent on the total for rounding. A normalized account file omits the
  original unit price and does not need `--section`.
- `--as-of` chooses the review date and effective policy. For a current review
  use today's date. A stale or undated snapshot, unresolved import or even
  a one-cent total difference blocks directional conclusions. Use a historical
  date only to answer a historical question. Use `--history PATH` for a
  separate policy directory or `--version ID` for a pinned policy.
- The broker's same-day position values support weight checks without a
  separate price feed. Optional `--prices FOLDER` cross-checks a saved
  [daily-prices](daily-prices.md) run. The review date, final completed
  session, snapshot date and exact share basis must agree. Require the
  same US listing, venue and USD currency. Missing evidence or any difference
  over one cent between market close times shares and position value blocks
  the account review because the weights may change. No adjusted close or
  later price replaces a snapshot value. For later valuations use `diagnose`.
- The same verified `--prices` folder also supplies optional [trends and
  momentum](signals.md) when the dates match. Include IVV:P and 22 completed
  sessions for the full comparison. The report retains each holding and
  candidate in review order. An absent benchmark or insufficient adjusted
  history leaves gaps in this evidence without changing allowed actions.
  The market-close checks above still apply.
- Use dated, sourced equity or bond classifications as described in diagnostics.
  Document externally established classifications separately from what the
  screenshot displayed. Without exact class weights, drift remains unknown.
  Optional `--holdings-run FOLDER` verifies issuer evidence under the same
  limits as diagnostics. Matching mandates suggest possible shared exposure.
  Only compatible dated constituent evidence measures overlap. A listing
  match alone cannot establish legal identity.
- To consider one new listing, add `--candidate PATH` to both commands.
  Supply a JSON object like
  `{"symbol":"SYNTH_J","market":"US","venue":"P","classification":{"asset_class":"bond","source":"Synthetic J factsheet","as_of":"2026-12-10"}}`.
  The candidate remains outside the snapshot, count, weights and pair checks.

## Replacement ETFs

Ask `$etf-expert:review Should I keep IVV for S&P 500 tracking or consider
VOO and SPY?` with an account, a saved issuer snapshot and saved prices.
You can also specify a maximum number of same-benchmark alternatives to
find in that snapshot. The review skill records the actual listings in
the scope file before comparing them. Additional issuer research requires
a separate, explicitly bounded request.

Use a fresh output directory and an explicit [issuer snapshot](../README.md)
with the same `records` array used by `screen`. The command never resolves
or publishes an active pool. Keep the scope, account and reports private.

```powershell
uv run --offline --no-sync etf-expert review-portfolio data/runs/import-1/snapshot.json --section 1 --as-of 2026-12-11 --prices data/runs/prices-1 --replacements data/runs/scope.json --issuer-snapshot data/runs/research/snapshot.json --output data/runs/switch-1
```

The following synthetic scope illustrates an exact list. A missing listing
stays in the comparison. Use uppercase US symbols and venues. Supply a
documented mandate in the same terms as the intended role and a named
benchmark for each listing. A general strategy description alone cannot
establish the benchmark. Retain source and collection dates when available.

```json
{
  "held": "AAA:P",
  "role": "US large cap index tracking",
  "fee_metric": "expense_ratio",
  "alternatives": ["BBB:Q", "CCC:P"],
  "facts": {
    "AAA:P": {
      "mandate": "US large cap index tracking", "benchmark": "Index A",
      "source": "Synthetic A factsheet", "as_of": "2026-09-30",
      "collected_at_utc": "2026-12-01T13:00:00Z"
    },
    "BBB:Q": {
      "mandate": "US large cap index tracking", "benchmark": "Index A",
      "source": "Synthetic B factsheet", "as_of": "2026-09-30",
      "collected_at_utc": "2026-12-01T14:00:00Z",
      "spread": {"bps": "2.5", "source": "Synthetic quote", "as_of": "2026-12-11"},
      "switch": {"trading_usd": "2", "taxes_usd": "1", "source": "Synthetic estimate", "as_of": "2026-12-11"}
    }
  }
}
```

Read `replacements.md` alongside `replacements.json`. Counts exclude the held
fund. The report preserves requested order and applies these checks.

- **Requested** covers every named alternative. **Researched** counts exact
  US listing matches with reviewed records. Missing reviews stay unresolved.
- **Comparable** requires both listings to pass the issuer screen, including
  applicable bond checks. Use one [fee measure](../scripts/screen_etfs.py)
  throughout, with no gross/net fallback. Mandates and benchmarks need a
  source and an observation within 180 days through the review date.
  The reviewed exposure must confirm the benchmark. Supply 21 consecutive
  USD adjusted closes ending on the review session for both funds. Return
  measures the change from first to last. Maximum drawdown measures the
  worst fall from a running peak. Neither predicts future results.
- **Eligible** means a comparable, distinct share class in the same identifier
  system with matching class, mandate and benchmark, ignoring case and
  repeated spaces. The incumbent must qualify for Hold under the personal
  policy. Already-held alternatives need a separate consolidation analysis.
  **Excluded** covers every other request with reasons. No eligibility
  here certifies tradability or selects an order. Only `--holdings-run`
  can support constituent overlap bounds against the incumbent and other
  positions. A share-class identifier alone cannot establish economic fit.
- Supply optional same-day sourced bid-ask spreads in basis points and
  separate estimates for all-in trading costs on both legs (including
  spread and slippage) and incremental taxes in USD. Use explicit zero
  only if supported. Without both costs, payback and net savings stay
  unknown. At constant value and fees, 10 bp saved on 6,000 USD is 6 USD
  annually. A 3 USD switch pays back in six months. Horizon net savings
  also require a policy horizon. A positive estimate leaves execution,
  future performance and any unresolved concentration risks open.

Run contributions, candidate reviews and finalized decisions separately.
The [offline tests](../tests/test_replacements.py) exercise the installed
command, exclusions, repeatability and unchanged inputs.

## New cash contributions

Ask `$etf-expert:review Where would a new 500 USD go in this account and why?`
with the account and saved prices. Supply the amount **outside** the reported
balance. If the deposit is already in the snapshot, use a pre-deposit snapshot
or review the existing cash separately. The command cannot detect a duplicate
deposit from one snapshot.

```powershell
uv run --offline --no-sync etf-expert review-portfolio data/runs/import-1/snapshot.json --section 1 --as-of 2026-12-11 --prices data/runs/prices-1 --contribution 500 --currency USD --fee-per-buy 1.00 --output data/runs/deposit-1
```

The command writes `contribution.md` and `contribution.json` in a new folder.
It preserves the original review evidence, including any pre-deposit checks,
alongside the scenario. It leaves positions, policy, research profile and
ledger unchanged. Run `--decisions` separately. No orders are submitted.

- Only the deposit can pay for purchases or fees. The positive contribution
  and optional nonnegative flat fee must be in whole cents. Fees default to
  zero and apply once per funded listing. Use whole shares at unadjusted
  market close, rounding each purchase up to cents. No FX, spread, taxes
  or other costs are modeled. Actual execution prices can differ.
- Use the same account, policy and valuation checks as above. Sizing needs
  known cash, dated classifications, verified US ETF closes in USD and
  matching quantities and share dates for all current positions. Missing
  or conflicting holding prices block all purchases. A missing or mismatched
  quote for the optional `--candidate` blocks that listing alone. Eligibility
  is for this personal policy review. It does not certify broker tradability,
  legal identity or eligibility for a separate research simulation.
- With cash included, measure gaps on account total plus the deposit. Spend
  only above the upper cash target. With cash excluded, measure gaps on
  invested value and grow that denominator with each purchase. An account
  with no invested base then has no measurable drift. A class inside its
  range or below the review threshold gets no addition.
- Start with the largest initial shortfall to a class minimum. Break ties
  by existing positions first, then smaller values and symbol. Visit each
  eligible listing once. Stop at the class minimum, remaining budget or
  applicable limit. Recheck headroom after fees, including earlier purchases.
  The policy limits fund weights and position count when specified. Unverified
  bond preference limits prevent bond purchases. A single pass can leave
  cash even if a different order could invest more.
- Before weights include the deposit. After weights include purchases and
  fees. For example, on a synthetic 1,000 USD account holding 600 in equity,
  300 in bonds and 100 in cash, a 500 deposit makes a 60/30/10 policy target
  900, 450 and 150 respectively. At prices of 50 and 25 with zero fees
  and sufficient room, six shares of each cost 450. The remaining 50 joins
  the original 100 in cash. See the [offline test](../tests/test_contribution.py).

## Rebalancing simulation

For a reconciled USD account, compare three alternatives at the same saved
close. Supply the anticipated contribution in USD. Keep all inputs and
outputs private under `data/runs/`.

```powershell
uv run --offline --no-sync etf-expert rebalance data/runs/import-1/snapshot.json --section 1 --as-of 2026-12-11 --prices data/runs/prices-1 --contribution 500 --fee-per-trade 1.00 --spread-bps 5 --share-step 1 --output data/runs/rebalance-1
```

You can also pass a normalized account file without `--section`. Use
`--history PATH` and `--version VERSION` to pin the saved policy as in a
review. The new directory contains `rebalance.md` and `rebalance.json`,
including the source evidence, terms and exclusions. Missing prices,
unreconciled cash, unconfirmed quantities, stale dates, missing classifications
or incomplete rebalancing rules block sizing. No order, ledger entry or
account update occurs.

| Scenario | Funding and permitted trades |
| --- | --- |
| Hold | Keep today's positions and cash. |
| Wait | Add the deposit. Leave it in cash or buy existing ETFs using only the deposit, including costs. |
| Rebalance | Use current cash and net sale proceeds, with no deposit. |

The simulation marks all shares at the verified close. It reports the
difference from broker totals within the review's one-cent tolerance per
position. The default is whole-share trades, zero fees and zero spread.
`--share-step 0.01` permits hundredths, including partial trims. Existing
fractions smaller than one step remain. Enter a one-way spread in integer
basis points. Apply it to gross value on each side, round outlays up and
receipts down to cents, then pay the flat fee once per traded fund.
Tax lots and taxes are unknown and excluded. Sale proceeds are available
immediately. The wait scenario assumes unchanged prices.

The search aims to clear count, fund and equity caps and bring class drift
strictly below the saved review threshold. It reports distance to the actual
target or range separately. All checks use the post-cost policy denominator,
including invested value for cash-excluded policies. Missing bond risk
evidence blocks bond purchases when the policy limits duration or credit.
Each scenario lists unchecked bond limits and missing position, fund weight
or equity preference limits. If measured breaches clear but any of these
checks remain unknown, the result is **unverified**.

Among passing plans the search favors lower gross trading, then lower cost.
Turnover divides gross sales plus purchases at close by starting value
including any deposit. For example, take a synthetic 1,000 USD account
with 14 equity shares at 50, eight bond shares at 25 and 100 cash. With
60/30/10 targets, a 200 bp threshold, a 60% fund cap and zero costs, selling
two equity shares funds four bond shares. Cash stays at 100 and turnover
is 20%. See the [offline tests](../tests/test_rebalance.py).

The search tries one net trade per held listing and keeps 12 alternatives
per trade count, up to 6,000 trials per scenario. It samples larger lot
ranges around policy and funding boundaries. It can miss a feasible plan
or a lower-turnover solution. **Infeasible in search** shows the best
funded attempt found, ranked by excess position count, cap excess, then
drift at or above threshold. Check its remaining breaches before interpreting
any trade quantities. The separate [contribution planner](#new-cash-contributions)
still uses its original one-pass purchase rules.

## Decisions and record

Python computes the observations and limits the available actions. Codex
chooses among them, weighs competing evidence and writes the explanations.
These are conservative rules for directional policy reviews.

| Action | Required evidence |
| --- | --- |
| Buy / Add | A new listing / existing position in a class underweight by at least the threshold, with cash above the policy range and room under applicable limits. New listings need a free slot. Unchecked bond risk limits block increases in bonds. |
| Hold | A documented holding within applicable weight and count limits whose class drift is below the review threshold. |
| Reduce | A partial trim for a breached fund or equity limit or a class overweight by at least the threshold. |
| Sell | Full exit only when the policy sets a zero upper bound for the entire class. Reported losses never select an action. |
| Insufficient Evidence | Always available. Required for missing targets or threshold, unresolved account gaps or conflicting signals such as a fund above its cap in an underweight class. |

For each row give `action`, `reason`, `conviction` (low, medium or high,
low for Insufficient Evidence), `conviction_reason`, `counterargument` and
`reassess_when`. State account-wide `priorities`. Keep trade amounts out
of the text. The current policy sets no fund-specific trade sizes. Nothing
places orders.

Repeat the preparation command with the same inputs, a new output directory
and `--decisions PATH`. Python recomputes the evidence and checks its digest,
row coverage, allowed actions and required fields. It cannot verify the
meaning of free text. Review the explanations against the dated observations.
Exit 2 indicates an invalid input, changed evidence or a file error. A
successful run writes `review.md` and a UTC-stamped `review.json` with
the decisions, evidence, policy version and sources. Preserve both files.
For [forward tracking](recommendations.md), add `--ledger PATH` to the
final command with `--decisions`. Keep this separate from policy `--history`.

To turn a holding's `reassess_when` note into investor-defined checks,
[save a versioned thesis](theses.md) against its tracked review. The original
decision and counterargument stay in the ledger.
