"""An act keeps every private column that it does not set, even one its computer never read.

Three coordinators' computers run on real SQLite files and record files. The first makes a
station, a deployment with its field team, a camera with a comment and a survey with a person's
typed name. The second makes one act, mostly after reading the shared records alone, and the
third reads every record (UC-13 V7, step 2).
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.records import COORDINATOR_RECORD_TYPES
from pacha.field_register.tables import (
    CameraRow,
    ContributorRow,
    DeploymentRow,
    StationRow,
)
from pacha.shared_kernel.dtos import (
    CameraDetails,
    ContributorEntry,
    Period,
    SurveyChanges,
    SurveyData,
)
from pacha.shared_kernel.enumerations import Role, SamplingDesign
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    PersonId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    RegisterWorld,
    camera_details,
    new_deployment,
    through_a_record_file,
)

EXPERT: Final = PersonId(uuid.UUID(int=0xE4))
TEAM: Final = "Nia Invented"
FIRST_COMMENT: Final = "Lent by the museum"


@dataclasses.dataclass(frozen=True)
class _Objects:
    """The objects that the first computer makes, which the other two computers then meet.

    Attributes:
        camera: The camera with a comment.
        deployment: The deployment with its field team, at a station of its own.
        station: The station of that deployment.
        survey: The survey of that deployment, with a person typed by hand.
    """

    camera: CameraId
    deployment: DeploymentId
    station: StationId
    survey: SurveyId


@dataclasses.dataclass(frozen=True)
class _PrivateValues:
    """What only coordinators read of the objects that the first computer makes."""

    location_name: str | None
    position: str | None
    set_up_by: str | None
    comment: str | None
    typed_name: str | None


def _typed(name: str) -> ContributorEntry:
    return ContributorEntry(member=None, typed_name=name, typed_kind=None, role="field technician")


def _make(first: RegisterWorld) -> _Objects:
    details = camera_details().model_copy(update={"comment": FIRST_COMMENT})
    first.service.create_camera(COORDINATOR, details)
    camera = first.camera_id(details.identifier)
    season = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
    first.service.create_survey(
        COORDINATOR,
        SurveyData(
            name="Monitoring 2026",
            period=season,
            design=SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=(_typed("Rita Invented"),),
        ),
    )
    (contributor,) = first.rows(ContributorRow)
    survey = SurveyId(uuid.UUID(contributor.survey))
    request = new_deployment(camera, frozenset({survey}))
    deployment = first.place(request.model_copy(update={"set_up_by": frozenset({TEAM})}))
    return _Objects(camera, deployment, first.station_of(deployment), survey)


def _private_values(world: RegisterWorld, made: _Objects, contributor: str) -> _PrivateValues:
    (station,) = world.rows(StationRow, StationRow.id == str(made.station))
    (deployment,) = world.rows(DeploymentRow, DeploymentRow.id == str(made.deployment))
    (camera,) = world.rows(CameraRow, CameraRow.id == str(made.camera))
    (person,) = world.rows(ContributorRow, ContributorRow.id == contributor)
    return _PrivateValues(
        station.location_name, station.position, deployment.setup_by, camera.comment, person.name
    )


def _receive(world: RegisterWorld, records: list[Record]) -> None:
    world.outbox.waiting.history.land(*[arrival(r, minute) for minute, r in enumerate(records)])
    world.outbox.bus.catch_up()


@contextlib.contextmanager
def _computer(folder: Path, records: list[Record]) -> Iterator[RegisterWorld]:
    """Open a computer that reads these records from a signed record file."""
    with RegisterWorld.open(folder) as world:
        _receive(world, through_a_record_file(records))
        yield world


def _shared(records: list[Record]) -> list[Record]:
    """Give the records that a computer without the coordinators' folder receives."""
    return [r for r in records if r.type not in COORDINATOR_RECORD_TYPES]


def _record_habitat(world: RegisterWorld, made: _Objects) -> None:
    world.service.record_habitat(COORDINATOR, made.station, "páramo")


def _delete_deployment(world: RegisterWorld, made: _Objects) -> None:
    world.service.delete_deployment(
        COORDINATOR, made.deployment, reopen_replaced_deployment=False, warning_confirmed=True
    )


def _give_serial_number(world: RegisterWorld, made: _Objects) -> None:
    details = CameraDetails.model_validate(
        camera_details().model_dump() | {"serial_number": "SN-9"}
    )
    world.service.update_camera(COORDINATOR, made.camera, details)


def _change_contributors(world: RegisterWorld, made: _Objects) -> None:
    changes = _survey_changes(contributors=(_typed("Omar Invented"),))
    world.service.update_survey(COORDINATOR, made.survey, changes, warning_confirmed=True)


def _survey_changes(
    *,
    design: SamplingDesign | None = None,
    contributors: tuple[ContributorEntry, ...] | None = None,
) -> SurveyChanges:
    return SurveyChanges(
        name=None,
        period=None,
        design=design,
        contributors=contributors,
        deployments_to_add=frozenset(),
        deployments_to_remove=frozenset(),
    )


@pytest.mark.parametrize(
    "act",
    [_record_habitat, _delete_deployment, _give_serial_number, _change_contributors],
    ids=["habitat", "deleted deployment", "camera's serial number", "survey's contributors"],
)
def test_an_act_of_a_computer_without_the_private_columns_keeps_them(
    tmp_path: Path, act: Callable[[RegisterWorld, _Objects], None]
) -> None:
    with RegisterWorld.open(tmp_path / "first") as first:
        made = _make(first)
        (typed,) = first.rows(ContributorRow)
        written = _private_values(first, made, typed.id)
        records = list(first.outbox.waiting.made)
    with _computer(tmp_path / "second", _shared(records)) as second:
        act(second, made)
        acted = list(second.outbox.waiting.made)

    with _computer(tmp_path / "third", records + acted) as third:
        kept = _private_values(third, made, typed.id)

    assert None not in dataclasses.astuple(written)
    assert kept == written


def test_an_act_of_a_computer_with_an_older_comment_keeps_the_newer_one(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "first") as first:
        made = _make(first)
        read_so_far = list(first.outbox.waiting.made)
        newer = camera_details().model_copy(update={"comment": "Back from the museum"})
        first.service.update_camera(COORDINATOR, made.camera, newer)
        records = list(first.outbox.waiting.made)
    with _computer(tmp_path / "second", read_so_far) as second:
        _give_serial_number(second, made)
        acted = list(second.outbox.waiting.made)

    with _computer(tmp_path / "third", records + acted) as third:
        (camera,) = third.rows(CameraRow)

    assert (camera.comment, camera.serial_number) == ("Back from the museum", "SN-9")


def test_an_experts_change_of_design_writes_the_survey_record_alone(tmp_path: Path) -> None:
    # An expert's roles do not open the coordinators' folder, so a second record would wait
    # in the expert's outbox for ever (D-354, D-606).
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        survey = world.survey()
        before = len(world.outbox.waiting.made)

        world.service.update_survey(
            EXPERT,
            survey,
            _survey_changes(design=SamplingDesign.TARGETED),
            warning_confirmed=False,
        )

        written = [record.type for record in world.outbox.waiting.made[before:]]
    assert written == ["Survey"]
