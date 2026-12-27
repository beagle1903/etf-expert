"""Synthetic brokerage transcriptions only. No images, network, or research pool."""

from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json

import pytest

from etf_expert.portfolio_import import displayed_amount, import_portfolio
from etf_expert.portfolio_diagnostics import diagnose
from test_cli import invoke, write


DAY = "2026-03-02"


def usa():
    rows = [dict(symbol=f"SYNTH_{i}", market="US", value="$123.45", unit_price="$41.15",
                 reported_gain_loss="($3.45)", reported_gain_pct="−2.72%") for i in range(9)]
    return dict(account="US funds", as_of=DAY, currency="USD", number_format="en-US",
                account_total="$1,211.06", invested_total="1,111.06", cash="100.00",
                position_count=9, positions=rows)


def form(*sections):
    return dict(schema_version=1, source="screenshot", sections=list(sections))


def check(tmp_path, section):
    folder, _ = import_portfolio(write(tmp_path / "input.json", form(section)), tmp_path / "result")
    return json.loads((folder / "snapshot.json").read_text())["sections"][0]


def test_nine_positions_rounding_and_diagnose(tmp_path):
    section = usa()
    source = write(tmp_path / "input.json", form(section))
    cli = invoke(tmp_path, "import-portfolio", source, "--output", "first")
    assert "9 rows, subtotal difference 0.01 USD" in cli.stdout
    folder = tmp_path / "first"
    saved = json.loads((folder / "snapshot.json").read_bytes())
    assert saved["input_sha256"] == sha256(source.read_bytes()).hexdigest()
    assert saved["source"] == "screenshot"
    assert datetime.fromisoformat(saved["collected_at_utc"]).utcoffset().total_seconds() == 0
    result, = saved["sections"]
    assert result["transcription"] == section and result["corrections"] == []
    assert result["reconciliation"] == dict(tolerance="0.01", known_positions_value="1111.05",
        subtotal="1111.06", subtotal_source="invested_total", subtotal_difference="0.01", account_difference="0.01")
    rows = result["normalized"]["positions"]
    assert len(rows) == 9 and rows[0]["unit_price"] == "41.15" and rows[0]["value"] == "123.45"
    assert rows[0]["quantity"] is rows[0]["quantity_basis_date"] is None
    assert rows[0]["reported_gain_pct"] == "-2.72" and rows[0]["reported_gain_loss"] == "-3.45"
    assert "cost_basis" not in rows[0] and "return_period" not in rows[0]
    invoke(tmp_path, "diagnose", folder / result["diagnostic_input"], "--as-of", DAY, "--output", "review")
    account = json.loads((tmp_path / "review/diagnostics.json").read_bytes())["snapshot"]
    assert len(account["positions"]) == 9 and account["positions"][0]["quantity"] is None
    assert account["unreconciled"] == "0.01" and account["gaps"]  # #103 still requires exact reconciliation.
    assert account["positions"][0]["reported_gain_loss"] == "-3.45"


def test_localized_sections_and_undated_account(tmp_path):
    tr = dict(account="Yatırım", currency="TRY", number_format="tr-TR", account_total="₺1.234,56",
              cash="0,00", reported_gain_loss="+₺10,50", reported_gain_pct="%+0,86",
              positions=[dict(market="TR", symbol="SYNTH", value="1.234,56 ₺", unit_price="100,45")])
    usd = usa()
    del usd["positions"][3]
    path = write(tmp_path / "input.json", form(usd, tr))
    cli = invoke(tmp_path, "import-portfolio", path, "--output", "result", status=1)
    assert "position_count" in cli.stdout and "positions differ" in cli.stdout
    folder = tmp_path / "result"
    first, second = json.loads((folder / "snapshot.json").read_bytes())["sections"]
    assert first["reconciliation"]["subtotal_difference"] == "123.46"
    assert len(first["normalized"]["positions"]) == 8 and first["diagnostic_input"] is None
    assert not (folder / "account-1.json").exists()
    assert second["reconciliation"]["subtotal_source"] == "account_total less cash"
    assert second["normalized"]["reported_gain_loss"] == "10.50"
    assert second["normalized"]["reported_gain_pct"] == "0.86"
    assert second["normalized"]["positions"][0]["unit_price"] == "100.45"
    account = diagnose(folder / "account-2.json", DAY, tmp_path / "history")["snapshot"]
    assert account["account"] == "Yatırım" and account["currency"] == "TRY"
    assert account["account_total"] == Decimal("1234.56") and account["cash"] == 0
    assert account["as_of"] is None and "unknown snapshot date" in account["gaps"]


