"""Synthetic USD accounts, dated FX quotes and installed-command replay. No network."""

from datetime import date
from decimal import Decimal
from io import BytesIO
import json

import pytest

from etf_expert import usd_try
from etf_expert.cli import main
from test_cli import invoke, write
from test_performance import START, MID, END, STAMP, account, args, cash, example, report


def fx(**rates):
    return dict(source=usd_try.SOURCE, fixing=usd_try.FIXING, quote="TRY per USD",
                observations={d: dict(rate=r, error=None, collected_at_utc=STAMP,
                                      url=usd_try.archive_url(date.fromisoformat(d))) for d, r in rates.items()})


def broker(**changes):
    row = dict(date=MID, amount_usd="500", type="deposit", rate="32.5")
    return dict(account="US funds", quote="TRY per USD", source="Synthetic fills",
                collected_at_utc=STAMP, conversions={"deposit": row | changes})


def replay(root, data):
    command = args(root, data)
    for name in ("fx", "broker_fx"):
        if name in data:
            command.extend(["--" + name.replace("_", "-"), write(root / (name + ".json"), data[name])])
    saved = invoke(root, *command).stdout
    for path in root.glob("*.json"):
        path.unlink()
    assert invoke(root, "performance", "replay", root / "run").stdout == saved
    return json.loads(saved)


@pytest.mark.parametrize("value,rate,investment,currency,interaction,total", [
    (900, 36, 0, 20, 0, 20),    # flat investments
    (1000, 30, 10, 0, 0, 10),   # flat FX
    (1000, 36, 10, 20, 2, 32),  # both rise
    (800, 36, -10, 20, -2, 8),
])
def test_factor_reconciliation_and_replay(tmp_path, value, rate, investment, currency, interaction, total):
    data = example(closing=account(END, value=value))
    data["fx"] = fx(**{START: 30, END: rate})
    result = replay(tmp_path, data)
    assert Decimal(result["returns"]["time_weighted_pct"]) == investment
    nominal = result["nominal_try"]
    assert nominal["opening"] == "30000" and Decimal(nominal["closing"]) == (100 + value) * rate
    assert Decimal(nominal["returns"]["time_weighted_pct"]) == total
    assert Decimal(nominal["returns"]["money_weighted_pct"]) == total
    a = nominal["attribution"]
    assert Decimal(a["investment_pp"]) == investment
    assert Decimal(a["currency_pp"]) == currency
    assert Decimal(a["interaction_pp"]) == interaction
    assert Decimal(a["residual_pp"]) == Decimal(a["residual_try"]) == 0


def test_dated_deposit_and_final_withdrawal_keep_broker_cost_separate(tmp_path):
    # USD earns 10% twice, as does FX. Day two starts with 1600 USD.
    data = example(cash("deposit", 500), cash("withdrawal", 100, END),
                   valuations={MID: 1600}, closing=account(END, cash=500, value=1160))
    data.update(fx=fx(**{START: "30", MID: "33", END: "36.3"}), broker_fx=broker())
    r = replay(tmp_path, data)
    assert r["net_contributions"] == "400" and r["investment_gain"] == "260"
    nominal = r["nominal_try"]
    deposit, withdrawal = nominal["external_flows"]
    assert deposit["reference_try"] == "16500" and deposit["broker_try"] == "16250.0"
    assert withdrawal["broker_try"] is None and Decimal(withdrawal["reference_try"]) == -3630
    assert Decimal(nominal["net_contributions"]) == 12870
    assert Decimal(nominal["gain"]) == 17388
    assert Decimal(nominal["conversion_effect"]) == 250
    assert Decimal(nominal["adjusted_gain"]) == 17638
    assert Decimal(nominal["adjusted_net_contributions"]) == 12620
    assert Decimal(nominal["returns"]["time_weighted_pct"]) == Decimal("46.41")
    assert Decimal(nominal["returns"]["money_weighted_pct"]) == Decimal("46.41")
    a = nominal["attribution"]
    assert Decimal(a["investment_pp"]) == Decimal(a["currency_pp"]) == 21
    assert Decimal(a["interaction_pp"]) == Decimal("4.41")
    assert Decimal(a["investment_try"]) == Decimal(a["currency_try"]) == 8280
    assert Decimal(a["interaction_try"]) == 828 and Decimal(a["residual_try"]) == 0
    assert [p["end"] for p in a["subperiods"]] == [MID, END]
    md = (tmp_path / "run/performance.md").read_text(encoding="utf-8")
    assert "purchasing power" in md and "observed at 32.5" in md and "Interaction" in md
    evidence = json.loads((tmp_path / "run/evidence.json").read_bytes())
    assert evidence["history"] == data["history"]
    evidence["fx"]["observations"][END]["rate"] = "37"
    write(tmp_path / "run/evidence.json", evidence)
    assert "does not replay" in invoke(tmp_path, "performance", "replay", tmp_path / "run", status=2).stderr


