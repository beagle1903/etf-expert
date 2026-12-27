# Import a brokerage screenshot or manual account

Attach the screenshot to Codex and use a prompt like this one.

> Follow docs/portfolio-import.md. Transcribe every visible account section
> and row into data/runs/transcription.json. Leave out personal identifiers.
> Mark cropped rows and ambiguous fields, including unclear tickers. Show me
> the reconciliation and any corrections from etf-expert import-portfolio.
> Keep the image out of the repository.

You can type the same JSON by hand with `"source": "manual"`. Python runs
offline and reads only JSON. Keep the transcription and outputs under
Git-ignored `data/runs/`. Do not copy images into the project. Investor
positions never update the research pool or issuer holdings.

## Try two synthetic sections

Save the following as `data/runs/transcription.json` in UTF-8. Each section
has its own currency and number format. The US account has a one-cent
difference. The TRY account has no visible date.

```json
{
  "schema_version": 1,
  "source": "screenshot",
  "sections": [
    {
      "account": "US funds", "currency": "USD", "number_format": "en-US",
      "as_of": "2026-03-02", "account_total": "$1,100.01",
      "invested_total": "$1,000.01", "cash": "$100.00", "position_count": 2,
      "positions": [
        {
          "symbol": "SYNTH_A", "market": "US", "unit_price": "$128.34",
          "value": "$750.00", "reported_gain_loss": "($4.00)", "reported_gain_pct": "-0.53%"
        },
        {"symbol": "SYNTH_B", "market": "US", "value": "$250.00", "quantity": null}
      ]
    },
    {
      "account": "Local funds", "currency": "TRY", "number_format": "tr-TR",
      "as_of": null, "account_total": "₺1.234,56", "cash": "0,00",
      "positions": [
        {"symbol": "SYNTH_C", "market": "TR", "value": "1.234,56 ₺", "reported_gain_pct": "%+1,25"}
      ]
    }
  ]
}
```

```powershell
etf-expert import-portfolio data/runs/transcription.json --output data/runs/import-1
etf-expert diagnose data/runs/import-1/account-1.json --as-of 2026-03-02 --output data/runs/review-1
```

Omit `--output` for a fresh UTC timestamp folder in `data/runs/portfolios/`.
Each import requires a new folder, including after corrections. The command
also accepts a single [normalized manual account](portfolio-diagnostics.md#try-a-synthetic-account)
as input with plain ungrouped decimals, without a `sections` wrapper.
The same import checks apply.

## What to transcribe

- Use a section per account and currency. Copy a positive `account_total`,
  the displayed securities subtotal as `invested_total` and known `cash`.
  Use zero only for a displayed or confirmed zero. Leave undisclosed values
  null or omit them. A subtotal alone can be reconciled, but does not
  establish an account total. Never combine currencies or convert amounts.
- Quote displayed amounts. Use `tr-TR` for `1.234,56` and `en-US` for
  `1,234.56`, even when the screen language differs from the currency.
  JSON numeric literals always use plain decimal notation. The optional
  money symbols are `$` for USD and `₺` for TRY. Only gains and losses may
  be negative. Percentages use percentage points. Both gain fields can
  appear on a section or position. No period or cost basis is assumed.
- Enter `symbol` and listing `market` for each position. Use `venue` when
  known. A row inherits the section currency unless explicitly specified.
  Copy total position value into `value` and the price of one share into
  `unit_price`. Never divide them to fill `quantity`. Supply an exact
  quantity only when known. The [diagnostics rules](portfolio-diagnostics.md#optional-evidence)
  apply to optional `quantity_basis_date` and `classification`.
- Use YYYY-MM-DD for a known `as_of`. The import time never fills a missing
  snapshot date. Missing dates and quantities remain null. An undated
  section can show weights but cannot support dated conclusions.
- Copy the displayed `position_count` if available. Include even partial
  rows. Set `"cropped": true` on a row or section cut off by the screenshot.
  For an uncertain field, preserve the visible text and list the field,
  for example `"symbol": "A?C", "ambiguous_fields": ["symbol"]`. Mark
  plausible but uncertain readings too. A matching sum cannot prove
  completeness or verify a ticker's identity.

## Reading the result

`snapshot.json` records the input hash, collection time, original section
fields, normalized values, reconciliation and corrections. Inspect
`sections` in input order. Each section sums only known position values
in its currency. The subtotal difference is the reported invested total
minus that sum. If the subtotal is absent, the comparison requires the
account total and known cash. With cash, the importer also checks the
account total against positions plus cash and any reported subtotal plus
cash. No residual is assigned to a position or to unknown cash.

The absolute tolerance is **0.01 inclusive** for USD and TRY to allow
a cent or kuruş of display rounding. Other currencies require exact
agreement. Differences stay visible. [Diagnostics](portfolio-diagnostics.md)
still requires exact agreement for allocation drift.

- **Exit 0** writes the record and one `account-N.json` per section for
  `diagnose`. These files carry only fields supported by diagnostics.
  Keep the record for unit prices and original readings.
- **Exit 1** saves the record and lists corrections. Cropping, ambiguous
  fields, missing markets or values, duplicate symbols within a section,
  incomplete counts, currency conflicts and unexplained totals withhold the
  affected account file. Correct the input before relying on that section.
  Independently valid sections retain their original one-based numbers.
- **Exit 2** indicates malformed input, an existing destination or an I/O
  error. Fix the cause and use a fresh output folder.
