# Distribution calendar and income history

## Collect without an account

```powershell
etf-expert distributions collect --symbols YMAX YMAG --output data/runs/calendar-1
etf-expert distributions replay data/runs/calendar-1
```

Open `distributions.md` for upcoming payments, past per-share totals and
individual declarations. `distributions.json` includes exclusions, revisions
and calculation inputs. The terminal shows coverage and the report path.
Keep the whole run under Git-ignored `data/runs/`, especially private reports.

Omit `--symbols` to use `data/runs/daily/watchlist.txt` or specify
`--watchlist PATH` in the [daily format](daily.md). No benchmarks are
added. Only the two pinned US listings below are fetched, once each at
most. Other symbols and conflicting venue pins remain in coverage as
unsupported. A failed request, changed page layout, missing identity or
invalid row is visible separately. Coverage counts usable tables and
does not establish completeness or freshness.

| Issuer table | NYSE Arca listing | CUSIP |
|---|---|---|
| [YieldMax YMAX](https://yieldmaxetfs.com/our-etfs/ymax/) | YMAX:P | 88636J659 |
| [YieldMax YMAG](https://yieldmaxetfs.com/our-etfs/ymag/) | YMAG:P | 88636J642 |

The pilot uses dollar amounts from these US listings as USD. Each row
includes declaration, ex-dividend, record and payable dates. The issuer's
ROC field is an estimate of return of capital. A distribution can include
returned capital. These amounts do not measure investment gain or taxable
income. The tables do not reliably classify one-offs. Type stays unknown
without review. Listing checks do not establish economic exposure.

### Check for corrections

```powershell
etf-expert distributions collect --symbols YMAX YMAG --previous data/runs/calendar-1 --output data/runs/calendar-2
```

Each table reports one total per ex-date. Conflicting rows on the same
date are excluded. Compare consecutive successful runs by listing and
ex-date. Only the current row enters totals. Changes retain both versions
and the earlier collection timestamp and response hash. The actual time
of correction is unknown. A disappeared row may reflect truncated history
or a changed ex-date. It is flagged when a usable new table exists, without
inferring cancellation or carrying the old amount forward. A failed fetch
leaves that symbol unavailable. Keep earlier runs for longer history.

## Add evidence offline

Use the original collection and any combination of these three optional
inputs. Each report uses the current New York date and the original
collection times. Replaying a report keeps its saved date.

```powershell
etf-expert distributions report data/runs/calendar-1 --review data/runs/types.json --eligibility data/runs/shares.json --performance data/runs/performance-1 --output data/runs/income-1
etf-expert distributions replay data/runs/income-1
```

The following UTF-8 JSON examples illustrate the format. Replace the
illustrative fields with evidence checked against your collection.

### Classify payments in types.json

```json
{
  "source": "Example dated issuer notice identifying the payment type",
  "as_of": "2026-12-22", "collected_at_utc": "2026-12-24T20:00:00Z",
  "rows": [
    {"symbol": "YMAX", "venue": "P", "ex_date": "2026-12-23",
     "amount_per_share": "0.0483", "type": "regular"}
  ]
}
```

Use `regular`, `special` or `other` only when documented. Omit unknown
classifications. Recheck the exact amount after corrections. For a simple
per-share scenario, take the last two past payments within 45 days after
skipping confirmed specials. Both must be reviewed regular. Partial tables,
missing prior rows and insufficient reviews block the estimate. This short
window is a pilot assumption for these funds. It projects one unannounced
amount without a date, annualization or projected share count. Special
payments still enter the announced history.

### Supply verified entitlements in shares.json

```json
{
  "account": "Demo", "currency": "USD", "source": "Example broker entitlement statement",
  "as_of": "2026-12-24", "collected_at_utc": "2026-12-24T20:00:00Z",
  "rows": [
    {"symbol": "YMAX", "venue": "P", "ex_date": "2026-12-16", "quantity": "10", "verified": true},
    {"symbol": "YMAX", "venue": "P", "ex_date": "2026-12-23", "quantity": "12.5", "verified": true}
  ]
}
```

Use actual eligible shares on the same share basis as each declaration.
Never apply a current position across prior dates. An ex-date must have
occurred by the evidence date, which cannot be later than the New York
collection date. An omitted row, null quantity or
`verified: false` leaves the personal amount unknown. Verified zero shares
means zero. The gross estimate multiplies eligible quantity by that event's
per-share amount, before withholding and without FX conversion or assumed
reinvestment. Past subtotals cover only verified events. Payments due today
stay in the upcoming list. Passing the payable date never confirms receipt.

### Read actual brokerage credits

Supply one [performance run](performance.md) for the same USD account.
The report verifies both performance files, then uses the distribution
credits after the opening close through the final close. Unreconciled or
incomplete activity withholds the confirmed total. A reconciled interval
with no credits shows zero. Those credits are account-wide, including
positions outside this pilot. The history has no ticker, tax breakdown or
reinvestment link for a credit. Do not match on date or amount alone.
Record a reinvestment purchase separately in performance. Neither the
purchase nor any forecast or announcement adds to the credit total.

The report freezes the credit extract and performance evidence hash.
Keep the original performance folder for independent reconciliation.
Replay checks the saved issuer responses and regenerates both calendar
files byte for byte without networking or reopening input paths. It cannot
authenticate supplied records. Each output needs a new directory. Invalid
inputs and replay mismatches exit with code 2. Source gaps are report results.
