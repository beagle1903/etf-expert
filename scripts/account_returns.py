"""Period returns with dated, end-of-day external flows. All amounts are Decimal."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import accumulate

from .build_portfolio import validate_fields
from .portfolio_diagnostics import amount, text
from .screen_etfs import observation_date


def collection_date(record):
    if not text(record["source"]):
        raise ValueError("Missing source")
    stamp = datetime.fromisoformat(record["collected_at_utc"])
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Expected a UTC collection time")
    return stamp.date().isoformat()


def money_weighted(start, end, opening, closing, flows):
    # Investor payments are negative. Combine same-day amounts *before*
    # checking sign changes, including liquidation at the closing value.
    payments = {day: -value for day, value in flows.items()}
    payments[start] = -opening
    payments[end] = closing + payments.get(end, 0)
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days
    terms = [(value, Decimal((date.fromisoformat(end) - date.fromisoformat(day)).days) / days)
             for day, value in sorted(payments.items()) if value]
    signs = [value > 0 for value, _ in terms]
    changes = sum(a != b for a, b in zip(signs, signs[1:]))
    if not changes:
        return None, "No positive growth factor solves the dated cash flows"
    if changes > 1:
        # Sufficient uniqueness test for interleaved deposits and withdrawals.
        # For x >= 1 the derivative weights of x**t decrease in date order.
        # Nonpositive prefix sums thus make the balance strictly decreasing.
        # For x <= 1 divide by x and apply the reverse argument to suffixes.
        amounts = [value for value, _ in terms]
        if (max(accumulate(amounts[:-1])) > 0
                or min(accumulate(amounts[:0:-1])) < 0):
            return None, "Multiple cash-flow sign changes, uniqueness of the IRR is ambiguous"

    # One sign change alone guarantees a unique positive root.
    # Solve directly for the period factor to avoid annualizing short intervals.
    def balance(factor):
        return sum(value * factor ** exponent for value, exponent in terms)

    if balance(Decimal(1)) == 0:
        return Decimal(0), None
    low, high = Decimal(0), Decimal(1)
    while balance(high) > 0:
        high *= 2
        if high > Decimal("1e30"):
            return None, "Money-weighted return outside supported range"
    for _ in range(180):
        mid = (low + high) / 2
        residual = balance(mid)
        if residual == 0:
            break
        if residual > 0:
            low = mid
        else:
            high = mid
    if abs(residual) > Decimal("1e-10"):
        return None, "Money-weighted return did not converge"
    return round((mid - 1) * 100, 12), None


def period_returns(start, end, opening, closing, flows, valuations):
    mwr, reason = money_weighted(start, end, opening, closing, flows)
    result = dict(money_weighted_pct=mwr, money_weighted_gap=reason,
                  time_weighted_pct=None, time_weighted_gap=None, subperiods=[])
    missing = sorted(day for day in flows if day != end and valuations.get(day) is None)
    if missing:
        result["time_weighted_gap"] = "Missing post-flow valuations on " + ", ".join(missing)
        return result
    factor, previous = Decimal(1), opening
    for day in sorted({*flows, end}):
        value = closing if day == end else valuations[day]
        before_flow = value - flows.get(day, 0)
        if before_flow < 0 or previous <= 0:
            result["time_weighted_gap"] = f"Invalid pre-flow value or opening capital for {day}"
            return result
        growth = before_flow / previous
        result["subperiods"].append(dict(end=day, opening=previous, pre_flow=before_flow,
                                         closing=value, return_pct=round((growth - 1) * 100, 12)))
        factor *= growth
        previous = value
    result["time_weighted_pct"] = round((factor - 1) * 100, 12) if factor != 1 else Decimal(0)
    return result


def compare_benchmark(data, currency, start, end, opening, flows, actual):
    if data is None:
        return dict(gap="No benchmark supplied")
    if not isinstance(data, dict):
        return dict(gap="Invalid benchmark record")
    result = dict(name=data.get("name"), currency=data.get("currency"), source=data.get("source"),
                  collected_at_utc=data.get("collected_at_utc"), treatment=data.get("treatment"))
    try:
        validate_fields(data, "name currency source collected_at_utc treatment levels", "benchmark")
        collected = collection_date(data)
        if not text(result["name"]) or result["currency"] != currency or result["treatment"] != "total_return":
            raise ValueError("Need a named total-return series in the account currency")
        required = sorted({start, *flows, end})
        levels = data["levels"]
        if not isinstance(levels, dict) or any(not observation_date(d) or d > collected for d in levels):
            raise ValueError("Invalid benchmark dates or collection time")
        result["unused_dates"] = sorted(set(levels) - set(required))
        prices = {day: amount(levels.get(day), "benchmark level") for day in required}
        missing = [day for day, value in prices.items() if not value]
        if missing:
            raise ValueError("Missing positive benchmark levels on " + ", ".join(missing))
    except (KeyError, TypeError, ValueError) as exc:
        return dict(result, gap=f"Unavailable benchmark evidence. {exc}")
    if actual is None:
        return dict(result, gap="Account returns unavailable")

    # Reinvested distributions are already in the series. Match external
    # cash only, never account trades, dividends, or hypothetical decisions.
    values = {start: opening}
    for previous, day in zip(required, required[1:]):
        values[day] = values[previous] * prices[day] / prices[previous] + flows.get(day, 0)
        if values[day] <= 0:
            return dict(result, gap=f"Benchmark depleted by withdrawal on {day}")
    returns = period_returns(start, end, opening, values[end], flows, values)
    differences = {}
    for key in ("time_weighted", "money_weighted"):
        a, b = actual[key + "_pct"], returns[key + "_pct"]
        differences[key + "_pp"] = a - b if a is not None and b is not None else None
    return dict(result, gap=None, closing=values[end], investment_gain=values[end] - opening - sum(flows.values()),
                returns=returns, actual_minus_benchmark=differences)
