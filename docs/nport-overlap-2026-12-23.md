# IVV and IVE N-PORT replay, December 23, 2026

**IVV and IVE fail the 50% direct equity overlap cap.** Their 435 shared
equity ISINs contribute at least **58.028009972196%** of NAV using the
lower of the two reported weights for each security. All 947 position
percentages reconcile. Both signed totals exceed NAV, so the full
upper bound and exact overlap remain unknown.

## Results from the frozen originals

All figures below come from offline replay. This review made no live
filing requests. Both reports cover September 30, 2026, 67 days before
the saved December 6 comparison, within the default 180-day limit.

| Measure | IVV | IVE |
| --- | ---: | ---: |
| Rows reconciled | 508 / 508 | 439 / 439 |
| Long corporate equity rows with valid ISIN | 503 | 436 |
| Duplicate or unmatched equity rows | 0 | 0 |
| Net assets (USD) | 881,268,883,563.93 | 48,203,207,616.27 |
| Liabilities (USD) | 1,403,565,541.82 | 66,791,506.46 |
| Cash outside position disclosures (USD) | 0 | 6,245,360.00 |
| Miscellaneous assets (USD) | 0 | 0 |
| Signed disclosed positions (% NAV) | 100.102203253534 | 100.043847165606 |
| Resolved direct equities (% NAV) | 99.845501872698 | 99.803831876139 |
| Signed disclosed less resolved (% NAV) | 0.256701380836 | 0.240015289467 |
| 100 less resolved (% NAV) | 0.154498127302 | 0.196168123861 |
| 100 less disclosed (% NAV) | -0.102203253534 | -0.043847165606 |
| NAV less positions and separate cash (USD) | -900,685,473.67 | -27,381,100.37 |

Total assets less liabilities agrees with net assets in each filing.
The negative residuals above describe the gap between the position list
and net assets. Neither residual establishes a filing error. In particular,
100 less resolved cannot serve as a budget for all other exposures here.

IVV has two other fund positions, one collateral fund position, a right
and a future. IVE has one other fund position, one collateral fund
position and a future. Each collateral position is counted once.
The futures' USD notionals are 1,266,113,550.00 and 84,561,938.71
respectively. Their reported values are 5,191,554.55 and -1,821,698.71.
IVE row 255 reconciles arithmetically but its negative weight violates
the overlap model. No futures look-through, collateral netting, rescaling
or sector assignment was attempted.

## Method and limits

- Calculate `100 × valUSD / netAssets` with 50-digit decimal precision.
  Truncation toward zero at 12 decimal places in percentage points
  (11 for IVE's negative future) reproduces every reported `pctVal`.
  This is an observed convention for these two files. No tolerance is
  added. Retain source strings, the calculated percentage, the signed
  difference and all reconciliation failures. Blanks stay unknown.
- Resolve only long USD corporate common equity share rows with one
  valid security ISIN and a reconciled weight. Preserve lending flags,
  duplicate rows, unmatched identifiers and non-equity rows separately.
  A duplicate needs review before a bound can be used.
- For the direct long equity lower bound, sum the smaller reported NAV
  weight for every shared ISIN. Use the original fund NAV denominators.
  Truncation can only reduce these positive weights. Unidentified equities
  can add matches. Cash, other funds, collateral, shorts, derivatives
  and liabilities contribute no direct long equity rows and cannot subtract
  from that sum. The metric does not measure net economic exposure.
- Require aligned, fresh dates, a reconciled balance sheet, verified
  percentages, usable long equity rows, no duplicate equity ISINs and
  direct equity value within NAV. Report any failures in
  `lower_bound_errors`. The separate `bounds_usable` flag describes
  eligibility for the [two-sided model](holdings-evidence.md#dates-sectors-and-overlap).
  Only that model can supply an upper bound, using the remaining NAV
  budget for unidentified holdings, truncation and cash. It requires a
  complete nonnegative accounting of NAV with no unsupported exposures.
- A lower bound above 50% fails. A pass requires an upper bound at or
  below 50%. All other cases remain unknown, including a lower bound
  of exactly 50% with no upper bound. The decision is research only.
- For #77, the resolved rows can support dated classification research.
  Their weights alone cannot prove portfolio sector compliance or make
  either fund eligible for selection.

## Evidence and replay

[Acquisition](https://github.com/beagle1903/etf-expert/issues/83#issuecomment-7941981959)
verified the originals on December 22. Provider logs date IVV
`0002071691-26-029094` to November 27 and IVE `0000940400-26-047639`
to November 25. The [#84 search](https://github.com/beagle1903/etf-expert/issues/84#issuecomment-7942340646)
reconciled 171 trust filings accepted from September 30 at 00:00 through
December 22 at 02:53:30 Eastern. No applicable amendment was observed.
Exact December 6 versions and complete correction history remain unknown.
The saved strict verifier still returns `handoff=false`. The separate
[#84 research decision](https://github.com/beagle1903/etf-expert/issues/84)
allows this diagnostic only. [#87](https://github.com/beagle1903/etf-expert/issues/87)
tracks strict historical verification.

Run from a checkout with the original private evidence. The first command
reproduces the prior #83 and #84 checks, including the December 20 review.
The second verifies pinned acquisition and history inputs, replays the
originals and writes a new local JSON file. Use an unused output path.

```powershell
uv run --offline --no-sync python -B data/runs/nport-84-20261222T075248Z/verify.py
uv run --offline --no-sync etf-expert holdings nport-replay data/runs data/runs/nport-76.json
```

The CLI and direct script produced identical bytes with SHA-256
`64e9c22a71b8515c00786d74cf7e43593a345963d1e532e7d45512c97fe0502d`.
An independent check using the original USD values and net assets gave
58.028009972416% to 12 decimal places, consistent with the slightly
smaller sum of the truncated reported percentages.
The private source directories are `nport-83-20261222T072741565516Z`
and `nport-84-20261222T075248Z`. The report contains row-level data and
belongs outside Git. It does not feed the allocator.

## Synthetic tests

`tests/test_nport_overlap.py` exercises the research boundary, input
integrity, dates, missing weights, precision, unsupported exposures,
accounting and deterministic replay. A partial fixture has 25% matched
and unresolved budgets of 10% and 5%, yielding 25–40% and passing the
50% cap. Another gives 45–55% and remains unknown. These examples use
synthetic positions only. Signed fixtures with collateral and futures
check that 49% and 50% lower bounds alone remain unknown and 51% fails.
