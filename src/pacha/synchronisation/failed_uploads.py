"""The files that fail their check right after an upload, and when PACHA stops sending one.

PACHA checks each medium and each weekly bundle against the hash that the storage gives, right
after the upload. A file that fails goes up again from the local copy. After three failures this
computer stops sending the file, keeps its copy, and signs a record that tells the person and
every coordinator which file failed (UC-10 E29, D-971). No other computer sees the failure for
itself, so the notice needs a record.

The count of failures lives in the module's own file. A connection lost between two tries
therefore leaves the count as it was, and the next exchange goes on from it. A person who retries
a card's failed upload, or starts a cancelled one again, gives each stopped medium of the card
three new tries (UC-50 E1.2, V2, V5). So does an update of PACHA that drops a failed upload from
her list, since she can no longer retry it (S2 of D-1061). A weekly bundle has no task in her
list, so this computer never sends a stopped bundle again, and another coordinator's computer may
pack the week.
"""

from collections.abc import Iterable
from typing import Final, Protocol

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.services import RecordOutbox
from pacha.synchronisation.records import UPLOAD_FAILURE, RecordMaker, UploadFailureBody

UPLOAD_TRIES: Final = 3
"""How many times a file may fail its check before PACHA stops sending it (D-971)."""


class FailureReports(Protocol):
    """Writes the record of a file that this computer stopped sending."""

    def write(self, author: PersonId, path: str, medium: MediaId | None) -> None:
        """Write the record of one stopped file.

        Args:
            author: The person whose computer stopped sending the file.
            path: The file's path: a medium's inside the media folder, a bundle's in the store.
            medium: The medium that failed; None for a weekly bundle.
        """


class OutboxFailureReports(FailureReports):
    """Signs the record of a stopped file and lets the next exchange send it."""

    def __init__(self, maker: RecordMaker, outbox: RecordOutbox, bus: RecordBus) -> None:
        """Write the records with this computer's key.

        Args:
            maker: Makes the record with this computer's key and the trusted clock (D-371).
            outbox: The records that wait to be sent.
            bus: The event bus, which learns of the record once the outbox holds it.
        """
        self._maker = maker
        self._outbox = outbox
        self._bus = bus

    def write(self, author: PersonId, path: str, medium: MediaId | None) -> None:
        """Append the record to the outbox, then hand it to the bus.

        Args:
            author: The person whose computer stopped sending the file.
            path: The file's path: a medium's inside the media folder, a bundle's in the store.
            medium: The medium that failed; None for a weekly bundle.
        """
        body = UploadFailureBody(path=path, medium=medium)
        record = self._maker.make(UPLOAD_FAILURE, body, author=author)
        self._outbox.append(record)
        # The record reaches the bus only once the outbox holds it, as every act's does (D-577).
        self._bus.hand_on_waiting([record])


class FailedUploads:
    """Counts the failed checks of each file, and reports a file at its third failure (E29).

    A file goes by its path. A week packed again with blanked copies has a path of its own, so
    its bundle starts a count of its own (UC-10 V7.6).
    """

    def __init__(self, own: OwnFile, reports: FailureReports) -> None:
        """Keep the counts in the module's own file.

        Args:
            own: The module's own file, open for writing.
            reports: Writes the record of each file that PACHA stops sending.
        """
        self._own = own
        self._reports = reports

    def tries_left(self, path: str) -> int:
        """Give how many more times a file may go up.

        Args:
            path: The file's path.

        Returns:
            Three for a file that never failed, down to zero for one that PACHA stopped sending.
        """
        row = self._own.connection.execute(
            "SELECT failures FROM failed_upload WHERE path = ?", (path,)
        ).fetchone()
        return UPLOAD_TRIES if row is None else UPLOAD_TRIES - int(row[0])

    def count(self, author: PersonId, path: str, medium: MediaId | None = None) -> None:
        """Count one more failed check of a file, and report the file at its third failure.

        The report comes before the count. A stop between the two repeats the last try and the
        report, while the other order would leave a stopped file that nobody hears of (D-577).

        Args:
            author: The person of this computer.
            path: The file's path.
            medium: The medium that failed; None for a weekly bundle.
        """
        if self.tries_left(path) == 1:
            self._reports.write(author, path, medium)
        with self._own.connection:
            self._own.connection.execute(
                "INSERT INTO failed_upload (path, failures) VALUES (?, 1)"
                " ON CONFLICT (path) DO UPDATE SET failures = failures + 1",
                (path,),
            )

    def forget(self, paths: Iterable[str]) -> None:
        """Give files their three tries again, such as those of an upload that its person retried.

        Args:
            paths: The paths of the files.
        """
        with self._own.connection:
            self._own.connection.executemany(
                "DELETE FROM failed_upload WHERE path = ?", [(path,) for path in paths]
            )
