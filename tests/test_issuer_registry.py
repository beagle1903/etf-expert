from io import BytesIO
from urllib.error import HTTPError

import pytest

from etf_expert import check_issuers, issuer_registry as registry


def inputs():
    candidate = dict(aliases=["A", "alias"], isin="example", manifest_symbol="A",
                     alternates=[dict(source="issuer page", url="https://example.org/alt")])
    return (dict(source="fixture", requests=["alias", "unknown", "A", "none"],
                 candidates=[candidate, dict(candidate, aliases=["A"]),
                             dict(aliases=["none"], manifest_symbol="B", isin="other")]),
            [dict(symbol="A", kind="factsheet", url="https://example.org/pdf")])


def test_failures_and_cache(tmp_path, monkeypatch):
    def fail(request, timeout):
        raise HTTPError(request.full_url, 404, "missing", {}, BytesIO(b"error"))

    monkeypatch.setattr(check_issuers, "urlopen", fail)
    folder = tmp_path / "live"
    rows = registry.run(*inputs(), folder)["rows"]
    assert [r["mapping"] for r in rows] == ["candidate", "missing", "ambiguous", "no_route"]
    assert [len(r["attempts"]) for r in rows] == [2, 0, 0, 0]
    first, second = rows[0]["attempts"]
    assert first["status"] == second["status"] == 404
    assert second["final_url"].endswith("/alt")
    assert registry.audit(folder)["rows"][0]["attempts"][0]["cache"] == "verified"
    (folder / first["raw_file"]).write_bytes(b"changed")
    (folder / second["raw_file"]).unlink()
    a, b = registry.audit(folder)["rows"][0]["attempts"]
    assert a["cache"] == "hash mismatch"
    assert b["cache"] != "verified"
    with pytest.raises(FileExistsError):
        registry.run(*inputs(), folder)


def test_alternate_success_is_unreviewed(monkeypatch, tmp_path):
    def fetch(source, folder, route):
        return dict(source, error="failed" if route == 0 else None)

    monkeypatch.setattr(registry, "collect", fetch)
    row = registry.run(*inputs(), tmp_path / "run")["rows"][0]
    assert [a["error"] for a in row["attempts"]] == ["failed", None]
    assert row["identity"] == "unreviewed" and row["reviewed_fields"] == []


@pytest.mark.parametrize("requests", [[], ["A"] * 21, [" "], "A"])
def test_explicit_bound(requests):
    config, manifest = inputs()
    with pytest.raises(ValueError):
        registry.plan(dict(config, requests=requests), manifest)
