"""Tests that every module of the core imports, so a skeleton that Python cannot read fails.

Python evaluates each annotation and Pydantic builds each model when a module loads, so an
import finds a name without a home or a model that Pydantic cannot build.
"""

import importlib
import pkgutil

import pytest

import pacha

MODULES = sorted(module.name for module in pkgutil.walk_packages(pacha.__path__, "pacha."))


def test_the_core_holds_the_files_of_the_skeletons() -> None:
    assert {"pacha.shared_kernel.dtos", "pacha.annotation.service", "pacha.media.ports"} <= set(
        MODULES,
    )


@pytest.mark.parametrize("module", MODULES)
def test_every_module_of_the_core_imports(module: str) -> None:
    assert importlib.import_module(module).__name__ == module
