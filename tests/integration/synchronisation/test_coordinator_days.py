"""Integration tests for the coordinators' daily record and the notice of three silent days.

Greta coordinates, and Nadia annotates (the people are invented). Their computers exchange through
one fake store, and each keeps its own SQLite file (UC-10 E28, D-908, D-987). The world's clock
starts on Monday 7 January 2030 at 09:30 in UTC.
"""

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.shared_kernel.enumerations import NoticeKind, Role, SynchronisationScope
from pacha.shared_kernel.enumerations import SynchronisationTrigger as Trigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.coordinator_days import CoordinatorDays
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState, ReceivedFile
from pacha.synchronisation.records import COORDINATOR_DAY, UPLOAD_FAILURE, RecordMaker
from tests.support.exchange_world import SHARED, Computer, RoomWatchParts, World, world_in
from tests.support.membership import found, grant, person_of, put, revoke, sign_up
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom, KeptNotices

if TYPE_CHECKING:
    from pydantic import JsonValue

_SILENT: Final = NoticeKind.NO_COORDINATOR_SYNCHRONISED
_MINUTE: Final = 1
_HOUR: Final = 60
_DAY: Final = 24 * _HOUR
_TO_MIDNIGHT: Final = 14 * _HOUR + 30
_COORDINATORS: Final = "coordinators"
_NEWER_FORMAT: Final = 2


@dataclass(frozen=True)
class _Office:
    """The two computers, with what Nadia's shell would list."""

    world: World
    greta: Computer
    nadia: Computer
    told: KeptNotices
    room: FakeRoom

    def days_signed(self, computer: Computer) -> int:
        """Count the computer's daily records that reached Greta's or Nadia's computer."""
        return len(
            {
                item.record.identifier
                for reader in (self.greta, self.nadia)
                for item in reader.arrived()
                if item.record.type == COORDINATOR_DAY and item.record.key == computer.key
            }
        )

    def days_of(self, computer: Computer) -> CoordinatorDays:
        """Give the rule over a computer's file, without the rest of its exchange."""
        return CoordinatorDays(
            own=computer.own,
            folders=FolderList((SHARED,)),
            outbox=computer.outbox,
            bus=computer.bus,
            clock=computer.clock,
            maker=RecordMaker(computer.clock, computer.key),
            notices=self.told,
        )

    def note_file(self, reader: Computer, sender: Computer, folder: str, state: FileState) -> None:
        """Note, on the reader's computer, a file that the sender's computer sent just now."""
        now = self.world.clock.now()
        reader.store.note_file(
            ReceivedFile(
                path=_path_of(sender, folder),
                key=sender.key,
                folder=folder,
                number=99,
                fingerprint=None,
                state=state,
                reason=None,
                arrived_at=now if state is FileState.ACCEPTED else None,
                seen_at=now,
                content=None,
            )
        )


def _path_of(sender: Computer, folder: str) -> str:
    return f"{folder}/records/2030-01-10/093000-{sender.key[:16]}-0099.jsonl"


def _run(computer: Computer) -> None:
    computer.service.synchronise(
        computer.author, Trigger.CLOCK, SynchronisationScope.RECORDS_AND_MEDIA
    )


@pytest.fixture
def office(tmp_path: Path) -> Iterator[_Office]:
    with world_in(tmp_path / "world") as world:
        world.acts = MembershipCheck()
        told, room = KeptNotices(), FakeRoom(ROOMY)
        # The notices of a full store go elsewhere, so a test reads the silence alone.
        parts = RoomWatchParts(room, KeptNotices())
        greta = world.computer(
            "greta", author=person_of("greta"), reacts=True, days=True, room=parts
        )
        nadia = world.computer(
            "nadia", author=person_of("nadia"), reacts=True, days=True, room=parts, notices=told
        )
        found(greta)
        grant(greta, greta.author, Role.COORDINATOR, world.clock.now())
        sign_up(nadia)
        grant(greta, nadia.author, Role.ANNOTATOR, world.clock.now())
        for computer in (greta, nadia, greta, nadia):
            _run(computer)
        yield _Office(world, greta, nadia, told, room)


