"""Habitats, periods without work, distances and the yearly notes answer, on the real SQLite file.

The commands run through the real service and subscriber over the module's file. The records of
the habitat and of the notes answer then go into a real signed record file, which a member's
computer reads without the coordinators' folder.
"""

# pylint: disable=duplicate-code  # Each record-file test writes its file's first line in full.

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.field_register.domain import Deployment, PeriodWithoutWork
from pacha.field_register.errors import PeriodWithoutWorkNotAllowed, WarningNotConfirmed
from pacha.field_register.records import (
    COORDINATOR_RECORD_TYPES,
    NOTES_ANSWER,
    RecordWriter,
    entity_of,
)
from pacha.field_register.tables import (
    DeploymentRow,
    HabitatRow,
    KeptAnswerRow,
    PeriodWithoutWorkRow,
    StationRow,
)
from pacha.shared_kernel.dtos import NewStation, Period
from pacha.shared_kernel.enumerations import FileState, RegisterNotesAnswer
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, VisitId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, Verdict, decode_record, encode_record
from pacha.shared_kernel.values import Fingerprint
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    NEAR,
    ORGANISATION,
    RegisterWorld,
    new_deployment,
)
from tests.support.records import signer_for_test

SEPTEMBER = Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27))
VISIT = VisitId(uuid.UUID(int=0x80CF))
SONG = Fingerprint("5a" * 32)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[RegisterWorld]:
    with RegisterWorld.open(tmp_path / "author") as opened:
        yield opened


def _deployment(world: RegisterWorld) -> DeploymentId:
    return world.deployment(world.camera(), frozenset({world.survey()}))


def _placed_elsewhere(
    world: RegisterWorld, deployment: DeploymentId, start: dt.datetime, *, deleted: bool = False
) -> str:
    """Record, as another computer does, the same camera placed at ST30 from start, and its code.

    This computer learns of that deployment only from its record. A deleted one carries its
    deletion time in the same record.
    """
    with world.own.bound():
        current = entity_of(Deployment, DeploymentRow.get_by_id(str(deployment)))
    code = f"ST30-CAM207-{start:%Y%m%d}"
    elsewhere = dataclasses.replace(
        current,
        id=DeploymentId(uuid.uuid4()),
        code=code,
        period=dataclasses.replace(current.period, start=start),
        deleted_at=start + dt.timedelta(days=60) if deleted else None,
    )
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, elsewhere)
    return code


