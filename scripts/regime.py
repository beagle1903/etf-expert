"""Explain US macro and market conditions independently of portfolio decisions."""

from calendar import monthrange
from datetime import date, datetime, time, timedelta
from hashlib import sha256

from .daily_prices import encode
from .diagnostic_markdown import show
from .us_sessions import NEW_YORK


# Name, statistic unit, inclusive thresholds for pressure and support respectively.
RULES = {
    "rates": ("Nominal 10-year Treasury change", "bp", 5, -5),
    "inflation": ("CPI-U inflation over 12 months", "%", 3, 2),
    "activity": ("Monthly unemployment rate change", "pp", 0.1, -0.1),
    "market": ("IVV:P adjusted 20-session return", "%", -1, 1),
}


def endpoints(key, observations, day, collected):
    if key == "rates":
        # Only Fed-confirmed closures can shorten the window. Keep ordinary gaps.
        dates = sorted(d for d, point in observations.items() if not point.get("market_closed"))
        if len(dates) < 2:
            raise ValueError("need two open H.15 dates")
        first, last = dates[0], dates[-1]
        end = date.fromisoformat(last)
        limit = 7
    else:
        last = max(observations)
        start = date.fromisoformat(last + "-01")
        end = start.replace(day=monthrange(start.year, start.month)[1])
        first = (f"{start.year - 1:04}-{start.month:02}" if key == "inflation"
                 else str(start - timedelta(days=1))[:7])
        limit = 50
    if end > collected or (key != "rates" and end == collected):
        raise ValueError("observation period incomplete at collection")
    if (day - end).days > limit:
        raise ValueError(f"stale through {last} (limit {limit} days)")
    before = observations.get(first, {}).get("value")
    after = observations[last]["value"]
    if before is None or after is None:
        raise ValueError(f"missing endpoint for {first} to {last}")
    if key == "inflation":
        value = 100 * (after / before - 1)
    else:
        value = (after - before) * (100 if key == "rates" else 1)
    return first, last, round(value, 4)


def observation(key, row, day, cutoff):
    source, release = row["source"], row["scheduled_release_utc"]
    result = dict(source=source, scheduled_release_utc=release, error=row["error"], value=None)
    if row["error"]:
        return result
    collected = datetime.fromisoformat(source["collected_at_utc"])
    if collected > cutoff:
        return dict(result, error="vintage unavailable by cutoff")
    if release and datetime.fromisoformat(release) > collected:
        return dict(result, error="scheduled release after collection")
    try:
        values = row["observations"]
        closed = [d for d, point in values.items() if point.get("market_closed")]
        if closed:
            result["market_closed"] = closed
        first, last, value = endpoints(key, values, day, collected.astimezone(NEW_YORK).date())
    except ValueError as exc:
        return dict(result, error=str(exc))
    return dict(result, value=value, start=first, end=last, endpoints=[values[first], values[last]],
                raw_unit=row["unit"], compared=row["compared"], revisions=row["revisions"])


def price_available(source, day):
    collected = datetime.fromisoformat(source["collected_at_utc"])
    return collected.astimezone(NEW_YORK).date() <= day


def market(trends, day):
    missing = dict(value=None, error="need aligned prices including 21 consecutive IVV:P closes")
    if not trends or trends["as_of"] != str(day) or trends["benchmark"]["symbol"] != "IVV" or (
            trends["benchmark"]["venue"] != "P"):
        return missing
    source = trends["sources"].get("IVV", {}).get("source")
    value = trends["benchmark_returns"]["current"]
    if source is None or value is None:
        return dict(missing, source=source, error=trends["benchmark_gap"] or missing["error"])
    if not price_available(source, day):
        return dict(missing, source=source, error="adjusted price vintage unavailable on as-of date")
    return dict(value=value, start=trends["sessions"][-21], end=trends["session"], source=source, error=None)


def interpret(observations):
    support, pressure, neutral, missing = [], [], [], []
    rules = {}
    for key, (_, unit, high_risk, low_risk) in RULES.items():
        rising = high_risk > low_risk
        rules[key] = (f"pressure {'>=' if rising else '<='} {high_risk} {unit}, "
                      f"support {'<=' if rising else '>='} {low_risk} {unit}")
        value = observations[key]["value"]
        if value is None:
            missing.append(key)
        elif (value >= high_risk if rising else value <= high_risk):
            pressure.append(key)
        elif (value <= low_risk if rising else value >= low_risk):
            support.append(key)
        else:
            neutral.append(key)
    if len(pressure) + len(support) < 2:
        label = "unknown"
        change = "Two directional readings would establish alignment or conflict."
    elif support and pressure:
        label = "mixed"
        change = "Two or more readings on one side with none opposing would resolve the conflict."
    else:
        label = "supportive" if support else "pressured"
        change = "One opposing reading would make conditions mixed. Losing the second reading makes them unknown."
    return dict(label=label, support=support, pressure=pressure, neutral=neutral, missing=missing,
                rules=rules, reassess=change,
                uncertainty="Low confidence. Windows differ, releases can change and unemployment covers only "
                            "one part of activity. These comparisons cannot establish cause or predict returns.")


