# Holdings pilot protocol · 2026-12-05

Freeze 30 November 2026 (month end), US iShares equity funds IVV
(Core S&P 500), IVE (S&P 500 Value) and IVW (S&P 500 Growth).
Compare broad and style exposures within one issuer export format.
Request full holdings CSVs once via US product IDs 239726, 239728,
239725 respectively. No substitutions or nearest-date fallback.

Require matching fund title and printed date, full export with footer,
nonnegative NAV percentages, equity and cash only, all equity ISINs
resolved and both equity and total weight within 0.5 percentage points
of 100. This fixed tolerance allows small residual cash and reporting
rounding but can reject genuinely complete files. Reject derivatives,
unknown types, top lists and missing evidence. Sum repeated equity ISINs,
keep different security classes distinct, exclude cash and never normalize.
