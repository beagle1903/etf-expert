# Issuer registry pilot, 5 December 2026

Pinned before collection in data/issue-27.json. Request SXR8.DE (equity),
EUNA (bond with an issuer ticker alias), VAGF.DE (second issuer) and VUAA
(intentional registry gap) twice live, then replay the first run offline.
Inspect ISIN, listing and named fee with its date for each accessible PDF.
These are Xetra candidates from the [November pilot](cross-venue-coverage-2026-11-22.md).

## Running from the checkout

Use trusted local inputs. The registry sits beside issuer_sources.json.
Exact, case-sensitive aliases are lookup hints only, including the unqualified
AGGH ticker which occurs on multiple venues. Supply 1–20 requests. Repeated
requests retain separate rows. Zero or multiple candidate matches trigger no
download. A unique match uses factsheet URLs in manifest order, then optional
candidate `"alternates": [{"url":"https://example.org/document.pdf","source":"issuer catalogue reference"}]`
(up to three HTTPS routes total). Collection stops at the first PDF processed
without error. A wrong or stale PDF still requires manual follow-up.

```powershell
etf-expert collect-issuers data/runs/issue27-1 --registry data/issue-27.json
etf-expert collect-issuers data/runs/issue27-2 --registry data/issue-27.json
etf-expert collect-issuers data/runs/issue27-1 --audit
```

Live runs require new folders. Each collection.json preserves the plan,
attempts, original URL, redirect destination where available, UTC times,
HTTP details and raw SHA-256. Transport failures may have no response.
Offline audit prints a copy with per-response cache status and makes no
requests. Inspect each status before reuse. Only raw bytes are checked against
the local manifest. Re-extract text from the verified PDF if in doubt.
A matching digest establishes neither authenticity nor freshness.

## Observations on 5 December 2026

Live starts around 13:03:29 and 13:03:33 UTC. Both runs returned three
HTTP 200 PDFs from three attempted routes and retained all four requests.
VUAA lacked a registry entry both times. No alternate was needed. Each pair
of raw hashes matched. Offline audit separately verified all three first-run
responses. This short repeat tests retrieval consistency only.

Manual inspection of three distinct first-run documents found three candidate
fee observations across four requests. The repeat needed three hash comparisons
and no additional distinct PDF reads. Review time was not measured.

| Request | Document and listing evidence | Named fee | Field date | SHA-256 prefix |
|---|---|---|---|---|
| SXR8.DE | October 2026, IE00B5BMR087, Xetra SXR8 | TER 0.07% | 2026-11-06 | f2c36df6a3a1 |
| EUNA | October 2026, IE00BDBRDM35, Xetra AGGH, RIC EUNA.DE | TER 0.10% | 2026-11-06 | 6fb4e19b9cb9 |
| VAGF.DE | 31 October 2026, IE00BG47KH54, Deutsche Börse VAGF | OCF 0.08% | 2026-10-31 | 105c079ed8d6 |
| VUAA | Missing mapping | Unknown | Unknown | — |

The iShares sheets date other data separately from October performance.
Both issuers reserve rights. The pilot established no redistribution or bulk
reuse permission. Keep PDFs and extracted text local and check current issuer
terms before expanding access.

## Manual handoff

Run `etf-expert review init cohort.json --output worksheet.json` with the
corresponding discovery cohort. Reconcile each request to its venue row and
ISIN, inspect the raw listing table and explicitly select the document.
Keep conflicting or absent links unresolved. Carry attempt provenance into
the worksheet attempts list and enter only individually reviewed claims
with source URL, collection time, field date, original units and fee basis.
Keep the collection report alongside the worksheet. Use the README review
export procedure. This pilot approved zero identities or fields and assessed
no economic exposure. Null document dates and empty reviewed fields in the
collector are intentional pending manual review.
