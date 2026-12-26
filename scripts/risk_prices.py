"""Measure the historical path of a fixed allocation from frozen Yahoo daily chart responses."""

from calendar import monthrange
from datetime import date, datetime, timedelta, UTC
from hashlib import sha256
from itertools import pairwise
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import stdev
from zoneinfo import ZoneInfo


def month_ends(as_of):
    end = as_of.replace(day=1) - timedelta(days=1)
    ends = []
    for _ in range(13):
        ends.append(end)
        end = end.replace(day=1) - timedelta(days=1)
    return ends[::-1]


def cached_response(folder, digest):
    # Cache filenames are content hashes, independent of user-supplied tickers.
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("invalid price cache hash")
    raw = (folder / (digest + ".raw")).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("price cache hash mismatch")
    return raw


def chart_result(raw):
    chart = json.loads(raw)["chart"]
    if chart.get("error"):
        raise ValueError(str(chart["error"]))
    result, = chart["result"]
    return result


VENUES = {"PCX": "P", "NGM": "Q", "NMS": "Q", "NCM": "Q", "NYQ": "N", "BTS": "Z"}


def validate_listing(meta, position, currency):
    if (position["market"] != "US" or meta["symbol"] != position["symbol"]
            or VENUES.get(meta["exchangeName"]) != position["venue"] or position["venue"] is None
            or meta["instrumentType"] != "ETF" or meta["dataGranularity"] != "1d"
            or meta["exchangeTimezoneName"] != "America/New_York"):
        raise ValueError("unsupported or mismatched US daily ETF listing")
    if meta["currency"] != currency or position["currency"] != currency:
        raise ValueError("price currency mismatch; FX conversion unavailable")


def monthly_closes(raw, position, currency, ends, collected):
    result = chart_result(raw)
    validate_listing(result["meta"], position, currency)
    if collected.date() <= ends[-1]:
        raise ValueError("collection predates the completed window")
    last = {}
    previous = None
    for stamp, price in zip(result["timestamp"], result["indicators"]["adjclose"][0]["adjclose"], strict=True):
        day = datetime.fromtimestamp(stamp, ZoneInfo("America/New_York")).date()
        if previous and day <= previous:
            raise ValueError("duplicate or unordered trading date")
        previous = day
        end = day.replace(day=monthrange(day.year, day.month)[1])
        if end in ends:
            if day.weekday() >= 5:
                raise ValueError("unexpected weekend trading date")
            last[end] = (day, price)
    closes = {}
    for end in ends:
        if end not in last:
            raise ValueError(f"missing month ending {end}")
        day, price = last[end]
        if ((end - day).days > 3 or type(price) not in (int, float)
                or not isfinite(price) or price <= 0):
            raise ValueError(f"missing or unusable month-end close at {end}")
        closes[day.isoformat()] = price
    return closes


def path_statistics(weights, series):
    dates = list(next(iter(series.values())))
    if any(list(prices) != dates for prices in series.values()):
        raise ValueError("monthly trading dates differ across funds")
    returns = []
    wealth = peak = 1.0
    drawdown = 0.0
    for start, end in pairwise(dates):
        change = sum(w / 10000 * (series[s][end] / series[s][start] - 1) for s, w in weights.items())
        returns.append(change)
        wealth *= 1 + change
        peak = max(peak, wealth)
        drawdown = max(drawdown, 1 - wealth / peak)
    return dict(status="measured", observation_dates=dates, monthly_returns=returns,
                months=len(returns), annualized_volatility_pct=100 * stdev(returns) * sqrt(12),
                maximum_month_end_drawdown_pct=100 * drawdown)


def history(positions, profile, manifest_path):
    ends = month_ends(date.fromisoformat(profile["as_of"]))
    manifest = json.loads(manifest_path.read_bytes()) if manifest_path else {}
    report = dict(status="insufficient_evidence", policy="monthly-adjusted-close-v1",
                  base_currency=profile["currency"], rebalancing="monthly at saved weights",
                  calendar_month_ends=[str(end) for end in ends], funds={})
    series = {}
    weights = {}
    for row in positions:
        symbol = row["symbol"]
        entry = manifest.get(symbol, {})
        evidence = report["funds"][symbol] = dict(source=entry)
        try:
            if entry.get("error") or not entry:
                raise ValueError(entry.get("error", "no price evidence"))
            raw = cached_response(manifest_path.parent, entry["sha256"])
            collected = datetime.fromisoformat(entry["collected_at_utc"])
            if collected.utcoffset() is None or not entry["url"].startswith("https://query1.finance.yahoo.com/v8/finance/chart/"):
                raise ValueError("missing dated Yahoo chart provenance")
            series[symbol] = monthly_closes(raw, row, profile["currency"], ends, collected.astimezone(UTC))
            weights[symbol] = row["weight_bps"]
            evidence["observation_dates"] = list(series[symbol])
        except (ValueError, TypeError, KeyError, OSError, IndexError, OverflowError) as exc:
            evidence["reason"] = str(exc)
    if positions and len(series) == len(positions):
        try:
            report.update(path_statistics(weights, series))
        except ValueError as exc:
            report["reason"] = str(exc)
    else:
        report["reason"] = "requires one usable, uniquely identified series for every selected position"
    return report
