# Unified local CLI acceptance — 29 November 2026

Issue #20 adds the installed `etf-expert` entry point. Its discovery,
worksheet, snapshot, screening and allocation commands call the existing
Python handlers. Direct `python scripts/...` callers remain supported.
The setuptools build backend packages those modules and the original
diagnostic universe used for discovery exclusions. There is no new runtime
dependency, collection route, issuer automation or allocation policy.

## Offline verification

`uv sync --locked --dev` installed the command. The offline suite passed
52 tests, including subprocess calls to the installed executable from a
temporary directory outside the checkout. The CLI tests compare discovery,
ticker resolution, snapshot, screening and allocation output bytes with
the script commands, retain unresolved tickers and untouched reviews, and
check usage errors and infeasible exit status 1.

`uv build` produced a source distribution and a wheel. The wheel was
installed with `uv pip install --no-deps` in a separate Python 3.14.0
environment. Its discovery and worksheet commands passed outside the
checkout using synthetic saved venue inputs. This exercises the bundled
universe instead of relying on a working-directory data path. The research
commands used here require only the standard library; a normal installation
still installs the project's existing dependencies.

The saved 65-listing issue #19 cohort and issuer-review export were replayed
using the existing scripts, the editable installed command, and the separate
wheel installation. Each read the same issue #17 profile with its historical
20 November 2026 evidence date. All three produced byte-identical artifacts:

| Artifact | SHA-256 |
| --- | --- |
| Snapshot JSON | `1acc4383d1dff4819d0cadc8fd50236d33c8c0ac388460b81accdeb327e39640` |
| Screening Markdown | `5a5a13f44b79599c9f8c4abf12b06f07d3624d13e1cbc8e819f4751649fb0098` |
| Portfolio JSON | `f29cb683c1f694c016dd35c0537240f8e06c7e6f1e40fc54041bfee57e7cfeb9` |
| Infeasible portfolio JSON | `f1549c661f2958cd3853c3e851269ef4d2eeca7c17650f879fde05274edd80e5` |

The portfolio retained 65 requested and researched listings, 57 comparison-ready,
18 eligible and three selected, with 10,000 allocated basis points. Increasing
the requested position count to 100 made the allocation infeasible. Each
interface saved blockers, an empty position list and the full unallocated
USD 1,000.01 initial budget before returning exit status 1.

Local evidence and the replay driver are under ignored
`data/runs/issue20-cli-2026-11-29/`. The replay reads
`data/runs/issue19-worksheet-replay/{cohort,reviewed}.json` and
`data/runs/issue17-2026-11-20/profile.json`. They are historical local
artifacts and are not included in a fresh checkout or the distribution.
The committed synthetic tests run without them.

## Live observations

No new venue, issuer or market-data collection was performed. These checks
establish command compatibility and offline replay, not current coverage,
recurring issuer access or new portfolio readiness.
