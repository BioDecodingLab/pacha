"""The report of an assignment's media that do not fit on its holder's computer (UC-07 E8).

Only the holder's computer knows that her media do not fit, and the coordinators decide whether to
wait or to replace her. That computer therefore writes a record, which travels to every computer,
and a later record with no sequence waiting ends the report. The design names no record for it, so
the arbiter ruled this one on 24 December 2026, reopenable (D-1114).

The report holds only the files that do not fit. The takes share the room above the floor in the
order in which a run brings them, and a run stops at the first file that does not fit (D-593).

A computer writes one report for each assignment and writes it again for none, so the coordinators
read one notice and the figures are those of the refusal. It ends only a report that it wrote,
because another computer of the same person may still lack room.
"""

# pylint: disable=duplicate-code  # The body holds the figures of the MediaShortfall DTO.

import dataclasses
import json
from collections.abc import Mapping
from typing import Final

import peewee
from pydantic import ValidationError

from pacha.media.ports import MediaPorts
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.tables import CardMediumRow, MediaShortfallRow
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey

SHORTFALL: Final = "MediaShortfall"
"""The record type of a report, and of the later record that ends it."""

_VERSION: Final = 1
# SQLite caps the parameters of one statement, so a long list of media goes in parts.
_CHUNK: Final = 500


class ShortfallBody(FrozenModel):
    """The body of a MediaShortfall record.

    Attributes:
        assignment: The take or assignment record whose media did not fit.
        person: The holder of the assignment.
        batch: The batch.
        sequences_waiting: The sequences that wait for media; 0 once the media fit.
        room_needed: The bytes that the media which do not fit need.
        room_free_above_floor: The bytes free above the floor of 2 GB once the media that fit
            have arrived, and 0 below the floor (D-593).
    """

    assignment: RecordId
    person: PersonId
    batch: BatchId
    sequences_waiting: int
    room_needed: int
    room_free_above_floor: int


@dataclasses.dataclass(frozen=True, slots=True)
class Lack:
    """What one open assignment still lacks in this computer's local store.

    Attributes:
        assignment: The take or assignment record that gave the person the batch here.
        holder: The person who holds the batch.
        batch: The batch.
        sizes: The size in bytes of each medium that the store lacks, in the order in which a
            run brings them; empty once all arrived.
    """

    assignment: RecordId
    holder: PersonId
    batch: BatchId
    sizes: Mapping[MediaId, int]


class ShortfallReports:
    """Writes the reports of this computer's person, and ends each once her media fit."""

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Keep the module's file and the ports to the outbox and the local store.

        Args:
            own: The module's own file.
            ports: Media's ports.
        """
        self._own = own
        self._ports = ports

    def update(self, lacking: list[Lack]) -> None:
        """Report each assignment whose missing media do not fit, and end the report of the rest.

        A second run with nothing new writes nothing (QA-9). A disk that does not answer gives no
        room to report, and the next run reports (D-1114).

        Args:
            lacking: What each open assignment of this computer lacks, in the order in which a run
                brings them. Those with nothing missing are included, since their report ends.
        """
        person = self._ports.computers.person_of(self._ports.key)
        if person is None:
            # A record needs an author, and the store has none while the key is unknown.
            return
        try:
            free = self._ports.store.free_space()
        except OSError:
            # The report must not stop the downloads that follow it, and the next run reports.
            return
        left_out, room = _beyond_room(lacking, max(0, free - MINIMUM_FREE_BYTES))
        with self._own.bound():
            due = [body for lack in left_out if (body := self._due(lack, room)) is not None]
        records = [
            make_record(
                self._ports.clock,
                record_type=SHORTFALL,
                version=_VERSION,
                author=person,
                key=self._ports.key,
                body=body.model_dump(mode="json"),
            )
            for body in due
        ]
        # The append hands the records to the subscriber, which writes the rows, so it runs
        # outside the read above.
        if records:
            self._ports.outbox.append(*records)

    def _due(self, lack: Lack, room: int) -> ShortfallBody | None:
        """Give the record that this assignment's report needs now, or None for none.

        ``lack`` holds only the media that do not fit, and ``room`` the bytes then left free.
        """
        row = MediaShortfallRow.get_or_none(
            (MediaShortfallRow.person == str(lack.holder))
            & (MediaShortfallRow.batch == str(lack.batch))
        )
        needed = sum(lack.sizes.values())
        if lack.sizes:
            if row is not None and row.assignment == str(lack.assignment):
                return None
            waiting = _sequences_of(lack.sizes)
        elif row is not None and row.computer == str(self._ports.key):
            waiting, needed = 0, 0
        else:
            return None
        return ShortfallBody(
            assignment=lack.assignment,
            person=lack.holder,
            batch=lack.batch,
            sequences_waiting=waiting,
            room_needed=needed,
            room_free_above_floor=room,
        )


def _beyond_room(lacking: list[Lack], room: int) -> tuple[list[Lack], int]:
    """Keep of each take only the media that a run cannot bring, and give the room then left.

    A run brings the takes in turn and stops at the first file that does not fit above the floor,
    so that file and every later one stay out (D-593). A file that two takes need arrives once.
    With room for 36 files of one size, the first take of 24 gets all of its own, and the second
    keeps 12 out.
    """
    arriving: set[MediaId] = set()
    stopped = False
    left_out: list[Lack] = []
    for lack in lacking:
        rest: dict[MediaId, int] = {}
        for medium, size in lack.sizes.items():
            if medium in arriving:
                continue
            stopped = stopped or size > room
            if stopped:
                rest[medium] = size
            else:
                arriving.add(medium)
                room -= size
        left_out.append(dataclasses.replace(lack, sizes=rest))
    return left_out, room


def _sequences_of(media: Mapping[MediaId, int]) -> int:
    """Count the sequences that hold the media; call it inside ``own.bound()``."""
    identifiers = sorted(map(str, media))
    found: set[str] = set()
    for start in range(0, len(identifiers), _CHUNK):
        rows = CardMediumRow.select(CardMediumRow.sequence).where(
            CardMediumRow.id.in_(identifiers[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
        found.update(str(row.sequence) for row in rows)
    return len(found)


class ShortfallHandler:
    """Keeps one row for each person and batch whose media do not fit (UC-07 E8.1)."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the report's row, or delete it when the record ends the report.

        A second handing writes the same row (C52 of D-1079). A record that does not count writes
        none, and a body that PACHA cannot read holds back no later record.

        Args:
            record: A MediaShortfall record.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The subscriber hands the records in arrival order, which the rows follow.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        try:
            body = ShortfallBody.model_validate_json(json.dumps(dict(record.body)))
        except ValidationError:
            return
        place = (MediaShortfallRow.person == str(body.person)) & (
            MediaShortfallRow.batch == str(body.batch)
        )
        if body.sequences_waiting == 0:
            peewee.ModelDelete(MediaShortfallRow).where(place).execute()
            return
        # pylint: disable-next=no-value-for-parameter  # Peewee fills the database in.
        MediaShortfallRow.insert(
            person=str(body.person),
            batch=str(body.batch),
            assignment=str(body.assignment),
            computer=str(record.key),
            sequences_waiting=body.sequences_waiting,
            room_needed=body.room_needed,
            room_free_above_floor=body.room_free_above_floor,
        ).on_conflict_replace().execute()
