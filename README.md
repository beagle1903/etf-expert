# ETF Expert

A local command-line tool for US ETF research, screening and illustrative allocation.

Early phases use Python scripts and local JSON/Markdown files. No GUI, Docker, agent framework, in-app LLM, or harness subagents.

## Current research scope

The current directory request list is [5,856 US ETF tickers](data/us-tickers.json),
collected December 6, 2026 from Nasdaq Trader's December 4 directory. It includes
all 45 funds from [the earlier reviewed cohort](data/us-cohort.json). Listing
venue defines US scope, so funds with global exposure remain included.

Use full directory discovery for broad research across issuers and strategies.
It keeps every non-test, Nasdaq-traded row marked ETF, with no issuer filter,
name-based strategy filter or quota. This is directory coverage, not proof of
every US fund's existence or portfolio eligibility. Leveraged, inverse, commodity
and other specialized funds remain requests until reviewed. Asset class, identity,
fees and holdings remain unresolved at discovery.

```powershell
$run = "data/runs/us-full-new"
uv run --offline --no-sync etf-expert discover-us "$run" --fetch --include data/us-cohort.json
uv run --offline --no-sync etf-expert review init "$run/cohort.json" --output "$run/worksheet.json"
# Replay the saved directory with the same prior-cohort input.
uv run --offline --no-sync etf-expert discover-us "$run" --include data/us-cohort.json
```

Use a new folder for each live collection. The optional included cohort retains
prior symbols absent from the directory as explicit unresolved requests. Failed
collection attempts and parse outcomes stay saved. A failed live fetch does not
silently reuse an older success. Review issuer evidence before screening or
allocation. Discovery does not carry over previously reviewed claims automatically.

The older `discover` command remains a bounded iShares equity/bond pilot with
per-group quotas. Its historical cross-venue runs remain replayable.

## Codex plugin

Choose a workflow in the local ETF Expert plugin.