def test_only_a_coordinator_signs_and_once_on_each_day_in_utc_without_a_file(
    office: _Office,
) -> None:
    signed: list[int] = []
    for minutes in (_TO_MIDNIGHT - _MINUTE, _MINUTE, _DAY - _MINUTE, _MINUTE):
        office.world.advance(minutes)
        _run(office.greta)
        _run(office.nadia)
        signed.append(office.days_signed(office.greta))

    assert signed == [0, 1, 1, 2]
    assert office.days_signed(office.nadia) == 0


def test_a_day_that_only_receives_is_signed_less_than_24_hours_after_an_act(
    office: _Office,
) -> None:
    office.world.advance(7 * _HOUR + 30)
    office.greta.append(1)
    _run(office.greta)
    office.world.advance(16 * _HOUR)
    for _ in range(16):
        _run(office.greta)
        office.world.advance(30)

    _run(office.nadia)

    # Greta acted on Monday at 17:00, and her computer only received on Tuesday from 09:00 on.
    days = [
        item.record.body for item in office.nadia.arrived() if item.record.type == COORDINATOR_DAY
    ]
    assert days == [{"day": "2030-01-08"}]


@pytest.mark.parametrize(
    ("sender", "folder", "state"),
    [
        ("greta", _COORDINATORS, FileState.ACCEPTED),
        ("greta", SHARED.folder, FileState.REJECTED),
        ("nadia", SHARED.folder, FileState.ACCEPTED),
    ],
    ids=["in the coordinators' folder", "rejected", "another coordinator's"],
)
def test_a_file_that_is_not_her_own_shared_one_leaves_the_day_to_sign(
    office: _Office, sender: str, folder: str, state: FileState
) -> None:
    grant(office.greta, office.nadia.author, Role.COORDINATOR, office.world.clock.now())
    # A computer sends once in 15 minutes at most, and its own records arrive an exchange later.
    for _ in range(2):
        office.world.advance(20)
        _run(office.greta)
    office.world.advance(_DAY)
    office.note_file(office.greta, office.world.computers[sender], folder, state)

    office.days_of(office.greta).sign(office.greta.author)

    waiting = [record.type for record in office.greta.outbox.records_for(SHARED)]
    assert waiting == [COORDINATOR_DAY]


def test_a_day_with_an_act_to_send_adds_no_daily_record(office: _Office) -> None:
    office.world.advance(2 * _DAY)
    revoke(office.greta, office.nadia.key)

    _run(office.greta)

    assert office.days_signed(office.greta) == 0


def test_the_notice_comes_on_the_third_day_and_ends_with_the_coordinators_next_file(
    office: _Office,
) -> None:
    office.world.advance(3 * _DAY - _MINUTE)
    _run(office.nadia)
    a_minute_early = office.told.episodes(_SILENT)
    office.world.advance(_MINUTE)
    _run(office.nadia)
    on_the_third_day = office.told.episodes(_SILENT)

    _run(office.greta)
    _run(office.nadia)

    assert a_minute_early == set()
    assert len(on_the_third_day) == 1
    assert office.told.episodes(_SILENT) == set()


def test_a_file_that_waits_for_its_stamps_shows_that_the_coordinator_synchronised(
    office: _Office,
) -> None:
    office.world.advance(2 * _DAY)
    office.world.silence_notaries()
    _run(office.greta)
    _run(office.nadia)
    office.world.advance(2 * _DAY)

    _run(office.nadia)

    assert office.told.episodes(_SILENT) == set()