@pytest.mark.parametrize("changes,error", [
    (dict(cropped=True), "cropped"),
    (dict(symbol="SYNTH_1"), "duplicate symbol"),
    (dict(symbol="synth_1", venue="P"), "duplicate symbol"),
    (dict(symbol="ABC/DEF"), "ambiguous symbol"),
    (dict(symbol=None), "missing or ambiguous symbol"),
    (dict(ambiguous_fields=["symbol"]), "ambiguous symbol"),
    (dict(ambiguous_fields=["venue"]), "ambiguous venue"),
    (dict(venue="P/Q"), "ambiguous venue"),
    (dict(market=None), "missing listing market"),
    (dict(currency="TRY", value="123,45 ₺"), "currency mismatch"),
    (dict(currency="TRY", value="123.45"), "currency mismatch"),
    (dict(currency=None), "currency mismatch"),
    (dict(value=None), "missing position value"),
    (dict(value="123,45"), "invalid grouping"),
    (dict(quantity="-3"), "quantity"),
    (dict(quantity_basis_date="2026-02-30"), "quantity_basis_date"),
    (dict(unit_price="₺41.15"), "currency"),
    (dict(quantity="$3"), "unit"),
    (dict(reported_gain_pct="1.23$"), "unit"),
])
def test_position_corrections_withhold_account_even_if_values_balance(tmp_path, changes, error):
    section = usa()
    section["positions"][0].update(changes)
    result = check(tmp_path, section)
    assert error in str(result["corrections"])
    assert result["transcription"] == section and len(result["normalized"]["positions"]) == 9
    assert result["diagnostic_input"] is None and not (tmp_path / "result/account-1.json").exists()
    if "currency" in changes or "value" in changes:
        assert result["reconciliation"]["known_positions_value"] == "987.60"


@pytest.mark.parametrize("changes,error", [
    (dict(account_total="1,211.08"), "inconsistent reported totals"),
    (dict(invested_total="1111.03"), "positions differ"),
    (dict(cash=None, invested_total="1111.04", account_total="1111.03"), "positions exceed"),
    (dict(currency=None), "invalid currency"),
    (dict(positions=[], invested_total="0.01", account_total="100.01", position_count=0), "no visible"),
    (dict(invested_total=None, cash=None), "missing invested_total"),
    (dict(cropped=True), "cropped"),
    (dict(account_total=None), "missing or nonpositive"),
    (dict(account=None), "account name"),
    (dict(as_of="2999-01-01"), "future"),
    (dict(ambiguous_fields=["as_of"]), "ambiguous as_of"),
    (dict(ambiguous_fields=["cash"]), "ambiguous cash"),
    (dict(position_count=10), "position_count"),
])
def test_section_corrections(tmp_path, changes, error):
    result = check(tmp_path, usa() | changes)
    assert error in str(result["corrections"]) and result["diagnostic_input"] is None


@pytest.mark.parametrize("currency,blocked", [("USD", False), ("TRY", False), ("JPY", True)])
def test_negative_cent_difference_and_exact_other_currencies(tmp_path, currency, blocked):
    section = dict(account="Synthetic", currency=currency, number_format="en-US",
                   account_total="1.00", cash="0.00",
                   positions=[dict(symbol="SYNTH", market="US", value="1.01")])
    result = check(tmp_path, section)
    assert result["reconciliation"]["subtotal_difference"] == "-0.01"
    assert bool(result["corrections"]) == blocked


def test_manual_schema_repeated_imports_are_private_and_append_only(tmp_path):
    row = dict(symbol="SYNTH_A", market="US", value=1.25, quantity="0.0000000001",
               classification=dict(asset_class="equity", source="Synthetic", as_of=DAY))
    data = dict(schema_version=1, account="Manual", currency="USD", as_of=DAY,
                account_total=2, invested_total="1.25", positions=[row])
    path = write(tmp_path / "input.json", data)
    invoke(tmp_path, "import-portfolio", path)
    history = tmp_path / "data/runs/portfolios"
    first, = history.iterdir()
    original = (first / "snapshot.json").read_bytes()
    assert json.loads(original)["source"] == "manual"
    account = diagnose(first / "account-1.json", DAY, tmp_path / "history")["snapshot"]
    assert account["cash"] is None and account["positions"][0]["asset_class"] == "equity"
    assert account["positions"][0]["quantity"] == Decimal("0.0000000001")
    write(path, form(usa()))
    invoke(tmp_path, "import-portfolio", path)
    assert len(list(history.iterdir())) == 2
    invoke(tmp_path, "import-portfolio", path, "--output", first, status=2)
    assert (first / "snapshot.json").read_bytes() == original
    assert not (tmp_path / "data/runs/pool").exists()


@pytest.mark.parametrize("token,locale,expected", [
    ("1.234", "en-US", "1.234"), ("1.234", "tr-TR", "1234"),
    ("$1.234,56", "tr-TR", "1234.56"), ("$-1,234.56", "en-US", "-1234.56"),
    ("1,234.56", "tr-TR", None), ("1,2,3", "en-US", None), ("12.34.56", "tr-TR", None),
    ("--1", "tr-TR", None), ("$1$", "en-US", None), (True, "en-US", None),
])
def test_locales_are_explicit(token, locale, expected):
    if expected is None:
        with pytest.raises(ValueError):
            displayed_amount(token, "reported_gain_loss", locale, "USD")
    else:
        assert displayed_amount(token, "reported_gain_loss", locale, "USD") == Decimal(expected)


@pytest.mark.parametrize("data", [
    form(), form(usa() | dict(number_format=None)), form(usa() | dict(positions=None)),
    form(usa() | dict(ambiguous_fields=["amount"])), form(usa() | dict(cropped="false")),
    form(usa()) | dict(image="private.png"), form(usa()) | dict(source="ocr"),
    form(usa()) | dict(schema_version=True), form(usa() | dict(extra=42)), usa() | dict(schema_version=1),
])
def test_invalid_input_creates_no_run(tmp_path, data):
    with pytest.raises(ValueError):
        import_portfolio(write(tmp_path / "input.json", data), tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_duplicate_json_keys_rejected(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('{"schema_version":1,"cash":0,"cash":1}')
    with pytest.raises(ValueError, match="Duplicate JSON field"):
        import_portfolio(path, tmp_path / "out")
