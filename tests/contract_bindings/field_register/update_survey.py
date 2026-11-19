"""The contract binding of update_survey: a coordinator's whole change of «Monitoring 2026».

The change renames the survey, moves its period to 12 January to 20 December 2026, changes its
design, replaces its typed contributor with a member and two typed names, adds the deployment of
«Wet season 2026» and removes its own. The survey counts nights before the change, so the plain
call confirms the warning of UC-35 E3, which the removal alone raises.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.tables import ContributorRow, DeploymentRow
from pacha.shared_kernel.dtos import ContributorEntry, Period, SurveyChanges
from pacha.shared_kernel.enumerations import ContributorKind, Role, SamplingDesign
from pacha.shared_kernel.identifiers import PersonId
from tests.contract_bindings.field_register.surveys import (
    EXPERT,
    changes,
    contributors,
    grouped_by,
    is_person,
    new_survey,
    scene,
    survey_of,
    survey_row,
)
from tests.contract_bindings.field_register.table import Arguments, Binding, opener
from tests.support.field_register import ANNOTATOR, COORDINATOR, RegisterWorld

NEW_NAME: Final = "Monitoring 2026, extended"
NEW_PERIOD: Final = Period(start=dt.date(2026, 1, 12), end=dt.date(2026, 12, 20))
MEMBER: Final = ContributorEntry(
    member=ANNOTATOR, typed_name=None, typed_kind=None, role="annotator"
)
PERSON: Final = ContributorEntry(member=None, typed_name="Ivo Rand", typed_kind=None, role="field")
INSTITUTION: Final = ContributorEntry(
    member=None, typed_name="River Trust", typed_kind=ContributorKind.INSTITUTION, role="partner"
)
ENTRIES: Final = (MEMBER, PERSON, INSTITUTION)


def _call(world: RegisterWorld, *, confirmed: bool = True, **given: object) -> Arguments:
    arranged = scene(world)
    whole = changes(
        name=NEW_NAME,
        period=NEW_PERIOD,
        design=SamplingDesign.TARGETED,
        contributors=ENTRIES,
        deployments_to_add=frozenset({arranged.elsewhere}),
        deployments_to_remove=frozenset({arranged.grouped}),
    )
    return {
        "member": COORDINATOR,
        "survey": arranged.survey,
        "changes": whole.model_copy(update=given),
        "warning_confirmed": confirmed,
    }


def _name_taken(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    new_survey(world, NEW_NAME)
    return arguments


def _edited_meanwhile(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    survey = survey_of(arguments)
    # She saves a first change, which is the version she read; then the expert changes the
    # design on another computer before her next save (UC-35 E5).
    design = changes(design=SamplingDesign.OPPORTUNISTIC)
    world.service.update_survey(COORDINATOR, survey, design, warning_confirmed=False)
    world.service.update_survey(EXPERT, survey, design, warning_confirmed=False)
    return arguments


def _changes(arguments: Arguments) -> SurveyChanges:
    given = arguments["changes"]
    assert isinstance(given, SurveyChanges)  # The arrangement above passes a SurveyChanges.
    return given


def _member(arguments: Arguments) -> PersonId:
    member = arguments["member"]
    assert isinstance(member, uuid.UUID)  # The arrangement passes a PersonId.
    return PersonId(member)


def _roles(world: RegisterWorld, arguments: Arguments) -> frozenset[Role]:
    return world.people.get(_member(arguments), frozenset())


def _credited(world: RegisterWorld, arguments: Arguments) -> list[ContributorRow]:
    return contributors(world, survey_of(arguments), removed=False)


def _of(world: RegisterWorld, arguments: Arguments, entry: ContributorEntry) -> ContributorRow:
    (row,) = [row for row in _credited(world, arguments) if row.role == entry.role]
    return row


def _deployments_exist(world: RegisterWorld, arguments: Arguments) -> bool:
    given = _changes(arguments)
    live = {row.id for row in world.rows(DeploymentRow, DeploymentRow.deleted_at.is_null())}
    known = {row.id for row in world.rows(DeploymentRow)}
    added = all(str(item) in live for item in given.deployments_to_add)
    return added and all(str(item) in known for item in given.deployments_to_remove)


def _expert_changes_design_only(world: RegisterWorld, arguments: Arguments) -> bool:
    given = _changes(arguments)
    only_design = given == changes(design=given.design)
    return Role.COORDINATOR in _roles(world, arguments) or only_design


open_world = opener(
    Binding(
        plain=_call,
        arranged={
            "X1": _name_taken,
            "X2": lambda world: _call(
                world, period=Period(start=NEW_PERIOD.end, end=NEW_PERIOD.start)
            ),
            # Swapping one open deployment for another placed the same day keeps the nights,
            # so only the removal changes them here.
            "X3": lambda world: _call(world, confirmed=False, deployments_to_add=frozenset()),
            "X4": _edited_meanwhile,
        },
        meets={
            "P1": lambda world, args: bool(_roles(world, args) & {Role.COORDINATOR, Role.EXPERT}),
            "P2": lambda world, args: survey_row(world, survey_of(args)).deleted_at is None,
            "P3": _deployments_exist,
            "P4": _expert_changes_design_only,
            "P6": lambda world, args: all(
                entry.member is None or entry.member in world.people
                for entry in _changes(args).contributors or ()
            ),
        },
        holds={
            "Q1": lambda world, args: survey_row(world, survey_of(args)).name == NEW_NAME,
            "Q2": lambda world, args: (
                survey_row(world, survey_of(args)).period
                == '{"end":"2026-12-20","start":"2026-01-12"}'
            ),
            "Q3": lambda world, args: (
                survey_row(world, survey_of(args)).sampling_design == SamplingDesign.TARGETED.value
            ),
            "Q4": lambda world, args: (
                [row.name for row in contributors(world, survey_of(args), removed=True)]
                == ["Dara Quill"]
            ),
            "Q5": lambda world, args: len(_credited(world, args)) == len(ENTRIES),
            "Q6": lambda world, args: (
                {row.role for row in _credited(world, args)} == {"annotator", "field", "partner"}
            ),
            "Q7": lambda world, args: (
                is_person(_of(world, args, MEMBER).kind)
                and is_person(_of(world, args, PERSON).kind)
                and _of(world, args, INSTITUTION).kind == ContributorKind.INSTITUTION.value
            ),
            "Q8": lambda world, args: all(
                row.survey == str(survey_of(args)) for row in _credited(world, args)
            ),
            "Q9": lambda world, args: (
                _of(world, args, PERSON).name == "Ivo Rand"
                and _of(world, args, INSTITUTION).name == "River Trust"
            ),
            "Q10": lambda world, args: _of(world, args, MEMBER).member == str(ANNOTATOR),
            "Q11": lambda world, args: all(
                str(item) in grouped_by(world, survey_of(args))
                for item in _changes(args).deployments_to_add
            ),
            "Q12": lambda world, args: (
                not any(
                    str(item) in grouped_by(world, survey_of(args))
                    for item in _changes(args).deployments_to_remove
                )
            ),
        },
    )
)
