# Review an account snapshot

`etf-expert diagnose` reports what was visible in one account section.
It runs offline without a research pool, simulation profile or allocation.
Keep inputs, evidence and results private under the ignored `data/runs/` folder.

## Try a synthetic account

Save this as `data/runs/account.json`. It uses the synthetic symbols from the
holdings tests. You can also use an `account-N.json` file from the
[brokerage importer](portfolio-import.md). Run that step first for localized
amounts or a screenshot transcription. Each diagnostic reads one normalized
section and checks exact differences even within the importer's rounding tolerance.

```json
{
  "schema_version": 1,
  "account": "Synthetic account",
  "currency": "USD",
  "as_of": "2026-12-11",
  "account_total": "1000.00",
  "cash": "100.00",
  "positions": [
    {
      "symbol": "SYNTH_A", "market": "US", "value": "500.00",
      "reported_gain_loss": "-1.23", "reported_gain_pct": "-0.25",
      "classification": {
        "asset_class": "equity", "mandate": "Large cap",
        "as_of": "2026-12-10", "source": "Synthetic fund A factsheet"
      }
    },
    {
      "symbol": "SYNTH_B", "market": "US", "value": "150.00",
      "classification": {
        "asset_class": "equity", "mandate": "Large cap",
        "as_of": "2026-12-10", "source": "Synthetic fund B factsheet"
      }
    },
    {
      "symbol": "SYNTH_C", "market": "US", "value": "250.00",
      "classification": {
        "asset_class": "bond", "as_of": "2026-12-10", "source": "Synthetic bond factsheet"
      }
    }
  ]
}
```

```powershell
etf-expert diagnose data/runs/account.json --as-of 2026-12-11 --output data/runs/review-1
etf-expert diagnose data/runs/account.json --as-of 2026-12-11 --holdings-run tests/fixtures/holdings-evidence --output data/runs/review-2
```

Read `diagnostics.md` for the review and `diagnostics.json` for the full
evidence, errors, file hash and resolved policy. Decimal amounts and computed
percentages are saved as strings. Unknown values are null. Each run requires
a new output folder. Missing evidence is a report result. Invalid required
inputs or an existing destination cause exit code 2.

The account is 65% equity, 25% bonds and 10% cash. With the example
[personal policy](investment-policy.md) saved, equity exceeds its upper
target by 5 percentage points. Without targets the weights remain available.
The second run also measures 50% security overlap for A and B. C has no
holdings in this cohort, so the two other pairs remain unknown.

## Reading the checks

- Supply a positive reported account total, one three-letter currency, a
  section name and a positions array with a symbol per row. Use plain decimal
  amounts (up to 15 whole and 10 fractional digits). Only gains and losses
  may be negative. Omit or use null for unknown optional values. Use an
  explicit zero for known zero cash. Do not enter a unit price as `value`.
  The report preserves reported gains without inferring a period or cost basis.
- Account weights divide each reported position value by the account total.
  The residual subtracts known position values and disclosed cash from that
  total. When cash is unknown, the residual may include cash. No part is
  automatically assigned. A supplied `invested_total` is checked independently.
  Otherwise invested value requires known cash and equals total less cash.
  Every difference, even one cent, stays visible and blocks exact allocation
  drift. Duplicate symbols and missing values remain visible as well.
- `--as-of` chooses the review policy. Use `--history PATH` for a separate
  policy history and `--version ID` to replay a recorded policy (including
  `none`). The snapshot date can be earlier. An undated snapshot retains
  reported weights but cannot establish dated classifications or drift.
  All monetary amounts stay in the account currency. No FX conversion is made.
- Policy weights use the account total for cash inclusion or invested value
  for exclusion. Missing cash treatment leaves the policy denominator unknown.
  The count excludes cash. The largest three positions use reported values.
  A partial list can show a count breach. A fund with its own valid value and
  denominator can be checked independently of missing classifications.
- A dated source on or before the snapshot supports a manual `bond` or
  `equity` classification. Other exposures remain in the denominator as
  unknown, blocking exact equity and bond deviations. Cash drift can still
  be measured. Positive drift is overweight, negative is underweight. Inside
  an inclusive range drift is zero. Reaching the absolute threshold calls
  for review. Preference caps on bond duration and credit need separate
  evidence and remain unassessed.

## Optional evidence

Matching documented `mandate` labels flag possible shared exposure only.
`--holdings-run` replays [raw issuer evidence](holdings-evidence.md) for
unique US symbols. This match does not establish legal fund identity.
Observation dates must satisfy the cohort checks and be within both 180 days
and the cohort age limit at the snapshot. Security overlap requires positive
resolved NAV for both funds on the same date. Partial coverage gives bounds.
Sector bounds use the documented equity sleeve, require a common observation
date and versioned taxonomy with classified exposure in every equity fund,
and retain unclassified NAV. JSON also shows contributions to the account.

For a later valuation, add `--prices PATH` pointing to a verified
[daily-prices run](daily-prices.md) for the review date. For example, a row
could contain `"market": "US", "venue": "P", "quantity": "2.5",
"quantity_basis_date": "2026-12-24"`. Supply the exact quantity only when
confirmed on the provider's share basis for the final completed trading
session. That session must follow the snapshot. Check splits first.
Only a matching US listing, venue, USD currency and that session's
`market_close` qualify. No quantity is inferred. An earlier close or
adjusted close cannot fill a gap. Missing quotes leave individual valuations
available and the combined invested value unknown. Later values exclude
cash and never change snapshot weights, gains or policy checks.
