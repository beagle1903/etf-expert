# Illustrative ETF portfolio rules

The portfolio command uses the complete saved cohort and the comparison rules
from issue #4. A profile sets the comparison date, market, trading currency,
and an equity or bond allocation, or both. Each allocation specifies its
weight in basis points, number of positions, and the fee metric used to rank
its candidates. Optional fee caps apply to that same metric. Optional bond
limits use dated effective duration, credit weights, and hedge evidence.
The profile may explicitly exclude listing symbols. The evidence age defaults
to 180 days as in comparison. All profile fields affect the rules or cash
arithmetic. Optional risk-tolerance and horizon controls apply the illustrative
policy below. There is no drawdown input or measured risk classification.

## Optional preference policy

Add `risk_tolerance` (`"low"`, `"medium"`, or `"high"`) and/or
`investment_horizon_months` (an integer from 1 through 1200) at profile level.
Omit an unknown preference; explicit nulls, booleans, fractional months and
strings containing numbers are invalid. The 100-year upper bound catches unit
mistakes; it is an input convention. The controls are independent.

Policy `illustrative-preferences-v1` applies these additional limits:

| Requested tolerance | Maximum equity weight | Maximum bond effective duration | Maximum bond below-IG upper bound |
| --- | ---: | ---: | ---: |
| low | 30% | 3 years | 0% |
| medium | 60% | 7 years | 10% |
| high | 100% | No added cap | No added cap |

| Horizon in months | Maximum equity weight | Maximum bond effective duration | Maximum bond below-IG upper bound |
| --- | ---: | ---: | ---: |
| 1–35 | 0% | 1 year | 0% |
| 36–83 | 60% | 3 years | 10% |
| 84–1200 | 100% | No added cap | No added cap |

