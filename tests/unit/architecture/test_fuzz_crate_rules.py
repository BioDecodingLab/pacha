"""Tests that the fuzz crate's cargo-deny rules keep every rule of the Rust loops.

The fuzz crate builds the loops into each target, so a crate that the loops gain enters the
fuzz crate's graph too. rust/fuzz/deny.toml therefore repeats rust/deny.toml, the bans of
database crates included (D-1046), and adds the two rules that only the fuzz crate needs.
"""

import tomllib
from pathlib import Path
from typing import Any

RUST = Path(__file__).resolve().parents[3] / "rust"


def _rules(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _without_the_fuzz_additions(rules: dict[str, Any]) -> dict[str, Any]:
    licences = [name for name in rules["licenses"]["allow"] if name != "NCSA"]
    bans = {key: value for key, value in rules["bans"].items() if key != "allow-wildcard-paths"}
    return rules | {"licenses": rules["licenses"] | {"allow": licences}, "bans": bans}


def test_the_fuzz_rules_equal_the_loops_rules_once_ncsa_and_wildcard_paths_leave() -> None:
    loops = _rules(RUST / "deny.toml")
    fuzz = _rules(RUST / "fuzz" / "deny.toml")

    remaining = _without_the_fuzz_additions(fuzz)

    assert remaining == loops


def test_the_fuzz_crate_admits_libfuzzers_licence_and_the_loops_by_their_path() -> None:
    fuzz = _rules(RUST / "fuzz" / "deny.toml")

    additions = (fuzz["licenses"]["allow"].count("NCSA"), fuzz["bans"]["allow-wildcard-paths"])

    assert additions == (1, True)
