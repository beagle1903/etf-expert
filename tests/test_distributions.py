"""Synthetic issuer tables and local statements only."""

from datetime import UTC, datetime
import shutil

import pytest

from etf_expert import distribution_sources as issuer
from etf_expert import distributions
from etf_expert.cli import main
from test_cli import invoke, write
from test_performance import account, args, cash, example, trade


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2025, 7, 4, 14, tzinfo=UTC).astimezone(tz)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(issuer, "datetime", Clock)
    monkeypatch.setattr(distributions, "datetime", Clock)
    monkeypatch.setattr(issuer, "fetch", lambda url: pytest.fail("unexpected network request"))


def row(dollars, declared, ex, pay, roc="--"):
    return "<tr>" + "".join(f"<td>{cell}</td>" for cell in (dollars, declared, ex, ex, pay, roc)) + "</tr>"


FIRST = row("$0.20", "06/10/2025", "06/11/2025", "06/12/2025")
SECOND = row("$0.40", "06/17/2025", "06/18/2025", "06/19/2025", "40.20%")
SPECIAL = row("$8.00", "06/24/2025", "06/25/2025", "06/26/2025")
DUE = row("$0.30", "07/01/2025", "07/02/2025", "07/07/2025")


def page(*rows):
    return ("""<div class="fund-label">Ticker:</div><div class="fund-value">YMAX</div>
<div class="fund-label">Primary Exchange:</div><div class="fund-value">NYSE Arca</div>
<div class="fund-label">CUSIP:</div><div class="fund-value">88636J659</div>
<table class="distributions-table"><thead><tr><th>DISTRIBUTION PER SHARE</th><th>DECLARED DATE</th>
<th>EX DATE</th><th>RECORD DATE</th><th>PAYABLE DATE</th><th>ROC</th></tr></thead><tbody>"""
            + "".join(rows) + "</tbody></table>").encode()


def read(folder):
    return distributions.load(folder / "distributions.json")


def collect(monkeypatch, folder, *rows, previous=None):
    monkeypatch.setattr(issuer, "fetch", lambda url: page(*rows))
    extra = ["--previous", str(previous)] if previous else []
    main(["distributions", "collect", "--symbols", "ymax:P", "--output", str(folder), *extra])
    return read(folder)


def evidence(*rows, **extra):
    return dict(as_of="2025-07-03", collected_at_utc="2025-07-04T02:00:00Z", source="Synthetic statement",
                rows=[dict(symbol="YMAX", venue="P", ex_date=day, **fields) for day, fields in rows], **extra)


def eligibility(*rows):
    return evidence(*rows, account="US funds", currency="USD")


def test_watchlist_failed_requests_and_wrong_venue(tmp_path, monkeypatch):
    attempted = []

    def fetch(url):
        attempted.append(url)
        if url.endswith("/ymag/"):
            raise OSError("missing source")
        return page(FIRST, DUE)

    monkeypatch.setattr(issuer, "fetch", fetch)
    path = tmp_path / "watchlist.txt"
    path.write_text("YMAG IVV\nymax:P")
    run = tmp_path / "run"
    main(["distributions", "collect", "--watchlist", str(path), "--output", str(run)])
    result = read(run)
    assert result["coverage"] == dict(announcements=2, attempted=2, covered=1, failed=1, invalid=0,
                                       partial=0, requested=3, unsupported=1)
    assert result["sources"]["IVV"]["url"] is None
    assert "missing source" in result["sources"]["YMAG"]["error"]
    assert result["sources"]["YMAG"]["collected_at_utc"]
    assert result["summaries"]["YMAG"]["historical_per_share"] is None
    assert result["upcoming"][0]["estimated_gross"] is None
    assert result["brokerage"] is None
    path.unlink()
    invoke(tmp_path, "distributions", "replay", run)
    other = tmp_path / "wrong"
    main(["distributions", "collect", "--symbols", "YMAX:Q", "--output", str(other)])
    assert read(other)["coverage"]["unsupported"] == 1
    assert len(attempted) == 2


