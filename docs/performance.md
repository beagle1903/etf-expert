# Measure account performance

Use two dated [normalized accounts](portfolio-diagnostics.md) from the
[importer](portfolio-import.md) or manual records, plus dated activity
for the entire interval. Keep all files, ledger and output private under
Git-ignored `data/runs/`. Measurement and replay run offline and print
private JSON to the terminal. Avoid sharing logs or uploading the report.

## Run a synthetic example

Save these three UTF-8 files in `data/runs/`. Use `opening.json` for the
first closing statement.

```json
{
  "schema_version": 1, "account": "Demo", "currency": "USD",
  "as_of": "2025-07-01", "account_total": "1000", "cash": "100",
  "positions": [
    {"symbol": "SYNTH", "market": "US", "venue": "P", "quantity": "9", "value": "900"}
  ]
}
```

Use `closing.json` for the final closing statement.

```json
{
  "schema_version": 1, "account": "Demo", "currency": "USD",
  "as_of": "2025-07-03", "account_total": "1597", "cash": "597",
  "positions": [
    {"symbol": "SYNTH", "market": "US", "venue": "P", "quantity": "10", "value": "1000"}
  ]
}
```

Use `history.json` for the sourced records. The July 2 account value
includes the deposit. The July 3 dividend funds the purchase of one share.

```json
{
  "account": "Demo", "currency": "USD", "start": "2025-07-01", "end": "2025-07-03",
  "source": "Synthetic statements and transactions", "collected_at_utc": "2025-07-04T02:00:00Z",
  "complete": true, "flow_timing": "end_of_day",
  "events": [
    {"id": "a", "date": "2025-07-02", "type": "deposit", "amount": "500"},
    {"id": "b", "date": "2025-07-03", "type": "distribution", "amount": "100"},
    {"id": "c", "date": "2025-07-03", "type": "buy", "symbol": "SYNTH",
     "quantity": "1", "unit_price": "100", "fees": "1"},
    {"id": "d", "date": "2025-07-03", "type": "fee", "amount": "2"}
  ],
  "valuations": {"2025-07-02": "1500"},
  "benchmark": {
    "name": "Synthetic index", "currency": "USD", "treatment": "total_return",
    "source": "Synthetic index closes", "collected_at_utc": "2025-07-04T02:00:00Z",
    "levels": {"2025-07-01": "100", "2025-07-02": "100", "2025-07-03": "105"}
  }
}
```

```powershell
$demo = 'data/runs'
etf-expert performance measure "$demo/opening.json" "$demo/closing.json" --history "$demo/history.json" --output "$demo/performance-1"
etf-expert performance replay "$demo/performance-1"
```

Read `performance.md` for the summary. The account grew by $597, including
$500 of new money and a $97 investment gain after $3 of fees. The
time-weighted return was 6.4667%. Investing the same external cash in
the synthetic index gave a $75 gain and a 5% time-weighted return.

## What counts

- The history source and UTC collection time cover both statements,
  intermediate valuations and events. Keep the original files and any
  import records. Use the same stable account label, currency and closing
  convention throughout. Enter actual values and quantities on a consistent
  share basis, including known cash. Omit personal identifiers. A matching
  listing cannot establish legal identity or economic exposure.
- Set `complete` to true only after checking all activity after the opening
  close through the final close, inclusive of the final day. Supply an
  explicit empty events array for confirmed inactivity. A screenshot,
  reconciled sum or ledger alone cannot prove that nothing is missing.
- Give every event a unique ID. Record positive `deposit` and `withdrawal`
  amounts for external transfers. Use `distribution` once per actual cash
  credit and `fee` for standalone debits. For reinvestment record the credit
  and the actual `buy` separately. Do not add a deposit or use adjusted
  prices for the account. A distribution paid out of the account requires
  the corresponding withdrawal.
- For a `buy` or `sell` supply positive quantity and execution price plus
  actual fees, zero if confirmed or null if unknown. Never repeat those fees
  as standalone debits. Use trade-date accounting and execution order within
  each day. Include market and venue on trades if neither statement holds
  the symbol. Short positions, margin, in-kind transfers, split adjustments
  and in-account FX trades are outside this method.
- Alternatively, add `--ledger data/runs/ledger` and omit **all** buys and
  sells from history. This uses validated [fills](recommendations.md) across
  tracked reviews of this account and currency, by New York execution date.
  Check that this covers every trade including reinvestments. Use manual
  history if any are missing. Excluded fills are listed separately.
  Recommendations and simulated trades never enter the calculation.

## Reading the results

`performance.json` details share and cash reconciliation. Expected cash
change equals net deposits plus distributions less net purchase principal
and fees. For each matched position, the change in market value less net
purchase principal measures the price effect. The unexplained total is
the observed change less net contributions, distributions and supported
price effects, adding back fees. Inspect the separate cash and quantity
differences even if the total is zero. Missing fees leave the balance
unknown. Incomplete history, possible duplicate events, inconsistent
listings and reconciliation gaps withhold performance. Identical same-day
cash amounts of one type or identical executions can trigger this check
even with different IDs. Investigate against the original statement.

For reconciled accounts, gain equals closing value less opening value and
net contributions. It includes both realized and unrealized changes.
Returns are cumulative over the stated period. Confirm `end_of_day` only
when the external cash-flow convention is appropriate. Other timing leaves
the gain available and the returns unknown.

- **Time-weighted return** links successive growth factors. Divide each
  post-flow account value less that day's net external flow by the previous
  post-flow value. Multiply the factors and subtract one. Provide
  `valuations` on every intermediate nonzero net flow date. Missing values
  prevent linking. The closing snapshot supplies the last value.
