"""The receiving half of an exchange: look at the cloud, download and check, apply (D-583).

A file counts only after the following, in this order (D-370, D-581, D-590):

1. Its signed last line has arrived whole, so the file reads as a record file.
2. This computer knows the public key of the key its first line names. Until the registration of
   the key arrives, the file waits (UC-10 V6).
3. The Rust check passes the file's signature and its place in its key's series (D-1046).
4. Two notaries' stamps check out, and the later one fixes the file's arrival (D-371). Until
   then the file waits, and its author's next file carries the stamps (D-597).

A record applies once, with the verdict of its own line against its fingerprint. The records of
all files reach the bus in the order of their arrival, never in the order this computer
downloaded them (D-694).
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

from pacha.shared_kernel.record_files import FirstLine, LastLine
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.arrival_check import FileCheck
from pacha.synchronisation.exchange_parts import FolderPlan, SigningKeys
from pacha.synchronisation.exchange_store import (
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.file_parts import (
    RECORDS_FOLDER,
    HalfSentFileError,
    first_line_of,
    last_line_of,
    record_lines_of,
)
from pacha.synchronisation.outgoing import FILE_STAMPS
from pacha.synchronisation.ports import CloudStore, StampChecker
from pacha.synchronisation.stamps import arrival_of

_BLANKED: Final = "its line no longer matches the fingerprint that its author signed"
_UNREADABLE_RECORD: Final = "a record line of the file does not read as a record"
_NOT_UTF8: Final = "the file is not UTF-8 text"
_NO_STAMPS: Final = "the file waits for the stamps of two notaries"
_NO_KEY: Final = "this computer holds no registration of the file's key yet"


@dataclass(frozen=True, slots=True)
class Received:
    """What one receiving turn did.

    Attributes:
        files: The files that this computer judged for the first time, rejected ones included.
        records: The records that arrived for the first time.
    """

    files: int = 0
    records: int = 0


class Incoming:
    """Downloads the new files of the readable folders, checks them and applies their records."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The receiving half needs each of these services, none twice.
        self,
        *,
        store: ExchangeStore,
        cloud: CloudStore,
        folders: FolderPlan,
        keys: SigningKeys,
        check: FileCheck,
        stamps: StampChecker,
        clock: TrustedClock,
    ) -> None:
        """Set the receiving half over its services.

        Args:
            store: The exchange's rows.
            cloud: The cloud store's files.
            folders: The folders this computer may read.
            keys: The public keys of the registered computer keys.
            check: The arrival check of a record file.
            stamps: The check of a notary's stamp.
            clock: The trusted clock, which dates the sight of each file (D-371).
        """
        self._store = store
        self._cloud = cloud
        self._folders = folders
        self._keys = keys
        self._check = check
        self._stamps = stamps
        self._clock = clock

    def receive(self) -> Received:
        """Look at the readable folders, judge each new file and retry the files that wait.

        Returns:
            What the turn judged and applied.

        Raises:
            CloudStoreError: When the cloud store did not answer. The files judged before stay
                judged, and the next exchange goes on from there (D-590).
        """
        files = 0
        records = 0
        seen = self._store.known_paths()
        for path in self._new_paths(seen):
            judged = self._admit(path, self._cloud.read_file(path), None)
            files += 1
            records += judged
        for waiting in self._store.files_in(FileState.WAITING_FOR_KEY):
            if waiting.content is not None:
                records += self._admit(waiting.path, waiting.content, waiting)
        return Received(files=files, records=records)

    def _new_paths(self, seen: set[str]) -> list[str]:
        listed = {
            stored.path
            for folder in self._folders.readable()
            for stored in self._cloud.list_files(f"{folder.folder}/{RECORDS_FOLDER}")
        }
        return sorted(listed - seen)

    def _admit(self, path: str, content: bytes, earlier: ReceivedFile | None) -> int:
        """Judge one file and apply it when it counts; return the records that arrived."""
        base = ReceivedFile(
            path=path,
            key=None,
            folder=None,
            number=None,
            fingerprint=None,
            state=FileState.REJECTED,
            reason=None,
            arrived_at=None,
            seen_at=self._clock.now() if earlier is None else earlier.seen_at,
            content=None,
        )
        try:
            content.decode("utf-8")
            parts = _Parts.read(content)
        except HalfSentFileError:
            # The file stopped early, so it has not arrived yet and no row is kept. Its author
            # sends it again whole to the same path, and the next listing finds it (D-590).
            return 0
        except ValueError as error:
            self._store.note_file(replace(base, reason=_unreadable(error)))
            return 0
        base = replace(base, key=parts.first.key, folder=parts.first.folder)
        base = replace(base, number=parts.first.number)
        public_key = self._keys.public_key_of(parts.first.key)
        if public_key is None:
            self._store.note_file(
                replace(base, state=FileState.WAITING_FOR_KEY, reason=_NO_KEY, content=content)
            )
            return 0
        return self._judge(base, content, parts, public_key)

    def _judge(self, base: ReceivedFile, content: bytes, parts: "_Parts", public_key: bytes) -> int:
        checked = self._check(content, public_key, self._previous(base))
        if not checked.accepted or checked.fingerprint is None:
            self._store.note_file(replace(base, reason=checked.reason))
            return 0
        try:
            records = [ReadRecord.read(line) for line in parts.lines]
        except ValueError:
            self._store.note_file(replace(base, reason=_UNREADABLE_RECORD))
            return 0
        base = replace(base, fingerprint=checked.fingerprint)
        # A copy of a file that this computer accepted already arrived when the first copy did, so
        # it takes that arrival even when its own last line carries no stamp (D-694).
        arrival = arrival_of(
            self._stamps, checked.fingerprint, parts.last.stamps
        ) or self._store.accepted_arrival(checked.fingerprint)
        if arrival is None:
            self._store.note_file(
                replace(
                    base, state=FileState.WAITING_FOR_STAMPS, reason=_NO_STAMPS, content=content
                )
            )
            return 0
        judged = _judged(records, checked.records_match)
        return self._store.settle(base, judged, arrival) + self._release_stamped(judged)

    def _previous(self, file: ReceivedFile) -> Fingerprint | None:
        if file.key is None or file.folder is None or file.number is None:
            return None
        return self._store.previous_in_series(file.key, file.folder, file.number)

    def _release_stamped(self, records: Sequence[ReadRecord]) -> int:
        """Apply the waiting files whose stamps these records carry (D-597)."""
        fresh = 0
        for record in (read.record for read in records):
            if record.type != FILE_STAMPS or record.verdict is not Verdict.COUNTS:
                continue
            fingerprint = record.body.get("file")
            stamps = record.body.get("stamps")
            if not isinstance(fingerprint, str) or not isinstance(stamps, list):
                continue
            texts = [text for text in stamps if isinstance(text, str)]
            arrival = arrival_of(self._stamps, Fingerprint(fingerprint), texts)
            if arrival is None:
                continue
            for waiting in self._store.waiting_with(Fingerprint(fingerprint)):
                # Only the author's computer may carry the stamps of its own file, signed with
                # its key (D-597); a record of another key names a file that its author did not
                # write.
                if waiting.key == record.key and waiting.content is not None:
                    fresh += self._release(waiting, waiting.content, arrival)
        return fresh

    def _release(self, waiting: ReceivedFile, content: bytes, arrival: dt.datetime) -> int:
        # The check runs again over the stored lines, since the records' verdicts come from it
        # and a waiting file kept only its bytes. The file's own key checks it, as at its
        # first sight.
        public_key = None if waiting.key is None else self._keys.public_key_of(waiting.key)
        if public_key is None:
            return 0
        checked = self._check(content, public_key, self._previous(waiting))
        if not checked.accepted:
            return 0
        records = [ReadRecord.read(line) for line in record_lines_of(content)]
        return self._store.settle(waiting, _judged(records, checked.records_match), arrival)


@dataclass(frozen=True, slots=True)
class _Parts:
    first: FirstLine
    last: LastLine
    lines: list[bytes]

    @classmethod
    def read(cls, content: bytes) -> "_Parts":
        """Read the parts of a file that the check and the records need.

        Args:
            content: The whole file.

        Returns:
            The first line, the last line and the records' lines.

        Raises:
            ValueError: When the file is no record file.
        """
        return cls(first_line_of(content), last_line_of(content), record_lines_of(content))


def _judged(records: Sequence[ReadRecord], matches: Sequence[bool]) -> list[ReadRecord]:
    # A blanked line keeps the fingerprint of the bytes that the file holds now, as any other
    # line does, since the record was read from those bytes (D-1092).
    return [
        replace(read, record=read.record.model_copy(update={"verdict": Verdict.COUNTS}))
        if match
        else replace(
            read,
            record=read.record.model_copy(
                update={"verdict": Verdict.NOT_COUNTED, "reason": _BLANKED}
            ),
        )
        for read, match in zip(records, matches, strict=True)
    ]


def _unreadable(error: ValueError) -> str:
    if isinstance(error, UnicodeDecodeError):
        return _NOT_UTF8
    return f"the file does not read as a record file: {error}".splitlines()[0]
