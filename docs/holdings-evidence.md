# Explicit cohort holdings evidence

Issue #40 adds `etf-expert holdings` beside the frozen issue #29 pilot.
It reuses the pilot's ISIN validation and issuer CSV approach; the old
`scripts/holdings.py` replay is retained for historical runs. The default holdings-based allocation policy and explicit legacy caps consume
raw-cache replay from `holdings_evidence.py`.
See the [portfolio rules](portfolio-rules.md#optional-diversification-caps).

## Collection and replay

```powershell
uv run --offline --no-sync etf-expert holdings collect data/issue-40-cohort.json data/runs/my-holdings
uv run --offline --no-sync etf-expert holdings replay data/runs/my-holdings
```

`collect` makes network requests. `replay` never does and writes
`holdings-report.json`. Collection requires a new directory, freezes the
cohort, and saves one request record and raw response per attempted source.
Replay verifies request equality, SHA-256 and length, including failed HTTP
responses. Missing files or errors retain the request and fund denominator.
Do not edit a frozen cohort to reinterpret the cache; collect a new run.
Keep the entire run directory to reproduce the report.

A cohort declares `funds`, `comparison_date`, `max_age_days` and `requests`.
Each request needs a unique filename-safe `id`, a `fund` in the cohort,
an explicit HTTPS issuer `url` and an `adapter`. `requested_date` is an
optional exact ISO date requirement. Limits: 20 funds, 40 source candidates,
one attempt per candidate, 25-second timeout and 5 MiB per response.
An oversize response retains only its first 5 MiB plus one byte and is unusable.
HTTP 403/429 or a transport failure stops later attempts, which remain in
the report as not attempted. There is no retry, source/date substitution,
identity lookup, automatic source discovery, or hidden request expansion.
Source URLs are user-supplied; issuer authority is a review responsibility.
Request IDs must be unique ignoring case; `cohort` and `holdings-report`
are reserved ignoring case to protect the frozen cohort and report files.

## Supported evidence and limits

### Vanguard research only

The [#59 review](vanguard-holdings-2026-12-17.md) leaves the production
dependency for [#60](https://github.com/beagle1903/etf-expert/issues/60)
open. Full holdings scope, a reconciled NAV denominator, instrument
treatment and compatible row classifications remain unverified.
Vanguard replay can diagnose printed fields only. It cannot supply
overlap bounds, sector comparisons or allocation inputs.

Use `adapter: "vanguard-json"` with the exact US symbol and reviewed
`https://investor.vanguard.com/irr/funds/profile/{id}-AdditionalFundData`
URL. Only VB (0969) and VEA (0936) are supported. The final URL must match
and the sibling `historicalPrice.ticker` must agree. Profile URL and class
CUSIP come from the dated review. Collection does not refresh that mapping.
The observation is `holdingDetails.asOfDate`. The usual date checks apply.

Each row keeps its original fields, array and one-based index. A valid ISIN
means syntax and checksum only. Duplicate groups list all occurrences.
No row, including a derivative with a valid ISIN, enters resolved positions.
The creation/redemption basket is excluded. Unexpected arrays or malformed
structures leave the request unsupported with raw bytes available.

Printed sums include signed two-decimal percentage strings within ±100%.
Missing or invalid weights are flagged and omitted, with null sums when
none are readable. `negative_fields` records leading minus signs on quantity,
value and face amount. Negative and negative-zero weights have distinct
statuses. `printed_residual_pct` subtracts the signed sum across all three
arrays from 100. This arithmetic cannot establish economic direction,
cash or NAV coverage. NAV totals and bounds remain null even if the
printed sum equals 100. See the [offline replay](vanguard-replay-60.md).

### CSV evidence

`ishares-csv` requires an exact `title` and the printed `Fund Holdings as of`
date. It reads either `Market Weight` or `Weight (%)` as percentage points,
never both, and retains the original fields. A full-export footer establishes
export scope, not security coverage. Only exactly one raw
`Market Weight Basis,% of NAV` declaration establishes the required denominator.
Numeric weights, exporter column names and a nearly 100% sum do not establish
NAV basis. Current exports without the declaration remain unverified.

The [December 17 iShares review](ishares-holdings-2026-12-17.md) found
the detailed IVV and IVE downloads identical to the corresponding CSVs.
The separate All-tab JSON provides security ISINs, but missing weights
and discrepancies with same-day net assets block overlap bounds.
That JSON remains research only.

`dated-csv` supports a metadata-rich local input schema. This adapter is
verified with synthetic fixtures only; no live issuer is claimed to publish
this schema. It must contain raw metadata rows `Observation Date` (ISO),
`Scope` (`full` or a partial/unverified description), `Weight Unit` (`percent`
or `fraction`), and `Weight Basis` (`NAV` for usable bounds). Optional
`Sector Taxonomy` and `Taxonomy Version` describe the source's classification.
Then a CSV header beginning with `ISIN` or `Ticker` contains `Type`, `ISIN`,
`Weight` and optionally `Sector`. Do not present synthetic or manually edited
files as raw issuer downloads. A reviewed transcription requires preserving
its original issuer evidence separately; this CLI does not certify transcriptions.
Unknown adapters retain raw bytes and explicitly report unsupported evidence.
Blank lines within `dated-csv` are skipped; later rows are still assessed.

Every parsed row remains in the JSON, including invalid/missing weights,
unmatched identifiers, cash, funds, derivatives and unknown instrument types.
Security identities are checksum-valid upper-case ISINs for explicit `EQUITY`
rows; issuer asset class `Equity` is used when `Type` is absent. Tickers and
names never resolve identity. Repeated ISIN weights are summed with duplicate
row indexes recorded. There is no issuer-level merger of share classes or
fund look-through. Cash and other instruments contribute disclosed weight
where numeric but remain unresolved for equity-security overlap. An equity
ISIN alone does not certify underlying fund exposure; review instrument types.

Weights are never normalized. Report disclosed and resolved weight,
unresolved/nonsecurity mass, invalid-weight rows and signed unexplained
residual separately. An entirely missing weight column/value does not become
zero disclosed weight. Any invalid weight or unverified unit/basis blocks
bounds. Disclosed weight above 100% is conflicting even if rounding could
explain it; this intentionally conservative rule needs review, not normalization.
`complete` requires full scope, no weight/basis errors and exactly 100%
resolved equity weight. Cash or rounding can therefore make a full export
partial. Status describes coverage; date usability is separately explicit.

## Dates, sectors and overlap

Observation dates come only from source content, separately from UTC
collection start/end. A future observation, observation after collection,
age exceeding the cohort's explicit maximum, or requested-date mismatch
blocks comparison. Comparison requires equal actual observation dates.
There is no nearest-date fallback. Freshness is relative to the frozen
comparison date, so historical replay does not silently become stale today.

For validated percentage NAV weights and identical fresh dates, weighted
security overlap is `sum(min(a_i, b_i))` over shared resolved ISINs.
If both sides are complete this is exact; otherwise it is a lower bound.
A conservative upper bound is
`min(100, lower + (100 - resolved_A) + (100 - resolved_B))`.
It can be loose: unresolved mass includes cash and unsupported instruments.
No usable evidence means null bounds, never zero overlap. Report both sides'
resolved coverage beside a bound. A zero *lower bound* is not proof of
independent exposure. These are direct security overlaps, not economic or
look-through exposure measures. The allocator uses these bounds in its
[holdings selection policy](portfolio-rules.md#default-holdings-selection).

Sectors are aggregated only from disclosed row weights, retaining unknown
weight. Their observation date is the holdings observation date because
they are derived from those same rows. Comparing two sector summaries
requires identical known taxonomy AND version, usable weights, and aligned
dates. Similar labels never establish compatibility. Missing taxonomy/version
is incompatible/unverified, including current iShares exports. There is no
crosswalk, sector zero fill or portfolio aggregation. More than one parsed
source for a fund is conservatively marked conflicting, with all candidates
retained for review; this includes agreeing duplicates rather than silently
selecting one. Their sector labels and weights remain available for inspecting
source disagreements.

## Offline example

```powershell
uv run --offline --no-sync etf-expert holdings replay tests/fixtures/holdings-evidence
```

This is explicitly synthetic, not issuer evidence: SYNTH_A has Apple 60%
(two duplicate rows) and Microsoft 40%; SYNTH_B has Apple 50% and Alphabet
50%. Exact overlap is 50%. SYNTH_PARTIAL has a disclosed Apple 60% position
and an unmatched 20%, leaving 20% unexplained; overlap with SYNTH_A is
bounded by 60–100%, with no exact score. Its different sector taxonomy
prevents a sector comparison. Tests additionally cover cache tampering,
missing requests, invalid units/weights, stale/future/misaligned dates,
cash/funds/derivatives, taxonomy versions and source conflicts.

See [the live report](holdings-2026-12-11.md) for actual issuer coverage.
The [SEC N-PORT bulk preflight](sec-nport-2026-12-12.md) records a separate
access-blocked source pilot; it supplies no additional usable holdings.
The [December 13 filing review](sec-nport-2026-12-13.md) links all four
share classes and checks two September position excerpts. Complete filings
and usable overlap bounds were unavailable at that stage.
The [December 17 Vanguard review](vanguard-holdings-2026-12-17.md) confirms
fresh VB and VEA observations. Portfolio completeness and the NAV basis
of the detailed percentages remain unverified.
The [December 20 IVV and IVE follow-up](sec-nport-2026-12-20.md) confirms
IVV's September index and records the remaining access and amendment gaps
for both funds.
The [version history review](sec-nport-history-2026-12-20.md) corroborates
both accessions. Neither fund has a verified public version for December 6.
The [December 23 N-PORT replay](nport-overlap-2026-12-23.md) reconciles
all 947 rows in the two subsequently acquired originals for research.
Both disclosed totals exceed 100% of NAV, so the full upper bound is
unavailable. The 435 shared direct equity ISINs alone establish a 58.0280%
lower bound and fail the 50% cap. This research result does not measure
economic exposure or change the allocator.
The [September sector pilot](nport-sectors-2026-12-23.md) retains all 504
distinct verified equity ISINs. No licensed historical classification
snapshot was verified, so both 40% sector checks remain unknown.
The [ten-fund aligned pilot](aligned-holdings-2026-12-24.md) replays
these two XMLs using the offline-only `nport-research` adapter alongside
six September issuer CSVs and two off-date Vanguard feeds. The normal
cache supplies no selectable holdings. The separate verified lower bound
excludes 56 five-fund sets and the remaining 196 are unknown.
The [IVE statement review](ive-statements-2026-12-24.md) confirms a
250,000-share difference and flags a contingent right in the earlier
EC population. The right was outside the 435 shared identifiers.
The filing-only lower bound stands. Combined bounds remain unavailable.
