# What changed at the fund?

The news command works offline from a manually reviewed watchlist. It
does not crawl for new releases. Each report covers only the primary
sources recorded for each listing. Keep private files in ignored
`data/runs/`.

## Try the public pilot

```powershell
etf-expert news report docs/fund-news-pilot.json --as-of 2025-12-20 --output data/runs/news-1
Get-Content data/runs/news-1/news.md
etf-expert news replay data/runs/news-1
```

The [four-listing input](fund-news-pilot.json) is a historical example.
On January 2, 2027 we reviewed the following primary documents. The dates
below describe what each document reported. Several notices were collected
well after publication. This is a retrospective briefing, with no claim
that a particular investor knew the information at the time.

| US listing at the notice | Primary evidence | Published | Change and date basis |
|---|---|---|---|
| QQQ on Nasdaq | [Invesco vote release](https://www.invesco.com/us-rest/contentdetail?contentId=13a2a8ea-b6e1-490e-a15b-1103475d503c&dnsName=us) | 2025-12-19 | Total expense ratio from 0.20% to 0.18%. December 22 was expected first trading after conversion. The release gives no separate start date for the fee. |
| PRF on NYSE Arca | [SEC summary prospectus, performance footnote 1](https://www.sec.gov/Archives/edgar/data/1209466/000119312525060837/d892807d497k.htm) | 2025-03-24 | Tracked index changed after the March 21 close. The performance comparison benchmark is a separate field. |
| CHGX on NYSE Arca | [Nasdaq DTN 2025-11](https://nasdaqtrader.com/TraderNews.aspx?id=DTN2025-11) | 2025-04-04 | Merger with Stance Sustainable Beta ETF. Scheduled Nasdaq trading under CHGX on April 7. Do not link the Arca and Nasdaq positions automatically. |
| EEB on NYSE Arca | [Invesco exhibit 99.1, pages 4 and 6](https://www.invesco.com/us-rest/contentdetail?contentId=fbb53c5611e6f610VgnVCM1000006e36b50aRCRD) | 2019-12-13 | Last trading date February 14, 2020. Liquidation proceeds were expected later. |

Direct SEC retrieval returned HTTP 403. The public prospectus was readable
through web search. The input retains both attempts. PRF remains incomplete.
For PRF we use the printed prospectus date, without inferring an earlier
announcement. For CHGX we use the exchange's dated announcement and omit
subsequent completion language. The [QQQ prospectus](https://www.sec.gov/Archives/edgar/data/1067839/000110465925123275/tm2529177d5_497k.htm)
also identifies the Nasdaq listing. No later prospectus terms enter the
December 20 example.

## Make a fresh review

1. Copy the input under `data/runs/` and define the requested listings and
   primary sources before searching. Use one entry per uppercase
   `SYMBOL:VENUE` with the [daily venue codes](daily-prices.md), exact fund
   or series and share class. Check issuer or filing identifiers where
   available. Keep separate snapshots for reused symbols on the same venue.
   Confirm identity independently of economic exposure.
2. Review the relevant issuer releases, exchange actions or regulatory
   disclosures. Bound the check to the agreed listings and source pages.
   Use public identifiers only. Record one source entry per attempt, with
   a descriptive source, type (`issuer`, `exchange` or `regulator`), direct
   HTTPS URL and actual UTC collection timestamp. Use neutral labels for
   sources spanning several dates. Keep the original documents locally.
3. Use `reviewed` with an empty notices array only after checking the source.
   Use `partial` with an error for incomplete results and `failed` with an
   error and empty notices for inaccessible sources. Include unavailable
   listings even when the source list is empty. A check made before the
   requested New York date leaves a gap. No relevant events found applies
   only to the supplied sources. Replay cannot detect omitted sources.
4. For each notice transcribe its listing, fund and share class from the
   evidence. Supply `kind` (fee, benchmark, methodology, mandate, merger or
   closure), a concise factual change, publication date and effective date
   in YYYY-MM-DD. Name the milestone and distinguish proposals from approvals
   and completion. Use null for an unknown effective date. Keep implications
   out of the fact. The report gives a separate question to reassess.
5. Assign a stable `event` within a listing. Reprints share the same event,
   revision number and normalized fact and terms. Keep each publication
   and source. For a correction, append the complete amended notice with
   the same event and next revision starting from 1. Preserve the earlier
   rows. Conflicting terms for one revision or inconsistent chronology
   withhold the event. Missing revisions are flagged. A later reprint of an
   older version cannot reverse an amendment.
6. Run the command above with your input, an inclusive publication cutoff
   and a new output directory. Reported future effective dates are allowed.
   The cutoff applies before consolidating amendments. Unknown publication
   dates or identity leave gaps. Mismatched classes, funds and listings
   are excluded. Read `news.md` and check `news.json` for source numbers,
   revisions, exclusions and coverage.

The frozen `evidence.json` retains the full input, including excluded rows.
Replay rebuilds the two outputs byte for byte without reopening the original
path or accessing the network. This checks consistency, not authenticity.
Invalid inputs, existing destinations or replay differences exit 2.
A report with search gaps still exits 0.

## Use with an existing workflow

Pass `--news data/runs/news-1` to [daily collect](daily.md) or
[monitor](monitor.md) for the same as-of date. Both show new publications,
changes effective since the comparison date, upcoming changes and unknown
effective dates. Daily also checks collection time against its run cutoff.
The match requires US market, USD, symbol and venue. Account and quote
rows lack independent legal identity, so verify the series and class
before reassessing a [thesis](theses.md). Nothing places a trade or
edits a thesis, ledger or policy.

[Offline tests](../tests/test_fund_news.py) use synthetic duplicates,
corrections, an upcoming closure, unrelated shares and failed searches.
They do not check live source availability.
