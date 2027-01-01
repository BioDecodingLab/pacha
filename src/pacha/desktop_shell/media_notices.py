"""The notice that tells the coordinators that a person's computer lacks room for her media.

It has a module of its own, because ``reactions.py``, which maps each record type to its notices,
reached Pylint's limit of 1,000 lines.
"""

# The reading repeats the fields of the record that the shell reads (C14 of D-1066).
# pylint: disable=duplicate-code  # Neither module may import the other, so the fields repeat.

import json

from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.notice_board import (
    NoticeBoard,
    Reading,
    counted,
    read_body,
)
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import BatchId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


class _ShortfallReading(Reading):
    """What the notice takes from a MediaShortfall record."""

    person: PersonId
    batch: BatchId
    sequences_waiting: int
    room_needed: int
    room_free_above_floor: int


class MediaDidNotFitNotice:
    """Tells the holder and every coordinator that her computer refused media (UC-07 E8.1).

    Only the holder's computer sees the refusal, so its record carries the figures. The record
    that ends the report, with no sequence waiting, tells nobody.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for the holder and for each coordinator at the record's arrival.

        A second handling of the record adds no notice (C52 of D-1079).

        Args:
            record: A MediaShortfall record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(_ShortfallReading, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        if body.sequences_waiting == 0:
            return
        text = json.dumps(
            body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        for person in sorted({body.person, *self._audience.coordinators(arrival)}):
            self._board.tell(record, arrival, person, NoticeKind.MEDIA_DID_NOT_FIT, text=text)
