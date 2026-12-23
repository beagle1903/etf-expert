# September IVV and IVE sector evidence · December 23, 2026

**The 40% equity-sector check remains unknown for both funds.** None of
the 504 distinct verified equity ISINs has an approved classification
effective September 30. The evidence does not establish a common sector
basis. This [#77](https://github.com/beagle1903/etf-expert/issues/77)
diagnostic does not select funds or change the portfolio.

## Public source review on December 23

- **S&P Global GICS History.** The [product brochure](https://www.spglobal.com/content/dam/spglobal/mi/en/documents/general/GICS-History-Brochure.pdf)
  describes company classifications going back to 1985, with from/thru
  dates, ISIN and GVKEY fields, and file or vendor delivery. It distinguishes
  the current GICS Direct product and flags separate CUSIP licensing.
  The [Marketplace listing](https://www.marketplace.spglobal.com/en/datasets/gics-%2890%29)
  was readable only in indexed excerpts. The brochure does not verify an
  effective-dated security-to-company link for each share class or show
  coverage of these 504 ISINs. The [October 2026 methodology](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-gics.pdf)
  describes 11 sectors and the March 2023 structure revision. It postdates
  the holdings and cannot identify the actual September dataset release.
  The methodology restricts copying and storage. No entitlement to retrieve,
  retain, process or redistribute the historical file was established.
- **FTSE Russell ICB.** The [product page](https://www.lseg.com/en/ftse-russell/industry-classification-benchmark-icb)
  lists quarterly universe snapshots from June 2008 and daily changes.
  Its [product overview](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/other/industry-classification-benchmark-product-overview-march-2020.pdf)
  specifies licensed use and distribution. The [equity rules](https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/icb-ground-rules.pdf)
  reviewed were v5.2, November 2026. Neither that edition nor the quarterly
  cadence proves the exact September snapshot, its ISIN fields, version
  or coverage. ICB has distinct industry and sector levels. No crosswalk
  to GICS or substitution of one level for another was made.

Only public documentation was checked. No licensed file or verified price
was available in the reviewed material. No purchase, registration, vendor
contact, credentials or classification download. The [earlier iShares
review](ishares-holdings-2026-12-17.md) also lacks a verified version
and covers December 16. Current labels cannot establish September sectors.

## Offline results from the pinned #76 report

| September 30, 2026 | IVV | IVE |
| --- | ---: | ---: |
| Verified direct equity ISINs | 503 | 436 |
| Classified / unmatched | 0 / 503 | 0 / 436 |
| Unclassified direct equity (% NAV) | 99.845501872698 | 99.803831876139 |
| NAV assigned to verified sectors (%) | 0 | 0 |
| Separately disclosed cash (USD) | 0 | 6,245,360 |
| Cash (% NAV, truncated to 12 places) | 0 | 0.012956316205 |
| Unknown noncash NAV (%) | 100 | 99.987043683795 |
| Other rows excluded from classification | 5 | 3 |
| Common classification date, taxonomy and version | unavailable | unavailable |
| Per-sector lower / conservative upper, including unseen sectors | unknown / unknown | unknown / unknown |
| 4,000 bp limit | unknown | unknown |

There are 939 direct equity rows, including 435 ISINs held by both
funds. The private report indexes the union once. Each fund retains its
own weights through the pinned input and lists every unmatched ISIN and
excluded row number. No classification records were received, so there
are no provider conflicts to adjudicate. Zero assigned NAV measures
coverage only. Empty sector maps and null bounds do not imply zero exposure.

Each diagnostic uses one fund as the entire 10,000 bp equity sleeve,
including cash. No combined portfolio weights were assumed. Unknown NAV
is the accounting remainder after subtracting classified NAV and disclosed
cash. It includes unclassified equities and the retained cash rounding
fraction. **It cannot bound gross exposures here.** Both [#76 filings](nport-overlap-2026-12-23.md)
exceed 100% of NAV in signed positions and include liabilities, derivatives,
collateral and unresolved balances. Even a licensed mapping would leave
the upper bounds unsupported. The separate direct overlap breach remains
unchanged.

Both results carry the [#84 decision](https://github.com/beagle1903/etf-expert/issues/84)
and provenance. The originals collected December 22 were indexed before
December 6, with no amendments observed in the bounded search. Exact
historical versions and full correction history remain unknown. Strict
handoff and backtest use remain false. [#87](https://github.com/beagle1903/etf-expert/issues/87)
tracks that separate question.

## Replay and interpretation

Use the original private report and an unused output path under ignored
`data/runs/`. The CLI accepts only the reviewed [#76 report digest](nport-overlap-2026-12-23.md#evidence-and-replay).
It has no external data input or network step.

```powershell
$inputReport = 'data/runs/nport-76-direct-equity-20261223/report.json'
uv run --offline --no-sync etf-expert holdings nport-sectors $inputReport data/runs/sector-check.json
uv run --offline --no-sync pytest --no-cov -q tests/test_nport_sectors.py tests/test_nport_overlap.py
```

The CLI and direct `scripts/holdings_evidence.py nport-sectors` replay
produced identical bytes with SHA-256
`36df0c61febd67abd714bea4859c0e2938cb182b0ffa0327ea031b3072f6f398`.

Before any future integration, verify rights for private replay and
derived outputs, pin the source file and collection time, and verify
the security link, sector level, version and effective dates. Resolve
provider interval conventions before producing exact-date snapshots.
Keep restricted rows and identifiers local. Never infer a match from
a ticker or silently choose between conflicting rows.

Synthetic tests exercise the join with a single date, provider,
taxonomy and version. A shared ISIN uses the same classification in
both funds. Each verified equity row contributes its own NAV weight.
The [existing checks](portfolio-rules.md) use `sector_input` and
`sector_report` to weight sectors by fund allocation across the full
equity sleeve. With compatible, usable evidence, a sector's lower bound
is its classified share. Its upper bound adds all unknown NAV, also
tested against an unseen sector. A 35% share with 10% unknown gives
35–45% and stays unknown. A lower bound above 40% fails and an upper
bound at or below 40% passes. The allocator still requires its own
verified holdings inputs. This diagnostic bypasses none of those checks.
