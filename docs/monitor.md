# What changed since my last review?

Ask `$etf-expert:monitor` with a finalized [review](portfolio-review.md)
and a later brokerage update or saved [daily prices](daily-prices.md).
Use one end-of-day account per comparison. The monitor runs offline on demand.
It writes no decisions and never changes the ledger, policy or standalone daily
briefing. Keep all personal inputs and outputs under ignored `data/runs/`.

## Compare two account dates

Use the same account label and currency. Supply a normalized
[account file](portfolio-diagnostics.md) or an imported
`snapshot.json --section N` with resolved corrections. The account date
must equal `--as-of` and follow the reviewed snapshot date. For a comparison
through today use today's date. The review must contain a same-day valuation,
its embedded policy and validated decisions. Historical work uses those saved
rules even if a different policy now applies.

```powershell
$run = 'data/runs'
$compare = @("$run/review/result/review.json", '--as-of', '2026-12-14', '--account', "$run/update/account-1.json")
uv run --offline --no-sync etf-expert monitor @compare --output "$run/check"
Get-Content "$run/check/monitor.md"
uv run --offline --no-sync etf-expert monitor @compare --verify "$run/check"
```

A new output directory is required. Keep the exact inputs and paths for
offline replay. `--verify` recomputes and compares the JSON and Markdown
byte for byte. A mismatch, invalid input or existing destination exits 2.
A successful report can still have gaps. `monitor.json` preserves both
valuations, the review digest and recording time, policy, source references,
available collection dates, errors, excluded activity and comparisons.
A normalized update has a file hash but no broker collection timestamp.

## Include investment theses

Add `--theses data/runs/ledger` to the command and verification to read
[saved assessments](theses.md) for the requested date. This works with
either valuation mode, independently of `--ledger` for fills. For an estimate
the trigger date may follow the last completed price session. Each matching
thesis shows the original rationale, supporting and conflicting observations,
manual checks and changes since its own previous assessment. A first breach,
continuing breach, clearance, revision or due review gets attention. Missing
assessments, unassessed numeric checks and conflicting listings leave gaps.
The report lists holdings outside thesis coverage. No assessment is created
by monitoring.

## Include fund notices

Pass `--news FOLDER` to both the comparison and verification for an
offline [fund news report](fund-news.md) with the same as-of date. Current
positions with consistent US listings can prompt reassessment for newly
published, upcoming or intervening changes. Search gaps on matching
listings make the comparison incomplete. Other positions are listed
outside news coverage. Confirm fund and class before acting. No thesis,
decision or account data is written back.

## Estimate with unchanged holdings

```powershell
uv run --offline --no-sync etf-expert monitor data/runs/review/result/review.json --as-of 2026-12-14 --prices data/runs/prices --confirm-basis 2026-12-14 --output data/runs/estimate
```

This mode assumes unchanged holdings, classifications and cash, including
no intervening trades or cash movements. Use an account update if you know
of any activity. A verified price run must match the requested date. Its
last completed session can be earlier on a weekend or holiday. The report
shows the actual valuation date. Exact saved quantities must be confirmed
on that session's share basis. Use `--confirm-basis YYYY-MM-DD` only after
checking every position for splits or other unit changes. It applies to the
estimate alone. Missing quantities stay missing.

Only exact US listing, venue and USD matches can use that session's
unadjusted market close. A missing quote leaves the other priced rows visible
and the estimated total and weights unknown. Never substitute an adjusted or
previous close. With both `--account` and `--prices`, prices cross-check
same-session reported amounts within one cent using dated quantities.
Any conflict remains a gap.

## Document activity

Add `--events data/runs/activity.json` to an account comparison and its replay.
Use positive amounts in the account currency, unique IDs and dates after the
first valuation through the second. The following events are synthetic.

```json
{
  "account": "US funds",
  "currency": "USD",
  "source": "Synthetic brokerage activity",
  "collected_at_utc": "2026-12-14T23:00:00Z",
  "events": [
    {"id":"1","date":"2026-12-14","type":"deposit","amount":"500"},
    {"id":"2","date":"2026-12-14","type":"withdrawal","amount":"30"},
    {"id":"3","date":"2026-12-14","type":"distribution","amount":"2"},
    {"id":"4","date":"2026-12-14","type":"buy","symbol":"IVV","quantity":"1","unit_price":"450","fees":"1"}
  ]
}
```

For buys and sells give positive quantities and unit prices, and nonnegative
fees. Use null for unknown fees. Use one trade source. With
`--ledger data/runs/ledger`, include only cash events in the events file.
The [recommendation ledger](recommendations.md) must contain the exact
review. Only fills linked to it within the interval by New York execution
date are counted. Other fills are excluded. If related trades span reviews,
supply a complete events file instead. A distribution must have account
evidence even if the price provider shows an ex-date.

The comparison matches unique symbols with the same market and venue.
This does not prove legal identity or economic equivalence. Check share
units across dates and fills. Missing quantities or a mismatch with documented
net trades leave the price effect unresolved. With matched quantities,
the price effect is the change in position value less purchases plus sales
at execution prices. It includes movement on traded shares. For example,
a position worth 900 at review and 808 after a sale for 99 has a price
effect of +7. With a fee of 1, documented cash rises 98 and account value
rises 6. Any remaining balance difference stays unexplained. Offset errors
can cancel in a total, so check each row. This reconciliation assumes complete
activity and cannot detect unreported round trips.

## Read the result

- **Incomplete** takes precedence over alerts. Check missing quotes,
  unmatched quantities, unresolved classifications, policy gaps, unknown
  fees and unexplained balances. A missing optional drawdown history alone
  does not block an otherwise complete policy comparison.
- **Attention** ranks new limit or drift crossings first, followed by
  continuing breaches, changed positions and reasons to reassess prior
  actions. Resolved limits and documented activity follow. Ties sort by
  subject. The original reassessment text remains for interpretation.
- **Quiet** means no such trigger on covered evidence. The monitor makes
  no decision about trading. A quiet estimate still assumes unchanged holdings.
- Concentration uses the largest and top three weights on total account
  value. Policy checks respect the saved cash treatment. Equity weight
  is unknown without complete classification. Optional 20-session maximum
  drawdown uses 21 consecutive adjusted closes ending on each valuation
  date in the same verified run. Changes are in percentage points.
  Unverified bond duration and credit limits stay unresolved.

The [offline tests](../tests/test_monitor.py) replay synthetic quiet,
threshold, cash, changed-position and missing-quote comparisons.
