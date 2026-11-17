"""Tests that the import contract keeps its three layers and that the core keeps to them.

The local API routes each call to a module; no module imports another; and every module reads
the others only through the shared kernel (C14 of D-1066, D-1038, D-1057). import-linter checks
the imports against the contract in pyproject.toml, so these tests fail when someone loosens
that contract as well as when the code breaks it.
"""

import tomllib
from pathlib import Path
from typing import Any, Final

from importlinter.cli import lint_imports

from tests.contracts.architecture.boundaries import MODULES

PYPROJECT: Final = Path(__file__).resolve().parents[3] / "pyproject.toml"
# import-linter separates the packages of one layer with «|» when none may import another,
# and with «:» when they may.
INDEPENDENT: Final = "|"


def _contracts() -> list[dict[str, Any]]:
    settings = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    contracts: list[dict[str, Any]] = settings["tool"]["importlinter"]["contracts"]
    return contracts


def test_one_layers_contract_puts_the_local_api_over_the_modules_over_the_kernel() -> None:
    (contract,) = [contract for contract in _contracts() if contract["type"] == "layers"]
    top, middle, bottom = contract["layers"]

    assert top == "pacha.local_api"
    assert {name.strip() for name in middle.split(INDEPENDENT)} == {
        f"pacha.{module}" for module in MODULES
    }
    assert bottom == "pacha.shared_kernel"


def test_the_contract_ignores_nothing() -> None:
    for contract in _contracts():
        assert "ignore_imports" not in contract
        assert contract.get("unmatched_ignore_imports_alerting", "error") == "error"


def test_the_core_keeps_every_import_contract() -> None:
    exit_code = lint_imports(config_filename=str(PYPROJECT), no_cache=True, no_logo=True)

    assert exit_code == 0
