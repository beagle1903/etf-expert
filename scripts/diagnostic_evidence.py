"""Optional offline evidence for investor positions. Never rebuild an allocation."""

from decimal import Decimal, localcontext
from itertools import combinations

from .daily_prices import verified_replay
from .diversification import holdings_inputs, sector_input, sector_report
from .holdings_evidence import pair
from .screen_etfs import Filters, observation_date


CACHE_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError)


def revalue(account, as_of, folder, *, same_session=False):
    check, _ = price_check(account, as_of, folder, same_session=same_session)
    return check


def listing_quote(daily, row, currency):
    session = daily["expected_sessions"][-1]
    fund = daily["funds"].get(row["symbol"], {})
    close = fund.get("observations", {}).get(session, {}).get("market_close")
    errors = []
    if close is None:
        errors.append("no market close for session")
    elif fund["listing"] != dict(symbol=row["symbol"], market=row["market"], venue=row["venue"],
                                 currency=currency):
        errors.append("market, venue or currency mismatch")
    return dict(market_close=close, errors=errors, source=fund.get("source"),
                price_errors=fund.get("errors", []))


def price_check(account, as_of, folder, *, same_session):
    """Return the valuation and the same verified price input for further analysis."""
    if folder is None:
        return dict(reason="no daily prices supplied"), None
    try:
        daily = verified_replay(folder)
    except CACHE_ERRORS as exc:
        return dict(reason=f"daily replay failed: {exc}"), None
    session = daily["expected_sessions"][-1]
    reasons = []
    if daily["as_of"] != as_of:
        reasons.append("price run does not match review date")
    if same_session:
        if session != account["as_of"]:
            reasons.append("close session does not match snapshot date")
    elif not account["as_of"] or session <= account["as_of"]:
        reasons.append("requires a session after a dated snapshot")
    rows = []
    for row in account["positions"]:
        symbol = row["symbol"]
        quote = listing_quote(daily, row, account["currency"])
        errors = reasons.copy()
        if symbol in account["duplicate_symbols"]:
            errors.append("duplicate symbol")
        if row["quantity"] is None:
            errors.append("no exact quantity")
        elif row["quantity_basis_date"] != session:
            errors.append("share basis not confirmed for session")
        errors.extend(quote["errors"])
        value = None if errors else row["quantity"] * Decimal(str(quote["market_close"]))
        rows.append(dict(quote, symbol=symbol, value=value, errors=errors))
    priced = [row["value"] for row in rows if row["value"] is not None]
    complete = len(priced) == len(rows) and not account["gaps"] and not reasons
    return dict(session=session, as_of=daily["as_of"], cutoff_utc=daily["cutoff_utc"],
                requests_sha256=daily["requests_sha256"], positions=rows, valued_count=len(priced),
                invested_value=sum(priced) if complete else None,
                reason=None if complete else "incomplete valuation or unreconciled snapshot"), daily


def mandate(row):
    if row["class_reason"] is None:
        label = row["classification"].get("mandate")
        if isinstance(label, str) and label.strip():
            return label.strip().casefold()
    return None


def look_through(account, folder, alternatives=()):
    day = observation_date(account["as_of"])
    available, evidence = {}, None
    problem = "no holdings run supplied" if folder is None else "unknown snapshot date"
    if folder is not None and day:
        try:
            available, evidence = holdings_inputs(folder, Filters(day, market="US"))
            problem = None
        except CACHE_ERRORS as exc:
            problem = f"holdings replay failed: {exc}"

    rows = account["positions"]
    held = {r["symbol"] for r in rows}
    extra = [r for r in alternatives if r["symbol"] not in held]
    sources, missing = {}, {}
    for row in [*rows, *extra]:
        symbol = row["symbol"]
        fund = available.get(symbol)
        if problem:
            missing[symbol] = problem
        elif symbol in account["duplicate_symbols"] or row["market"] != "US":
            missing[symbol] = "requires a unique US symbol"
        elif not fund:
            missing[symbol] = evidence["funds"].get(symbol, {}).get("reason", "outside holdings cohort")
        elif (day - observation_date(fund["metadata"]["observation_date"])).days > evidence["cohort"]["max_age_days"]:
            missing[symbol] = "stale at snapshot under cohort age limit"
        elif not fund["resolved_weight_pct"]:
            missing[symbol] = "no verified constituent weight"
        else:
            sources[symbol] = fund

    pairs = []
    for left, right in combinations(rows, 2):
        a, b = left["symbol"], right["symbol"]
        label = mandate(left)
        shared = label if label and label == mandate(right) and a != b else None
        measured = pair(sources.get(a), sources.get(b))
        pairs.append(dict(symbols=[a, b], possible_shared_mandate=shared, **measured))

    result = dict(evidence=evidence, verified_funds=len(held & sources.keys()), missing=missing, pairs=pairs,
                  pairs_with_bounds=sum(p["upper_pct"] is not None for p in pairs),
                  sectors=equity_sectors(account, sources))
    if extra:
        result["alternatives"] = {
            r["symbol"]: {s: pair(sources.get(r["symbol"]), sources.get(s)) for s in sorted(held)}
            for r in extra
        }
    return result


def equity_sectors(account, sources):
    rows = account["positions"]
    equity = [r for r in rows if r["asset_class"] == "equity" and r["value"]]
    if account["gaps"] or any(r["asset_class"] == "unknown" and r["value"] for r in rows):
        return dict(reason="equity denominator uncertain due to snapshot or classification gaps")
    if not equity:
        return dict(reason="no equity sleeve")
    if any(r["symbol"] not in sources for r in equity):
        return dict(reason="each equity fund needs verified dated constituents")
    inputs = {r["symbol"]: sector_input(sources[r["symbol"]], None) for r in equity}
    if any(not basis or not sum(weights.values()) for basis, weights, _, _ in inputs.values()):
        return dict(reason="each equity fund needs classified sectors and a versioned taxonomy")
    if len({item[0] for item in inputs.values()}) != 1:
        return dict(reason="incompatible sector taxonomy, version or observation dates")
    positions = [dict(symbol=r["symbol"], strategy="equity", weight_bps=r["weight_pct"] * 100)
                 for r in equity]
    # Avoid introducing residual NAV when multiplying fractional account weights.
    with localcontext() as context:
        context.prec = 60
        return sector_report(positions, inputs.get, None)
