"""Offline replay of the local December 6 issue #46 pilot after pool updates."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp

from etf_expert.expand import digest, encode, load, read, reference, require


# Pins taken at the December 12 review, including the original executable and
# expected result. The December 6 manifests independently pin the source bytes.
PINS = {
    "replay.py": "cbd4e14d5cab0247754d6d320173bfbf7af743085168d706aabd28763e03fce1",
    "preservation.json": "b33b789908fed88bcb4cfd1b80946c28f09e2e62d45cadace2bd2887d40c04c2",
    "plan.json": "17d257f3ac3ad08d9b566a1794814cb7a3a36a90879f2dd0c3cae9088769fb02",
    "baseline-records.json": "7e8ed6a5835a9e890dd2e69a962a9ebec2b65777f5882d3a2c2e3a46e5b9d710",
    "baseline-source-audit.json": "51d4b8fd4bfdb4b9ac62261df3a1e161b4d80868c7130761804f384fbd9ffd70",
    "collection.json": "7b8a6e123d6be95ac82ccaec5ccd2c48357ad9ab10a04ac476ce7ea206c91b44",
    "manual-review.json": "395334da039ccc35afbd09bfbb5341c31c163872fe1fc5f71f4486829c981ebd",
    "comparison.json": "4fe2c6f36aebee976e1c5998cb26bef4a37f395ba17b5b0198fb903f939157b4",
}


def live_state(pool):
    pointer = pool / "current.json"
    before = digest(pointer.read_bytes())
    current = load(pointer)
    refs = [current["active"]]
    if current["previous"] is not None:
        refs.append(current["previous"])
    for ref in refs:
        require({"snapshot.json", "cohort.json", "reviewed.json", "profile.json"}
                <= ref["hashes"].keys(), "Incomplete pool reference")
        actual = reference(Path(ref["folder"]), ref["hashes"])
        require(actual == ref, f"Changed pool evidence in {ref['folder']}")
    require(before == digest(pointer.read_bytes()), "Pool changed during verification")
    return before


def rebuild(pilot, pool, work):
    for name, expected in PINS.items():
        data = (pilot / name).read_bytes()
        require(digest(data) == expected, f"Changed pilot file: {name}")
        if name != "comparison.json":
            (work / name).write_bytes(data)

    # The first subsequent plan captured the entire former pointer value.
    # Reproduce expand.seal's bytes privately. Change only the path in the
    # scratch manifest, retaining every original hash for replay.py to check.
    value = load(pool / "equity-1208-111341" / "state.json")["current"]
    historical = encode(dict(value=value, sha256=digest(encode(value))))
    manifest = read(work / "preservation.json")
    [entry] = [f for f in manifest["files"] if Path(f["path"]) == pool / "current.json"]
    require(digest(historical) == entry["sha256"], "Historical reference mismatch")
    proof = work / "historical-reference.bin"
    proof.write_bytes(historical)
    entry["path"] = str(proof)
    (work / "preservation.json").write_bytes(encode(manifest))

    for row in read(work / "collection.json")["rows"]:
        raw = (pilot / row["raw_file"]).read_bytes()
        require(len(raw) == row["bytes"] and digest(raw) == row["sha256"],
                f"Changed response: {row['symbol']}")
        (work / row["raw_file"]).write_bytes(raw)

    # Isolated interpreter ignores PYTHONOPTIMIZE so all original assertions run.
    subprocess.run([sys.executable, "-I", "-B", "replay.py"], cwd=work, check=True,
                   stdout=subprocess.DEVNULL)
    result = (work / "comparison.json").read_bytes()
    require(digest(result) == PINS["comparison.json"] and
            result == (pilot / "comparison.json").read_bytes(), "Comparison mismatch")
    return result, digest(historical)


def replay(runs):
    pool = runs / "pool"
    pilot = runs / "alpha-vantage-issue46-20261206-live"
    before = live_state(pool)
    with TemporaryDirectory() as scratch:
        result, historical = rebuild(pilot, pool, Path(scratch))
    after = live_state(pool)
    require(before == after, "Pool changed during replay")
    output = Path(mkdtemp(prefix="issue46-replay-", dir=runs))
    (output / "comparison.json").write_bytes(result)
    (output / "verification.json").write_bytes(encode(dict(
        historical_reference_sha256=historical, comparison_sha256=digest(result),
        current_before_sha256=before, current_after_sha256=after)))
    return output


if __name__ == "__main__":
    print(replay(Path("data/runs").resolve()))
