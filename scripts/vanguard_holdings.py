"""Research-only diagnostics for the two profiles reviewed in issue #59."""
import json
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

if __package__:
    from .holdings import valid_isin
else:
    from holdings import valid_isin


# Profile and class identity are external to holdingDetails. See the dated review.
PROFILES = {"VB": ("0969", "922908751"), "VEA": ("0936", "921943858")}
ARRAYS = ("equityHoldings", "shortTermReservesHoldings", "derivativeHoldings")


def check_source(request):
    fund = request["fund"]
    if fund not in PROFILES:
        raise ValueError("unreviewed Vanguard fund")
    fund_id, _ = PROFILES[fund]
    if request["url"] != f"https://investor.vanguard.com/irr/funds/profile/{fund_id}-AdditionalFundData":
        raise ValueError("Vanguard fund ID or URL mismatch")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate Vanguard JSON field: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid Vanguard JSON number: {value}")


def printed_weight(raw):
    if raw is None:
        return None, "missing"
    if not isinstance(raw, str) or not re.fullmatch(r"-?[0-9]{1,3}\.[0-9]{2}%", raw):
        return None, "invalid"
    value = Decimal(raw[:-1])
    if abs(value) > 100:
        return None, "invalid"
    if value.is_signed():
        return value, "negative_zero" if not value else "negative"
    return value, "printed"


def parse(raw, request):
    check_source(request)
    fund = request["fund"]
    fund_id, cusip = PROFILES[fund]
    payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields,
                         parse_constant=reject_constant)
    if payload["historicalPrice"]["ticker"] != fund:
        raise ValueError("Vanguard ticker mismatch")
    details = payload["holdingDetails"]
    observed = datetime.strptime(details["asOfDate"], "%m/%d/%Y").date()
    if any(isinstance(v, list) and k not in ARRAYS for k, v in details.items()):
        raise ValueError("unreviewed Vanguard holdings array")
    metadata = dict(observation_date=observed.isoformat(), ticker=fund, fund_id=fund_id,
                    class_cusip=cusip, profile_review="2026-12-17",
                    profile_url=f"https://investor.vanguard.com/investment-products/etfs/profile/{fund.lower()}",
                    scope="unverified", weight_unit="percent", weight_basis=None,
                    taxonomy=None, taxonomy_version=None)
    errors = ["unverified portfolio scope", "unverified NAV weight basis",
              "instrument treatment unverified", "missing row sectors and taxonomy version"]
    rows, arrays = [], {}
    occurrences = defaultdict(list)
    invalid = 0
    total = None
    for name in ARRAYS:
        source = details[name]
        if not isinstance(source, list):
            raise ValueError(f"invalid Vanguard array: {name}")
        subtotal = None
        for index, row in enumerate(source, 1):
            if not isinstance(row, dict):
                raise ValueError(f"invalid Vanguard row: {name}[{index}]")
            code = row.get("isin")
            if code is None or code == "":
                isin_status = "missing"
            elif isinstance(code, str) and code.isupper() and valid_isin(code):
                isin_status = "valid"
                occurrences[code].append(dict(array=name, row=index))
            else:
                isin_status = "invalid"

            weight, status = printed_weight(row.get("marketValuePercentage"))
            if weight is None:
                invalid += 1
            else:
                subtotal = weight if subtotal is None else subtotal + weight
            negative_fields = [key for key in ("shareQuantity", "marketValueBaseCurrency", "faceAmount")
                               if str(row.get(key)).startswith("-")]
            rows.append(dict(raw=row, array=name, row=index, kind=row.get("securityType"),
                             identity=None, isin_status=isin_status, negative_fields=negative_fields,
                             weight_pct=weight, weight_status=status))
        arrays[name] = dict(rows=len(source), printed_sum_pct=subtotal)
        if subtotal is not None:
            total = subtotal if total is None else total + subtotal

    if invalid:
        errors.append("missing or invalid weights retained")
    # A difference from 100 printed points is not unexplained NAV or cash.
    return dict(metadata=metadata, rows=rows, arrays=arrays, positions={},
                duplicate_rows=[dict(isin=k, occurrences=v) for k, v in occurrences.items() if len(v) > 1],
                invalid_weight_rows=invalid, printed_sum_pct=total,
                printed_residual_pct=100 - total if total is not None else None,
                disclosed_weight_pct=None, resolved_weight_pct=None, unexplained_residual_pct=None,
                unresolved_or_nonsecurity_weight_pct=None,
                sectors=dict(weights_pct={}, unknown_weight_pct=None, taxonomy=None, version=None),
                bounds_usable=False, status="partial", errors=errors)
