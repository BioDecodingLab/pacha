"""Tests of the report that a computer writes when its person's media do not fit (UC-07 E8).

The scenario of UC-07 E8 proves the report, the notice and the download once room is freed. These
tests carry the record to a coordinator's computer, and check when a computer writes the report or
ends it (the arbiter's ruling of 24 December 2026 under D-1114).
"""

import dataclasses
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.media.assignment_media import DOWNLOAD_WORK
from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import MediaShortfall
from pacha.shared_kernel.enumerations import NoticeKind, TaskKind, TaskState
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import BatchId, ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.desktop_shell import shell_in
from tests.support.media import FakeAssignments, FakeComputers
from tests.support.media_shortfall import (
    GIB,
    NEEDED,
    PHOTO_BYTES,
    PHOTOS,
    SEQUENCES,
    ShortLaptop,
    short_laptop,
)
from tests.support.media_upload import BusyApart
from tests.support.media_world import MediaWorld
from tests.support.notice_audience import FakeAudience

HOLDER: Final = PersonId(uuid.UUID(int=8101))
BATCH: Final = BatchId(uuid.UUID(int=8102))
COORDINATOR: Final = PersonId(uuid.UUID(int=8103))
SECOND_COMPUTER: Final = ComputerKeyId("e" * 64)
OTHER_BATCH: Final = BatchId(uuid.UUID(int=8104))
OTHER_HOLDER: Final = PersonId(uuid.UUID(int=8105))
_ROOM: Final = int(1.1 * GIB)
_REPORT: Final = MediaShortfall(
    person=HOLDER,
    batch=BATCH,
    sequences_waiting=SEQUENCES,
    room_needed=NEEDED,
    room_free_above_floor=0,
)


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[ShortLaptop]:
    with short_laptop(tmp_path / "hers", HOLDER, BATCH) as opened:
        opened.store.free_bytes = _ROOM
        opened.take()
        yield opened


def _report(laptop: ShortLaptop) -> Record:
    laptop.start()
    (report,) = laptop.reports()
    return report


def _land(
    world: MediaWorld, record: Record, minute: int, verdict: Verdict = Verdict.COUNTS
) -> None:
    world.outbox.waiting.history.land(arrival(record, minute, verdict))
    world.outbox.bus.catch_up()


def _like(report: Record, **body: object) -> Record:
    changed = {**report.body, **body}
    return report.model_copy(update={"identifier": new_record_id(START), "body": changed})


def _digest(world: MediaWorld) -> str:
    with world.own.transaction() as connection:
        return str(database_digest(connection))


def _listed(laptop: ShortLaptop) -> list[MediaShortfall]:
    return laptop.world.service.list_media_shortfalls(COORDINATOR)


def test_the_report_reaches_a_coordinators_computer_once(
    tmp_path: Path, laptop: ShortLaptop
) -> None:
    report = _report(laptop)
    with MediaWorld.open(tmp_path / "coordinator") as office, shell_in(tmp_path) as shell:
        assignments = FakeAssignments(open={(HOLDER, BATCH)})
        office.ports = dataclasses.replace(office.ports, assignments=assignments)
        office.service = type(office.service)(office.own, office.ports)
        audience = FakeAudience(coordinator_set=frozenset({COORDINATOR}))
        office.outbox.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)

        _land(office, report, 1)
        listed = office.service.list_media_shortfalls(COORDINATOR)
        once = _digest(office)
        notices = [each.kind for each in shell.service.list_notices(COORDINATOR, None)]
        _land(office, report, 1)
        twice = _digest(office)
        laptop.store.free_bytes = 2 * GIB + NEEDED
        laptop.start()
        _land(office, laptop.reports()[-1], 2)

        assert office.service.list_media_shortfalls(COORDINATOR) == []
        assert listed == [_REPORT]
        assert notices == [NoticeKind.MEDIA_DID_NOT_FIT]
        assert twice == once
        assert len(shell.service.list_notices(COORDINATOR, None)) == 1


def test_a_second_start_with_the_same_shortfall_writes_nothing(laptop: ShortLaptop) -> None:
    _report(laptop)

    laptop.start()

    assert len(laptop.reports()) == 1
    assert _listed(laptop) == [_REPORT]


def test_the_report_ends_once_the_media_fit_above_the_floor(laptop: ShortLaptop) -> None:
    _report(laptop)
    laptop.store.free_bytes = 2 * GIB + NEEDED

    laptop.start()

    _, ending = laptop.reports()
    assert ending.body["sequences_waiting"] == 0
    assert _listed(laptop) == []
    assert laptop.held() == PHOTOS


def test_media_that_the_store_holds_need_no_room(laptop: ShortLaptop) -> None:
    laptop.store.free_bytes = 2 * GIB + NEEDED
    laptop.start()
    laptop.store.free_bytes = _ROOM

    laptop.start()

    assert laptop.held() == PHOTOS
    assert laptop.reports() == []