def test_corrected_amount_and_missing_row_replay_without_prior(tmp_path, monkeypatch):
    before, after = tmp_path / "before", tmp_path / "after"
    collect(monkeypatch, before, FIRST, SECOND, DUE)
    corrected = SECOND.replace("0.40", "0.45").replace("06/19", "06/20").replace("40.20%", "50.00%")
    result = collect(monkeypatch, after, FIRST, corrected, previous=before)
    changes = result["sources"]["YMAX"]["revisions"]
    assert [c["status"] for c in changes] == ["changed", "missing from current observations"]
    assert changes[0]["prior"]["amount_per_share"] == "0.40"
    assert changes[0]["current"]["amount_per_share"] == "0.45"
    assert changes[0]["current"]["payment_date"] == "2025-06-20"
    assert changes[0]["prior_sha256"] == read(before)["sources"]["YMAX"]["sha256"]
    assert result["summaries"]["YMAX"]["historical_per_share"] == "0.65"
    assert not result["upcoming"]
    shutil.rmtree(before)
    main(["distributions", "replay", str(after)])
    with pytest.raises(SystemExit):
        main(["distributions", "collect", "--symbols", "YMAX", "--output", str(after)])
    (after / "YMAX.html").write_bytes(page(FIRST))
    assert "response changed" in invoke(tmp_path, "distributions", "replay", after, status=2).stderr


def test_eligible_shares_special_and_actual_reinvested_credit_stay_separate(tmp_path, monkeypatch):
    base, local = tmp_path / "base", tmp_path / "local"
    result = collect(monkeypatch, base, DUE, SPECIAL, SECOND, FIRST)
    assert result["summaries"]["YMAX"]["modeled_next"]["per_share"] is None
    reviewed = evidence(("2025-06-11", dict(type="regular", amount_per_share="0.20")),
                        ("2025-06-18", dict(type="regular", amount_per_share="0.40")),
                        ("2025-06-25", dict(type="special", amount_per_share="8.00")))
    holdings = eligibility(("2025-06-11", dict(quantity="10", verified=True)),
                           ("2025-06-18", dict(quantity="12.5", verified=True)),
                           ("2025-06-25", dict(quantity="12.5", verified=False)),
                           ("2025-07-02", dict(quantity="5", verified=True)))
    statement = example(cash("distribution", 100), trade(fees=1), closing=account("2025-07-03", 99, 1000, 10))
    main(args(tmp_path, statement))
    main(["distributions", "report", str(base), "--output", str(local),
          "--performance", str(tmp_path / "run"), "--review", str(write(tmp_path / "types.json", reviewed)),
          "--eligibility", str(write(tmp_path / "shares.json", holdings))])
    result = read(local)
    assert [r["estimated_gross"] for r in result["historical"]] == ["2.00", "5.000", None]
    assert result["historical"][-1]["quantity_gap"] == "unverified"
    assert [r["estimated_roc"] for r in result["historical"]] == [None, "40.20%", None]
    assert result["upcoming"][0]["estimated_gross"] == "1.50"
    summary = result["summaries"]["YMAX"]
    assert summary["historical_per_share"] == "8.60"
    assert summary["estimated_gross_subtotal"] == "7.000"
    assert summary["modeled_next"]["per_share"] == "0.30"
    assert summary["modeled_next"]["basis_ex_dates"] == ["2025-06-11", "2025-06-18"]
    assert result["brokerage"]["confirmed_total"] == "100"
    assert len(result["brokerage"]["reported_credits"]) == 1
    assert read(base)["eligibility"] is None
    shutil.rmtree(base)
    shutil.rmtree(tmp_path / "run")
    invoke(tmp_path, "distributions", "replay", local)
    (local / "distributions.md").write_text("changed")
    assert "does not replay" in invoke(tmp_path, "distributions", "replay", local, status=2).stderr