def implications(exposures, assessment, trends):
    """Group listings only by documented exposure. Preserve unclassified rows."""
    groups = {}
    for symbol, kind in exposures:
        groups.setdefault(kind, []).append(symbol)
    results = []
    for kind, symbols in groups.items():
        notes = []
        if kind == "unknown":
            notes.append("Exposure evidence unavailable. No fund implication.")
        elif kind == "Developed ex-US":
            notes.append("US conditions are indirect. Local rates, earnings and currencies remain unmeasured.")
        elif kind == "US small cap":
            if "rates" in assessment["pressure"] + assessment["support"]:
                cost = "raise" if "rates" in assessment["pressure"] else "lower"
                notes.append(f"Yield changes could {cost} refinancing costs for smaller borrowers.")
            notes.append("The large-cap trend may not carry over. Financing needs are unmeasured.")
            if "market" not in assessment["missing"]:
                vb = next(row for row in trends["rows"] if row["symbol"] == "VB")
                excess = vb["current"]["excess20_pp"]
                source = trends["sources"]["VB"]["source"]
                if excess is not None and price_available(source, date.fromisoformat(trends["as_of"])):
                    notes.append(f"VB returned {excess:+.2f} pp relative to IVV over 20 sessions.")
                else:
                    notes.append("Comparable small-cap return unavailable by the as-of date.")
        else:
            bond = kind == "bond"
            if "rates" in assessment["pressure"]:
                notes.append("Higher yields can lower fixed-rate bond prices." if bond else
                             "Higher yields may raise discount rates and weigh on valuations.")
            if "rates" in assessment["support"]:
                notes.append("Lower yields can lift fixed-rate bond prices." if bond else
                             "Lower yields may support valuations through lower discount rates.")
            if "inflation" in assessment["pressure"]:
                notes.append("Inflation can erode fixed payments' purchasing power." if bond else
                             "Higher input costs can squeeze margins where pricing power is weak.")
            if "inflation" in assessment["support"]:
                notes.append("Low inflation may limit erosion of purchasing power." if bond else
                             "Low inflation may ease input cost pressure.")
            if not bond:
                if "activity" in assessment["pressure"]:
                    notes.append("Rising unemployment could weaken consumer demand.")
                if "activity" in assessment["support"]:
                    notes.append("Falling unemployment could support consumer demand.")
                if "market" in assessment["pressure"] + assessment["support"]:
                    move = "weakness" if "market" in assessment["pressure"] else "strength"
                    notes.append(f"IVV shows US large-cap {move}. Other exposures can diverge.")
            if not notes:
                notes.append("No directional reading for this exposure.")
            if bond:
                notes.append("Duration and credit sensitivity unknown.")
            elif kind == "equity":
                notes.append("US sensitivity and holdings mix are unmeasured.")
            else:
                notes.append("Sector sensitivities are unmeasured.")
        results.append(dict(symbols=symbols, exposure=kind, note=" ".join(notes)))
    return results


def build(snapshot, as_of, trends, exposures, *, cutoff_utc=None):
    day = date.fromisoformat(as_of)
    cutoff = datetime.combine(day, time.max, NEW_YORK)
    if cutoff_utc:
        cutoff = min(cutoff, datetime.fromisoformat(cutoff_utc))
    observations = {k: observation(k, row, day, cutoff) for k, row in snapshot["series"].items()}
    observations["market"] = market(trends, day)
    for key, row in observations.items():
        row.update(indicator=RULES[key][0], unit=RULES[key][1])
    assessment = interpret(observations)
    return dict(policy="us-conditions-v1", as_of=as_of, macro_cutoff=cutoff.isoformat(),
                snapshot_sha256=sha256(encode(snapshot)).hexdigest(), previous_sha256=snapshot["previous_sha256"],
                observations=observations, assessment=assessment,
                implications=implications(exposures, assessment, trends))


def markdown(report):
    view = report["assessment"]
    lines = ["", "## US macro and market observations", "",
             f"Macro cutoff {report['macro_cutoff']}. {4 - len(view['missing'])}/4 readings usable.", ""]
    for key, row in report["observations"].items():
        name, unit = row["indicator"], row["unit"]
        source = row.get("source")
        title = f"[{name}]({source['url']})" if source else name
        detail = show(row["error"])
        if row["value"] is not None:
            detail = f"{row['value']:+g} {unit} ({row['start']} to {row['end']})"
            if "endpoints" in row:
                before, after = row["endpoints"]
                comparison = (f"{len(row['revisions'])} changes in {row['compared']} overlapping periods"
                              if row["compared"] else "revisions unknown")
                detail += f", {before['value']} to {after['value']} {row['raw_unit']}, {comparison}"
        if row.get("market_closed"):
            detail += ". Markets closed " + ", ".join(row["market_closed"])
        if source:
            detail += f". Collected {source.get('collected_at_utc', 'unavailable')}"
        if key != "market":
            detail += f". Scheduled release {row['scheduled_release_utc'] or 'unknown'}"
        lines.append(f"- {title} — {detail}.")
    lines.extend(["", f"### Interpretation · {view['label']}", "",
                  "At least two directional readings are required. Opposing readings mean mixed conditions.",
                  "Values between the thresholds are neutral.", ""])
    for group in ("support", "pressure", "neutral", "missing"):
        lines.append(f"- **{group.title()}** " + (", ".join(view[group]) or "none"))
    lines.extend(["", *(f"- {k.title()} — {rule}" for k, rule in view["rules"].items()), "",
                  view["uncertainty"], view["reassess"], "",
                  "### Possible exposure effects", "", "These scenarios do not determine actions.", ""])
    for item in report["implications"]:
        names = ", ".join(show(symbol) for symbol in item["symbols"])
        lines.append(f"- **{names}** ({item['exposure']}) — {item['note']}")
    return lines