| Example prompt | Scope |
| --- | --- |
| `$etf-expert:monitor What changed since my last review?` | [Monitor](docs/monitor.md) one account using a dated update or verified closing prices. |
| `$etf-expert:review` with a brokerage screenshot | [Review](plugins/etf-expert/skills/review/SKILL.md) each position and explain what would change the decision. |
| `$etf-expert:review data/runs/import-1/snapshot.json section 1 as of 2026-12-11` | Review a saved account with its dated policy. |
| `$etf-expert:review Where would a new 500 USD go in this account?` | Model a [buy-only contribution](docs/portfolio-review.md#new-cash-contributions) using a saved price run and the personal policy. |
| `$etf-expert:review Compare keeping IVV with VOO and SPY for S&P 500 tracking.` | [Compare replacements](docs/portfolio-review.md#replacement-etfs) using a dated account and saved evidence. |
| `$etf-expert:daily` | [Brief](plugins/etf-expert/skills/daily/SKILL.md) the last completed US session for IVV, VB, VEA and the saved watchlist. |
| `$etf-expert:daily VTI SPY` | Use an explicit watchlist for this briefing, keeping the benchmarks and leaving any saved list intact. |
| `$etf-expert:run` | [Assess](plugins/etf-expert/skills/run/SKILL.md) the complete active pool offline with the saved profile and verified holdings. |
| `$etf-expert:run live refresh holdings for VB and VEA, one issuer request each, keep the saved date` | [Refresh](plugins/etf-expert/skills/run/references/refresh.md) only the specified evidence and reassess the full snapshot in a separate folder. |
| `$etf-expert:expand 3` | [Research](plugins/etf-expert/skills/expand/SKILL.md) up to three candidates, simulate impact in the saved selection mode and publish validated research locally. |

These are skill prompts. The Python CLI still uses the individual commands
below. In ETF Expert context, `/expand 3` is also understood as a prompt.

Register the local marketplace from the repository root.

```powershell
codex plugin marketplace add .
```

Select **ETF Expert** in **ETF Expert Local** in Codex and install or
update the plugin. Version 0.11.0 adds optional [fund notices](docs/fund-news.md)
to daily briefings and monitoring.
Reload the desktop app after installation if the new skill has not appeared. This
local plugin requires the project on the same machine. It
uses `D:/cdx-dev/etf-expert` unless a checkout is supplied. Install the
locked CLI as described below. Installation performs no live research.

**Review** uses `etf-expert review-portfolio` offline. Codex writes the
explanations and Python checks the account, policy and permitted directions.
See the [nine-position example](docs/portfolio-review.md#nine-position-example)
and single-position follow-up. The separate `etf-expert review` command
still handles issuer worksheets.

Use [`etf-expert rebalance`](docs/portfolio-review.md#rebalancing-simulation)
to compare holding, waiting for a contribution and trading existing ETFs now.
It simulates partial sales and purchases offline, with configurable share
increments, fees and spread.

To [track recommendations](docs/recommendations.md), add `--ledger data/runs/ledger`
when finalizing each review. Use `etf-expert recommendations show data/runs/ledger`
to revisit decisions and `recommendations evaluate` to compare them with
subsequent saved closes.

Use [`etf-expert performance measure`](docs/performance.md) to reconcile two
dated account snapshots with actual activity, separate gain from new money
and compare period returns with a supplied total-return benchmark. For a
USD account, [add nominal TRY results](docs/performance.md#usd-and-nominal-try)
with `performance collect-fx` and `measure --fx` to see investment, currency
and interaction effects. Use `performance replay` to verify a private report offline.

Run [`etf-expert distributions collect`](docs/distributions.md) for a dated
YMAX and YMAG calendar from the daily watchlist or explicit symbols.
No account is required. Offline reports keep announced payments, modeled
distributions and actual account credits separate.

Record why you hold a confirmed listing with `etf-expert thesis save`.
Use `thesis assess` for dated trigger checks, `thesis replay` for earlier
assessments and `monitor --theses data/runs/ledger` for changes that need
review. See the [offline example](docs/theses.md).

**Daily** works on a fresh checkout. Run `etf-expert daily collect` to
fetch up to 22 completed sessions per symbol and save a dated briefing under
`data/runs/daily/`. Add symbols to `data/runs/daily/watchlist.txt` or use
`--symbols VTI SPY`. Use `etf-expert daily replay <run-folder>` offline.
See [daily briefing](docs/daily.md) for alerts and data limitations.

Run `etf-expert radar <run-folder>` on that briefing to check the
[watchlist for rebounds](docs/radar.md) offline. It explains each flag,
the evidence against it and any unresolved comparisons. No account is needed.

**Fund notices** run offline from reviewed primary sources. Try
`etf-expert news report docs/fund-news-pilot.json --as-of 2025-12-20 --output data/runs/news-1`.
See [the four-listing pilot](docs/fund-news.md) for coverage, amendments,
replay and the optional `--news` input.

**Optional US context** uses `etf-expert macro collect data/runs/macro-1`.
Pass `--macro data/runs/macro-1` to `daily collect` or `review-portfolio`
for [dated rates, inflation, unemployment and IVV comparisons](docs/macro.md).
These readings leave portfolio actions unchanged.
Use `etf-expert signals <run-folder>/prices` to reproduce the [trend and
momentum comparison](docs/signals.md) offline or select a different benchmark.

**Run** requires an intact active `data/runs/pool/current.json` (or a
specified pool) and its publication history. Supply a reviewed holdings
cache or use the compatible frozen cache from the [December 19 assessment](docs/portfolio-assessment-2026-12-19.md)
where available. Missing holdings leave the evidence gap visible. The
[CLI recipe](plugins/etf-expert/skills/run/references/assessment.md) saves
the baseline, input hashes, source records, `run.json`, `assessment.json`,
`risk.json` and `changes.md` in a new `data/runs/assessment-*` directory.
Only an explicit date change creates a separate profile variant. Run
never initializes, expands or publishes the pool.

**Expand** can initialize the pool from the documented complete baseline
on first use. Automatic planning includes [offline fee screening](docs/expansion.md#offline-fee-screening).
Expand reviews official sources, preserves the saved date and
profile, and reports gains, losses and effort. Three candidates can yield
zero eligible additions. A historical fee-first simulation can still select
positions that a separate holdings assessment must withhold.

## Local workflow

Allocation now defaults to **holdings-based diversification**. Supply a frozen
`--holdings-run` cache. It enforces configurable default limits of 50% pairwise
security overlap and 40% of equity-sleeve NAV in any sector, then prefers lower
overlap and sector concentration before fees. Different benchmark labels do
not establish diversification. Missing or incompatible evidence withholds the
allocation and reports the gaps; it never falls back to fee-first selection.
See [the policy and historical replay option](docs/portfolio-rules.md#default-holdings-selection).
Use `--selection-mode legacy_fee` only to reproduce historical fee-first runs.
The examples without a holdings cache now produce a withheld evidence report.


Save a [personal review policy](docs/investment-policy.md) separately from
the research profile. Partial policies are welcome. Inspect the rules, their
sources and missing preferences for a review date with
`etf-expert policy show --as-of 2026-03-31`.

To [import a brokerage screenshot or manual account](docs/portfolio-import.md),
have Codex transcribe the visible fields into private JSON. The offline
importer checks each currency section and saves a new snapshot. Resolve any
flagged rows before using that section.

```powershell
etf-expert import-portfolio data/runs/transcription.json --output data/runs/import-1
```

Compare an [account snapshot](docs/portfolio-diagnostics.md) with the
personal policy even when allocation is withheld. The offline command
writes Markdown and JSON in a new directory.

```powershell
etf-expert diagnose data/runs/import-1/account-1.json --as-of 2026-12-11 --output data/runs/review-1
```

Use [daily prices](docs/daily-prices.md) for a US ETF watchlist or benchmark
even when allocation is withheld. Each new run stores both market and adjusted
closes and can be verified offline.

```powershell
etf-expert daily-prices collect data/runs/watch-1 --symbols IVV VB VEA --as-of 2026-12-25
etf-expert daily-prices replay data/runs/watch-1
```

Use the [portfolio risk report](docs/portfolio-risk.md) to check a saved allocation
against its profile and measure volatility and month-end drawdown from cached prices.

Use [bounded research batches](docs/expansion.md) to plan and resume issuer
collection, review claims, compare a complete candidate against a saved run,
and publish or restore a local research reference with `etf-expert expand`.
The December 6 VYM batch added one researched listing and zero eligible funds.

The [ten-fund bulk issuer pilot](docs/issuer-pilot-2026-12-06.md) adds
`issuer-pilot collect` and `issuer-pilot replay` for pinned collection, hash-checked
extraction and explicit worksheet review. Its five comparison-ready funds
include three gains over the December 6 baseline. Failed sources and partial
reviews remain visible. The complete directory remains the research universe.

Install the locked Python environment and `etf-expert` command with
`uv sync --locked --dev --python 3.14.0`. Run it from this checkout with
`uv run --offline --no-sync etf-expert --help`, or activate `.venv` and run
`etf-expert` directly. Python 3.12 or later is supported; CI uses 3.14.0.
Installation needs access to the locked dependencies and the setuptools
build backend. Offline operation afterward uses saved local evidence.

The command also installs with `pip install .` in an existing Python
environment, or from a wheel produced by `uv build`. The wheel includes
the diagnostic universe used by discovery exclusions; raw provider responses
and issuer reviews are kept separately in local run folders.

Run `etf-expert COMMAND --help` for required inputs, outputs and examples.

| Command | Inputs | Outputs |
| --- | --- | --- |
| `discover-us` | New run folder, `--fetch`, optional prior US cohort | Full cohort, raw directory, collection and parse outcomes |
| `discover` | Run folder; `--fetch nasdaq` for collection, omit for replay | Saved responses, `collection.json`, pinned `pilot-universe.json`, `coverage.json` |
| `discover-tickers` | Pinned ticker JSON, saved Nasdaq directory, collection metadata | Cohort JSON with every request and its resolution |
| `review init` / `review export` | Cohort or ticker list / manually edited worksheet and evidence date | Blank worksheet / checked issuer-review JSON |
| `prepare-snapshot` | Cohort (or worksheet) and reviewed issuer JSON | Snapshot JSON retaining missing reviews and attempts |
| `refresh report` / `refresh apply` | Saved snapshot, explicit date and maximum age / original snapshot and manually edited subset worksheet | Full-cohort refresh report and blank targeted worksheet / new complete snapshot with review history |
| `screen` | Snapshot and `--as-of` date; optional filters | Markdown on stdout or at `--output` |
| `allocate` | Snapshot and profile JSON | Portfolio JSON on stdout or at `--output`, including blockers |

```powershell
$run = "data/runs/my-research"
uv run --offline --no-sync etf-expert discover "$run" --fetch nasdaq --per-group 10
uv run --offline --no-sync etf-expert review init "$run/pilot-universe.json" --output "$run/worksheet.json"
# Manually enter dated, source-backed issuer claims in worksheet.json.
uv run --offline --no-sync etf-expert review export "$run/worksheet.json" --as-of 2026-11-20 --output "$run/reviewed.json"
uv run --offline --no-sync etf-expert prepare-snapshot "$run/worksheet.json" "$run/reviewed.json" --output "$run/snapshot.json"
uv run --offline --no-sync etf-expert screen "$run/snapshot.json" --as-of 2026-11-20 --output "$run/comparison.md"
uv run --offline --no-sync etf-expert allocate "$run/snapshot.json" "$run/profile.json" --output "$run/portfolio.json"
```

Use your evidence date and create your own [allocation profile](docs/portfolio-rules.md).
Optional `risk_tolerance` and `investment_horizon_months` apply documented
[illustrative preference limits](docs/portfolio-rules.md#optional-preference-policy)
to explicit sleeve weights and existing bond screens. Conflicts are saved as
infeasible results; omitting these controls adds no preference limits.
Holdings-based selection remains the default.
Optional [diversification caps](docs/portfolio-rules.md#optional-diversification-caps)
limit fund weight, equity-sector concentration and pairwise holdings overlap.
Use `--holdings-run` to replay dated sector and overlap evidence.
The `--offline` option controls uv's package access; `discover --fetch` still
explicitly requests network collection. Omit `--fetch` to replay discovery.
Discovery is research scope, not portfolio eligibility. Issuer review remains
manual. Allocation returns status **1** when it withholds the portfolio and writes its
full report and blockers when `--output` is supplied; invalid input returns **2**.
All existing `python scripts/...` commands below remain supported and use
the same handlers. The [unified CLI replay](docs/unified-cli-2026-11-29.md)
records offline acceptance against the saved pilot.

The original script workflow is:

1. Run `scripts/check_broader_coverage.py` with a new local run folder,
   `--fetch nasdaq --per-group 10`, and an optional timeout. The
   command saves the discovery cohort as `pilot-universe.json`. Run it
   again without `--fetch` to replay saved inputs.
2. Collect and review issuer facts for the requested listings using the
   [full-cohort review](docs/full-cohort-coverage-2026-11-18.md) as an
   example. Keep source files and a local `reviewed.json` with a
   `records` array and any `attempts`. Use the exact discovery
   `listing` object in each row. Add the class `identifier` with
   `type` and `value`, `trading_currency`, `listing_source`,
   `fee_and_exposure_source`, `exposure`, and `annual_fees` claims.
   Each fee needs a named `metric`, a `raw_percent` or
   `annual_basis_points`, and its own `as_of` date. Source objects
   include `url` and `collected_at_utc` when known. For bonds, add
   `bond_risk` with `duration_method`, `duration_years`,
   `duration_as_of`, `credit_weights_percent`, `credit_as_of`
   and its `source`. Preserve conflicting and missing claims as covered
   in the [comparison rules](docs/comparison-rules.md#saved-input).
3. Assemble the pinned cohort and reviewed facts, then screen or allocate
   from that snapshot. The assembler retains unreviewed members and
   collection attempts, and converts explicit fee percentages to basis
   points where the normalized amount is missing.

```powershell
$run = "data/runs/my-research"
uv run --offline --no-sync python scripts/prepare_snapshot.py "$run/pilot-universe.json" "$run/reviewed.json" --output "$run/snapshot.json"
uv run --offline --no-sync python scripts/screen_etfs.py "$run/snapshot.json" --as-of 2026-11-18 --output "$run/comparison.md"
uv run --offline --no-sync python scripts/build_portfolio.py "$run/snapshot.json" "$run/profile.json" --output "$run/portfolio.json"
```

Use your evidence date and a [local allocation profile](docs/portfolio-rules.md).
The Git checkout contains the tooling. Saved provider responses, reviewed
datasets and outputs stay on the machine that collected or copied them.
The [acceptance report](docs/cli-acceptance-2026-11-20.md) distinguishes
the live venue fetch, historical issuer evidence and offline replay.

For an explicit U.S. ticker list, `scripts/discover_tickers.py` resolves a
pinned JSON `tickers` array against a saved Nasdaq Trader directory and its
collection metadata. It retains missing and ambiguous symbols and does not
infer asset class from the name. Review the issuer facts and classification
before assembling the snapshot. See the [25-ticker pilot](docs/user-ticker-pilot-2026-11-20.md).

The [cross-venue pilot](docs/cross-venue-coverage-2026-11-22.md) measures
comparison readiness for eight iShares and Vanguard listings on U.S. venues
and Xetra.

### Issuer-review worksheet

Use the worksheet to fill in issuer claims without copying listing records.
Start with a discovery cohort, or give `init` a pinned U.S. `tickers` JSON
list. For a ticker list, provide both `--directory` and `--source-metadata`
to match against a saved Nasdaq Trader file. With no directory, ticker
venues stay unresolved. A pinned `listings` array with fields such as
market and symbol can also be used.

```powershell
$run = "data/runs/my-research"
uv run --offline --no-sync python scripts/review_worksheet.py init "$run/pilot-universe.json" --output "$run/worksheet.json"
# Edit the review entries in worksheet.json, then run:
uv run --offline --no-sync python scripts/review_worksheet.py export "$run/worksheet.json" --as-of 2026-11-20 --output "$run/reviewed.json"
uv run --offline --no-sync python scripts/prepare_snapshot.py "$run/worksheet.json" "$run/reviewed.json" --output "$run/snapshot.json"
```

Keep the prefilled listing and row keys. Each row starts with
`"review": null`. Replace that value with an object containing the
issuer fields listed in step 2, excluding the copied `listing` object.
For a listing with no strategy, add `"reviewed_strategy": "equity"`
or `"bond"` with the `fee_and_exposure_source` that establishes it.
Leave untouched rows at `null` and record source attempts in `attempts`.
Unmatched or ambiguous directory rows remain visible. Use saved discovery
evidence to resolve the venue before expecting a comparison-ready record.

Export shows field and date gaps, fee disagreements under the comparison
rules, and reviewer-flagged conflicts for each listing. Keep competing fee
claims as separate entries in `annual_fees`. For other fields, preserve
the alternate claims and their source details in a `conflicting_claims`
array and name the affected fields in `conflicts`, as described in the
[comparison rules](docs/comparison-rules.md#saved-input). Export keeps the
claims as entered for the existing snapshot workflow.

Issuer ongoing charges use the distinct metric `ongoing_charges_figure`.
Preserve the original issuer label and value, source, units and observation
date as described in the [evidence rules](docs/comparison-rules.md#ongoing-charges-evidence).
Screen with `--fee-cap ongoing_charges_figure=7`, or select that exact
`fee_metric` in an allocation profile. Other fee bases are not substitutes.
The [historical Vanguard replay](docs/ongoing-charges-2026-12-05.md) records
which evidence gaps changed and which remain.

The [25-ticker pilot](docs/user-ticker-pilot-2026-11-20.md) reported several
minutes of manual source selection, checking and preparation. The
worksheet removes the listing-copy step and moves evidence checks before
snapshot assembly. Issuer source selection and fact review still require
manual work. An offline round trip of the saved 65-listing pilot produced
identical screening and allocation outputs, with 57 comparison-ready,
18 eligible and three selected. That replay did not measure time savings.

### Evidence freshness and targeted refresh

Run a local diagnostic on a saved snapshot at an explicit comparison date.
It uses the existing comparison rules and the same inclusive maximum age
(default 180 calendar days). It performs no collection or automatic approval.

```powershell
$run = "data/runs/my-research"
uv run --offline --no-sync etf-expert refresh report "$run/snapshot.json" --as-of 2026-12-05 --max-age-days 180 --output "$run/refresh.json" --worksheet "$run/refresh-worksheet.json"
# Manually edit review and review_note on explicitly checked rows only.
uv run --offline --no-sync etf-expert refresh apply "$run/snapshot.json" "$run/refresh-worksheet.json" --output "$run/refreshed-snapshot.json"
uv run --offline --no-sync etf-expert screen "$run/refreshed-snapshot.json" --as-of 2026-12-05 --output "$run/refreshed-comparison.md"
```

`refresh.json` has `scope: full_cohort`, one disposition and field diagnostics
for every original listing, and the complete `prior_snapshot` with claims,
sources, collection attempts, errors and metadata. `fields` distinguishes
missing, undated (including invalid dates), stale, future-only and conflicting
evidence. Every dated observation has its own date state. A future fee claim
alongside usable historical evidence is explicitly annotated and does not by
itself require refresh. Older fee observations remain in context; the existing
latest-on-or-before rule determines usability. Separate fee metrics remain
separate. Identity, trading currency, exposure, strategy and venue have no age
gate in the current comparison rules; collection time never becomes an
observation date. Duration and credit apply to bonds. Supplied bond hedge
claims are checked as optional evidence; absent hedge claims do not become a
new baseline requirement. The report is a research diagnostic, not allocation
eligibility or a change to screening policy.

The worksheet is labelled `scope: affected_listings_subset`. Only listings
with field problems appear there, with their complete `prior_record` and
`prior_attempts` as context. Every row starts with `review: null` and
`review_note: null`; prior facts are never pre-approved. For a row you actually
review, copy the prior record's issuer fields into `review`, excluding
`listing` and `review_status`, then enter dated, sourced updates and an explicit
`review_note`. This is a complete reviewed record, not a partial field patch.
Keep prior fee claims in `annual_fees` when adding a newer observation. Keep
`conflicts` and `conflicting_claims`, including alternate sources; this refresh
operation rejects deleting them and does not resolve conflicts. Changes to
single-valued fields retain the complete previous record in `refresh_history`.
Append new collection successes or failures to `attempts`; `prior_attempts`
is reference context. Leave all untouched reviews at `null`.

`refresh apply` validates the worksheet against the exact original snapshot,
retains every unaffected or untouched record, replaces only explicitly reviewed
rows, and appends attempts and review history in a new full-cohort snapshot.
Do not feed the subset into `prepare-snapshot` as a new universe: that would
lose unaffected members. Keep the original snapshot and use the refreshed
complete snapshot for subsequent screening or allocation. Output paths must
be new and distinct from inputs and each other. An empty affected subset is
valid and applies without changing records. The direct script equivalent is
`python scripts/refresh_evidence.py report ...` or `apply ...`.

## First milestone: data feasibility

The default Yahoo and issuer diagnostics now use 12 US listings from `data/universe.json`. The original sample contained 24 listings: 12 US and 12 EU listings across equity and bond strategies. It is a deliberately chosen coverage sample, not a complete catalogue or an eligible portfolio pool. EU means listing venue; underlying investments may be global. London listings are excluded from this sample.

```powershell
uv sync
uv run python scripts/check_coverage.py
uv run pytest
```

The check collects Yahoo profile data, recent daily prices and reported top holdings. It saves raw responses locally under ignored `data/runs/` and generates a coverage report with per-listing failures and missing fields. Zero numeric values count as present; missing values never become zero. Reported holdings are partial and cannot establish complete overlap.

The sample labels are research intentions, not verified classifications. Yahoo trading currency is not assumed to be fund base currency. Collection time does not establish the observation date of a profile or holdings field.

The later sections describe the issuer supplementation, broader cohort, and comparison and allocation commands.

## Observed first pass

On 17 November 2026, all 24 sample listings returned recent daily prices and ETF quote types. Category coverage was 12/12 US and 0/12 EU; nonempty reported holdings were 9/12 US and 7/12 EU. These are field-availability observations, not validation of accuracy or investment eligibility. See the [feasibility assessment and next step](docs/feasibility-2026-11-17.md) and [per-listing report](docs/coverage-2026-11-17.md).

Yahoo/yfinance is an unofficial research route; access and reuse remain subject to source terms. See [yfinance](https://github.com/ranaroussi/yfinance) and [Yahoo terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html). Raw provider responses are not committed.

The [Alpha Vantage pilot and offline replay](docs/alpha-vantage-2026-12-12.md)
tested a supplemental source against eight saved issuer records. It resolved
none of the five fee-basis gaps.

The previous project's outcome and lessons are preserved in [retirement.md](retirement.md).

## Official issuer supplementation experiment

Issue #1 tested the same 24 listings against official sources. See the
[dated assessment](docs/issuer-feasibility-2026-11-17.md) and
[per-listing field report](docs/issuer-coverage-2026-11-17.md).
The result is **change the route before scaling**: 23 parsed factsheets and a
limited QQQ product-page fallback supply useful facts, but do not establish a
complete, permitted, unattended research service.

`data/issuer_sources.json` contains manually located URL candidates, including
failed candidates. It is an experiment manifest, not a catalogue or eligibility
list. Raw PDFs, HTML, extracted text, collection metadata and JSON assessments
remain in ignored `data/runs/`. The only new runtime dependency is `pypdfium2`
for extracting the downloaded factsheets.

Live collection command (review the source-specific access limitations in the
assessment before repeating downloads):

```powershell
uv run python scripts/check_issuers.py
# Explicit probe; it does not establish coverage of the complete sample:
uv run python scripts/check_issuers.py --symbols SPY VTI BND AGG --kinds factsheet
```

Replay the actual saved evidence without network access:

```powershell
uv run python scripts/assess_issuers.py data/runs/issuers-20261117T174001860718Z data/runs/issuers-20261117T174127895555Z data/runs/issuers-20261117T174613957126Z --output data/runs/issuers-20261117T174613957126Z/assessment.md
uv run pytest
```

The replay writes Markdown plus a paired JSON assessment. On another machine,
use locally collected run folders in chronological order; the ignored evidence
is not distributed with the repository. A report distinguishes extracted source
claims, dated composition, undated fields and failures. Missing base currency or
hedging is not filled from a trading or performance currency. Bond measures are
not universal equity requirements. This diagnostic replay covers issuer evidence.

## Source-backed ETF records

Convert the saved diagnostic observations to one local JSON record per requested
listing. The converter works offline and preserves the evidence needed to review
listing and share-class links, fees, currencies and material gaps.
See the [record format, comparison requirements and replay findings](docs/etf-records-2026-11-18.md).

```powershell
uv run --offline --no-sync python scripts/assess_issuers.py data/runs/issuers-20261117T174001860718Z data/runs/issuers-20261117T174127895555Z data/runs/issuers-20261117T174613957126Z --output data/runs/issuers-20261117T174613957126Z/assessment-records.md
uv run --offline --no-sync python scripts/normalize_records.py data/runs/issuers-20261117T174613957126Z/assessment-records.json --yahoo-run data/runs/20261117T172137188429Z --output data/runs/records-2026-11-18.json
```

Use your local run folders. Omit `--yahoo-run` for an issuer-only conversion.
Regenerate any earlier assessment JSON from its saved run folders so the
converter receives each successful issuer observation.

## Broader coverage pilot

Issue #3 tested venue-level discovery and bulk research for 40 additional
listings across US and Xetra equity and bond groups. The initial bulk
sources left material comparison evidence unresolved for every listing.
The one-time issuer-document review later cleared the evidence gate for
all 40. See the [initial bulk pilot](docs/broader-coverage-2026-11-18.md)
and the [full-cohort review](docs/full-cohort-coverage-2026-11-18.md).

## Offline comparison and screening

Run `scripts/screen_etfs.py` on the saved 40-listing review. It renders a
source-linked Markdown table with a reason for every screening result.
The [comparison rules and examples](docs/comparison-rules.md) document
the local input, evidence dates and supported filters.

```powershell
uv run --offline --no-sync python scripts/screen_etfs.py data/runs/full-cohort-2026-11-18/manual-coverage.json --as-of 2026-11-18
```

## Illustrative allocation

`scripts/build_portfolio.py` reads the same saved snapshot and a local
profile. It applies the profile's screens and holdings diversification policy, then reports
candidate decisions, weights, and cash amounts. See the
[selection rules and complete example](docs/portfolio-rules.md).
The [December 19 reassessment](docs/portfolio-assessment-2026-12-19.md)
shows how to replay a saved simulation and check why holdings evidence
left the new allocation unfilled.
The [December 24 five-position assessment](docs/five-position-assessment-2026-12-24.md)
compares selection modes, position counts and frozen holdings evidence
using the same full snapshot.

## Continuous integration

GitHub Actions runs the offline tests on pull requests targeting `main` and on
pushes to `main`. The single Windows job uses Python 3.14.0 and uv 0.9.7, installs
the locked dependencies, then runs `uv run --offline --no-sync pytest`.
This command also enforces the line-coverage minimum configured once in
`pyproject.toml`, using pytest-cov and coverage.py from the locked dev dependencies.
The minimum is 83%, calculated as `floor(84.79 - 1)` from the December 8,
2026 baseline: 2,229 of 2,629 executable statements, with all 137 tests passing.

Dependency installation needs network access. The tests use supplied inputs;
the workflow does not run the live Yahoo or issuer collectors and does not need
the ignored local evidence. It performs no deployment. To run the same checks
locally with Python 3.14.0 selected:

```powershell
uv sync --locked --dev --python 3.14.0
uv run --offline --no-sync pytest
```

Coverage measures all Python source in `scripts/` (installed as `etf_expert`)
and `data/`, including files no test imports. Python subprocesses launched by
the CLI tests are measured too. Tests, virtualenvs, dependencies and build
artifacts are outside these source roots; ignored generated research runs in
`data/runs/` are explicitly omitted. There is no frontend. JSON evidence,
Markdown documentation and plugin instructions are outside executable Python
coverage. No application source is omitted to improve the result.

The terminal report lists missing lines. This is an offline test coverage gate;
it does not establish live provider access or ETF evidence completeness.
For the check to block merging, repository branch protection or a ruleset must
require the `Windows / Python 3.14` status check. Adding this workflow alone
does not make the check required.

See the [bounded issuer collection pilot](docs/issuer-registry.md) for candidate PDF retrieval, offline hash checks and manual review.

## Compare two saved runs

Supply each side in the order **snapshot JSON, allocation report JSON, profile JSON**.
Use the complete report from `allocate`, including an infeasible result if applicable.
The saved candidate decisions provide screening results. No standalone screen
Markdown, network request or rerun of current selection rules is involved.

```powershell
etf-expert compare --before old/snapshot.json old/portfolio.json old/profile.json --after new/snapshot.json new/portfolio.json new/profile.json --output changes.md
```

Choose a new output file. Each supplied profile must match its report. The
snapshot and report must cover the same market/venue/symbol keys on each
side. Duplicate keys and inconsistent position membership are rejected.
An absent venue uses the existing empty venue key. Matching keys cannot
prove file provenance, so keep each run's inputs together.

Read context first. The dates are the profiles' as_of values. The default
max_age_days is 180. Profile and cohort changes can affect decisions even
with identical evidence. The report shows saved reasons, blockers, eligibility,
weights and cash alongside field changes. An identifier link is distinct from
an exposure-label match. No causal or performance attribution is attempted.

Changes read from left to right. `<missing>`, JSON null and numeric zero
are distinct. Listings and positions are matched by key regardless of row
order. Other arrays (including fees and collection attempts) compare by
index, so reordering them may produce differences. Snapshot metadata is
reported separately from listing evidence.

See [optional gross fee fallback and benchmark groups](docs/portfolio-rules.md#optional-fee-fallback-and-benchmark-groups) for a three-region allocation example.

## Dated holdings evidence

`etf-expert holdings collect COHORT.json NEW_DIRECTORY` saves bounded issuer
requests; `etf-expert holdings replay DIRECTORY` checks raw hashes and produces
dated coverage, sector compatibility and weighted security overlap bounds.
See [the evidence protocol](docs/holdings-evidence.md) and
[11 December coverage and gaps](docs/holdings-2026-12-11.md).
Profiles with enabled sector or overlap caps can consume this cache offline.
