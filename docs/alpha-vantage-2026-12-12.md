# Alpha Vantage pilot and offline replay

[Issue #46](https://github.com/beagle1903/etf-expert/issues/46) supports
**limited use for private research leads only**. Keep the issuer review and
Yahoo workflows. No vendor claim passed review for use in screening.

## December 6 live observations

The plan pinned five State Street funds with the same fee gap and three
already reviewed controls across two other issuers. All eight ETF_PROFILE
requests returned HTTP 200 JSON, one per symbol, without retries. This
purposive equity sample cannot establish broad coverage or reliability.

| Saved evidence | Funds | Result under the December 6 profile |
| --- | --- | --- |
| State Street product pages dated December 6 | SPTM, SPYG, SPYV, SPDW, SPEM | Gross fees only. All five still lacked `expense_ratio`. |
| iShares and Vanguard factsheets dated September 30 | IVV, VB, VEA | Already had `expense_ratio`. No additional fee confirmed. |

All responses supplied `net_expense_ratio`. The [endpoint documentation](https://www.alphavantage.co/documentation/#etf-profile)
does not establish its units, detailed basis or effective date. Numeric
similarity under an assumed conversion cannot supply the
[requested metric](comparison-rules.md). The December 4 provider update
stamp supplies neither a fee nor a holdings observation date.

The responses lacked fund identifiers, explicit listing currency, exchange
and named benchmark. The saved pages and factsheets link classes to listings
and benchmarks. Control trading currencies retain their Yahoo attribution.
Holdings had unresolved symbols, unverified weight basis and no dated scope.
Different issuer counts and vendor row totals cannot measure missing securities
across different dates and definitions. No complete overlap comparison follows.

The preceding issuer expansion took comparison readiness from 39 to 44
of 5,856, with 54 researched, 18 eligible and three selected afterward.
The vendor pilot resolved **0 of 5** blockers and made no pool changes.
These counts describe the historical run only.

Collection took 110.485 seconds including pacing, with 5.355 seconds of HTTP
time. The 108.215-second final review, report and replay window overlapped
collection. Selection and earlier inspection were not timed separately.
There is no measured end-to-end saving.

The [standard limit](https://www.alphavantage.co/premium/) is 25 requests
per day. The account plan and remaining allowance were unverified.
[Terms §2](https://www.alphavantage.co/terms_of_service/) describe conditional
personal, non-commercial use. No redistribution rights were established.
Raw responses, issuer files and the per-fund comparison stay local.

## December 12 offline verification

Use the original Windows checkout with its installed environment and trusted
ignored runs at their saved absolute paths. A clean clone lacks the evidence.

```powershell
.venv/Scripts/python scripts/replay_alpha_vantage.py
```

The original `data/runs/alpha-vantage-issue46-20261206-live/replay.py --check`
still rejects today's `pool/current.json`. Its preservation check compared a
mutable reference with its December 6 hash. Four December 8 publications
advanced the reference from `five-equity-20261206-172643` to
`styles-1208-113135`. The snapshot, cohort, reviews, profile and original
allocation still match their recorded hashes.

The [helper](../scripts/replay_alpha_vantage.py) verifies the sealed
`pool/equity-1208-111341/state.json` and encodes its saved `current` value
using the [publication format](expansion.md). The reconstructed bytes match
the original reference SHA-256 (`211acd79…`). Only a scratch copy of the
manifest points to these bytes. All six historical hashes remain mandatory.
The helper separately checks the live pointer seal, active and previous files
before and after replay and requires an unchanged live pointer (`0901c7e1…`
on December 12). Never restore the pool for this check.

The original replay runs in isolation with assertions enabled. It checks
the eight issuer files, eight raw responses and baseline records against
the full snapshot. Two fresh runs reproduced the original `comparison.json`
byte for byte (`4fe2c6f3…`). Each prints a new directory with that historical
comparison and a separate `verification.json` for today's checks. The six
protected files in the comparison refer to the historical inputs.

The helper pins pilot metadata, replay code and expected output as observed
on December 12. Those pins cannot authenticate earlier history. Missing or
changed inputs fail closed. Synthetic tests cover publication during replay,
wrong history and altered inputs. Additional local checks rejected damaged
copies of all six historical inputs and all eight issuer files. No new ETF
requests, screening or allocation runs were needed.
