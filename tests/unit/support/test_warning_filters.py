"""Tests of the warning filters that pyproject.toml sets for every test.

Every warning fails its test, so a misuse of a library shows at once (D-1119). Two warnings are
the exceptions, because neither names a fault of PACHA. PyTorch's describes the Mac that runs the
suite, and the tests below hold it. pytest's «(rm_rf) error removing» names an old folder that
another run deletes too, and tests/integration/checks/test_old_folders_race.py holds it (D-1114).
"""

import warnings
from typing import Final

import pytest

METAL_WARNING: Final = (
    "Skipping device Invented Paravirtual device that does not support Metal 2.0"
    " (Triggered internally at aten/src/ATen/mps/MPSDevice.mm:28.)"
)
"""PyTorch's warning on a Mac whose only graphics lack Metal 2.0, with an invented device."""


def test_pytorchs_warning_about_graphics_without_metal_2_fails_no_test() -> None:
    with warnings.catch_warnings(record=True) as shown:
        warnings.warn(METAL_WARNING, UserWarning, stacklevel=1)

    assert shown == []


def test_another_warning_about_a_device_still_fails_its_test() -> None:
    other = "Skipping device Invented GPU that does not support Metal 3.0"

    with pytest.raises(UserWarning, match="Metal 3"):
        warnings.warn(other, UserWarning, stacklevel=1)
