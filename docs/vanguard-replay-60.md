# Vanguard offline replay · issue #60

The [December 17 review](vanguard-holdings-2026-12-17.md) collected the
two feeds on December 17, 2026 UTC. Both observations are November 30,
17 days old at comparison. This check made **no new issuer requests**.
The [diagnostic rules](holdings-evidence.md#vanguard-research-only) leave
both feeds partial. Zero of two funds supplied usable holdings. The one
pair has null overlap bounds and unknown sector comparability.

| Fund | Equity | Reserves | Derivatives | Missing weights | Signed printed sum | 100 minus sum |
|---|---:|---:|---:|---:|---:|---:|
| VB | 1,289 | 8 | 7 | 5 | 100.02% | −0.02 pp |
| VEA | 3,881 | 18 | 315 | 8 | 97.49% | +2.51 pp |

All 5,518 original rows and their indexes matched the saved inputs.
Array counts, printed sums, ISIN diagnostics and negative entries agreed
with the [review aggregates](vanguard-holdings-2026-12-17.json). VEA has
four repeated equity ISIN groups, three derivative ISINs, 78 negative
weights and 76 negative zeros. Neither difference from 100 measures NAV.

Separately, the preserved December 6 profile's saved simulation at review
time had 5,856 requested, 354 researched, 336 comparison-ready, 168
eligible and three selected. This two-fund check produced no portfolio
and did not reassess or backfill that simulation. First publication
remains unknown.

## Reproduce locally

The original responses and request records stay in the ignored #59 run.
Tests use synthetic issuer-shaped responses. With the saved run available,
execute this once from the repository root in PowerShell to prepare a new
cache. It checks the original metadata and bytes against the tracked review,
retaining the original collection times. Keep the linked profile evidence
in the original run. For an existing cache, skip to replay.

```powershell
@'
import hashlib, json
from pathlib import Path
from etf_expert import holdings_evidence as h

source = Path("data/runs/vanguard-59-20261217")
review = json.loads(Path("docs/vanguard-holdings-2026-12-17.json").read_bytes())
root = source.parent / "vanguard-60-replay"
root.mkdir()
cohort = dict(funds=["VB", "VEA"], comparison_date="2026-12-17", max_age_days=31, requests=[])
for fund in cohort["funds"]:
    key = fund.lower()
    name = key + ".data"
    raw = (source / name).read_bytes()
    record = json.loads((source / (name + ".json")).read_bytes())
    expected = review["sources"][name]
    assert all(record[k] == v for k, v in expected.items())
    assert record["attempted"] and not record.get("error") and record["status"] == 200
    assert len(raw) == record["length"] and hashlib.sha256(raw).hexdigest() == record["sha256"]
    request = dict(id=key, fund=fund, adapter="vanguard-json", url=record["url"])
    cohort["requests"].append(request)
    # The #59 collector disallowed redirects.
    record.update(request=request, bytes=len(raw), started=record["start"],
                  finished=record["end"], final_url=record["url"], error=None)
    (root / (key + ".raw")).write_bytes(raw)
    (root / (key + ".json")).write_text(h.dump(record), encoding="utf-8")
(root / "cohort.json").write_text(h.dump(cohort), encoding="utf-8")
'@ | .venv/Scripts/python -B -
```

```powershell
$run = 'data/runs/vanguard-60-replay'
.venv/Scripts/etf-expert holdings replay $run
$first = (Get-FileHash "$run/holdings-report.json").Hash
.venv/Scripts/etf-expert holdings replay $run
if ($first -ne (Get-FileHash "$run/holdings-report.json").Hash) { throw 'Replay changed' }
```

Both Windows reports had SHA-256
`cf4d0a9d39face74b51e94a01e511a59baf348607624a00bd143a9f5a56a8388`.
The original response digests remain platform independent. Report bytes
can vary with platform line endings.
