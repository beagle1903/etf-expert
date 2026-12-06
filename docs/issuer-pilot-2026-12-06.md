# Bulk issuer evidence pilot, 6 December 2026

Ten requests produced five comparison-ready records. IUSB, XBI and SPSB
became ready relative to the saved December 6 baseline. A separately assembled
full snapshot retains 5,856 requests and increases readiness from 36 to 39.
These are evidence counts. Allocation eligibility was not remeasured.

## Sample and threshold

The sample was pinned before collection. One intended equity and one intended
bond fund per issuer covers all ten issuer/asset-class pairs. VXUS, IXUS and
SCHF test international equities. XBI, RSP and BKLN test specialized strategies.
Selection was purposive, with no statistical estimate of population coverage.
It includes three previously reviewed requests to test continuity and seven
without prior reviews. Ten bounds the manual work for this first experiment.
The sample is a research subset of the existing directory.

[The manifest](../data/issue-37.json) retains the rule and routes. The initial
15-route plan is saved locally as `issue37-live/plan.json`. Three supplemental
routes were selected after initial failures or field gaps. They are recorded in
`supplement-plan.json` and included in the committed manifest for future runs.
The original ten requests never changed.

The threshold chosen before collection requires both requests for an issuer
to be comparison-ready, explicit identity reconciliation and average measured
review time at most ten minutes per request. That would bound a subsequent
ten-fund batch at roughly 100 minutes of review. Two successes demonstrate
route feasibility only. They cannot establish general issuer coverage.

## Live observations

The saved local collection is under `data/runs/issue37-live` in this worktree.
Raw responses, hashes, redirects, errors, UTC collection times and source URLs
are retained. The first collection manifest remains as `initial-collection.json`.
The final manifest includes the three supplemental attempts. Raw issuer files
are ignored by Git and stay local.

All counts below use the ten requested funds as their denominator. Catalogue
requests are separate and never inflate fund counts.

| Stage | Count |
|---|---|
| Directory discovered | 10/10 |
| Issuer collection attempted | 10/10 |
| At least one successful saved response | 9/10 |
| Explicit identity match | 7/10 |
| Reviewed, including partial reviews | 7/10 |
| Comparison-ready | 5/10 |
| Unresolved | 5/10 |

Successful response means saved and decoded PDF/HTML. Invesco's two HTML
shells count at that transport stage, while supplying no approved facts.
Seven PDFs were inspected. Eighteen HTTP attempts returned fourteen successes
and four errors, including catalogue probes. None of the five catalogue probes
established a usable structured bulk dataset in this experiment.

| Request | Result and material evidence |
|---|---|
| VXUS | Ready. CUSIP 921909768, Nasdaq, FTSE Global All Cap ex US. Expense ratio 0.05%. Historical Yahoo trading-currency evidence retained. |
| BSV | Partial. CUSIP 921937827, NYSE Arca, government/credit exposure, expense ratio 0.03%. Reported average duration 2.6 years does not establish effective duration. Trading currency missing. |
| IXUS | Ready. CUSIP 46432F834, Nasdaq, MSCI ACWI ex USA IMI. Expense ratio 0.07%. Historical Yahoo trading-currency evidence retained. |
| IUSB | Newly ready. CUSIP 46434V613, Nasdaq, broad USD bond exposure, expense ratio 0.06%, effective duration 5.53 years and full reported credit buckets. Historical Yahoo trading-currency evidence retained. |
| XBI | Newly ready. Matching factsheet/product CUSIP 78464A870, NYSE Arca and explicit USD trading currency. Biotech exposure. Gross and net expense ratios both 0.35%. |
| SPSB | Newly ready. Matching CUSIP 78464A474, NYSE Arca and explicit USD trading currency. Corporate bonds, option-adjusted/effective duration 1.89 years. Gross and net expense ratios both 0.04%. Credit rating groups mapped explicitly, with unrated exposure retained. |
| SCHF | Unresolved. Product route HTTP 403. No issuer claims approved. |
| SCHR | Partial. Initial product route HTTP 403. Linked public PDF succeeded, identifying CUSIP 808524854, NYSE Arca, Treasury exposure, total expense ratio 0.03% and credit composition. Weighted average duration 4.8 years is retained with its original label. Effective duration and trading currency remain missing. |
| RSP | Unresolved. HTTP 200 HTML shell has no usable identity/fee table. |
| BKLN | Unresolved. HTTP 200 HTML shell has no usable identity/fee table. |

All seven inspected factsheets report September 30, 2026. Fee dates use that
reporting date for the displayed fee, with the original issuer label retained.
Separate prospectus effective dates were not supplied. Collection time and
HTTP Last-Modified never substitute for observation dates. Legal identifiers,
benchmark exposure and listing currency were checked separately. No base
currency was substituted for trading currency. BSV's government bucket remains
as reported, and is not silently converted to a rating. No competing fee
values were found. Missing fields remain unresolved.

### Issuer routes and effort