def test_missing_flow_rate_keeps_usd_and_partial_values(tmp_path):
    data = example(cash("deposit", 500), valuations={MID: 1500}, closing=account(END, cash=600))
    data.update(fx=fx(**{START: 30, END: 34, "2025-06-30": 29}), broker_fx=broker())
    r = replay(tmp_path, data)
    assert r["investment_gain"] == "0" and r["returns"]["time_weighted_pct"] == "0"
    nominal = r["nominal_try"]
    assert nominal["unused_dates"] == ["2025-06-30"]
    assert MID in str(nominal["gaps"]) and nominal["closing"] == "51000"
    assert nominal["external_flows"][0]["broker_try"] == "16250.0"
    assert nominal["gain"] is nominal["returns"] is nominal["attribution"] is None


def test_offsetting_flows_preserve_both_receipts_without_a_false_return_boundary():
    data = example(cash("deposit", 500), cash("withdrawal", 500))
    data.update(fx=fx(**{START: 30, MID: 32, END: 30}), broker_fx=broker())
    data["broker_fx"]["conversions"]["withdrawal"] = dict(date=MID, type="withdrawal", amount_usd=500, rate=31)
    nominal = report(data)["nominal_try"]
    assert len(nominal["external_flows"]) == 2
    assert nominal["returns"]["time_weighted_pct"] == "0" and nominal["gain"] == "0"
    assert Decimal(nominal["adjusted_gain"]) == -750
    assert len(nominal["attribution"]["subperiods"]) == 1


def test_unknown_transfer_timing_keeps_gain_only():
    data = example(cash("deposit", 500), closing=account(END, cash=600), flow_timing=None)
    data["fx"] = fx(**{START: 30, MID: 32, END: 34})
    nominal = report(data)["nominal_try"]
    assert nominal["gain"] == "5000"
    assert "timing" in nominal["returns_gap"]
    assert nominal["returns"] is nominal["attribution"] is None


def test_missing_valuation_incomplete_activity_and_bad_conversion():
    data = example(cash("deposit", 500), closing=account(END, cash=600))
    data.update(fx=fx(**{START: 30, MID: 33, END: 36}), broker_fx=broker(date=END))
    nominal = report(data)["nominal_try"]
    assert "Unmatched" in nominal["broker_gap"] and "adjusted_gain" not in nominal
    assert nominal["returns"]["money_weighted_pct"] and nominal["attribution"] is None
    assert MID in nominal["returns"]["time_weighted_gap"]
    data["history"]["complete"] = False
    nominal = report(data)["nominal_try"]
    assert nominal["gaps"] and nominal["gain"] is nominal["returns"] is None


@pytest.mark.parametrize("change", [
    dict(rate=0), dict(rate=None), dict(rate="-5"), dict(error="HTTP 404"),
    dict(url="wrong"), dict(collected_at_utc="2025-07-03T12:29:59Z"),
])
def test_unusable_closing_reference_keeps_usd(change):
    data = example()
    data["fx"] = fx(**{START: 30, END: 35})
    data["fx"]["observations"][END].update(change)
    r = report(data)
    assert r["returns"]["money_weighted_pct"] == "0"
    assert END in str(r["nominal_try"]["gaps"]) and r["nominal_try"]["closing"] is None


def test_wrong_direction_and_non_usd_account():
    data = example()
    data["fx"] = dict(fx(**{START: 30, END: 35}), quote="USD per TRY")
    assert "TRY per USD" in str(report(data)["nominal_try"]["gaps"])
    for key in ("opening", "history", "closing"):
        data[key]["currency"] = "EUR"
    r = report(data)
    assert r["currency"] == "EUR" and "USD account" in str(r["nominal_try"]["gaps"])


def test_collector_freezes_failed_dates_and_checks_bulletin(tmp_path, monkeypatch):
    xml = b'''<Tarih_Date Tarih="01.07.2025"><Currency Kod="USD" CurrencyCode="USD">
        <Unit>1</Unit><ForexBuying>39.1234</ForexBuying><ForexSelling>40</ForexSelling>
        </Currency></Tarih_Date>'''

    def fetch(url, timeout):
        if url.endswith("/03072025.xml"):
            raise OSError("no response")
        return BytesIO(xml)

    monkeypatch.setattr(usd_try, "urlopen", fetch)
    output = tmp_path / "rates.json"
    command = ["performance", "collect-fx", START, MID, END, "--output", str(output)]
    main(command)
    data = json.loads(output.read_bytes())
    rows = data["observations"]
    assert rows[START]["rate"] == "39.1234" and rows[START]["collected_at_utc"]
    assert "mismatch" in rows[MID]["error"] and rows[MID]["rate"] is None
    assert "no response" in rows[END]["error"] and rows[END]["rate"] is None
    with pytest.raises(SystemExit):
        main(command)
    result = replay(tmp_path, dict(example(), fx=data))
    assert "no response" in str(result["nominal_try"]["gaps"])
    assert result["investment_gain"] == "0"
    for broken in (xml.replace(b">1<", b">100<"), xml.replace(b"ForexBuying", b"BanknoteBuying")):
        with pytest.raises(ValueError):
            usd_try.parse_rate(broken, date.fromisoformat(START))
