"""The contract binding of create_survey: a survey with one member and one typed name."""

import datetime as dt
from typing import Final

from pacha.field_register.rules import survey_code
from pacha.field_register.tables import ContributorRow, SurveyRow
from pacha.shared_kernel.dtos import ContributorEntry, Period, SurveyData
from pacha.shared_kernel.enumerations import ContributorKind, SamplingDesign
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import ANNOTATOR, COORDINATOR, ORGANISATION, RegisterWorld

NAME: Final = "Monitoring 2026"
PERIOD: Final = Period(start=dt.date(2026, 2, 1), end=dt.date(2026, 4, 30))
MEMBER: Final = ContributorEntry(
    member=ANNOTATOR, typed_name=None, typed_kind=None, role="annotator"
)
TYPED: Final = ContributorEntry(member=None, typed_name="Dara Quill", typed_kind=None, role="field")


def _call(period: Period = PERIOD) -> Arguments:
    data = SurveyData(
        name=NAME,
        period=period,
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(MEMBER, TYPED),
    )
    return {"coordinator": COORDINATOR, "survey": data}


def _taken_name(world: RegisterWorld) -> Arguments:
    world.survey(NAME)
    return _call()


def _survey(world: RegisterWorld) -> SurveyRow:
    (row,) = world.rows(SurveyRow, SurveyRow.name == NAME)
    return row


def _contributors(world: RegisterWorld) -> list[ContributorRow]:
    return world.rows(ContributorRow, ContributorRow.survey == _survey(world).id)


def _of(world: RegisterWorld, entry: ContributorEntry) -> ContributorRow:
    (row,) = [c for c in _contributors(world) if c.role == entry.role]
    return row


def _entries(arguments: Arguments) -> tuple[ContributorEntry, ...]:
    data = arguments["survey"]
    assert isinstance(data, SurveyData)  # The arrangement above passes a SurveyData.
    return data.contributors


open_world = opener(
    Binding(
        plain=lambda _world: _call(),
        arranged={
            "X1": _taken_name,
            "X2": lambda _world: _call(Period(start=PERIOD.end, end=PERIOD.start)),
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: all(
                e.member is None or e.member in world.people for e in _entries(args)
            ),
            "P3": lambda _world, args: all(
                (e.member is None) != (e.typed_name is None) and e.role for e in _entries(args)
            ),
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(SurveyRow)) == 1,
            "Q2": lambda world, _args: _survey(world).name == NAME,
            "Q3": lambda world, _args: _survey(world).code == survey_code(NAME, PERIOD, ()),
            "Q4": lambda world, _args: (
                _survey(world).period == '{"end":"2026-04-30","start":"2026-02-01"}'
            ),
            "Q5": lambda world, _args: _survey(world).organisation == str(ORGANISATION),
            "Q6": lambda world, _args: (
                _survey(world).sampling_design == SamplingDesign.SYSTEMATIC_RANDOM.value
            ),
            "Q7": lambda world, _args: len(_contributors(world)) == len((MEMBER, TYPED)),
            "Q8": lambda world, _args: (
                {c.role for c in _contributors(world)} == {"annotator", "field"}
            ),
            "Q9": lambda world, _args: (
                {c.kind for c in _contributors(world)} == {ContributorKind.PERSON.value}
            ),
            "Q10": lambda world, _args: all(
                c.survey == _survey(world).id for c in _contributors(world)
            ),
            "Q11": lambda world, _args: _of(world, TYPED).name == "Dara Quill",
            "Q12": lambda world, _args: _of(world, MEMBER).member == str(ANNOTATOR),
        },
    )
)
