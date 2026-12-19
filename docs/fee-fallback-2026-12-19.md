# Gross fee fallback at 25 bp | 2026-12-19

**Recommendation for [#64](https://github.com/beagle1903/etf-expert/issues/64).**
Opt in to `allow_gross_fallback` for a future US equity profile that accepts
pre-waiver costs. It resolves 13 of 14 missing primary fees, admits 12 funds
and rejects one above the cap. Keep the default off for profiles requiring
exactly `expense_ratio`. Keep TER separate. For FLJP, collect the issuer's
explicit gross field in a future review instead of introducing a TER alias.

## Offline comparison

Replayed the December 16 snapshot twice with the December 6, 2026 US/USD
profile, 180-day age limit, inclusive 25 bp cap, three equity positions and
explicit `legacy_fee` selection. Only the fallback flag changed in memory.
The baseline matched the saved simulation. Some documents were collected
after December 6, so this tests dated observations retrospectively and
cannot establish what was available on that day.

| Full cohort | Saved | Gross fallback |
| --- | ---: | ---: |
| Requested | 5,856 | 5,856 |
| Researched | 354 | 354 |
| Comparison-ready (all strategies) | 336 | 336 |
| Eligible | 168 | 180 |
| Failed | 157 | 158 |
| Unknown | 5,531 | 5,518 |
| Distinct eligible equity exposure labels | 158 | 167 |
| Selected | 3 | 3 |

No eligible listing was lost. SPDW and SPTM tied the 3 bp cutoff and
followed the three incumbents in symbol order. Both runs selected ITOT
(3,334 bp), IVV and MLRG (3,333 bp each). Position records and both cash
budgets matched exactly. This says nothing about selection with holdings
constraints or the independence of the additional exposures.

### All 14 missing primary fees among 325 comparison-ready equities

Every row started **unknown**. Amounts are annual basis points. Collection
dates are UTC. All dates in the table are in 2026.

| Ticker | Evidence (bp) | Observed | Collected | With fallback |
| --- | --- | --- | --- | --- |
| AQLT | Gross 22, net 20 | Sep 30 | Dec 6 | Pass at 22 |
| FLJP | TER 9 | Aug 1 | Dec 16 | Unknown |
| SPDW | Gross 3 | Dec 6 | Dec 6 | Pass at 3 |
| SPEM | Gross 7 | Dec 6 | Dec 6 | Pass at 7 |
| SPTM | Gross 3 | Dec 6 | Dec 6 | Pass at 3 |
| SPY | Gross 9.45, net 9.45 | Sep 30 | Dec 6 | Pass at 9.45 |
| SPYG | Gross 4 | Dec 6 | Dec 6 | Pass at 4 |
| SPYV | Gross 4 | Dec 6 | Dec 6 | Pass at 4 |
| XBI | Gross 35, net 35 | Sep 30 | Dec 6 | Fail at 35 |
| XLB | Gross 8 | Sep 30 | Dec 8 | Pass at 8 |
| XLE | Gross 8 | Sep 30 | Dec 8 | Pass at 8 |
| XLI | Gross 8 | Sep 30 | Dec 8 | Pass at 8 |
| XLP | Gross 8 | Sep 30 | Dec 8 | Pass at 8 |
| XLU | Gross 8 | Sep 30 | Dec 8 | Pass at 8 |

December 6 observations use the dated State Street Fund Information section.
September 30 observations use factsheet dates. Neither establishes a separate
prospectus effective date. The saved [AQLT factsheet](https://www.ishares.com/us/literature/fact-sheet/aqlt-ishares-msci-global-quality-factor-etf-fund-fact-sheet-en-us.pdf)
(page 1, September 30) shows 20 bp management plus 2 bp acquired fund
expenses, a 2 bp waiver through December 31, 2029 and 20 bp net. The saved
gross metric captures the pre-waiver total. Gross can penalize a waived
fund in ranking or reject it even when net would pass.

### FLJP document check, separate from replay

The [September 30 factsheet](https://www.franklintempleton.com/forms-literature/download/FLJP-FF)
ties its 0.09% TER to the applicable prospectus. The [August 1 summary
prospectus](https://www.sec.gov/Archives/edgar/data/1655589/000165558926001089/c497k.htm)
for Franklin FTSE Japan ETF (FLJP, NYSE Arca) shows 9 bp management,
no distribution fee and zero other expenses, totaling 9 bp with no waiver
line. This explains the August 1 observation on the saved TER. Both original
documents were collected December 16 and their hashes matched the saved
claims. The December 19 web check also found the [issuer product page](https://www.franklintempleton.com/investments/options/exchange-traded-funds/products/26357/SINGLCLASS/franklin-ftse-japan-etf)
matching CUSIP 35473P744 and ISIN US35473P7446, with explicit August 1
gross and net ratios of 9 bp each. No web evidence entered either simulation.

For this class and period the numbers reconcile. A TER comparison needs
the same class, applicable date, annual percentage basis, expense scope
(including acquired fund costs where applicable) and waiver treatment.
Keep TER separate if any of these is unclear, stale or inconsistent.
Equal amounts alone cannot establish the basis. One example does not
justify another automatic fallback. Preserve the original labels and
sources even when a separately documented gross claim is available.

## Reproduce without writing to the pool

Run this Python from the repository root with the local December 16 run.
The fixed directory avoids following a moving pool pointer. The three
SHA-256 checks pin the input and reference output bytes.

```python
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from scripts.build_portfolio import build

run = Path("data/runs/pool/equity10-20261216-074254/6ce3eca313ac445d888c1cbfac8dbcb2")

def load(name, digest):
    data = (run / name).read_bytes()
    assert sha256(data).hexdigest() == digest, name
    return json.loads(data)

snapshot = load("snapshot.json", "52515f504997a69914c5362cb6cd6c7299e25fd0af416661b1d70604606acc4b")
profile = load("profile.json", "5116b45f118429d9ad085003efbfad0f0dada6d78ca37f5f9f2b55f40842d248")
saved = load("simulation.json", "5d60863904e8f1caa8b1f0d671df31e26d589c9358afdd89f3415c2c6648fdb3")
trial = deepcopy(profile)
trial["allocations"][0]["allow_gross_fallback"] = True
before, after = [build(snapshot["records"], p, selection_mode="legacy_fee")
                 for p in (profile, trial)]
assert before == saved
assert before["positions"] == after["positions"] and before["cash"] == after["cash"]
for result in (before, after):
    print(result["counts"], result["allocation_capacity"])
    print(Counter(r["screen_status"] for r in result["candidates"]))
    print([(r["symbol"], r["weight_bps"]) for r in result["positions"]])

for a, b in zip(before["candidates"], after["candidates"], strict=True):
    assert (a["symbol"], a["venue"]) == (b["symbol"], b["venue"])
    fees = a["fee_observations"]
    if a["strategy"] == "equity" and a["comparison_ready"] and all(
        f["metric"] != "expense_ratio" for f in fees
    ):
        print(a["symbol"], a["screen_status"], b["screen_status"], b["reasons"])
        for f in fees:
            source = f.get("source") or a["evidence"]["fee_and_exposure_source"]
            print(f["metric"], f["annual_basis_points"], f["as_of"], source["collected_at_utc"])
    else:
        assert a == b
```

## Offline boundary checks

Run `python -m pytest -o addopts= -q tests/test_build_portfolio.py -k gross_fallback`.
Synthetic cases exercise conditions absent from the 14 rows. A primary
claim blocks substitution even when stale, future, undated, invalid,
unsourced, conflicting or over cap. Unusable evidence stays unknown.
A valid amount above the cap fails. Gross must independently meet the
same checks and 25 bp passes exactly. Conflict flags block eligibility
even without a primary claim. Net alone and TER alone stay unknown.
With a 20 bp net fee, gross 22 ranks behind a 21 bp primary and gross
26 fails. No fee projection beyond a waiver's expiry is assumed.
