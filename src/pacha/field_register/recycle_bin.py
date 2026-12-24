"""The register's recycle bin, «Papelera», which erases the kept answers once their days end.

A coordinator's «no» to the yearly line sends the typed notes and recordings to the bin with the
time they entered it (UC-51 V6.3). The bin holds them, still restorable, for the organisation's
setting of days, 30 at the start; PACHA then erases them as «Borrar el archivo» does: each row
stays, marked erased, and its text goes (D-956, D-968). No person acts at that moment, so the
erasure writes no record (D-1056). Every computer derives it from the same records and the
trusted time, and dates it at the end of the bin's days instead of the moment it runs, so every
computer writes the same row whenever it runs.
"""

import datetime as dt
from typing import TYPE_CHECKING, Final, cast

from pacha.field_register.domain import KeptAnswer
from pacha.field_register.ports import Organisations
from pacha.field_register.records import entity_of
from pacha.field_register.tables import KeptAnswerRow
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.services import TrustedClock

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable


OUT_OF_USE: Final = frozenset({FileState.IN_THE_RECYCLE_BIN, FileState.ERASED})
"""The states of a kept answer that has left use already, so a yearly «no» leaves it (D-968)."""


def erased_from_bin(kept: KeptAnswer, now: dt.datetime, days: int) -> KeptAnswer | None:
    """Give a kept answer as the bin leaves it at a time, or None when the bin changes nothing.

    The days count as whole periods of 24 hours from the bin's time in UTC, so a computer's
    change to summer time moves no erasure. An answer erases once those days have passed in
    full: one binned on 4 November at 10:00 UTC with 30 days erases at 10:00 on 4 December.

    Args:
        kept: The kept answer, as the register's file holds it.
        now: The trusted time.
        days: How many days the bin holds a file, the organisation's setting (D-968).

    Returns:
        The answer erased, dated at the end of its days and without its text, once those days
        have passed; an erased answer that still holds a text, without it; otherwise None. A
        recording keeps its fingerprint, so the part that removes an erased file from the cloud
        store can still find the file (D-956); no part does so yet.

    Raises:
        ValueError: When the days are fewer than zero, since a file cannot leave the bin before
            it entered.
    """
    if days < 0:
        message = f"the bin holds a file for zero days or more, not {days} (D-968)"
        raise ValueError(message)
    if kept.file_state is FileState.ERASED:
        # The record for coordinators travels in its own folder and may arrive after the
        # erasure. Its handler (RowHandler) then writes the text back over the row, so the bin
        # drops the text again: an erased answer keeps no text (D-956).
        return None if kept.text is None else kept.change_text(None)
    if kept.file_state is not FileState.IN_THE_RECYCLE_BIN or kept.file_state_since is None:
        return None
    ends = kept.file_state_since + dt.timedelta(days=days)
    if now < ends:
        return None
    # The design's basic command sets the file's state and its time together, whichever state.
    return kept.send_to_bin(FileState.ERASED, ends).change_text(None)


class RecycleBin:
    """Erases the kept answers whose days in «Papelera» have passed, in the register's own file.

    The core runs it at each start, once every subscriber has caught up, and before each call
    of the local API (pacha.local_api.core). It changes the rows only, so a replay of the record
    files brings the binned rows back, and the next run erases them again with the same dates.

    A scan of the kept answers costs about 5 ms over 20,000 rows, too much before every call, so
    the bin remembers what it saw. While the register's file stays unchanged, only the time can
    end a wait, and the bin reads the clock and the setting only while an answer waits.
    """

    def __init__(self, own: OwnRows, clock: TrustedClock, organisations: Organisations) -> None:
        """Keep the register's file, the trusted clock and the organisation's setting.

        Args:
            own: The module's own file, open for writing (D-1057).
            clock: The trusted clock (D-371).
            organisations: The organisation, whose setting gives the bin's days (D-968).
        """
        self._own = own
        self._clock = clock
        self._organisations = organisations
        # The count of rows that the file's connection has changed when the bin last scanned,
        # and the earliest time that a kept answer then in the bin entered it.
        self._seen: int | None = None
        self._waiting_since: dt.datetime | None = None

    def erase_due(self) -> int:
        """Erase each kept answer whose days in the bin have passed by the trusted time.

        When the trusted clock has no time to give, its refusal reaches the caller while an
        answer waits, and no row changes.

        Returns:
            How many kept answers changed.
        """
        if self._changes() == self._seen and not self._wait_ended():
            return 0
        with self._own.bound():
            rows = KeptAnswerRow.select().where(
                (KeptAnswerRow.file_state == FileState.IN_THE_RECYCLE_BIN.value)
                | (
                    (KeptAnswerRow.file_state == FileState.ERASED.value)
                    & KeptAnswerRow.text.is_null(is_null=False)
                )
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            held = [entity_of(KeptAnswer, row) for row in rows]
        erased: list[KeptAnswer] = []
        if held:
            now = self._clock.now()
            days = self._organisations.recycle_bin_days()
            erased = [
                changed
                for kept in held
                if (changed := erased_from_bin(kept, now, days)) is not None
            ]
        if erased:
            with self._own.transaction():
                for kept in erased:
                    KeptAnswerRow.update(
                        text=kept.text,
                        file_state=kept.file_state.value,
                        file_state_since=to_column(kept.file_state_since),
                    ).where(KeptAnswerRow.id == str(kept.id)).execute()
        # An answer erased in this run still counts as waiting, so the next call scans once
        # more and finds it gone; an erasure is rare, and the rule stays in one place.
        self._waiting_since = min(
            (
                kept.file_state_since
                for kept in held
                if kept.file_state is FileState.IN_THE_RECYCLE_BIN
                and kept.file_state_since is not None
            ),
            default=None,
        )
        self._seen = self._changes()
        return len(erased)

    def _changes(self) -> int:
        """Give how many rows the file's one connection has changed since it opened.

        Only the Field register writes its file, through this connection on the core's thread
        (D-1057), so a record that bins an answer or writes a text back raises the count.
        """
        # Peewee's stubs leave connection() untyped, so the cast names what it returns.
        connect = cast("Callable[[], sqlite3.Connection]", self._own.database.connection)
        return connect().total_changes

    def _wait_ended(self) -> bool:
        """Tell whether the earliest answer in the bin has reached the end of its days."""
        if self._waiting_since is None:
            return False
        days = self._organisations.recycle_bin_days()
        return self._clock.now() >= self._waiting_since + dt.timedelta(days=days)
