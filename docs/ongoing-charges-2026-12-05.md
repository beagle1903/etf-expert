# Ongoing charges implementation and historical replay, 5 December 2026

Issue #26 adds `ongoing_charges_figure` to the shared named-fee registry used
by worksheet diagnostics, snapshot percentage conversion, screening,
refresh diagnostics and allocation profile validation/ranking. The older
issuer diagnostic normalizer emits the same canonical name instead of `ocf`.
No fee bases are equated. There are no new dependencies or allocation,
freshness, identity, duration or credit policies.

## Historical saved evidence replay

This was an offline replay of the original eight-listing
[cross-venue pilot](cross-venue-coverage-2026-11-22.md) at its original
comparison date, **22 November 2026**, with the default inclusive 180-day
age limit. No source was downloaded or newly reviewed on 5 December.
The local original `cohort.json`, `reviewed.json`, `snapshot.json`, raw
documents, attempts and reports were preserved. Reassembling the original
cohort and reviews produced a snapshot equal to the original, including
claims, collection metadata and attempts; no relabeling or new evidence was
needed for these already named `ongoing_charges_figure` claims.

| Listing | Fee observation retained | Change in gaps | Outcome |
|---|---|---|---|
| VUAA | Ongoing charges figure 0.07%, 7 bp, 31 October | `no usable annual fee` clears | Unknown becomes passed and comparison-ready |
| VAGF | Ongoing charges figure 0.08%, 8 bp, 31 October | `no usable annual fee` clears; `effective duration missing or invalid` remains | Unknown; not comparison-ready |
| BND | Expense ratio 0.03%, 3 bp, 30 September | No change; `effective duration missing or invalid` remains | Unknown; not comparison-ready |
| VOO | Expense ratio 0.03%, 3 bp, 30 September | No change | Passed and comparison-ready |

All four iShares rows and their reasons remain unchanged. The cohort remains
eight listings: comparison-ready/passed rises from **5 to 6**, unknown falls
from **3 to 2**, failed remains zero. Vanguard readiness rises from 1/4 to
2/4. Supported fee metrics now cover 8/8 instead of 6/8. Identifier, currency
and issuer exposure evidence remains 8/8; numeric credit disclosures remain
4/4 bonds; labeled effective duration remains 2/4 bonds. Average duration
(BND 5.7 years, VAGF 6.0 years) does not establish effective duration.
Credit uncertainty, hedge differences and holdings-overlap limits are
unchanged. No allocation on this eight-listing cohort was evaluated.

The saved fee claims retain original percentages, named metrics, dates and
issuer source metadata. Their original label context is in the retained
documents and dated pilot report; this replay does not fabricate new
`issuer_label` fields on historical records. New reviews should preserve that
label directly as described in the [evidence rules](comparison-rules.md#ongoing-charges-evidence).

Local before/after reports and the reassembled snapshot are under ignored
`data/runs/issue26-offline-2026-12-05/`. To reproduce the after result on the
machine holding the original evidence, choose new output paths:

```powershell
$original = "data/runs/issue18-2026-11-22"
$out = "data/runs/my-issue26-replay"
uv run --offline --no-sync etf-expert prepare-snapshot "$original/cohort.json" "$original/reviewed.json" --output "$out/snapshot.json"
uv run --offline --no-sync etf-expert screen "$out/snapshot.json" --as-of 2026-11-22 --output "$out/comparison.md"
```

The saved evidence is historical and is not distributed in fresh checkouts.
Committed tests use synthetic issuer fixtures and do not claim to recreate
the actual issuer documents or live coverage.

## Compatibility and verification

- All **90 offline tests passed**, including 24 new parameterized cases.
  They cover both normalizers, original label/value/source preservation,
  worksheet export, refresh diagnostics, zero, precise percentage conversion,
  inclusive caps, age boundaries, future-only and mixed historical/future
  observations, conflicts, missing sources, unrelated evidence gaps, explicit
  allocation metric selection and installed CLI screening/allocation.
- For each of the five existing supported metrics, synthetic screening and
  allocation outputs match those obtained with the new metric removed from
  the screening registry.
- The separate fixed 65-listing snapshot in `fresh-2026-12-04` was replayed
  at comparison date 5 December: 56 comparison-ready/passed, nine unknown.
  Its screening Markdown and allocation JSON serialization matched the
  before-change outputs exactly. The original allocation profile (dated
  4 December) was retained for that allocation comparison: 18 eligible,
  three selected (IVV, VB, VEA). This is compatibility evidence, not a fresh
  issuer review or current investment assessment.
- `uv build --offline` succeeded. No live provider collection was performed.
