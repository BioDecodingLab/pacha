"""Tests of the test selection that mutmut runs from its copy in mutants/ (D-1119).

pytest passes over an ignored path or a deselected test that does not exist without a word.
A folder or test renamed after it left the mutation run would therefore return to it, fail in
mutmut's copy and leave every mutant unchecked, which the nightly run shows only the next day.
"""

import ast
import tomllib
from pathlib import Path
from typing import Final

_ROOT: Final = Path(__file__).resolve().parents[3]
_IGNORE: Final = "--ignore="
_DESELECT: Final = "--deselect="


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


def test_the_mutation_run_starts_from_every_test_so_a_new_test_joins_it() -> None:
    assert _mutmut_setting("pytest_add_cli_args_test_selection")[0] == "tests/"


def test_each_folder_left_out_of_the_mutation_run_exists() -> None:
    folders = _selection(_IGNORE)

    assert folders
    assert [folder for folder in folders if not (_ROOT / folder).is_dir()] == []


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
