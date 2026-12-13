# Holdings selection acceptance - December 13, 2026

## Behavior change

Normal `allocate` calls and Python `build` calls now use holdings selection,
even when an older profile omits `selection_mode`. Default inclusive limits
are 50% pairwise weighted-security overlap and 40% aggregate sector weight
within the equity sleeve. These are explicit, configurable illustrative policy
choices. The search minimizes conservative overlap and sector upper bounds
before annual fees. It retains identity checks and requested weights/counts.
Benchmark names do not establish diversification.

Holdings must establish usable dated NAV weights and resolved security ISINs.
Sector checks require a common date, taxonomy and version. Missing evidence
cannot pass. The full research universe and all screening decisions remain
visible; separate evidence diagnostics identify candidates outside the supported
search. An allocation is optimized only within that documented subset.

## Offline verification

Synthetic regression cases establish that three funds holding the same
securities cannot fill the portfolio merely through different benchmark labels.
A supported replacement can be more expensive and still win through lower
overlap or concentration. Tests also cover matching labels with different
holdings, fees as a tie-break, partial and absent coverage, source hashes,
stale/future/misaligned dates, incompatible taxonomy, explicit cap overrides,
search limits, cash reconciliation, CLI defaults and risk-report replay.
These are offline tests, not measurements of live ETF diversification.
The full locked-environment suite passed 247 tests with 86.86% line coverage.

Explicit legacy mode reproduced the December 13 saved allocation JSON
byte-for-byte: all 5,893 requests, 244 researched, 226 comparison-ready,
158 eligible and ITOT/IVV/MLRG selected. Historical evidence and the published
pool pointer were not changed. Research expansion continues to replay its
saved construction mode; that historical simulation is not a new diversified
allocation.

## Live source observation

A separate live probe fetched the official ITOT, IVV and MLRG latest-holdings
CSV URLs on December 13. All three returned HTTP 200 and raw responses plus
request metadata/hashes were retained. This was a three-fund evidence probe,
not a full-universe holdings refresh.

Under the existing evidence protocol none supplied usable NAV-basis evidence.
ITOT was partial; IVV conflicting; MLRG partial. IVV and MLRG also had invalid
or missing weights retained as errors. No weights, identities, dates or sector
classifications were inferred to force a pass.

The new allocator run against the full December 13 snapshot therefore returned
`unknown_evidence`: 5,893 requested, 244 researched, 226 comparison-ready,
158 screen-eligible, zero selected. Of 158 eligible funds, three had unusable
cache evidence and 155 had no cache source. Both cash budgets stayed fully
unallocated. No actual pairwise overlap percentage or live diversified
replacement portfolio is claimed.

Local, ignored artifacts are in
`data/runs/holdings-selection-2026-12-13/`: `live-holdings/` contains frozen
requests, raw bytes and the holdings report; `portfolio.json` contains the new
withheld allocation; `legacy-replay.json` contains the historical reproduction.
The input snapshot/profile remain at the original checkout's
`data/runs/live-refresh-2026-12-13-172929/`.