These are transparent illustrative engineering defaults, not empirically
calibrated suitability recommendations. The qualitative rationale is to limit
equity exposure when tolerance or time available is lower, and to restrict
bond interest-rate and credit exposure rather than treating all bonds as safe.
[Investor.gov's asset-allocation guidance](https://www.investor.gov/introduction-investing/getting-started/asset-allocation)
supports considering both horizon and tolerance; it does not prescribe these
numeric thresholds. The thresholds are deliberately simple policy choices.
Effective duration is interest-rate sensitivity, not maturity or a promise of
recovery by the requested horizon. A longer horizon never guarantees loss
recovery. A passing profile does not establish capital preservation, measured
volatility, drawdown, diversification, or personal suitability. Even the short
horizon bond-only profile can lose money; the current allocator has no cash
reserve sleeve.

Explicit allocation weights remain mandatory, positive and summing to 10,000
bp. The policy checks those weights without rewriting them or inventing bond
positions. A cap of 30% equity implies at least 70% bonds in this two-class
model. A zero equity cap requires omitting the equity allocation entirely.
When controls coexist, use the smallest applicable equity cap and the smallest
applicable bond caps, including explicit allocation caps. A stricter explicit
cap is honored; a looser one cannot override a preference. Fees, hedge targets,
position counts and source-evidence rules retain their existing meaning.
Absent preference caps add no restriction and do not erase explicit caps.

A weight conflict is a valid but infeasible request: the CLI saves actionable
blockers and every candidate, withholds all positions and cash, and exits 1.
Correct weights can still be infeasible if enough eligible bonds or equities
are unavailable. Missing or ambiguous bond evidence cannot pass a cap.
Invalid preference values exit 2 as other invalid inputs do.

For example, extend the JSON example below with `"risk_tolerance": "medium"`
and `"investment_horizon_months": 120`, and change weights to 6000/4000.
Its requested 5.10-year bond cap remains stricter than the policy's 7-year cap,
and its 5% credit cap remains stricter than 10%. Leaving equity at 6001 bp
instead produces a policy conflict. Lowering horizon to 36 months retains
the 60% equity cap but tightens bond duration to 3 years. Run it through the
same `etf-expert allocate snapshot.json profile.json --output portfolio.json`.

Controlled results include `preference_policy`: requested values (null for
an omitted control), version, effective weights/counts/fee/bond constraints,
explanations, limitations, and a `weight_check` with its blockers. That check
covers the requested mix only; overall `status` and candidate reasons cover
evidence and fund capacity. It is not a measured risk label. Profiles omitting
both controls have the exact historical output schema and behavior, with no
inferred preferences or extra policy field.

See the [saved-cohort acceptance report](risk-controls-2026-12-08.md) for
contrasting offline profiles, including an infeasible low-tolerance request.

## Default holdings selection

New allocation calls use `selection_mode: "holdings"`, including profiles that
omit this field. Provide `--holdings-run` with a frozen, hash-checked cache.
The current adapter model supports unique US fund symbols and direct equity
security ISINs; bond and other unsupported evidence can remain unresolved.

The default inclusive guardrails are 5,000 bp (50%) maximum pairwise security
overlap and 4,000 bp (40%) maximum sector weight within the equity sleeve.
These are configurable illustrative policy choices, not universal investment
limits. Explicit profile caps override these defaults and are printed in
`selection_policy.effective_caps`; neither defaults nor requested caps are
silently relaxed. Sleeve weights, position counts and fee eligibility screens
remain profile inputs.

Among all supported combinations that pass the bounds, minimize, in order:

1. The largest pairwise holdings-overlap upper bound.
2. The largest aggregate equity-sector upper bound.
3. Weighted average annual fees within each sleeve, in alphabetic asset-class
   order, then symbol and venue for deterministic ties. Different sleeve fee
   metrics are not added together.

Identical security holdings with different benchmark names fail the overlap
check. Benchmark spelling is not a diversification measure or a gate in this
mode. Share-class identity deduplication and explicitly requested exposure
groups still apply. Same benchmark labels can coexist only when their actual
holdings pass the controls.

Every candidate remains in the report. `counts.holdings_supported` is separate
from fee-screen eligibility. `candidate_evidence` identifies eligible
funds outside the holdings-supported search, with reasons. Optimality is only
within the supplied, usable evidence subset, not the complete directory.
Partial portfolios can pass only when their conservative upper bounds pass.
Missing evidence is unknown, never zero overlap. If coverage is insufficient,
return `unknown_evidence` with no positions and both cash budgets unallocated.
The search is exhaustive within that subset up to 1,000 combinations and 20
positions. If the bound prevents completion, withhold even a feasible interim
combination as `search_limit`; do not claim an optimum.

These checks measure direct holdings and sector concentration. They do not
establish independent economic risks, geographic/style diversification, low
return correlation, volatility or drawdown limits. Sector compatibility still
requires matching dates, taxonomy and version; no classification is guessed.

```powershell
etf-expert allocate snapshot.json profile.json --holdings-run holdings-cache --output portfolio.json
# Explicit historical reproduction only:
etf-expert allocate snapshot.json profile.json --selection-mode legacy_fee --output historical-replay.json
```

`legacy_fee` can also be set explicitly in a profile. It retains the old
fee/symbol/venue ranking, exact benchmark-label deduplication and optional
first-feasible cap search. Without a profile edit, the CLI override reproduces
historical reports byte-for-byte. Existing research-pool expansion and risk
reporting replay the saved report's construction mode; an old expansion
simulation does not become a new holdings-diversified allocation.

## Optional diversification caps

Set any of these top-level profile fields. Values are inclusive integer basis
points. Omitted overlap/sector fields use the defaults above in holdings mode;
legacy mode omits those checks. Nulls, booleans, fractional values and numeric
strings are invalid.

| Profile field | Range | Denominator and scope |
| --- | --- | --- |
| `max_fund_weight_bps` | 1–10,000 | Total portfolio weight per selected fund, in either sleeve |
| `max_sector_weight_bps` | 0–10,000 | Equity sleeve NAV per sector, aggregated across selected equity funds |
| `max_pairwise_overlap_bps` | 0–10,000 | Issue #40 weighted security overlap for each fund pair, including across sleeves |

For example, add `"max_fund_weight_bps": 3500`,
`"max_sector_weight_bps": 3000` and `"max_pairwise_overlap_bps": 2500`
to require 35% per fund, 30% of equity sleeve NAV per sector and 25% per
fund pair. The caps work alongside preferences, fee screens, class
identifiers and configured exposure groups. Exact exposure-label deduplication
applies only in explicit legacy mode.

```powershell
etf-expert allocate snapshot.json profile.json --holdings-run data/runs/my-holdings --output portfolio.json
```

The fund-weight cap needs only profile weights. For sector or overlap
evidence, use a frozen [holdings cache](holdings-evidence.md#collection-and-replay).
Allocation replays the raw responses offline and retains the cohort, source
requests, collection metadata and errors in the result. Keep the snapshot,
profile and raw cache for replay and save the allocation outside the cache.
Cohort fund names must match exact listing symbols. Before collection,
verify that each issuer source refers to the corresponding class for the
profile's market. A symbol used by multiple listings in that market is
ambiguous, even if one listing fails screening. Missing sources and
conflicting parsed sources leave the fund unresolved. The original holdings
date checks apply. The observation must also be on or before the allocation
`as_of` and within its `max_age_days`.

The sector calculation multiplies classified equity row weights by the
portfolio weight of each equity fund. The report shows lower and upper
bounds in equity-sleeve and total-portfolio basis points. For example, a
sector at 50% of a 60% equity sleeve is 30% of the portfolio. The denominator
includes the full equity sleeve, including cash inside its funds.
The report shows disclosed cash separately. Unclassified equity, other
instruments and undisclosed residual weight stay in the unknown bucket.
Each source row contributes once. A shared security contributes its
fund-weighted share from each selected fund. Sector aggregation requires
a common actual date, taxonomy and version. Case and whitespace variations
of sector labels within that basis are grouped together.

A sector upper bound assigns all unknown NAV to one sector, including one
absent from the disclosed list. A cap passes only with usable, compatible
evidence for every equity fund and an upper bound at or below the cap.
A known lower bound above the cap fails even when other funds lack evidence.
A portfolio with zero equity weight has an empty sector scope.

Pairwise overlap follows the [issue #40 definition](holdings-evidence.md#dates-sectors-and-overlap).
An exact 50% overlap is 5,000 bp. The metric compares the funds' own NAV
weights by resolved equity ISIN. Each pair needs matching actual dates.
With partial sources, an upper bound at or below the cap passes and a
lower bound above the cap fails. Missing, stale, unverified or
date-incompatible evidence leaves the pair unknown, even with a 100% cap.
A one-fund portfolio has zero pairs. Bond pairs use the issue #40 equity-ISIN
model, which can leave their overlap unresolved. These controls do not
measure economic overlap, portfolio volatility or maximum loss.

Weights and requested counts stay fixed. A fund cap below the rounded-up
equal weight makes the sleeve infeasible. Remainder basis points go to the
earliest positions in fee order. In explicit legacy mode with evidence caps, the search
checks the legacy portfolio first, then enumerates combinations in
lexicographic fee/symbol/venue rank order within alphabetically ordered
sleeves. It selects the first verified combination. The method expresses
a ranking preference within sleeves and does not optimize total fees.
The search examines at most 1,000 full combinations, including structural
rejects, and supports up to 20 requested positions per evidence-based run.
The report retains the full candidate universe and every examined alternative
with its checks or rejection reason. Alternatives reference shared pair checks
by zero-based index.

The JSON includes requested caps and a versioned `diversification` result.
`allocated` means a verified combination was selected. An exhausted search
returns `unknown_evidence` if a combination remained undecided without a
known breach, or `infeasible` if all supported combinations were ruled out
or weights or screened capacity blocked construction. `search_limit` means
the supported search did not establish an answer. All withheld runs exit 1
and leave both cash budgets unallocated.

### Saved portfolio replay

The [December 6 saved portfolio](risk-controls-2026-12-08.md) replays
byte-for-byte with the new caps omitted. The snapshot has 5,856 requested
listings and 18 eligible funds. A 3,334 bp fund cap keeps IVV, VB and VEA
at 3,334, 3,333 and 3,333 bp. A 3,333 bp cap withholds the allocation.
With both evidence caps set to 10,000 bp and the
[December 11 raw cache](holdings-2026-12-11.md), the same snapshot produces
`unknown_evidence` after examining 816 alternatives. This occurs at both
the original December 6 date and an illustrative December 11 comparison date.
The three parsed December 9 observations postdate the original comparison
date and still lack verified NAV basis and sector taxonomy on December 11.
Both controlled replays leave cash unallocated. These were offline replays
of saved inputs. The live collection remains the separate issue #40 run,
where all 21 pairwise comparisons were unknown.

## Selection and weights

Supported ranking metrics are `expense_ratio`, `gross_expense_ratio`,
`net_expense_ratio`, `total_annual_fund_operating_expenses`, `ter` and
`ongoing_charges_figure`. Select the exact basis in each allocation's
`fee_metric`. For example, `"fee_metric": "ongoing_charges_figure"` with
`"fee_cap_bps": 7` ranks that allocation by ongoing charges and admits values
at or below 7 annual bp. Without a cap, a usable observation of the named
metric is still required for ranking. No other fee basis is a fallback.
The [ongoing-charges evidence rules](comparison-rules.md#ongoing-charges-evidence)
describe attribution, units and limitations. Fees from different bases are not
pooled into a common ranking; each allocation uses its explicitly named metric.
Existing profiles retain their metrics; historical selection behavior requires
explicit legacy mode.

The following steps describe **explicit legacy mode**; normal allocation uses
the holdings selection described above.

1. Screen every requested listing. A candidate must be in the requested
   market, currency and asset class, pass the applicable comparison rules,
   and have a usable observation for the profile's named fee metric.
2. If eligible listings for the same class disagree on asset class or
   exposure label, mark those identity links unresolved for this run.
   Consider all remaining eligible listings. In each asset class, order
   by the named annual fee in basis points, then symbol and venue.
3. Starting with the least expensive listing, take up to the requested
   count, with at most one listing per supported class identifier and
   one listing per exact exposure label within an asset class. Label
   matching ignores case and whitespace. This is a simple way to avoid
   known duplicates. It does not establish independent risks or complete
   holdings overlap, and it can group distinct strategies under the same
   published label. If the count is infeasible, return a blocker and
   omit allocations for the entire portfolio.
4. Split each asset-class allocation equally among the selected positions
   at one basis point precision. Assign any leftover basis points in
   selection order. Exposure weights and position counts are profile
   inputs. Fees affect the choice of positions within an asset class.

## Cash

The profile supplies initial and recurring cash in its trading currency.
USD and EUR use cents. Cash can be zero. The command computes each position's
ideal share of each budget separately, floors to cents, then assigns any
leftover cents by descending fractional remainder and selection order.
The amounts represent fractional-share dollar or euro budgets. There are
no price, share quantity, transaction-cost, cash reserve or FX calculations.
For cash ties, asset-class names are sorted alphabetically, then the
selection order within each asset class is used.

Requested, researched, eligible, shortlisted and selected counts are
reported separately. The CLI uses all eligible rows directly, so the
shortlist count is null. The report preserves per-listing evidence and
reasons, including exclusions, unknowns and eligible rows omitted by the
position count or known duplicate rules. Each candidate and selected
position includes its input record under `evidence`, preserving collection
metadata, field dates, and any hedge evidence.
Researched means there is a source link for the fee, exposure or bond risk.
Comparison-ready follows the baseline evidence rules for the comparison
date. Eligible applies the profile and rejects conflicting identity links.
The output includes distinct exposure-label capacity and the fee at each
asset class's selection cutoff. An infeasible profile exits with status 1,
saves its reasons when given an output path, and leaves both cash budgets
unallocated.

## Example on the saved 40 listings

Save this profile as a local JSON file. Cash values are decimal strings in
the selected currency. The weights, caps and budgets illustrate the command.

```json
{
  "as_of": "2026-11-18",
  "market": "EU",
  "currency": "EUR",
  "initial_cash": "1000.01",
  "recurring_cash": "99.99",
  "allocations": [
    {
      "strategy": "equity",
      "positions": 3,
      "weight_bps": 6001,
      "fee_metric": "ter",
      "fee_cap_bps": 25
    },
    {
      "strategy": "bond",
      "positions": 2,
      "weight_bps": 3999,
      "fee_metric": "ter",
      "fee_cap_bps": 20,
      "max_duration_years": 5.10,
      "max_below_ig_pct": 5
    }
  ]
}
```

```powershell
$folder = "data/runs/full-cohort-2026-11-18"
uv run --offline --no-sync python scripts/build_portfolio.py "$folder/manual-coverage.json" "$folder/illustrative-profile.json" --output "$folder/illustrative-portfolio.json"
```

The dated [issuer-reviewed cohort](full-cohort-coverage-2026-11-18.md)
produced 40 requested, 40 researched, 40 comparison-ready, 11 eligible
and 5 selected listings. 32XG is at the 5.10-year duration cap. There are
exactly two eligible bonds under this profile. The three equities are
selected from nine eligible listings, with ticker order deciding which
three of the four 15 bp sector ETFs fit.

| Listing | Weight | Initial EUR | Recurring EUR |
|---|---:|---:|---:|
| 31IG | 20.00% | 200.00 | 20.00 |
| 32XG | 19.99% | 199.90 | 19.99 |
| 2B7A | 20.01% | 200.11 | 20.00 |
| 2B7B | 20.00% | 200.00 | 20.00 |
| 2B7C | 20.00% | 200.00 | 20.00 |
| **Total** | **100.00%** | **1,000.01** | **99.99** |

In the second run, adding `"excluded_symbols": ["2B7A"]` and raising the
duration cap to `6` replaced 2B7A with 2B7D. The change admitted 33GI, which
ranked behind the first two equal-cost bond listings. The position weights
and total cash were identical. Lowering that duration cap to `4.29` produced
zero qualifying bonds for two requested positions and withheld the entire
allocation. All three runs replayed saved issuer evidence offline.

## Optional fee fallback and benchmark groups

See the [25 bp gross fallback evaluation](fee-fallback-2026-12-19.md)
for the fixed-cohort replay, waiver checks and FLJP fee comparison.

Run the [three-group example](../data/us-equity-groups.json) on a reviewed
snapshot from the checkout root with a fresh output path.

```powershell
etf-expert allocate snapshot.json data/us-equity-groups.json --output grouped.json
```

Both allocation fields are optional. Historical replay also requires
`--selection-mode legacy_fee`; normal selection still requires holdings evidence.

* Set `allow_gross_fallback` to true with `fee_metric` set to
  `expense_ratio` to use a sourced, dated `gross_expense_ratio` only when
  there is no primary claim or unresolved primary-metric conflict flag. A stale, future, invalid, conflicting or
  over-cap primary claim cannot trigger substitution. The same age and
  cap apply. The actual metric appears in `ranking_fee_metric` and its
  amount determines ranking. Gross expenses can overstate costs after
  waivers. Net fees alone do not qualify for this fallback.
* Map group names to lists of issuer benchmark labels in `exposure_groups`.
  Matching ignores case and repeated whitespace. Each label may occur once.
  The existing fee order picks at most one position per group. Unmapped
  funds retain their screening status and cannot fill a position. Review
  new or changed labels before extending the map. Insufficient groups
  withhold the allocation. Share-class and exact-label checks still apply.

The example assumes three equal equity positions across broad US (including
large-cap proxies), developed ex-US and emerging markets. These are deliberate
portfolio preferences. Index providers may classify countries differently.
The groups do not measure holdings overlap or guarantee independent exposures.
A sector or style fund can pass screening and still fall outside this example.
The standalone screen continues to evaluate its explicitly requested metrics.