| Issuer | Catalogue observation | Manual evidence inspected | Final verification block, minutes | Ready |
|---|---|---|---|---|
| Vanguard | HTTP 200, static response only 33 visible characters | 2 PDFs, historical Yahoo VXUS currency source | 0.28 | 1/2 |
| iShares | Structured catalogue HTTP 406 | 2 PDFs, historical Yahoo currency sources | 0.54 | 2/2 |
| State Street | HTTP 200, no usable fund rows established | 2 PDFs and 2 listing pages | 0.23 | 2/2 |
| Schwab | Catalogue and 2 product pages HTTP 403 | 1 linked PDF plus failed routes | 0.34 | 0/2 |
| Invesco | HTTP 200 catalogue shell | 2 product shells, no approved facts | 0.70 | 0/2 |

These measured blocks are the final verification pass after initial inspection.
They include tool overhead and exclude earlier search, document reading and
worksheet preparation. They are lower bounds on effort. Complete review
minutes remain null in the worksheet and coverage report. The source searches,
seven distinct PDF inspections, two listing inspections and partial timing are
the measured work units. No claim of end-to-end time savings is supported.

No issuer meets the complete expansion threshold because total review time
was not measured. State Street is the strongest next candidate for a ten-fund
batch after a fully timed two-fund pass. iShares is next after repairing its
catalogue route. First resolve Vanguard's currency/duration evidence, Schwab's
access and duration gaps, and Invesco's data-bearing download route. This pilot
supports supervised document collection and review, with limited coverage gain.
It has not established unattended full-directory evidence collection or bulk
reuse rights. Issuer files stay local under their respective source terms.

## Offline verification and handoff

The command collects candidate evidence only. Replay verifies raw SHA-256,
re-extracts PDF text, produces candidate snippets with null observation dates,
and creates blank issuer reviews. It never converts extracted text to approvals.
An explicit worksheet supplies reviewed claims and identity notes. A reviewed
fee/exposure source must match a hash-verified pilot response. The existing
snapshot and screening functions evaluate all records without policy changes.

```powershell
# Use a new folder. The parent cohort remains the complete directory.
etf-expert issuer-pilot collect data/runs/pilot-new --plan data/issue-37.json --cohort parent/cohort.json
etf-expert issuer-pilot replay data/runs/pilot-new --as-of 2026-12-06 --output data/runs/pilot-initial
# Inspect original evidence, then edit a COPY of worksheet.json.
# Add pilot_review.identity_note and measured pilot_review.minutes when known.
etf-expert issuer-pilot replay data/runs/pilot-new --as-of 2026-12-06 --worksheet manual-worksheet.json --output data/runs/pilot-reviewed
etf-expert review export data/runs/pilot-reviewed/worksheet.json --as-of 2026-12-06 --output reviewed.json
etf-expert prepare-snapshot data/runs/pilot-reviewed/worksheet.json reviewed.json --output snapshot.json
etf-expert screen snapshot.json --as-of 2026-12-06 --output comparison.md
```

The actual local handoff in `data/runs/issue37-final` includes the manual
worksheet, exported reviews, snapshot, extraction and complete request-level
coverage. CLI export and assembly produced the same snapshot as replay, and
the screening Markdown matched byte-for-byte. The three historical Yahoo listing
sources remain explicitly referenced in the worksheet, requiring the original
saved December 6 baseline for independent inspection.

For the full-universe reconciliation, `combined-reviewed.json` retains every
baseline review outside the seven reviewed sample symbols and replaces those
seven explicitly. It retains old and new collection attempts. Assemble it
against the original full cohort, never against the ten-fund sample.

```powershell
etf-expert prepare-snapshot D:/cdx-dev/etf-expert/data/runs/us-live-2026-12-06-091527/cohort.json data/runs/issue37-final/combined-reviewed.json --output data/runs/full-replay-new.json
etf-expert screen data/runs/full-replay-new.json --as-of 2026-12-06 --output data/runs/full-comparison-new.md
```

The original universe files matched byte-for-byte between worktrees and prior
runs were untouched. Offline tests cover retained requests and failures,
ambiguous discovery, zero fees, blank review boundaries, explicit review,
conflicting fees, corrupt caches, path containment and existing-output refusal.
The full offline suite passed 116 tests. These tests establish local behavior,
and do not establish current issuer accessibility. The tracked
[request-level results and source metadata](issuer-pilot-2026-12-06.json)
allow inspection of counts and failures without distributing issuer documents.

## Expansion conflict check after PR review

Expansion now checks all supported fee metrics for reviewer-flagged conflicts,
same-date disagreements and conflicting undated claims, using the existing fee
evidence rules. A usable metric can still establish comparison readiness while
a conflict in another metric blocks expansion. Older dated observations and
different fee bases retain their existing meaning. Per-request `fee_conflicts`
records the blockers. No screening or allocation policy changed.

Offline replay in `data/runs/issue37-fee-gate-review` retained the original
counts and expansion decisions. The regression cases cover an explicit conflict
flag without claims, same-date and undated disagreements, clean evidence,
resolved historical observations and different fee metrics. All 122 offline
tests passed. No new live collection was performed for this correction.