def _through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read them back, as another computer does."""
    signer = signer_for_test()
    first = FirstLine(
        format=1,
        organisation=ORGANISATION,
        folder="shared",
        key=signer.key,
        number=1,
        previous=None,
    )
    written = write_record_file(first, [encode_record(r) for r in records], signer)
    lines = written.content.split(b"\n")[1 : 1 + len(records)]
    return [decode_record(line) for line in lines]


def test_one_name_gives_one_habitat_and_each_new_name_the_next_number(
    world: RegisterWorld,
) -> None:
    first = world.station_of(_deployment(world))
    place = NewStation(code="ST23", location_name="Lower stream", coordinates=NEAR)
    surveys = frozenset({world.survey("Dry season 2026")})
    second = world.station_of(
        world.place(new_deployment(world.camera("CAM 216"), surveys, place=place))
    )

    world.service.record_habitat(COORDINATOR, first, "páramo")
    world.service.record_habitat(COORDINATOR, second, "páramo")
    world.service.record_habitat(COORDINATOR, second, "montane forest")

    numbers = {row.name: row.number for row in world.rows(HabitatRow)}
    stations = {row.code: row.habitat for row in world.rows(StationRow)}
    ids = {row.name: row.id for row in world.rows(HabitatRow)}
    assert numbers == {"páramo": 1, "montane forest": 2}
    assert stations == {"ST22": ids["páramo"], "ST23": ids["montane forest"]}


def test_a_member_keeps_the_habitat_number_without_its_name(
    world: RegisterWorld, tmp_path: Path
) -> None:
    station = world.station_of(_deployment(world))
    world.service.record_habitat(COORDINATOR, station, "páramo at a lake shore")
    shared = [r for r in world.outbox.waiting.made if r.type not in COORDINATOR_RECORD_TYPES]
    read_back = _through_a_record_file(shared)

    with RegisterWorld.open(tmp_path / "member") as member:
        member.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(read_back)])
        member.outbox.bus.catch_up()
        (habitat,) = member.rows(HabitatRow)
        (row,) = member.rows(StationRow)

    assert (habitat.number, habitat.name) == (1, None)
    assert row.habitat == habitat.id
    assert all("páramo" not in str(r.body) for r in read_back)


def test_a_period_from_the_placement_day_starts_at_the_placement(world: RegisterWorld) -> None:
    deployment = _deployment(world)
    with world.own.bound():
        placed = entity_of(Deployment, DeploymentRow.get_by_id(str(deployment))).period.start

    world.service.record_period_without_work(
        COORDINATOR,
        deployment,
        Period(start=dt.date(2026, 5, 15), end=dt.date(2026, 5, 20)),
        None,
        warning_confirmed=False,
    )

    (row,) = world.rows(PeriodWithoutWorkRow)
    with world.own.bound():
        period = entity_of(PeriodWithoutWork, row)
    assert period.period.start == placed
    assert period.nights == 5


def test_a_period_that_meets_another_is_refused_saying_which(world: RegisterWorld) -> None:
    deployment = _deployment(world)
    world.service.record_period_without_work(
        COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
    )
    before = world.snapshot()

    later = Period(start=dt.date(2026, 9, 26), end=dt.date(2026, 10, 2))
    with pytest.raises(PeriodWithoutWorkNotAllowed, match="another period without work"):
        world.service.record_period_without_work(
            COORDINATOR, deployment, later, None, warning_confirmed=False
        )

    assert world.snapshot() == before


def test_a_period_over_a_deployment_that_another_computer_recorded_names_it(
    world: RegisterWorld,
) -> None:
    deployment = _deployment(world)
    code = _placed_elsewhere(world, deployment, dt.datetime(2026, 9, 1, 15, 0, tzinfo=dt.UTC))

    with pytest.raises(PeriodWithoutWorkNotAllowed, match=code):
        world.service.record_period_without_work(
            COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
        )


def test_a_deleted_deployment_of_the_camera_over_the_days_refuses_nothing(
    world: RegisterWorld,
) -> None:
    deployment = _deployment(world)
    _placed_elsewhere(
        world, deployment, dt.datetime(2026, 9, 1, 15, 0, tzinfo=dt.UTC), deleted=True
    )

    world.service.record_period_without_work(
        COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
    )

    assert [row.deployment for row in world.rows(PeriodWithoutWorkRow)] == [str(deployment)]


def test_a_deployment_of_the_camera_after_the_period_refuses_nothing(
    world: RegisterWorld,
) -> None:
    deployment = _deployment(world)
    # The later deployment meets the open deployment's months, yet none of the period's days.
    _placed_elsewhere(world, deployment, dt.datetime(2026, 10, 1, 15, 0, tzinfo=dt.UTC))

    world.service.record_period_without_work(
        COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
    )

    assert [row.deployment for row in world.rows(PeriodWithoutWorkRow)] == [str(deployment)]


def test_two_cameras_each_record_a_period_on_the_same_days(world: RegisterWorld) -> None:
    surveys = frozenset({world.survey()})
    first = world.deployment(world.camera(), surveys)
    place = NewStation(code="ST23", location_name="Lower stream", coordinates=NEAR)
    second = world.place(new_deployment(world.camera("CAM 216"), surveys, place=place))

    for deployment in (first, second):
        world.service.record_period_without_work(
            COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
        )

    owners = {row.deployment for row in world.rows(PeriodWithoutWorkRow)}
    assert owners == {str(first), str(second)}


def test_a_period_over_imported_media_waits_for_the_warning(world: RegisterWorld) -> None:
    deployment = _deployment(world)
    # One medium on 22 September falls inside; the 19th and the 28th fall outside (D-667).
    world.media.add(
        deployment,
        dt.datetime(2026, 9, 19, 12, 0, tzinfo=dt.UTC),
        dt.datetime(2026, 9, 22, 12, 0, tzinfo=dt.UTC),
        dt.datetime(2026, 9, 28, 12, 0, tzinfo=dt.UTC),
    )

    with pytest.raises(WarningNotConfirmed, match=r"^1 photos and videos"):
        world.service.record_period_without_work(
            COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
        )
    world.service.record_period_without_work(
        COORDINATOR, deployment, SEPTEMBER, "La cámara se cayó", warning_confirmed=True
    )

    (row,) = world.rows(PeriodWithoutWorkRow)
    assert (row.reason, row.nights) == ("La cámara se cayó", 7)


def test_media_just_outside_the_period_need_no_warning(world: RegisterWorld) -> None:
    deployment = _deployment(world)
    # At UTC-5, 04:59 UTC on 20 September is the evening of the 19th, and 12:00 UTC on 27
    # September falls on the period's last day, which starts no night of it.
    world.media.add(
        deployment,
        dt.datetime(2026, 9, 20, 4, 59, tzinfo=dt.UTC),
        dt.datetime(2026, 9, 27, 12, 0, tzinfo=dt.UTC),
    )

    world.service.record_period_without_work(
        COORDINATOR, deployment, SEPTEMBER, None, warning_confirmed=False
    )

    (row,) = world.rows(PeriodWithoutWorkRow)
    assert (row.deployment, row.nights) == (str(deployment), 7)


def test_a_distance_that_no_photo_has_writes_no_record(world: RegisterWorld) -> None:
    with pytest.raises(ValueError, match="positive number of metres"):
        world.service.record_reference_distance(COORDINATOR, MediaId(uuid.UUID(int=3)), 0.0)

    assert world.outbox.waiting.made == []


def test_a_no_bins_the_notes_in_use_on_every_computer_at_one_time(
    world: RegisterWorld, tmp_path: Path
) -> None:
    rain = world.kept_answer(VISIT, "Rain since dawn", recording=SONG)
    gone = world.kept_answer(VISIT, "Fog", FileState.ERASED)
    earlier = world.clock.now()
    wind = world.kept_answer(VISIT, "Wind", FileState.IN_THE_RECYCLE_BIN, since=earlier)
    world.clock.advance(dt.timedelta(hours=2))
    binned_at = to_column(world.clock.now())

    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)

    records = list(world.outbox.waiting.made)
    (answer,) = [r for r in records if r.type == NOTES_ANSWER]
    assert answer.body["kept_answers"] == [str(rain)]
    shared = [r for r in records if r.type not in COORDINATOR_RECORD_TYPES]
    read_back = _through_a_record_file(shared)
    with RegisterWorld.open(tmp_path / "member") as member:
        member.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(read_back)])
        member.outbox.bus.catch_up()
        on_member = {
            (r.id, r.file_state, r.file_state_since, r.text, r.recording)
            for r in member.rows(KeptAnswerRow)
        }
    on_author = {(r.id, r.file_state, r.file_state_since) for r in world.rows(KeptAnswerRow)}
    expected = {
        (str(rain), FileState.IN_THE_RECYCLE_BIN.value, binned_at),
        (str(gone), FileState.ERASED.value, None),
        (str(wind), FileState.IN_THE_RECYCLE_BIN.value, to_column(earlier)),
    }
    assert on_author == expected
    assert {r.recording for r in world.rows(KeptAnswerRow)} == {SONG, None}
    assert on_member == {(*row, None, None) for row in expected}


def test_a_refused_no_leaves_the_kept_answers_in_use(world: RegisterWorld, tmp_path: Path) -> None:
    world.kept_answer(VISIT, "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    shared = [r for r in world.outbox.waiting.made if r.type not in COORDINATOR_RECORD_TYPES]
    (answer,) = [r for r in shared if r.type == NOTES_ANSWER]
    kept = [r for r in shared if r.type != NOTES_ANSWER]

    # The arrival check refuses the answer, as it refuses one signed without the coordinator's
    # role (QA-5), so the member's computer keeps the note in use.
    with RegisterWorld.open(tmp_path / "member") as member:
        member.outbox.waiting.history.land(
            *[arrival(r, m) for m, r in enumerate(kept)],
            arrival(answer, len(kept), Verdict.NOT_COUNTED),
        )
        member.outbox.bus.catch_up()
        states = [(r.file_state, r.file_state_since) for r in member.rows(KeptAnswerRow)]

    assert states == [(FileState.AVAILABLE.value, None)]


def test_still_needed_changes_no_note(world: RegisterWorld) -> None:
    world.kept_answer(VISIT, "Rain since dawn")
    before = world.rows(KeptAnswerRow)

    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.STILL_NEEDED)

    (answer,) = [r for r in world.outbox.waiting.made if r.type == NOTES_ANSWER]
    assert answer.body == {"answer": "StillNeeded", "binned_at": None, "kept_answers": []}
    assert [repr(r.__data__) for r in world.rows(KeptAnswerRow)] == [
        repr(r.__data__) for r in before
    ]
