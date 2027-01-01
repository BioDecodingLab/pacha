"""The notices that no counted record carries, which two modules hand to the shell.

A full store, a store whose room runs out and a shared drive near its item limit concern every
coordinator, and each coordinator's computer finds the state at her own exchange (UC-10 E3.2,
E27.1; D-591). So does a record file that fails the arrival check (UC-10 E13 to E16, E21, E22),
and so does a medium that is missing or altered, a file that no import names and a deleted file
that came back, which the check of Media finds (UC-10 E20.1, E24.1). A computer's clock that is
more than two minutes off concerns its own person, whom PACHA reminds at each check of the time
(UC-10 E19.2, D-371). Three days without a file from any coordinator's computer concern every
member, and her own computer's exchange finds the silence and ends its notice once such a file
arrives (UC-10 E28, D-908). No record carries these findings, so the exchange, the core's start
and the check of Media hand each notice here, and only the shell's code writes the shell's file
(D-1057, D-1059).

A new computer key also concerns the coordinators before any record of it counts. Its
registration waits, unapplied, until a coordinator's computer countersigns the key, so the
exchange hands its notice here too (UC-10 E12.3, UC-44 V4.1, D-954).
"""

import uuid
from typing import Final

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import NoticeId, PersonId
from pacha.shared_kernel.services import TrustedClock

# The notice's identifier comes from its kind, its person and its occasion: the episode of the
# store's state or of the clock, the file that failed the check, the episode of a finding on a
# medium, the time of the coordinators' last file, or the new computer key. Each exchange of one
# occasion therefore lists the notice once, and a rebuilt file lists it again unread.
_STORE_NOTICES: Final = uuid.UUID("5d0c9f6e-2a41-4b8e-9c37-81e4a6f2b0d3")


def notice_of_occasion(person: PersonId, kind: NoticeKind, occasion: str) -> NoticeId:
    """Name a notice by its person, kind and occasion, so one occasion lists it once.

    A reaction to a record names its notice so too when an exchange may have listed the notice
    before the record counted. Both then name one notice, and its read mark holds for both.

    Args:
        person: The person whom the notice tells.
        kind: What the notice is.
        occasion: What the notice is about, such as the fingerprint of a new computer key.

    Returns:
        The same identifier for the same person, kind and occasion.
    """
    return NoticeId(uuid.uuid5(_STORE_NOTICES, f"{kind.value}|{person}|{occasion}"))


class ShellStoreNotices:
    """Lists the notices that no counted record carries in the shell's file, and ends one kind.

    It serves the port ``StoreNotices`` of Synchronisation and membership and the port
    ``FindingNotices`` of Media, whose ``tell`` takes the same arguments.
    """

    def __init__(self, own: OwnFile, clock: TrustedClock) -> None:
        """Write the notices into the shell's file.

        Args:
            own: The shell's own file, open for writing.
            clock: The trusted time, which dates each notice (D-371).
        """
        self._own = own
        self._clock = clock

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        """List a notice for this computer's person, unless this occasion already listed it.

        Args:
            person: The person of this computer: a coordinator for the room, the files and a new
                computer key, and any member for the clock, the coordinators' silence and the
                refusal of her own computer's key.
            kind: StoreFull, RoomRunningOut or ItemsRemaining for the room; RecordFileRejected,
                RecordFileMissing, FileNameMismatch or MisplacedFile for a record file;
                MediumMissingOrAltered, UnimportedFile or CopyRemoved for a medium file;
                ComputerAdded for a new computer key whose registration waits;
                KeyRegistrationRefused for one that was refused; ClockOff for the clock;
                NoCoordinatorSynchronised for the coordinators' silence.
            text: What the notice names, such as the items that remain, the clock's error in
                whole seconds, or the person of a new key with the command that made it; None for
                nothing.
            occasion: Names what the notice is about, such as the time the store became full, the
                time of the first check that found the clock off, the key, folder and number of a
                record file, the problem, the finding and the time of the run that first found
                it, the time of the coordinators' last file, or the new key's fingerprint.
        """
        notice = str(notice_of_occasion(person, kind, occasion))
        raised_at = to_column(self._clock.now())
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO notice (id, notice, person, read, kind, text, raised_at)"
                " VALUES (?, ?, ?, 0, ?, ?, ?)",
                (notice, notice, str(person), kind.value, text, raised_at),
            )

    def lists(self, person: PersonId, kind: NoticeKind, occasion: str) -> bool:
        """Tell whether this occasion already listed its notice, read or unread.

        Args:
            person: The person of this computer.
            kind: The notice's kind.
            occasion: What the notice is about, as ``tell`` takes it.

        Returns:
            Whether the person's list holds the notice.
        """
        notice = str(notice_of_occasion(person, kind, occasion))
        row = self._own.connection.execute("SELECT 1 FROM notice WHERE id = ?", (notice,))
        return row.fetchone() is not None

    def end(self, person: PersonId, kind: NoticeKind, *, spared: str) -> None:
        """Take a person's notices of one kind off her list, once what they name is over.

        Args:
            person: The person of this computer.
            kind: NoCoordinatorSynchronised, which ends when a coordinator's file arrives.
            spared: The latest occasion, whose notice stays when it has one.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "DELETE FROM notice WHERE person = ? AND kind = ? AND id <> ?",
                (str(person), kind.value, str(notice_of_occasion(person, kind, spared))),
            )
