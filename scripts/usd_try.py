"""Dated TCMB reference marks and offline translation of a reconciled USD account."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from http.client import HTTPException
from urllib.request import urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from .account_returns import collection_date, period_returns
from .build_portfolio import validate_fields
from .portfolio_diagnostics import amount
from .screen_etfs import observation_date


SOURCE = "TCMB USD ForexBuying"
QUOTE = "TRY per USD"
FIXING = "15:30 Europe/Istanbul"
ISTANBUL = ZoneInfo("Europe/Istanbul")


def archive_url(day):
    return f"https://www.tcmb.gov.tr/kurlar/{day:%Y%m}/{day:%d%m%Y}.xml"


def positive_rate(value):
    rate = amount(value, "USD/TRY rate")
    if not rate:
        raise ValueError("Missing positive USD/TRY rate")
    return rate


def parse_rate(raw, day):
    root = ElementTree.fromstring(raw)
    if root.tag != "Tarih_Date" or root.get("Tarih") != day.strftime("%d.%m.%Y"):
        raise ValueError("TCMB bulletin date mismatch")
    rows = root.findall("Currency[@CurrencyCode='USD']")
    if len(rows) != 1 or rows[0].get("Kod") != "USD" or rows[0].findtext("Unit") != "1":
        raise ValueError("Expected one TCMB quote for one USD")
    if len(rows[0].findall("ForexBuying")) != 1:
        raise ValueError("Expected one ForexBuying rate")
    return positive_rate(rows[0].findtext("ForexBuying"))


def collect(dates):
    if not all(observation_date(d) for d in dates):
        raise ValueError("Supply ISO dates YYYY-MM-DD")
    observations = {}
    for key in sorted(set(dates)):
        day = observation_date(key)
        url = archive_url(day)
        row = observations[key] = dict(url=url, rate=None, error=None)
        try:
            with urlopen(url, timeout=20) as response:
                raw = response.read(256001)
            if len(raw) > 256000:
                raise ValueError("Oversized TCMB response")
            row["rate"] = parse_rate(raw, day)
        except (OSError, HTTPException, ValueError, LookupError, ElementTree.ParseError) as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        row["collected_at_utc"] = datetime.now(UTC).isoformat()
    return dict(source=SOURCE, quote=QUOTE, fixing=FIXING, observations=observations)


def reference_rates(data, dates, result):
    validate_fields(data, "source quote fixing observations", "FX")
    if (data["source"], data["quote"], data["fixing"]) != (SOURCE, QUOTE, FIXING):
        raise ValueError(f"Expected {SOURCE}, {QUOTE}, {FIXING}")
    observations = data["observations"]
    if not isinstance(observations, dict) or not all(observation_date(d) for d in observations):
        raise ValueError("Invalid FX observation dates")
    result["unused_dates"] = sorted(set(observations) - dates)
    rates = {}
    for key in sorted(dates):
        day = observation_date(key)
        row = observations.get(key)
        try:
            if row is None:
                raise ValueError("No exact-date reference rate")
            validate_fields(row, "url collected_at_utc rate error", "FX observation")
            if row.get("error") is not None:
                raise ValueError(f"Reference retrieval failed. {row['error']}")
            stamp = datetime.fromisoformat(row["collected_at_utc"])
            if row["url"] != archive_url(day) or stamp.utcoffset() != timedelta(0):
                raise ValueError("Expected dated TCMB URL and UTC collection time")
            if stamp < datetime.combine(day, time(15, 30), ISTANBUL) or day.weekday() >= 5:
                raise ValueError("No compatible business-day fixing at collection")
            rates[key] = positive_rate(row["rate"])
        except (KeyError, ValueError, TypeError) as exc:
            result["gaps"].append(f"{key} — {exc}")
        result["observations"][key] = dict(rate=rates.get(key), url=archive_url(day),
                                           collected_at_utc=row.get("collected_at_utc") if isinstance(row, dict) else None)
    return rates


def broker_rates(data, account, events):
    validate_fields(data, "account quote source collected_at_utc conversions", "broker FX")
    collected = collection_date(data)
    if data["account"] != account or data["quote"] != QUOTE or not isinstance(data["conversions"], dict):
        raise ValueError(f"Expected same account and conversions in {QUOTE}")
    rates = {}
    for key, row in sorted(data["conversions"].items()):
        validate_fields(row, "date type amount_usd rate", "broker conversion")
        event = events.get(key)
        if (not event or row["date"] != event["date"] or row["date"] > collected
                or row["type"] != event["type"] or amount(row["amount_usd"], "amount_usd") != Decimal(event["amount"])):
            raise ValueError(f"Unmatched broker conversion {key}")
        rates[key] = positive_rate(row["rate"])
    return rates


def attribution(usd, nominal, rates):
    # Both TWR series use the same post-flow boundaries and reference marks.
    # Link returns geometrically, but add currency amounts across intervals.
    start = usd["start"]
    periods = []
    for sub in usd["returns"]["subperiods"]:
        end = sub["end"]
        move = rates[end] - rates[start]
        gain = sub["pre_flow"] - sub["opening"]
        periods.append(dict(start=start, end=end, investment_try=gain * rates[start],
                            currency_try=sub["opening"] * move, interaction_try=gain * move))
        start = end
    amounts = {k: sum(p[k] for p in periods) for k in ("investment_try", "currency_try", "interaction_try")}
    investment = usd["returns"]["time_weighted_pct"]
    fx = round((rates[usd["end"]] / rates[usd["start"]] - 1) * 100, 12)
    interaction = round(investment * fx / 100, 12)
    total = nominal["returns"]["time_weighted_pct"]
    return dict(investment_pp=investment, currency_pp=fx, interaction_pp=interaction,
                residual_pp=total - investment - fx - interaction, subperiods=periods,
                residual_try=nominal["gain"] - sum(amounts.values()), **amounts)


def translate(usd, events, values, evidence):
    result = dict(currency="TRY", source=SOURCE, quote=QUOTE, fixing=FIXING, observations={},
                  opening=None, closing=None, external_flows=[], net_contributions=None, gain=None,
                  returns=None, returns_gap=usd["returns_gap"], attribution=None, gaps=[])
    if usd["currency"] != "USD":
        result["gaps"].append("Translation requires a USD account")
        return result
    start, end = usd["start"], usd["end"]
    transfers = {e["id"]: e for e in events if e["type"] in ("deposit", "withdrawal")}
    dates = {start, end} | {e["date"] for e in transfers.values()}
    try:
        rates = reference_rates(evidence["fx"], dates, result)
    except (KeyError, ValueError, TypeError) as exc:
        result["gaps"].append(f"Invalid reference evidence. {exc}")
        return result
    observed = {}
    if "broker_fx" in evidence:
        broker = evidence["broker_fx"]
        try:
            observed = broker_rates(broker, usd["account"], transfers)
            result["broker_source"] = broker["source"]
            result["broker_collected_at_utc"] = broker["collected_at_utc"]
        except (KeyError, ValueError, TypeError) as exc:
            result["broker_gap"] = f"Invalid brokerage evidence. {exc}"
    for key, day in (("opening", start), ("closing", end)):
        if day in rates:
            result[key] = usd[key] * rates[day]
    adjustment = Decimal(0)
    for key, event in transfers.items():
        day = event["date"]
        signed = Decimal(event["amount"]) * (1 if event["type"] == "deposit" else -1)
        reference = signed * rates[day] if day in rates else None
        actual = signed * observed[key] if key in observed else None
        result["external_flows"].append(dict(id=key, date=day, type=event["type"], amount_usd=signed,
                                             reference_try=reference, broker_rate=observed.get(key), broker_try=actual))
        if reference is not None and actual is not None:
            adjustment += reference - actual
    if usd["gaps"]:
        result["gaps"].append("Incomplete or unreconciled USD account history")
    if result["gaps"]:
        return result
    # All transfers on a date share one reference mark. Reuse the USD
    # net flow dates so the linked returns have identical boundaries.
    flows = {day: value * rates[day] for day, value in usd["external_flows"].items()}
    net = sum(flows.values(), Decimal(0))
    gain = result["closing"] - result["opening"] - net
    result.update(net_contributions=net, gain=gain)
    if observed:
        result.update(conversion_effect=adjustment, adjusted_net_contributions=net - adjustment,
                      adjusted_gain=gain + adjustment)
    if usd["returns"] is not None:
        converted = {day: values[day] * rates[day] for day in flows if values.get(day) is not None}
        result["returns"] = period_returns(start, end, result["opening"], result["closing"], flows, converted)
        if (usd["returns"]["time_weighted_pct"] is not None
                and result["returns"]["time_weighted_pct"] is not None):
            result["attribution"] = attribution(usd, result, rates)
    return result


def markdown(r, show, rates):
    yield from ["", "## Nominal TRY performance", "",
                "No adjustment for inflation or purchasing power.",
                f"Reference — {SOURCE}, {QUOTE}, {FIXING}. Exact dates only, no carry-forward.", ""]
    for day, row in r["observations"].items():
        yield f"- {day} — {show(row['rate'])} collected {row['collected_at_utc'] or 'unknown'}"
    if r.get("unused_dates"):
        yield "- Unused dates — " + ", ".join(r["unused_dates"])
    if "broker_source" in r:
        yield f"- Brokerage — {r['broker_source']} collected {r['broker_collected_at_utc']}"
    if "broker_gap" in r:
        yield f"- Check — {r['broker_gap']}"
    for flow in r["external_flows"]:
        line = (f"- {flow['date']} {flow['type']} {flow['id']} — {show(flow['amount_usd'])} USD, "
                f"{show(flow['reference_try'])} TRY reference")
        if flow["broker_rate"] is not None:
            line += f", {show(flow['broker_try'])} TRY observed at {show(flow['broker_rate'])}"
        yield line
    yield from ["", f"- Opening value — {show(r['opening'])} TRY",
                f"- Closing value — {show(r['closing'])} TRY",
                f"- Net contributions — {show(r['net_contributions'])} TRY",
                f"- Nominal gain at reference rates — {show(r['gain'])} TRY"]
    if r["returns"]:
        yield from rates(r["returns"])
    elif r["returns_gap"]:
        yield f"- {r['returns_gap']}"
    if "conversion_effect" in r:
        yield (f"- Using observed conversions where supplied and reference elsewhere, "
               f"net contributions were {show(r['adjusted_net_contributions'])} TRY and "
               f"gain was {show(r['adjusted_gain'])} TRY "
               f"(conversion effect {show(r['conversion_effect'])} TRY).")
    for gap in r["gaps"]:
        yield f"- Check — {gap}"
    a = r["attribution"]
    if not a:
        yield "- Attribution unavailable without compatible time-weighted returns."
        return
    yield from ["", "### Reference attribution", "",
                "Time-weighted growth multiplies the USD and FX growth factors. "
                "The interaction is the product of their returns. The residual reflects rounding. "
                "TRY gains add across intervals split at net transfers.", "",
                "| Component | Return (pp) | Gain (TRY) |", "|---|---:|---:|"]
    for key, label in (("investment", "USD investment"), ("currency", "USD/TRY"),
                       ("interaction", "Interaction"), ("residual", "Residual")):
        yield f"| {label} | {a[key + '_pp']:+.6f} | {a[key + '_try']:+.2f} |"
