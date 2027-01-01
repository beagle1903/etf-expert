# Track recommendations locally

## Start at the decision

In the [review example](portfolio-review.md#nine-position-example), replace
the final command with the following. Use a fresh result directory for
each review and keep the same private ledger for the same account.

```powershell
$ledger = 'data/runs/ledger'
etf-expert review-portfolio @reviewArgs --decisions "$demo/decisions.json" --output "$demo/result" --ledger $ledger
etf-expert recommendations show $ledger
```

The ledger is optional. Preparation writes no decisions. At finalization,
the CLI archives the complete validated review at
`reviews/<review ID>.json` in the ledger. The ID is the SHA-256 of the
canonical review JSON, including its UTC recording time. Open that file
to see the original policy, priorities, account values, optional close
checks, holdings evidence, gaps and source references. Keep the original
source files for deeper audits. The digest can detect edits but cannot
authenticate the local clock or prove when evidence became public.

Each new review creates another version, even for the same action.
`show` lists decisions chronologically. A `supersedes` link points back
to the previous row for the same account label, symbol, market, venue
and currency. Use unique, stable account labels. Incomplete or ambiguous
identifiers cannot establish continuity. A listing match alone cannot
establish legal identity or equivalent exposure.

The same ledger can hold [investment theses and assessments](theses.md)
in `theses/`. Use `thesis replay` for this history. Decision, fill and
forward outcome reports stay separate.

## Compare later observations

Use a [daily price run](daily-prices.md) covering the first eligible close
through the latest horizon you want to check. Use actual tracked symbols
and dates. The synthetic screenshot symbols have no real price history.

```powershell
etf-expert recommendations evaluate $ledger --prices data/runs/watch-1 --output data/runs/check-1
etf-expert recommendations replay data/runs/check-1
```

Evaluation is offline. Each new folder contains the tracked reviews,
price manifest, raw responses, daily report and two outcome files. Read
`outcomes.md` for a comparison table linked to the original reviews and
`outcomes.json` for endpoint dates, prices, revisions and reasons. Replay
checks the frozen price evidence and reviews, then compares the rebuilt
report byte for byte. Later reviews, policy changes, fills and price
collections do not enter that replay. Keep evaluations in new directories.
A malformed input or failed replay exits 2. Coverage gaps appear in the
report even when evaluation succeeds.

### Measurement rules for forward-v1

- Entry is the first scheduled US close on a date strictly after **both**
  the review's as-of date and its actual recording date in New York.
  This excludes the recording day even for a morning review. Historical
  snapshots reviewed today cannot start tracking in the past.
- Exit is the close 5, 20 or 60 US trading sessions after entry. The
  [daily calendar](daily-prices.md#calendar-and-completion) determines
  those dates independently of which quotes arrived. Only the two
  endpoints are required. Other gaps and provider errors stay visible.
- Use the exact US listing and USD adjusted closes from one saved run.
  The percentage return is `100 × (exit / entry − 1)`. Use the provider's
  dividend and split adjustments once. Do not substitute the broker
  valuation or an unadjusted price. The collection time identifies the
  vintage of the data, which can include later corrections.
- For Buy, Add and Hold compare one unit of ETF exposure with leaving
  that unit in zero-interest USD cash. For Reduce and Sell compare moving
  one unit into cash with continuing to hold it. The difference in
  percentage points is hypothetical return less alternative return.
  For example, a 3% rise after a Reduce gives −3 points on the trimmed
  portion. There is no assumption about how much was trimmed.
- Ignore taxes, spreads, trading costs and slippage. These comparisons
  measure directional exposure only. They cannot assess policy suitability,
  account performance or realized profits.

Each horizon counts all tracked rows, including repeated and superseded
decisions. Overlapping samples are dependent. Do not infer predictive
accuracy from these counts.

| Status | Interpretation |
| --- | --- |
| measured | Both required adjusted closes are available. |
| revised | A required adjusted close changed versus the baseline supplied to `daily-prices collect --previous`. The report uses the new value and shows both versions. |
| pending | The next required close lies beyond the price run's last completed session. |
| missing | A required close is already due but absent, including an omitted symbol or a window starting too late. |
| unevaluable | Insufficient Evidence, unsupported or mismatched listing, or calendar coverage exhausted. |

Without an overlapping baseline a measured return can still contain
undetected revisions. Inspect the daily report for the compared sessions.
No previous evaluation is overwritten.

## Record an actual fill only if supplied

Copy the review ID and one-based row from `show`. Supply one JSON file
per execution, with a unique ID, the exact symbol and a timestamp with
an offset. The timestamp must follow the review. Prices and fees use
account currency. Use `null` for unknown fees.

```json
{
  "id": "example-fill-1",
  "review": "<review ID>",
  "row": 1,
  "symbol": "IVV",
  "executed_at": "2026-12-23T11:00:00-05:00",
  "side": "sell",
  "quantity": "0.25",
  "unit_price": "100.00",
  "fees": null
}
```

```powershell
etf-expert recommendations trade $ledger data/runs/fill.json
etf-expert recommendations show $ledger
```

Fills are stored separately in `transactions/`. An actual buy or sell can
differ from the recommendation. No orders are placed or inferred. A fill
alone cannot establish realized results, so those remain unknown and
fills never enter hypothetical outcomes.

With two dated snapshots and confirmed activity coverage, you can use
these fills in a separate [account performance report](performance.md).
