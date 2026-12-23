"""Tests of the species that a survey shows, joined from three modules' files (UC-35 Retrieve).

The season of tests/support/publication_season.py runs through March 2025: its first sequence, of
3 March, holds a Final «Tapirus pinchaque», and its second, of 10 March, a Final «Tapirus». Both
lie at the east deployment, and the west one holds no Final species.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.adapters import SurveySpecies
from pacha.field_register.tables import open_own_file
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SurveyId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import AnswerView
from tests.support.clock import START
from tests.support.export_scope import SURVEY, arrange_scope_state, media_view, update
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import ORGANISATION, SEASON

TAPIRUS: Final = "Tapirus"
TAPIRUS_PINCHAQUE: Final = "Tapirus pinchaque"
SPECIES_OF_THE_FIRST: Final = uuid.UUID(int=6001)
"""The season's species field of its first sequence, which names «Tapirus pinchaque»."""
SPECIES_OF_THE_SECOND: Final = uuid.UUID(int=6006)
"""The season's species field of its second sequence, which names «Tapirus»."""


@pytest.fixture
def season(tmp_path: Path) -> ModuleFiles:
    files = ModuleFiles(tmp_path)
    arrange_scope_state(files)
    return files


def _species_of(files: ModuleFiles, survey: SurveyId = SURVEY) -> list[str]:
    """Read a survey's species as the core wires the read, over the real files and views."""
    answers = AnswerView(files.owner_file(Module.ANNOTATION))
    with open_own_file(files.folder) as own:
        return SurveySpecies(own, media_view(files.folder), answers).species_at_final(survey)


def _leave_final(files: ModuleFiles, *fields: uuid.UUID) -> None:
    """Open fields again, as a new answer that breaks their consensus does (D-269)."""
    for field in fields:
        update(files, Module.ANNOTATION, "field_of_a_sequence", field, state=FieldState.OPEN)


def test_a_survey_names_each_species_of_its_final_fields_in_alphabetical_order(
    season: ModuleFiles,
) -> None:
    assert _species_of(season) == [TAPIRUS, TAPIRUS_PINCHAQUE]


def test_a_survey_without_a_final_species_field_names_none(season: ModuleFiles) -> None:
    _leave_final(season, SPECIES_OF_THE_FIRST, SPECIES_OF_THE_SECOND)

    assert _species_of(season) == []


def test_a_field_that_left_final_no_longer_names_its_species(season: ModuleFiles) -> None:
    _leave_final(season, SPECIES_OF_THE_FIRST)

    assert _species_of(season) == [TAPIRUS]


@pytest.mark.parametrize(
    ("first", "last", "named"),
    [(1, 9, [TAPIRUS_PINCHAQUE]), (4, 31, [TAPIRUS]), (3, 10, [TAPIRUS, TAPIRUS_PINCHAQUE])],
)
def test_a_sequence_outside_the_survey_s_own_period_names_no_species(
    season: ModuleFiles, first: int, last: int, named: list[str]
) -> None:
    period = Interval(dt.date(2025, 3, first), dt.date(2025, 3, last))
    update(season, Module.FIELD_REGISTER, "survey", SURVEY, period=period)

    assert _species_of(season) == named


def test_a_survey_names_no_species_of_another_survey_s_deployment(season: ModuleFiles) -> None:
    register = Module.FIELD_REGISTER
    march = Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31))
    (second,) = season.arrange(
        register,
        "survey",
        {
            "id": uuid.uuid4(),
            "name": "West ridge",
            "period": march,
            "organisation": ORGANISATION,
        },
    )
    season.arrange(register, "survey_deployments", {"survey": second, "deployment": SEASON.west})

    assert _species_of(season, SurveyId(uuid.UUID(second))) == []


def test_a_deleted_survey_still_names_its_species(season: ModuleFiles) -> None:
    update(season, Module.FIELD_REGISTER, "survey", SURVEY, deleted_at=START)

    assert _species_of(season) == [TAPIRUS, TAPIRUS_PINCHAQUE]


def test_two_values_with_one_scientific_name_and_other_marks_name_it_once(
    season: ModuleFiles,
) -> None:
    # The season marks its mountain tapir sensitive, and the second value carries no mark.
    update(
        season,
        Module.ANNOTATION,
        "species",
        SEASON.values["Tapir"],
        scientific_name=TAPIRUS_PINCHAQUE,
    )

    assert _species_of(season) == [TAPIRUS_PINCHAQUE]