def test_one_byte_short_of_the_room_reports_only_the_file_that_does_not_fit(
    laptop: ShortLaptop,
) -> None:
    laptop.store.free_bytes = 2 * GIB + NEEDED - 1

    _report(laptop)

    (listed,) = _listed(laptop)
    assert (listed.sequences_waiting, listed.room_needed, listed.room_free_above_floor) == (
        1,
        PHOTO_BYTES,
        PHOTO_BYTES - 1,
    )
    assert laptop.held() == PHOTOS - 1


def test_two_batches_share_the_room_and_only_the_second_is_reported(laptop: ShortLaptop) -> None:
    laptop.split(OTHER_BATCH)
    laptop.take(OTHER_BATCH)
    laptop.store.free_bytes = 2 * GIB + 36 * PHOTO_BYTES

    laptop.start()

    (listed,) = _listed(laptop)
    assert (listed.batch, listed.room_needed, listed.room_free_above_floor) == (
        OTHER_BATCH,
        12 * PHOTO_BYTES,
        0,
    )
    assert laptop.held() == 36


def test_room_for_one_batch_ends_only_the_report_of_the_batch_that_downloads(
    laptop: ShortLaptop,
) -> None:
    laptop.split(OTHER_BATCH)
    laptop.take(OTHER_BATCH)
    laptop.start()
    laptop.store.free_bytes = 2 * GIB + PHOTOS // 2 * PHOTO_BYTES

    laptop.start()
    laptop.start()

    assert [listed.batch for listed in _listed(laptop)] == [OTHER_BATCH]
    assert len(laptop.reports()) == 3
    assert laptop.held() == PHOTOS // 2


def test_a_batch_taken_while_a_download_runs_is_reported_at_once(laptop: ShortLaptop) -> None:
    busy = BusyApart()
    busy.busy.add(DOWNLOAD_WORK)

    laptop.start(busy)

    assert _listed(laptop) == [_REPORT]


@pytest.mark.parametrize(
    ("running", "reported"),
    [(True, BATCH), (False, OTHER_BATCH)],
    ids=["a download runs", "none runs"],
)
def test_a_batch_taken_while_a_download_runs_comes_after_the_one_that_arrives(
    laptop: ShortLaptop, *, running: bool, reported: BatchId
) -> None:
    # BATCH sorts first, and her take of it now is newer than the take of OTHER_BATCH.
    laptop.split(OTHER_BATCH)
    laptop.take(OTHER_BATCH)
    laptop.take()
    laptop.store.free_bytes = 2 * GIB + PHOTOS // 2 * PHOTO_BYTES
    busy = BusyApart()
    if running:
        busy.busy.add(DOWNLOAD_WORK)

    laptop.start(busy)

    assert [listed.batch for listed in _listed(laptop)] == [reported]


def _cancel_the_first_download(laptop: ShortLaptop) -> None:
    """Take her first batch's media with ample room, and cancel at the second file."""

    def cancel() -> None:
        (task,) = (each for each in laptop.world.tasks() if each.kind is TaskKind.DOWNLOAD)
        laptop.world.shell.service.cancel_task(HOLDER, task.task)

    laptop.store.free_bytes = 2 * GIB + NEEDED
    laptop.cloud.meanwhile[1] = cancel
    laptop.start()


def test_a_cancelled_download_still_reports_what_has_no_room(laptop: ShortLaptop) -> None:
    _cancel_the_first_download(laptop)
    laptop.store.free_bytes = _ROOM

    laptop.start()

    (task,) = (each for each in laptop.world.tasks() if each.kind is TaskKind.DOWNLOAD)
    (report,) = laptop.reports()
    assert task.state is TaskState.CANCELLED
    assert report.body["room_needed"] == (PHOTOS - laptop.held()) * PHOTO_BYTES


def test_a_cancelled_take_leaves_the_room_to_the_one_that_downloads(laptop: ShortLaptop) -> None:
    laptop.split(OTHER_BATCH)
    _cancel_the_first_download(laptop)
    laptop.take(OTHER_BATCH)
    laptop.store.free_bytes = 2 * GIB + PHOTOS // 2 * PHOTO_BYTES

    laptop.start()

    assert [listed.batch for listed in _listed(laptop)] == [BATCH]


def test_a_file_that_two_batches_need_takes_its_room_once(laptop: ShortLaptop) -> None:
    laptop.assignments.batches[OTHER_BATCH] = set(laptop.assignments.batches[BATCH])
    laptop.take(OTHER_BATCH)
    laptop.store.free_bytes = 2 * GIB + NEEDED

    laptop.start()

    assert laptop.reports() == []


def test_the_files_after_the_first_that_does_not_fit_wait_too(laptop: ShortLaptop) -> None:
    # The first file of the run alone needs more than the room, and the others would fit.
    first = min(row.id for row in laptop.world.card_media())
    with laptop.world.own.transaction():
        MediaRow.update(size_bytes=NEEDED).where(MediaRow.id == first).execute()
    laptop.store.free_bytes = 2 * GIB + NEEDED - 1

    laptop.start()

    (listed,) = _listed(laptop)
    assert (listed.sequences_waiting, listed.room_needed, laptop.held()) == (
        SEQUENCES,
        NEEDED + (PHOTOS - 1) * PHOTO_BYTES,
        0,
    )