@pytest.mark.parametrize(
    ("folder", "state"),
    [(_COORDINATORS, FileState.ACCEPTED), (SHARED.folder, FileState.REJECTED)],
    ids=["in the coordinators' folder", "rejected"],
)
def test_a_file_that_proves_no_coordinators_exchange_leaves_the_notice(
    office: _Office, folder: str, state: FileState
) -> None:
    office.world.advance(3 * _DAY)
    _run(office.nadia)
    before = office.told.episodes(_SILENT)
    office.note_file(office.nadia, office.greta, folder, state)

    office.days_of(office.nadia).tell(office.nadia.author)

    assert len(before) == 1
    assert office.told.episodes(_SILENT) == before


@pytest.mark.parametrize(
    ("sender", "folder", "ends"),
    [
        ("greta", SHARED.folder, True),
        ("nadia", SHARED.folder, False),
        ("greta", _COORDINATORS, False),
    ],
    ids=["a coordinator's", "a member's", "in the coordinators' folder"],
)
def test_a_coordinators_file_in_a_format_still_unreadable_here_ends_the_notice(
    office: _Office, sender: str, folder: str, *, ends: bool
) -> None:
    office.world.advance(3 * _DAY)
    _run(office.nadia)
    before = office.told.episodes(_SILENT)
    path = _path_of(office.world.computers[sender], folder)
    office.nadia.store.leave_unread(path, _NEWER_FORMAT, office.world.clock.now())

    office.days_of(office.nadia).tell(office.nadia.author)

    assert len(before) == 1
    assert office.told.episodes(_SILENT) == (set() if ends else before)


def test_a_full_store_tells_of_no_silence_while_the_coordinators_record_waits(
    office: _Office,
) -> None:
    office.room.reading = RESERVE_LEFT
    for _ in range(4):
        office.world.advance(_DAY)
        _run(office.greta)
        _run(office.nadia)

    waiting = [record.type for record in office.greta.outbox.records_for(SHARED)]
    assert waiting == [COORDINATOR_DAY]
    assert office.told.episodes(_SILENT) == set()


def test_a_second_silence_takes_the_place_of_the_notice_of_the_first(office: _Office) -> None:
    office.world.advance(4 * _DAY)
    _run(office.nadia)
    first = office.told.episodes(_SILENT)
    _run(office.greta)
    office.world.advance(4 * _DAY)

    _run(office.nadia)

    second = office.told.episodes(_SILENT)
    assert len(second) == 1
    assert second != first


def test_a_computer_that_was_offline_itself_tells_of_no_silence(office: _Office) -> None:
    office.world.advance(4 * _DAY)
    office.world.store.unreachable = True

    _run(office.nadia)

    assert office.told.episodes(_SILENT) == set()


def test_a_members_own_files_never_end_the_silence(office: _Office) -> None:
    office.world.advance(2 * _DAY)
    office.nadia.append(1)
    _run(office.nadia)
    office.world.advance(_DAY + _MINUTE)

    _run(office.nadia)

    (last,) = office.told.episodes(_SILENT)
    assert office.world.clock.now() - dt.datetime.fromisoformat(last) > dt.timedelta(days=3)


def test_a_daily_record_that_a_member_signs_counts_on_no_computer(office: _Office) -> None:
    office.world.advance(20)
    forged = put(office.nadia, COORDINATOR_DAY, {"day": "2030-01-07"})
    _run(office.nadia)
    office.world.advance(20)

    _run(office.greta)

    (arrived,) = [
        item.record
        for item in office.greta.arrived()
        if item.record.identifier == forged.identifier
    ]
    assert arrived.verdict is Verdict.NOT_COUNTED


def test_a_failed_upload_that_an_annotator_reports_counts_on_a_coordinators_computer(
    office: _Office,
) -> None:
    body: dict[str, JsonValue] = {"path": "CAM03_R1/DCIM/05150001.JPG", "medium": None}
    office.world.advance(20)
    report = put(office.nadia, UPLOAD_FAILURE, body)
    _run(office.nadia)
    office.world.advance(20)

    _run(office.greta)

    verdicts = [
        item.record.verdict
        for item in office.greta.arrived()
        if item.record.identifier == report.identifier
    ]
    assert verdicts == [Verdict.COUNTS]
