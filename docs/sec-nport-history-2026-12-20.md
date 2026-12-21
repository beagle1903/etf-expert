# IVV and IVE N-PORT version history · 20 December 2026

**Neither fund has a verified version for 6 December.** Keep
[#84](https://github.com/beagle1903/etf-expert/issues/84) open and
[#76](https://github.com/beagle1903/etf-expert/issues/76) blocked for both.
Two public fund histories corroborate the September leads. Neither establishes
a complete amendment chain or when each version first became public.

## Versions observed

The target is **30 September 2026** for iShares Trust, CIK `0001100663`.
All observations below were collected on **20 December 2026 UTC**, including
the [earlier filing review](sec-nport-2026-12-20.md). Times in the filing
index are shown as displayed. Both leads are NPORT-P.

| Fund and series / class | Accession for 30 Sep | Filed | Accepted | First public | Version public by 6 Dec | Latest verified through collection |
|---|---|---|---|---|---|---|
| IVV · S000004310 / C000012040 | [0002071691-26-029094](https://www.sec.gov/Archives/edgar/data/1100663/000207169126029094/0002071691-26-029094-index.htm) | 27 Nov 2026 | 27 Nov 2026 13:43:13 | Unknown | Unknown | Unknown |
| IVE · S000004312 / C000012042 | [0000940400-26-047639](https://www.sec.gov/Archives/edgar/data/1100663/000094040026047639/primary_doc.xml) | 25 Nov 2026, secondary only | Unknown | Unknown | Unknown | Unknown |

- **IVV** — A newly retrieved SEC index excerpt matches the accession,
  form, CIK, ticker, series, class, period, filing date and acceptance time.
  The original submission header remains unverified.
- **IVE** — The saved September XML excerpt matches the accession path,
  form, CIK, series, class and exact report date. The
  [June index](https://www.sec.gov/Archives/edgar/data/1100663/000094040026035154/0000940400-26-035154-index.htm)
  links the ticker to the class. The [September index](https://www.sec.gov/Archives/edgar/data/1100663/000094040026047639/0000940400-26-047639-index.htm)
  and original header remain unverified. ABC Invest agrees with
  [The Valuation Street](https://thevaluationstreet.com/etf/IVE) on the filing
  date. The directory's 25 November 15:37:46 modification time cannot verify
  acceptance. No signature, filing date, search age or page update establishes
  dissemination.
- **Amendments** — Exclude IVV [0002071691-26-015790](https://www.sec.gov/Archives/edgar/data/1100663/000207169126015790/primary_doc.xml).
  Its NPORT-P/A excerpt matches the IDs but reports **30 September 2025**.
  Its July 2026 filing also predates the window. No September 2026 amendment
  was verified for either fund. The number of applicable amendments, any
  corrections or withdrawals, and their effective public dates remain unknown.

## Live coverage and gaps

The [IVV](https://abc-invest.com/fund/IVV/filings) and
[IVE](https://abc-invest.com/fund/IVE/filings) histories each list 29 N-PORT
reports with EDGAR links. Each contains one September 2026 entry, the newest
shown for that fund. The pages give 27 and 25 November as their respective
update dates. They do not certify completeness for either form. The
[trust history](https://screwstreet.com/etf/IVV/filings) explicitly covers
multiple series. Its all-time form counts cannot identify a particular
fund or reporting period.

| 2026 interval | Evidence for CIK 0001100663 | Unresolved coverage |
|---|---|---|
| 30 Sep | Daily master skipped after the SEC archive host stopped | Entire Q3 boundary day |
| 1 Oct–29 Nov | Two fund leads above, Q4 master denied | All other originals, amendments and corrections, including intervening releases |
| 30 Nov–6 Dec | 45 of the trust page's 60 displayed rows, including 35 on its oldest day, 30 Nov | Truncated boundary and no complete history through the comparison date |
| 7–18 Dec | Remaining 15 rows | Later releases and corrections cannot be ruled out |
| 19–20 Dec through collection | No later rows shown | No coverage attestation through collection |

None of those 60 distinct accessions is listed as NPORT-P or NPORT-P/A.
The list cannot exclude either form in any interval. The full-text query
for both forms failed on its first page. The earlier denied submissions
request was left untouched, so its segment names, counts and ranges remain
unknown. No verified local history export was found in the project data,
temporary files or the top level of Downloads and Documents.

[SEC index guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
explains that subsequent removals can remain in historical daily indexes
while rebuilt full indexes incorporate corrections. Retain both views and
resolve discrepancies by accession. The [SEC N-PORT listing](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets)
still ended at Q3. Cross-check Q4 when published for additional candidates.
It cannot prove the release timeline or complete coverage through collection.

## Acquisition handoff

For [#75](https://github.com/beagle1903/etf-expert/issues/75), retain the
two accessions above as leads for original index, header and XML acquisition.
**No accession is cleared for historical use.** Obtain a documented history
covering both forms across all intervals, including correction records,
and reconcile each candidate's header and index to the IDs and exact period.
Require dated public dissemination evidence for each version. Retain any
post-cutoff amendment separately, even if it was filed before 6 December.
Record the latest verified version independently of the historical choice.

## Collection and offline replay

The ignored run `data/runs/nport-84-20261220/` holds the pre-collection
plan, exact request pins, sanitized logs, original HTTP bodies, rendered
web results, prior excerpts, SHA-256 hashes, lengths and skip reasons.
Five GETs retained **326,307 bytes**. The plan allowed 18 requests, 40 MB
each, 95 MB total, 30-second timeout, two-second spacing, no retries or
redirects, and a stop on error for each host.

| UTC start | Request | HTTP | Body bytes |
|---|---|---:|---:|
| 18:09:00 | [Q4 master](https://www.sec.gov/Archives/edgar/full-index/2026/QTR4/master.gz) | 403 | 4,818 |
| 18:09:05 | [EDGAR search](https://www.sec.gov/edgar/search/) for CIK and both forms, 30 Sep–20 Dec | 403 | 4,818 |
| 18:13:14 | Screw Street trust history | 200 | 254,787 |
| 18:13:17 | ABC Invest IVE | 200 | 30,474 |
| 18:13:20 | ABC Invest IVV | 200 | 31,410 |

Both denials returned automated-tool notices despite the declared project
identity. Separately, 14 web calls covered 24 searches, 20 opens and one
click. Their saved text is rendered output. The underlying HTTP byte counts,
timeouts and request counts are unavailable.

```powershell
$run = 'data/runs/nport-84-20261220'
.venv/Scripts/python -B "$run/replay.py"
.venv/Scripts/python -B "$run/preserve.py"
```

Offline replay reproduced `comparison.json` byte for byte. Eleven synthetic
checks cover missing intervals, contradictory dates, missing evidence,
identity, conflicts and cutoff handling. An amendment filed 4 December and
released 7 December changed only the later selection in the test.
These dates are hypothetical. The live evidence selects neither fund.

The two inventories matched all 10,195 pre-existing data files by length and
SHA-256, including the active pointer, profile, allocations and earlier runs.
Seven additions belonged to a concurrent run. The preservation command
compares the saved inventories. Add `--rescan` to recheck the original paths
against the current workspace.
