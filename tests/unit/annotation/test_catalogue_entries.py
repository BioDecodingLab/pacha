"""The rule that pacha.annotation.domain.Characteristic guards whoever builds a version of it."""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.annotation.domain import Characteristic
from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import SpeciesId
from pacha.shared_kernel.values import MultilingualText

_MADE_AT = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)


def _wording(text: str) -> MultilingualText:
    return MultilingualText(text, InterfaceLanguage.SPANISH, {})


@pytest.mark.parametrize("text", ["", " ", "\t \n"])
def test_a_characteristic_refuses_an_empty_wording(text: str) -> None:
    with pytest.raises(ValueError, match="needs a wording"):
        Characteristic.create(SpeciesId(uuid.UUID(int=7)), _wording(text), made_at=_MADE_AT)


def test_a_correction_to_an_empty_wording_is_refused() -> None:
    marks = Characteristic.create(
        SpeciesId(uuid.UUID(int=7)), _wording("torn left ear"), made_at=_MADE_AT
    )

    with pytest.raises(ValueError, match="needs a wording"):
        marks.reword(_wording("  "), made_at=_MADE_AT)


def test_the_wording_of_a_version_never_changes() -> None:
    marks = Characteristic.create(
        SpeciesId(uuid.UUID(int=7)), _wording("torn left ear"), made_at=_MADE_AT
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(marks, "wording", _wording(""))  # noqa: B010  # A plain assignment fails mypy.

    assert marks.wording.original == "torn left ear"
