"""Append records to an outbox without end, reporting each one once append has returned.

The integration test of D-577 runs this script in a process of its own and kills that process
while it writes. Each line on standard output names a record whose append returned, which is
the moment PACHA would show the act as saved. The first line of standard input gives the key that
locks the database, in hexadecimal digits (D-880).

Usage: python append_until_killed.py <database> <folder>
"""

import datetime as dt
import sys
import uuid
from itertools import count
from pathlib import Path

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.own_lock import FileKey, unlocked
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.services import MarkedTime, OneFolder, RecordOutbox, TimeMark


class _SteppingClock:
    """A trusted clock that moves one millisecond at each reading, from an invented instant."""

    def __init__(self) -> None:
        self._current = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)

    def now(self) -> dt.datetime:
        """Give the next instant, so that no two records share a time.

        Returns:
            The instant one millisecond after the last one given.
        """
        self._current += dt.timedelta(milliseconds=1)
        return self._current

    def marked_now(self) -> MarkedTime:
        """Give the next instant with the mark of a checked time.

        Returns:
            The instant that ``now`` gives next, marked checked.
        """
        return MarkedTime(self.now(), TimeMark.CHECKED)


def main(database: Path, folder: str, key: FileKey) -> None:
    """Append one record after another until the process is killed.

    Args:
        database: The outbox's SQLite file.
        folder: The text of the folder that every record goes to.
        key: The key that locks the database.
    """
    clock = _SteppingClock()
    author = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
    where = OneFolder(SharedFolder(folder=folder, shared_by="test"))
    with unlocked(database.parent, key), RecordOutbox(database, where) as outbox:
        for number in count():
            record = make_record(
                clock,
                record_type="Answer",
                version=1,
                author=author,
                key=ComputerKeyId("ab" * 32),
                body={"number": number, "species": "tapir"},
            )
            outbox.append(record)
            print(record.identifier, flush=True)  # noqa: T201  # The parent reads this line.


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], FileKey(bytes.fromhex(sys.stdin.readline())))