- **Money-weighted return** uses dated investor cash flows and the closing
  value. It solves for a period growth factor using actual days remaining
  divided by total days as the exponent for each flow. Intermediate
  valuations are optional. Multiple sign changes after same-day netting
  can give multiple roots. For mixed signs, opening capital must cover
  net withdrawals through each intermediate date, and closing capital
  must cover net deposits after each such date. Otherwise uniqueness is
  uncertain and the rate is withheld. See the [GIPS calculation guidance](https://www.gipsstandards.org/standards/gips-standards-for-firms/gips-standards-handbook-for-firms/).
- **Hypothetical benchmark** is optional. Supply one named total-return
  series in the account currency on the exact endpoint and net flow dates,
  with its own source and collection time. The series must include reinvested
  distributions. Verify the provider's treatment before using it. The model
  starts with the opening value and applies the same external transfers at
  day end, with fractional exposure and no extra fees or taxes. It never
  adds the account's dividends. Missing levels, incompatible evidence or a
  withdrawal depleting the comparison prevent comparison. No date rolling
  or currency conversion is attempted.

Each run requires a new folder. `evidence.json` freezes the inputs, original
file hashes and relevant ledger evidence. Replay rebuilds both reports
byte for byte from that file without reopening the ledger or fetching data.
This detects changes against the saved reports and cannot authenticate
a statement. Evidence gaps are report results. Malformed inputs, duplicate
IDs, date or account mismatches, an existing destination and failed replay
exit with code 2.

To see the same credits alongside issuer announcements, supply the saved
folder to [`distributions report --performance`](distributions.md). This
reads the reconciled distribution total once. Never enter an announcement
or estimate as a second credit.

## USD and nominal TRY

For a USD account, collect public rates for both statement dates and **every
deposit and withdrawal date**, even if transfers cancel. Only `collect-fx`
uses the network. It requests the explicit dates, without opening account
files. To run the synthetic example above with historical reference rates,
use a fresh output file and report directory.

```powershell
$demo = 'data/runs'
etf-expert performance collect-fx 2025-07-01 2025-07-02 2025-07-03 --output "$demo/fx.json"
etf-expert performance measure "$demo/opening.json" "$demo/closing.json" --history "$demo/history.json" --fx "$demo/fx.json" --output "$demo/performance-try"
etf-expert performance replay "$demo/performance-try"
```

The reference is the Central Bank of the Republic of Türkiye's
[15:30 Istanbul indicative rate](https://tcmb.gov.tr/wps/wcm/connect/EN/TCMB%2BEN/Main%2BMenu/Core%2BFunctions/Exchange%2BRate%2BPolicy/Foreign%2BExchange%2Band%2BBanknotes%2BMarkets/Indicative%2BExchange%2BRates).
In each [dated XML bulletin](https://www.tcmb.gov.tr/kurlar/202507/01072025.xml)
use `ForexBuying` for one USD, in **TRY per USD**. Multiply USD by this
rate. The account uses the statement close and the FX mark occurs earlier
than the US close. This convention measures translation at different times
of day. It cannot establish an executable price or intraday attribution.

Match the calendar date exactly. A Turkish holiday, missing quote or
retrieval failure leaves a gap even when US markets traded. Never roll,
interpolate or substitute a broker fill. The collector saves the dated
URL, UTC collection time, rate or null and any error. Inspect these even
when the command succeeds. `nominal_try` lists unused dates, available
values, signed transfers and any gaps. Missing required rates withhold
TRY performance. USD reconciliation, returns and benchmark remain
independent. Replay uses frozen evidence only. Omitting `--fx` preserves
the original report format.

### Observed conversions

Optionally add `--broker-fx "$demo/broker.json"` to measurement with
`--fx`. This example records a synthetic full conversion for event `a`.

```json
{
  "account": "Demo", "source": "Synthetic broker conversion receipt",
  "collected_at_utc": "2025-07-04T02:00:00Z", "quote": "TRY per USD",
  "conversions": {
    "a": {"date": "2025-07-02", "type": "deposit", "amount_usd": "500", "rate": "39.80"}
  }
}
```

Include only observed conversions matching the account, event ID, date,
type and full positive USD amount. An invalid set is flagged and excluded.
Reference returns always use the same fixing for values and cash flows.
A separate gain uses observed rates where supplied and reference rates
elsewhere. Its conversion effect equals signed reference contributions
less signed adjusted contributions. A more expensive deposit reduces this
gain. A withdrawal yielding more TRY increases it. The original account,
trades, ledger and policy stay unchanged.

### Reading attribution

Both currencies use the same end-of-day flow convention. Translate each
transfer before daily netting and each post-flow value at that day's rate.
Compute money-weighted returns separately from the dated cash amounts.
Attribution requires compatible **time-weighted** returns. A missing
intermediate valuation can still leave money-weighted results available.

For cumulative USD return `u` and currency return `f = final rate / initial rate - 1`,
the linked nominal TRY return is `(1 + u)(1 + f) - 1 = u + f + u*f`.
For example, 10% investment growth and a 20% USD rise give 32% in TRY,
including 2 percentage points of interaction. Subperiod growth factors
multiply. The residual shows any difference after rounding return components
to 12 decimal places in percentage points.

For TRY amounts, split at net transfers. In each interval use starting USD
capital `V`, pre-transfer USD gain `G`, initial rate `S` and rate change `D`.
Add `G*S` (investment), `V*D` (currency) and `G*D` (interaction) across
intervals. Their sum reconciles to closing TRY less opening TRY and net
reference contributions. The amount residual should be zero. New capital
participates only after its deposit. These are nominal lira results.
Purchasing power would require separate inflation evidence.