def test_unreconciled_receipts_are_unknown_and_wrong_account_rejected(tmp_path, monkeypatch):
    base = tmp_path / "base"
    collect(monkeypatch, base, DUE)
    main(args(tmp_path, example(cash("distribution", 100))))
    command = ["distributions", "report", str(base), "--performance", str(tmp_path / "run")]
    main([*command, "--output", str(tmp_path / "missing")])
    broker = read(tmp_path / "missing")["brokerage"]
    assert broker["confirmed_total"] is None and broker["gaps"]
    path = write(tmp_path / "shares.json", eligibility() | dict(account="Other"))
    with pytest.raises(SystemExit):
        main([*command, "--eligibility", str(path), "--output", str(tmp_path / "wrong")])
    (tmp_path / "run" / "performance.json").write_text("{}")
    with pytest.raises(SystemExit):
        main([*command, "--output", str(tmp_path / "changed")])


@pytest.mark.parametrize("flag,data", [
    ("--eligibility", eligibility(("2025-07-02", dict(quantity=1, verified="yes")))),
    ("--eligibility", eligibility(("2025-07-02", dict(quantity=1, verified=True))) | dict(as_of="2025-07-01")),
    ("--eligibility", eligibility(("2025-07-02", dict(quantity=1, verified=True))) |
     dict(as_of="2025-07-02", collected_at_utc="2025-07-02T01:00:00Z")),
    ("--eligibility", eligibility(("2025-07-02", dict(quantity=1, verified=True))) | dict(currency="EUR")),
    ("--eligibility", eligibility(("2025-07-02", dict(quantity=1, verified=True)),
                                  ("2025-07-02", dict(quantity=2, verified=True)))),
    ("--review", evidence(("2025-07-02", dict(type="regular", amount_per_share="0.01")))),
    ("--review", evidence(("2025-07-01", dict(type="special", amount_per_share="0.30")))),
    ("--review", evidence() | dict(collected_at_utc="2025-07-04T14:01:00Z")),
])
def test_invalid_or_stale_inputs_rejected(tmp_path, monkeypatch, flag, data):
    base = tmp_path / "base"
    collect(monkeypatch, base, DUE)
    with pytest.raises(SystemExit):
        main(["distributions", "report", str(base), flag, str(write(tmp_path / "input.json", data)),
              "--output", str(tmp_path / "new")])
    assert not (tmp_path / "new").exists()


def test_bad_rows_and_conflicting_totals_do_not_pass(tmp_path, monkeypatch):
    future = row("$0.40", "07/06/2025", "07/07/2025", "07/08/2025")
    result = collect(monkeypatch, tmp_path / "run", FIRST, FIRST.replace("$0.20", "$0.50"),
                     SECOND.replace("$0.40", ""), DUE, future)
    assert result["coverage"]["partial"] == 1
    assert len(result["sources"]["YMAX"]["excluded"]) == 3
    assert not result["historical"] and len(result["upcoming"]) == 1


def test_due_today_verified_zero_and_missing_shares(tmp_path, monkeypatch):
    base, local = tmp_path / "base", tmp_path / "local"
    collect(monkeypatch, base, FIRST, SECOND, DUE.replace("07/07", "07/04"))
    holdings = eligibility(("2025-06-11", dict(quantity="0", verified=True)),
                           ("2025-06-18", dict(quantity=None, verified=True)))
    main(["distributions", "report", str(base), "--output", str(local),
          "--eligibility", str(write(tmp_path / "shares.json", holdings))])
    result = read(local)
    assert result["upcoming"][0]["payment_date"] == "2025-07-04"
    assert result["upcoming"][0]["quantity_gap"] == "missing"
    assert [r["estimated_gross"] for r in result["historical"]] == ["0.00", None]
    assert result["summaries"]["YMAX"]["verified_past_quantities"] == 1


@pytest.mark.parametrize("bad", [page(FIRST).replace(b"88636J659", b"88636J642"),
                                 page(FIRST).replace(b"RECORD DATE", b"TAX DATE"), b"unavailable", page()])
def test_identity_and_layout_fail_closed(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(issuer, "fetch", lambda url: bad)
    main(["distributions", "collect", "--symbols", "YMAX", "--output", str(tmp_path / "run")])
    result = read(tmp_path / "run")
    assert result["coverage"]["invalid"] == 1 and not result["historical"]
    assert result["sources"]["YMAX"]["error"]
