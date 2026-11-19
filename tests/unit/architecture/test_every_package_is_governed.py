"""Tests that no package of the core escapes the import contract or the coverage floors.

import-linter checks only the packages that its contract names, so a package missing from
the contract could import any module without a failure (C14 of D-1066).
"""

import pkgutil
import re
import tomllib
from pathlib import Path

import pacha
from tools.coverage_floors import FLOORS

PYPROJECT = Path(__file__).resolve().parents[3] / "pyproject.toml"


def _packages_of_the_core() -> set[str]:
    return {module.name for module in pkgutil.iter_modules(pacha.__path__) if module.ispkg}


def _packages_in_the_layers_contract() -> set[str]:
    settings = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    contracts = settings["tool"]["importlinter"]["contracts"]
    layers = next(contract["layers"] for contract in contracts if contract["type"] == "layers")
    names = (name.strip() for layer in layers for name in re.split(r"[|:]", layer))
    return {name.removeprefix("pacha.") for name in names}


def test_the_core_holds_seven_modules_the_kernel_and_the_local_api() -> None:
    assert _packages_of_the_core() == {
        "annotation",
        "synchronisation",
        "models",
        "field_register",
        "media",
        "publication",
        "desktop_shell",
        "shared_kernel",
        "local_api",
    }


def test_every_package_of_the_core_sits_in_the_layers_contract() -> None:
    assert _packages_in_the_layers_contract() == _packages_of_the_core()


def test_every_package_of_the_core_and_the_worker_has_a_coverage_floor() -> None:
    # The models worker's package, pacha_worker, counts as the module «worker» (D-1119).
    assert set(FLOORS) == _packages_of_the_core() | {"worker"}
