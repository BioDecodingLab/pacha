"""Tests of the training pack as the worker finds it on its import path (S5 of D-1061)."""

import sys

import pytest

from pacha_worker.pack import InstalledPack, TrainingPackError


def test_the_installed_pack_makes_pytorch_importable() -> None:
    InstalledPack().load()

    assert "torch" in sys.modules


def test_a_computer_without_the_pack_says_why_it_cannot_train() -> None:
    absent = InstalledPack(module="pacha_invented_absent_pack")

    with pytest.raises(TrainingPackError, match="lacks the training pack: No module named"):
        absent.load()
