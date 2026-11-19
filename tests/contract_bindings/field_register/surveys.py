"""Surveys arranged for the bindings and tests of the survey commands (UC-35).

The survey «Monitoring 2026» runs through 2026 and groups the deployment of CAM 207 at ST22,
placed on 15 May 2026 and still open; the survey «Wet season 2026» groups the deployment of
CAM 208 at ST23. Every name is invented.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.field_register.tables import ContributorRow, SurveyDeploymentsRow, SurveyRow
from pacha.shared_kernel.dtos import (
    ContributorEntry,
    NewStation,
    Period,
    RestoreFix,
    SurveyChanges,
    SurveyData,
)
from pacha.shared_kernel.enumerations import (
    ContributorKind,
    RestoreConflictKind,
    Role,
    SamplingDesign,
)
from pacha.shared_kernel.identifiers import DeploymentId, PersonId, SurveyId
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    RegisterWorld,
    new_deployment,
)

EXPERT: Final = PersonId(uuid.UUID(int=3))
"""An expert, who changes only a survey's design (D-606)."""

NAME: Final = "Monitoring 2026"
WHOLE_2026: Final = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
TYPED: Final = ContributorEntry(member=None, typed_name="Dara Quill", typed_kind=None, role="field")


@dataclasses.dataclass(frozen=True)
class SurveyScene:
    """A survey with one deployment and a typed contributor, beside a second survey.

    Attributes:
        survey: «Monitoring 2026», which groups the deployment «grouped».
        grouped: The open deployment of CAM 207 at ST22, placed on 15 May 2026.
        other: «Wet season 2026», which groups the deployment «elsewhere».
        elsewhere: The open deployment of CAM 208 at ST23, placed on 15 May 2026.
    """

    survey: SurveyId
    grouped: DeploymentId
    other: SurveyId
    elsewhere: DeploymentId


def with_expert(world: RegisterWorld) -> None:
    """Give the world's people an expert, as Synchronisation and membership would."""
    world.people = {**world.people, EXPERT: frozenset({Role.EXPERT})}


def new_survey(
    world: RegisterWorld, name: str = NAME, *, with_contributor: bool = False
) -> SurveyId:
    """Create a survey through 2026, with the typed contributor when asked."""
    data = SurveyData(
        name=name,
        period=WHOLE_2026,
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(TYPED,) if with_contributor else (),
    )
    world.service.create_survey(COORDINATOR, data)
    (row,) = world.rows(SurveyRow, SurveyRow.name == name, SurveyRow.deleted_at.is_null())
    return SurveyId(uuid.UUID(row.id))


def scene(world: RegisterWorld) -> SurveyScene:
    """Arrange the two surveys and their deployments of the module docstring."""
    with_expert(world)
    survey = new_survey(world, with_contributor=True)
    other = new_survey(world, "Wet season 2026")
    grouped = world.deployment(world.camera("CAM 207"), frozenset({survey}))
    place = NewStation(code="ST23", location_name="Lower ford", coordinates=HERE)
    elsewhere = world.place(
        new_deployment(world.camera("CAM 208"), frozenset({other}), place=place)
    )
    return SurveyScene(survey, grouped, other, elsewhere)


def changes(**given: object) -> SurveyChanges:
    """Give a change that changes nothing but what the test gives."""
    nothing = SurveyChanges(
        name=None,
        period=None,
        design=None,
        contributors=None,
        deployments_to_add=frozenset(),
        deployments_to_remove=frozenset(),
    )
    return nothing.model_copy(update=given)


def survey_row(world: RegisterWorld, survey: SurveyId) -> SurveyRow:
    """Read a survey's row."""
    (row,) = world.rows(SurveyRow, SurveyRow.id == str(survey))
    return row


def grouped_by(world: RegisterWorld, survey: SurveyId) -> set[str]:
    """Give the deployments that a survey's links name."""
    links = world.rows(SurveyDeploymentsRow, SurveyDeploymentsRow.survey == str(survey))
    return {link.deployment for link in links}


def contributors(world: RegisterWorld, survey: SurveyId, *, removed: bool) -> list[ContributorRow]:
    """Give a survey's contributors, those removed or those that it still credits."""
    held = ContributorRow.removed_at.is_null(is_null=not removed)
    return world.rows(ContributorRow, ContributorRow.survey == str(survey), held)


def deleted(world: RegisterWorld, name: str = "Pilot 2024") -> SurveyId:
    """Create a survey and delete it on 19 October 2026, when the world's clock stands."""
    survey = new_survey(world, name)
    world.service.delete_survey(COORDINATOR, survey, warning_confirmed=True)
    return survey


def restored(world: RegisterWorld, name: str = "Pilot 2024") -> SurveyId:
    """Delete a survey, let another take its name a day later, and restore it under a fix."""
    survey = deleted(world, name)
    world.clock.advance(dt.timedelta(days=1))
    new_survey(world, name)
    world.service.restore_survey(COORDINATOR, survey, [name_fix(f"{name} (restored)")])
    return survey


def name_fix(name: str) -> RestoreFix:
    """Give the fix that restores a survey under another name (UC-35 V2.2)."""
    return RestoreFix(kind=RestoreConflictKind.NAME_TAKEN, survey_name=name)


def survey_of(arguments: Mapping[str, object]) -> SurveyId:
    """Give the survey that a binding's arguments name."""
    survey = arguments["survey"]
    assert isinstance(survey, uuid.UUID)  # Each binding passes a SurveyId.
    return SurveyId(survey)


def is_person(kind: str) -> bool:
    """Tell whether a contributor's kind column names a person (D-928)."""
    return kind == ContributorKind.PERSON.value
