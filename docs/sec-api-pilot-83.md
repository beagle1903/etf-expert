# September N-PORT acquisition pilot

[Issue #83](https://github.com/beagle1903/etf-expert/issues/83) needs the original
30 September 2026 filings for IVV and IVE. Both accessions are leads until the
index, submission header and XML agree. Keep this issue open until the real
files have been verified and reconciled with the [history review](sec-nport-history-2026-12-20.md).

## Scope and cost

The [Download API](https://sec-api.io/docs/edgar-file-and-sec-filings-download-api)
offers individual files from its own archive. It requires a key. On 21 December
2026 the [pricing page](https://sec-api.io/pricing) advertised 100 free calls
in total without a card. Section 3.3 of the [terms](https://sec-api.io/policies/terms-of-service)
limits free use to personal, noncommercial work and restricts sharing provider
data. Keep the files private. Use a free key with at least six calls left.

Run from the repository root. The plan is offline. Collection reads
`SEC_API_KEY` from the environment or local ignored `.env` and otherwise
prompts with hidden input. Each collection starts a new directory and
can consume another six calls.

```powershell
.venv\Scripts\python -B scripts\nport_pilot.py --plan
.venv\Scripts\python -B scripts\nport_pilot.py --collect
```

The pilot saves the plan before the first GET. It uses a 30 second socket
timeout, two seconds between calls and a limit of 4,000,000 bytes per response
(24,000,000 total). It makes no redirects or retries. It stops on the first
failure and records skips. HTTP error bodies are discarded to protect the key.
Successful downloads, including conflicting versions, stay in the ignored
run folder with source URLs, timestamps, lengths and SHA-256 hashes.

1. Check IVV accession `0002071691-26-029094`, including the index size
   of 514,823 bytes for the XML and 516,380 for the complete submission. Extract the header from the complete
   submission text. Compare identity, period and filing and acceptance
   dates before fetching the XML. Compare the original XML with the embedded
   document, allowing outer whitespace only.
2. If IVV passes, check IVE accession `0000940400-26-047639` independently,
   using both sizes from its own index and its own header. Check both funds against the
   [pinned series and classes](sec-nport-2026-12-20.md).

## Replay

Collection replays automatically. For a subsequent offline check, use
the exact directory printed at startup.

```powershell
.venv\Scripts\python -B scripts\nport_pilot.py --replay data\runs\<run-directory>
```

Read `report.json` for per-fund outcomes and `requests.json` for errors
and skips. A nonzero exit means collection or verification remains incomplete.
An acquisition pass alone cannot establish amendment coverage or public
availability on 6 December. Preserve any later amendments in separate runs.
The pilot leaves handoff to #76 disabled and makes no allocation decision.

## Evidence on 21 December

The local policy refresh failed before receiving a body. The prior day's
saved terms and the public pricing and API documentation informed the plan.
Local DNS resolution failed for the archive host and no trial key was
configured. Zero archive calls were made. Neither fund has a verified original.
The parser and replay tests use synthetic responses only.
