"""Synthetic local files only. No provider access or private run required."""
import pytest

from etf_expert import expand, replay_alpha_vantage as av


@pytest.fixture
def run(tmp_path, monkeypatch):
    pilot = tmp_path / "alpha-vantage-issue46-20261206-live"
    pilot.mkdir()
    pool = tmp_path / "pool"
    batch = pool / "equity-1208-111341"
    batch.mkdir(parents=True)
    names = ["snapshot.json", "cohort.json", "reviewed.json", "profile.json"]
    for name in names:
        (pool / name).write_bytes(b"{}")
    active = expand.reference(pool, names)
    pointer = pool / "current.json"
    old = dict(active=active, previous=None, revision="old")
    expand.seal(pointer, old)
    saved = dict(path=str(pointer), sha256=av.digest(pointer.read_bytes()))
    expand.seal(batch / "state.json", dict(current=old))
    expand.seal(pointer, dict(old, revision="new"))
    expand.save(pilot / "preservation.json", dict(files=[saved]))
    (pilot / "sample.raw").write_bytes(b"abc")
    row = dict(symbol="SYN", raw_file="sample.raw", bytes=3, sha256=av.digest(b"abc"))
    expand.save(pilot / "collection.json", dict(rows=[row]))
    (pilot / "comparison.json").write_bytes(b"abc")
    (pilot / "replay.py").write_text("""
from pathlib import Path
import json, hashlib
entry, = json.loads(Path('preservation.json').read_bytes())['files']
assert hashlib.sha256(Path(entry['path']).read_bytes()).hexdigest() == entry['sha256']
assert not Path('comparison.json').exists()
Path('comparison.json').write_bytes(Path('sample.raw').read_bytes() if __debug__ else b'')
""")
    monkeypatch.setenv("PYTHONOPTIMIZE", "1")
    monkeypatch.setattr(av, "PINS", {p.name: av.digest(p.read_bytes())
                                     for p in pilot.iterdir() if p.suffix != ".raw"})
    return tmp_path, pilot, pool, batch


def test_replay_after_publication(run):
    runs, pilot, pool, _ = run
    original = {p: p.read_bytes() for p in runs.rglob("*") if p.is_file()}
    a, b = av.replay(runs), av.replay(runs)
    assert a != b
    for file in ("comparison.json", "verification.json"):
        assert (a / file).read_bytes() == (b / file).read_bytes()
    assert (a / "comparison.json").read_bytes() == original[pilot / "comparison.json"]
    proof = av.read(a / "verification.json")
    current = av.digest(original[pool / "current.json"])
    assert proof["current_before_sha256"] == proof["current_after_sha256"] == current
    assert proof["historical_reference_sha256"] != current
    assert all(path.read_bytes() == data for path, data in original.items())


@pytest.mark.parametrize("file", ["sample.raw", "replay.py", "preservation.json", "comparison.json"])
def test_changed_pilot(run, file):
    runs, pilot, _, _ = run
    (pilot / file).write_bytes(b"xyz")
    with pytest.raises(ValueError, match="Changed"):
        av.replay(runs)
    assert not list(runs.glob("issue46-replay-*"))


def test_other_sealed_history(run):
    runs, _, pool, batch = run
    expand.seal(batch / "state.json", dict(current=av.load(pool / "current.json")))
    with pytest.raises(ValueError, match="Historical reference mismatch"):
        av.replay(runs)


def test_live_evidence_and_concurrent_publication(run, monkeypatch):
    runs, _, pool, _ = run
    rebuild = av.rebuild

    def publish_during_replay(*args):
        result = rebuild(*args)
        pointer = pool / "current.json"
        expand.seal(pointer, dict(av.load(pointer), revision="later"))
        return result

    monkeypatch.setattr(av, "rebuild", publish_during_replay)
    with pytest.raises(ValueError, match="Pool changed during replay"):
        av.replay(runs)
    assert not list(runs.glob("issue46-replay-*"))
    (pool / "snapshot.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed pool evidence"):
        av.replay(runs)
