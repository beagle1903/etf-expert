# Risk and horizon controls: December 8, 2026

Issue #39 adds optional controls to the existing CLI allocation profile.
The [policy](portfolio-rules.md#optional-preference-policy) checks explicit
weights and tightens existing bond screens. It does not estimate portfolio
risk or automatically choose an asset mix.

## Offline saved-cohort observations

All six runs used the same saved 5,856-request snapshot in
`data/runs/pool/five-equity-20261206-172643/c2482d418d4e48d9b9921389b69204f8/snapshot.json`
with SHA-256 `18c66cc872859ee1f189712199248309199d3b35ee47cf754422636389c7281e`.
The comparison date remained December 6, 2026. This is replay of existing
evidence, not December 8 collection or a claim that holdings/prices are current.
No new live ETF source requests were made.

Each profile kept the original USD 1,000.01 initial and USD 99.99 recurring
budgets, 25 bp expense-ratio cap and three requested equity positions. The
balanced cases explicitly added one bond position and changed sleeve weights;
these are example inputs, not weights inferred by the tool.

| Profile | Explicit equity/bond mix | Result |
| --- | --- | --- |
| Original, preferences omitted | 100% / 0% | IVV 33.34%, VB 33.33%, VEA 33.33%; legacy JSON bytes match |
| High tolerance, 120 months | 100% / 0% | Same three funds and weights |
| Medium tolerance, 120 months | 100% / 0% | Infeasible: requested equity exceeds 60% cap |
| High tolerance, 12 months | 100% / 0% | Infeasible: requested equity exceeds 0% cap |
| Low tolerance, 120 months | 30% / 70% | Infeasible: no bond fits the rules for the one requested bond position |
| Medium tolerance, 120 months | 60% / 40% | IUSB 40%, IVV/VB/VEA 20% each |

All cases retain all 5,856 requests. Original coverage is 54 researched,
44 comparison-ready, 18 eligible and 3 selected; these are separate counts.
All infeasible cases retain candidate reasons and leave both budgets entirely
unallocated. The existing pool/current reference, source files, historical
profile and allocation remain intact: 61 protected files matched their hashes
before and after replay. No profile or result here was published to the pool.

## Reproduce locally

The ignored evidence folder `data/runs/issue39-20261208/` contains the unchanged
pre-change CLI result (`legacy-before.json`), each example profile and complete
portfolio JSON, `summary.json`, `protected.json`, and `replay.py`. These files
are local evidence, not distributed in Git. From a checkout with this change
and the installed locked environment:

```powershell
uv run --offline --no-sync python D:/cdx-dev/etf-expert/data/runs/issue39-20261208/replay.py . --check
```

The replay checks protected-file hashes, recomputes all six results, verifies
saved JSON bytes and the original pre-change result, and asserts the complete
request count. It performs no network collection. Raw source hashes and
observation dates remain in the saved evidence; replay does not renew them.

## Verification and limits

Focused offline tests exercise invalid controls, inclusive horizon boundaries,
independent tolerance/horizon effects on the same cohort, strictest-cap
precedence, unchanged weights, missing bond evidence, insufficient funds,
weight conflicts and CLI exit/report behavior. The full offline suite also
checks existing discovery, expansion, comparison and historical profile paths.

The illustrative thresholds are documented assumptions. Passing them does
not calculate volatility or maximum drawdown, guarantee recovery, or prove
sector/holdings diversification. Those remain separate issues #40–#42.