def test_the_files_that_leave_free_their_room_before_the_report(laptop: ShortLaptop) -> None:
    laptop.split(OTHER_BATCH)
    laptop.store.free_bytes = 2 * GIB + PHOTOS // 2 * PHOTO_BYTES
    laptop.start()
    laptop.assignments.open.remove((HOLDER, BATCH))
    laptop.take(OTHER_BATCH)

    laptop.start()

    assert laptop.reports() == []
    assert laptop.held() == PHOTOS // 2


def test_a_person_who_lost_her_access_reports_nothing(laptop: ShortLaptop) -> None:
    computers = FakeComputers(people={laptop.world.ports.key: HOLDER}, removed={HOLDER})
    laptop.world.ports = dataclasses.replace(laptop.world.ports, computers=computers)

    laptop.start()

    assert laptop.reports() == []


def test_a_batch_taken_again_is_reported_again(laptop: ShortLaptop) -> None:
    _report(laptop)
    laptop.take()

    laptop.start()

    first, second = laptop.reports()
    assert first.body["assignment"] != second.body["assignment"]


def test_a_computer_ends_no_report_that_another_computer_wrote(laptop: ShortLaptop) -> None:
    report = _report(laptop)
    # Her other computer reports the same assignment, and its record arrives after this one's.
    other = report.model_copy(update={"identifier": new_record_id(START), "key": SECOND_COMPUTER})
    # Both arrive, since a record that still waits is handed again after each catch-up.
    _land(laptop.world, report, 4)
    _land(laptop.world, other, 5)
    laptop.store.free_bytes = 2 * GIB + NEEDED

    laptop.start()

    assert len(laptop.reports()) == 1
    assert _listed(laptop) == [_REPORT]


def test_a_report_that_does_not_count_lists_nothing(tmp_path: Path, laptop: ShortLaptop) -> None:
    report = _report(laptop)
    with MediaWorld.open(tmp_path / "coordinator") as office:
        assignments = FakeAssignments(open={(HOLDER, BATCH)})
        office.ports = dataclasses.replace(office.ports, assignments=assignments)
        office.service = type(office.service)(office.own, office.ports)

        _land(office, report, 1, Verdict.NOT_COUNTED)

        assert office.service.list_media_shortfalls(COORDINATOR) == []


@pytest.mark.parametrize(
    "elsewhere",
    [{"batch": str(OTHER_BATCH)}, {"person": str(OTHER_HOLDER)}],
    ids=["another batch", "another person"],
)
def test_the_end_of_one_report_leaves_the_other_reports(
    laptop: ShortLaptop, elsewhere: dict[str, str]
) -> None:
    report = _report(laptop)
    other = _like(report, **elsewhere)
    laptop.assignments.open.update({(HOLDER, OTHER_BATCH), (OTHER_HOLDER, BATCH)})
    _land(laptop.world, report, 1)
    _land(laptop.world, other, 2)

    _land(laptop.world, _like(report, sequences_waiting=0), 3)

    (left,) = _listed(laptop)
    assert (str(left.person), str(left.batch)) == (
        elsewhere.get("person", str(HOLDER)),
        elsewhere.get("batch", str(BATCH)),
    )


def test_a_body_that_pacha_cannot_read_holds_back_no_later_report(
    tmp_path: Path, laptop: ShortLaptop
) -> None:
    report = _report(laptop)
    unreadable = report.model_copy(update={"identifier": new_record_id(START), "body": {}})
    with MediaWorld.open(tmp_path / "coordinator") as office:
        office.ports = dataclasses.replace(
            office.ports, assignments=FakeAssignments(open={(HOLDER, BATCH)})
        )
        office.service = type(office.service)(office.own, office.ports)

        _land(office, unreadable, 1)
        _land(office, report, 2)

        assert office.service.list_media_shortfalls(COORDINATOR) == [_REPORT]


def test_a_waiting_report_that_the_arrival_check_refuses_leaves_the_list(
    laptop: ShortLaptop,
) -> None:
    report = _report(laptop)
    waiting = _listed(laptop)

    _land(laptop.world, report, 1, Verdict.NOT_COUNTED)

    assert (waiting, _listed(laptop)) == ([_REPORT], [])


def test_a_refused_report_tells_nobody_in_the_shell(tmp_path: Path, laptop: ShortLaptop) -> None:
    report = _report(laptop)
    with MediaWorld.open(tmp_path / "coordinator") as office, shell_in(tmp_path) as shell:
        audience = FakeAudience(coordinator_set=frozenset({COORDINATOR}))
        office.outbox.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)

        _land(office, report, 1, Verdict.NOT_COUNTED)

        assert shell.service.list_notices(COORDINATOR, None) == []


def test_a_computer_whose_key_has_no_person_reports_nothing(laptop: ShortLaptop) -> None:
    laptop.world.ports = dataclasses.replace(laptop.world.ports, computers=FakeComputers(people={}))
    laptop.world.service = type(laptop.world.service)(laptop.world.own, laptop.world.ports)

    laptop.start()

    assert laptop.reports() == []
