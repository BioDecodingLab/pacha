"""Tests of the code that mutmut mutates, and of what it runs from its copy in mutants/ (D-1119).

D-1119 scores the mutants of the consensus rule and of the record checks only. A source path
beyond them spends the nightly run on code that D-1119 does not score: with all of
Synchronisation and membership, mutmut had tested 5,694 of its 7,609 mutants when the nightly
run of 3 December 2026 hit its limit of 240 minutes.

mutmut stops at the first failing test of its stats run or its clean run and then checks no
mutant, which the nightly run shows only the next day. pytest passes over an ignored path or a
deselected test that does not exist without a word, so a folder or test renamed after it left
the mutation run would return to it and fail in the copy. A package missing from the copy, a
test that reads a file outside the copy, a benchmark timed under mutmut, or a test whose outside
service does not answer stops the run in the same way.
"""

import ast
import tomllib
from pathlib import Path
from typing import Final

_ROOT: Final = Path(__file__).resolve().parents[3]
_IGNORE: Final = "--ignore="
_DESELECT: Final = "--deselect="
# The consensus rule's package, and the modules of Synchronisation and membership that check a
# record file at arrival and decide whether its records count (D-1119). writers.py stays out:
# its one function runs while the module loads, before mutmut picks a mutant.
_SCORED_CODE: Final = frozenset(
    {
        Path("src/pacha/annotation/consensus"),
        Path("src/pacha/synchronisation/arrival_check.py"),
        Path("src/pacha/synchronisation/incoming.py"),
        Path("src/pacha/synchronisation/stamps.py"),
        Path("src/pacha/synchronisation/file_parts.py"),
        Path("src/pacha/synchronisation/records.py"),
        Path("src/pacha/synchronisation/act_check.py"),
        Path("src/pacha/synchronisation/record_acts.py"),
        Path("src/pacha/synchronisation/key_trust.py"),
    }
)
# The tests of the tools and of the scripts read the repository itself, such as docs/ and
# scripts/, which mutmut's copy lacks. On 17 December 2026 a new test of a tool, the first in
# tests/integration/tools/, read a page of docs/ and left all 3,617 mutants unchecked.
_REPOSITORY_TEST_FOLDERS: Final = frozenset({"tools", "checks"})
# The marker of the tests that reach an outside service, such as a notary or a public model.
_NETWORK_MARKER: Final = "network"


def _mutmut_setting(name: str) -> list[str]:
    settings = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    value = settings["tool"]["mutmut"][name]
    assert isinstance(value, list)
    return [str(item) for item in value]


def _selection(prefix: str) -> list[str]:
    selection = _mutmut_setting("pytest_add_cli_args_test_selection")
    return [item.removeprefix(prefix) for item in selection if item.startswith(prefix)]


def _test_functions(test_file: Path) -> set[str]:
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


def test_mutmut_mutates_exactly_the_consensus_rule_and_the_record_checks() -> None:
    # mutmut mutates all of src/ when the list is empty, and a missing path drops a scored rule.
    mutated = {Path(path) for path in _mutmut_setting("source_paths")}

    assert mutated == _SCORED_CODE


def test_each_path_that_mutmut_mutates_exists() -> None:
    # mutmut passes over a path that names nothing, so a renamed record check would leave the
    # score without a word.
    mutated = _mutmut_setting("source_paths")

    assert [path for path in mutated if not (_ROOT / path).exists()] == []


def test_the_mutation_run_starts_from_every_test_so_a_new_test_joins_it() -> None:
    assert _mutmut_setting("pytest_add_cli_args_test_selection")[0] == "tests/"


def test_each_folder_left_out_of_the_mutation_run_exists() -> None:
    folders = _selection(_IGNORE)

    assert folders
    assert [folder for folder in folders if not (_ROOT / folder).is_dir()] == []


def test_the_tests_of_the_tools_and_the_scripts_stay_out_of_the_mutation_run() -> None:
    folders = {
        folder.relative_to(_ROOT).as_posix() + "/"
        for folder in (_ROOT / "tests").rglob("*")
        if folder.is_dir() and folder.name in _REPOSITORY_TEST_FOLDERS
    }

    assert folders
    assert sorted(folders - set(_selection(_IGNORE))) == []


def test_each_test_left_out_of_the_mutation_run_is_a_test_function_of_its_file() -> None:
    missing = []
    for node_id in _selection(_DESELECT):
        path, _, name = node_id.partition("::")
        test_file = _ROOT / path
        if not test_file.is_file() or name not in _test_functions(test_file):
            missing.append(node_id)

    assert _selection(_DESELECT)
    assert not missing


def test_each_path_that_mutmut_copies_exists() -> None:
    copied = _mutmut_setting("also_copy")

    assert [path for path in copied if not (_ROOT / path).exists()] == []


def test_every_run_of_mutmut_skips_the_benchmarks_that_the_nightly_times_alone() -> None:
    # On 20 November 2026, the inference benchmark of QA-3 took 82 minutes per 1,000 images
    # under mutmut against its 48, and the failure stopped mutmut before its first mutant.
    assert "--benchmark-skip" in _mutmut_setting("pytest_add_cli_args")


def test_every_run_of_mutmut_leaves_out_the_tests_that_reach_an_outside_service() -> None:
    # On 17 December 2026 the node could not reach the notary FreeTSA, and two network tests
    # failed; in mutmut's stats run, the first such failure leaves every mutant unchecked.
    # «not network» leaves out nothing once no test carries the marker, so it must stay declared.
    settings = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    markers = settings["tool"]["pytest"]["ini_options"]["markers"]
    arguments = _mutmut_setting("pytest_add_cli_args")

    assert any(marker.startswith(_NETWORK_MARKER + ":") for marker in markers)
    assert arguments[arguments.index("-m") + 1] == f"not {_NETWORK_MARKER}"


def test_each_package_of_the_build_lies_in_the_copy_so_its_tests_import_it() -> None:
    # The models worker's package joined the build on 19 November 2026 but not the copy, so the
    # first test that imported it stopped mutmut's clean run and left every mutant unchecked.
    settings = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    packages = settings["tool"]["uv"]["build-backend"]["module-name"]
    copied = {Path(path) for path in _mutmut_setting("also_copy")}

    assert packages
    assert [name for name in packages if Path("src", name) not in copied] == []
