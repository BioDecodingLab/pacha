"""The shared scene of the Epicollect bindings: a connected project and the import of entries.

The connection bindings read the connection's row, and the import bindings arrange entries in
the fake project and read the rows that the confirmation leaves (D-363, UC-13 V8, V9, V13).
"""

import contextlib
import dataclasses
import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Final

import peewee

from pacha.field_register.domain import CarcassAnswer, Entry, WrittenAnswer
from pacha.field_register.imports import plan_import
from pacha.field_register.records import Entity, entity_of
from pacha.field_register.tables import EpicollectConnectionRow
from pacha.shared_kernel.dtos import ImportConfirmation, ImportRequest, QuestionMatch
from pacha.shared_kernel.enumerations import EpicollectConnectionState, VisitAction, VisitAnswerKind
from pacha.shared_kernel.identifiers import SurveyId
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    Reading,
    TableWorld,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld, entry, typed_time

PROJECT: Final = "Camera trap register"
CLIENT: Final = ("client-4471", "secret-old")
NEW_CLIENT: Final = ("client-4472", "secret-new")
OFFSET: Final = dt.timedelta(hours=-5)
MAPPING: Final = frozenset(
    {
        QuestionMatch(question="3_Accion", meaning=VisitAnswerKind.ACTION),
        QuestionMatch(question="4_Fecha", meaning=VisitAnswerKind.DATE_AND_TIME),
        QuestionMatch(question="5_Camara", meaning=VisitAnswerKind.CAMERA),
        QuestionMatch(question="6_Encendida", meaning=VisitAnswerKind.CAMERA_ON),
        QuestionMatch(question="7_Reloj", meaning=VisitAnswerKind.CLOCK_FOUND_WRONG),
        QuestionMatch(
            question="8_Hora_camara", meaning=VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION
        ),
    }
)
NOTES: Final = "14_Observaciones"


def connected(world: RegisterWorld) -> RegisterWorld:
    """Connect the organisation to its project with the first client app."""
    world.service.connect_epicollect_project(COORDINATOR, PROJECT, *CLIENT)
    return world


def connection_world(
    call: Callable[[RegisterWorld], Arguments], *, connected_before: bool, holds: Reading
) -> Callable[[Path], contextlib.AbstractContextManager[TableWorld]]:
    """Give the open_world of a connection command: P2 asks for a connection, or for none."""
    return opener(
        Binding(
            plain=call,
            meets={
                "P1": coordinator_holds_role,
                "P2": lambda world, _args: (
                    bool(connections(world, EpicollectConnectionState.CONNECTED))
                    is connected_before
                ),
            },
            holds={"Q1": holds},
        )
    )


def connections(world: RegisterWorld, state: EpicollectConnectionState) -> list[str]:
    """Give the project names of the connections in one state."""
    rows = world.rows(EpicollectConnectionRow, EpicollectConnectionRow.state == state.value)
    return [row.project_name for row in rows]


def visit_entry(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per answer a scene sets.
    number: int,
    action: VisitAction,
    typed: dt.datetime,
    *,
    camera: str = "CAM 301",
    station: str = "ST41",
    camera_on: bool | None = True,
    rich: bool = False,
    brought: str | None = None,
) -> Entry:
    """Give an invented entry; a rich one answers every optional question of the form."""
    plain = entry(number + 7000, action, typed, camera_on=camera_on, camera_label=camera)
    found = dataclasses.replace(plain, station_name=station, camera_brought=brought)
    if not rich:
        return found
    return dataclasses.replace(
        found,
        clock_found_wrong=True,
        camera_time_before_correction=typed - dt.timedelta(minutes=20),
        purposes=("Cebo",),
        carcass=CarcassAnswer(supplied=True, animal="goat", weight=12.5, state="fresh"),
        kept_answers=(WrittenAnswer(question=NOTES, text="Heavy rain all week"),),
        control_photos=("IMG_0001.JPG", "IMG_0002.JPG"),
        team_names=("Team member A",),
    )


def season(
    world: RegisterWorld, first: int = 1, *, camera: str = "CAM 301", station: str = "ST41"
) -> list[Entry]:
    """Put a placement, a revision that found the camera off and a retrieval in the project."""
    entries = [
        visit_entry(
            first,
            VisitAction.PLACEMENT,
            typed_time(2026, 3, 2, 9, 0),
            rich=True,
            camera=camera,
            station=station,
        ),
        visit_entry(
            first + 1,
            VisitAction.REVISION,
            typed_time(2026, 3, 20, 10, 0),
            camera_on=False,
            camera=camera,
            station=station,
        ),
        visit_entry(
            first + 2,
            VisitAction.RETRIEVAL,
            typed_time(2026, 4, 15, 11, 0),
            camera=camera,
            station=station,
        ),
    ]
    world.epicollect.add(*entries)
    return entries


def request(surveys: frozenset[SurveyId]) -> ImportRequest:
    """Give a request for every entry of the project, at UTC minus five."""
    return ImportRequest(register_file=None, period=None, utc_offset=OFFSET, surveys=surveys)


def confirm_all(world: RegisterWorld, surveys: frozenset[SurveyId]) -> ImportConfirmation:
    """Give the confirmation of every deployment that the project's entries plan."""
    a_request = request(surveys)
    plan = plan_import(world.epicollect.read_entries(a_request), OFFSET)
    return ImportConfirmation(
        request=a_request,
        grouping_corrections=(),
        confirmed_deployments=frozenset(b.id for b in plan),
        doubt_resolutions=(),
    )


def one[E: Entity](
    world: RegisterWorld, model: type[peewee.Model], kind: type[E], *where: peewee.Expression
) -> E:
    """Read the one row that the conditions name, as its object."""
    (row,) = world.rows(model, *where)
    with world.own.bound():
        return entity_of(kind, row)
