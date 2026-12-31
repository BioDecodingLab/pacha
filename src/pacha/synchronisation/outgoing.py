"""The sending half of an exchange: pack, stamp and send the record files of the outbox.

A file goes through three places, and a power cut or a lost connection at any point leaves the
records waiting in the outbox (D-577, D-590):

1. The outbox writes the file whole into this computer's ``outgoing`` folder, where the file
   waits as a local copy.
2. The notaries stamp the file's fingerprint, and the stamps join the file's last line.
3. The file goes up to the cloud store, its records leave the outbox and the local copy goes.

The next exchange sends again, whole, any file still in ``outgoing``, so the store holds one
copy that applies once. A file sent while fewer than two notaries answer goes up marked stamp
pending, with the one stamp that came or none. Once both notaries answer, this computer's next
record file carries the two stamps in a ``FileStamps`` record (D-597).

The outbox notes each upload before it begins, since a lost connection then leaves unknown whether
the store holds the file. When a file carried an act that PACHA took back, the sending half writes
the file again with its other records (UC-01 E9, ``UnsentActs``).
"""

import datetime as dt
import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.own_lock import WrongKeyError, read_locked, save_locked
from pacha.shared_kernel.record_files import discard_partial_files
from pacha.shared_kernel.records import Record, decode_record, make_record
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.values import Fingerprint, SentFile
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.blanked_lines import difference_of
from pacha.synchronisation.exchange_parts import FolderPlan, SignerSource, ThisComputer
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReceivedFile
from pacha.synchronisation.file_parts import (
    FILE_SUFFIX,
    first_line_of,
    last_line_of,
    record_lines_of,
    sent_file_of,
    store_path,
    with_stamps,
)
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreRefusedError,
    NotaryPort,
    StoredFileMissingError,
)
from pacha.synchronisation.records import FILE_STAMPS
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD
from pacha.synchronisation.stamps import STAMPS_NEEDED, decode_stamp, encode_stamp

if TYPE_CHECKING:
    from pydantic import JsonValue

_LOG: Final = logging.getLogger(__name__)
_LOCAL_TIME: Final = "%Y%m%dT%H%M%S"
_TOKEN_LENGTH: Final = 8


@dataclass(frozen=True, slots=True)
class Sent:
    """What one sending turn did.

    Attributes:
        files: The record files that reached the cloud store.
        records: The records in those files.
    """

    files: int = 0
    records: int = 0

    def __add__(self, other: Self) -> "Sent":
        """Count two turns together."""
        return Sent(self.files + other.files, self.records + other.records)


class Outgoing:  # pylint: disable=too-many-instance-attributes  # The sending half keeps each service that it was given.
    """Packs the outbox into record files, stamps them and sends them (D-583)."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The sending half needs each of these services, none twice.
        self,
        *,
        computer: ThisComputer,
        outbox: RecordOutbox,
        store: ExchangeStore,
        folders: FolderPlan,
        signers: SignerSource,
        cloud: CloudStore,
        notary: NotaryPort,
        clock: TrustedClock,
        outgoing: Path,
    ) -> None:
        """Set the sending half over its services.

        Args:
            computer: Who this computer is.
            outbox: The records that wait to be sent.
            store: The exchange's rows, which tell the files that wait for their stamps.
            folders: The folders this computer writes.
            signers: The secure store that gives this computer's signer.
            cloud: The cloud store's files.
            notary: The two notaries.
            clock: The trusted clock, which names each file's upload day and time (D-371).
            outgoing: The folder where a packed file waits until it is sent.
        """
        self._computer = computer
        self._outbox = outbox
        self._store = store
        self._folders = folders
        self._signers = signers
        self._cloud = cloud
        self._notary = notary
        self._clock = clock
        self._outgoing = outgoing

    def remembers(self) -> None:
        """Delete the local copies that the outbox never remembered writing, or that are damaged.

        A cut between the writing of a file and the outbox's note of it leaves a copy that the
        outbox does not know. Its records still wait, so the next packing writes the file again,
        and keeping the copy would send one series number twice (D-577).
        """
        self._outgoing.mkdir(parents=True, exist_ok=True)
        discard_partial_files(self._outgoing)
        for path in sorted(self._outgoing.glob(f"*{FILE_SUFFIX}")):
            if not self._is_known(path):
                path.unlink()

    def _is_known(self, path: Path) -> bool:
        try:
            content = read_locked(path)
        except WrongKeyError:
            # A damaged copy never opens again, and its error would stop every later exchange.
            # Its records leave the outbox only once the file went up, so none is lost.
            return False
        return self._outbox.remembers_sending([sent_file_of(content)])

    def pack(self, admits: Callable[[Record], bool]) -> list[Path]:
        """Write one record file for each folder that holds records not yet in a local file.

        Args:
            admits: Says whether a record goes up now; a record it leaves out waits in the
                outbox, as an answer does while the store counts as full (D-594).

        Returns:
            The paths of the new files, one per folder with new records.
        """
        held = self._held_identifiers()
        packed: list[Path] = []
        signer = self._signers.signer_of(self._computer.key)
        for folder in self._folders.written():
            records = [
                record
                for record in self._outbox.records_for(folder)
                if record.identifier not in held and admits(record)
            ]
            if not records:
                continue
            now = self._clock.now()
            path = (
                self._outgoing / f"{now.astimezone(dt.UTC):{_LOCAL_TIME}}-{_token()}{FILE_SUFFIX}"
            )
            written = self._outbox.write_file(
                folder, records, self._computer.organisation, signer, path
            )
            if written is not None:
                packed.append(path)
        return packed

    def waiting_files(self) -> list[Path]:
        """List the local files that wait to be sent, the oldest first.

        Returns:
            The paths, ordered by the day and time in their names.
        """
        return sorted(self._outgoing.glob(f"*{FILE_SUFFIX}"))

    def files_to_send(self) -> list[Path]:
        """List the waiting files in the order they go up, answer copies before their act.

        A coordinator's act on a field's readers goes to the shared folder, and the copies of the
        field's earlier answers go to the folder of the new readers. That folder's files go up
        first, so the values lie there before any computer learns of the act (UC-10 V7). Files of
        one folder keep their order, since each names the one before it (D-581).

        Returns:
            The paths of ``waiting_files``, each once.
        """
        files = [(path, *self._folder_and_types(path)) for path in self.waiting_files()]
        copies = {folder for _, folder, types in files if ANSWER_COPY in types}
        acts = {folder for _, folder, types in files if OBSERVATION_FIELD in types}
        first = copies - acts
        return [path for path, folder, _ in sorted(files, key=lambda file: file[1] not in first)]

    def _folder_and_types(self, path: Path) -> tuple[str, frozenset[str]]:
        folder = first_line_of(read_locked(path)).folder
        return folder, frozenset(record.type for record in self.records_in(path))

    def records_in(self, path: Path) -> list[Record]:
        """Read the records of one local file.

        Args:
            path: A file of ``waiting_files``.

        Returns:
            The records, in file order.
        """
        return [decode_record(line) for line in record_lines_of(read_locked(path))]

    def send(self, path: Path) -> Sent:
        """Stamp one local file, send it, take its records out of the outbox and delete the copy.

        Args:
            path: A file of ``waiting_files``.

        Returns:
            What the turn sent.

        Raises:
            CloudStoreError: When the cloud store did not keep the file. The copy stays, and the
                next exchange sends it again, whole (D-590).
        """
        content = read_locked(path)
        fingerprint = sent_file_of(content).fingerprint
        if not _carries_stamps(content):
            stamps = tuple(
                encode_stamp(answer) for answer in self._notary.stamp_fingerprint(fingerprint)
            )
            # A file with fewer than two stamps goes up marked stamp pending, and a lone stamp
            # stays in its last line: UC-10 E11 counts the file provisionally from that stamp
            # until the second comes, and the author's next file carries both (D-597).
            content = with_stamps(content, stamps)
            save_locked(path, content)
        # The note comes before the first byte, so no lost connection and no power cut leaves an
        # upload that this computer takes for one that never began (UC-01 E9).
        self._outbox.note_upload(sent_file_of(content))
        self._cloud.write_file(_place_in_store(path, content), content)
        return self.confirm(path)

    def confirm(self, path: Path) -> Sent:
        """Take a local file's records out of the outbox and delete the copy: the store holds it.

        Args:
            path: A file of ``waiting_files`` that the cloud store holds whole.

        Returns:
            The file and its records, counted as sent.
        """
        records = self.records_in(path)
        self._outbox.remove(records)
        path.unlink()
        return Sent(files=1, records=len(records))

    def local_files(self) -> list[tuple[Path, SentFile]]:
        """List the local files that wait, each with its place in its key's series.

        Returns:
            The paths of ``waiting_files``, in its order, each with what the outbox remembers.
        """
        return [(path, sent_file_of(read_locked(path))) for path in self.waiting_files()]

    def lies_whole_in_store(self, path: Path) -> bool:
        """Tell whether the store holds a local file whole, and clear a part that it holds.

        A file stays whole when a coordinator's act took the text of one of its records, since every
        computer goes on counting the file (D-953).

        The part of an upload that stopped halfway counts for nobody (D-590). PACHA deletes the
        part, because the file may not go up again under the same name. When the store refuses the
        deletion, every computer goes on skipping the part, so the exchange goes on too. PACHA
        deletes nothing else, since another file may lie there, such as one that this computer
        sent before a restore from an earlier backup (UC-10 E12).

        Args:
            path: A file of ``waiting_files`` whose upload began.

        Returns:
            True only when blanked record lines alone set the store's file apart from the local
            copy, or nothing does.

        Raises:
            CloudStoreError: When the store did not answer.
        """
        content = read_locked(path)
        place = _place_in_store(path, content)
        try:
            stored = self._cloud.read_file(place)
        except StoredFileMissingError:
            return False
        if difference_of(content, stored) is not None:
            return True
        if not content.startswith(stored):
            return False
        try:
            self._cloud.remove_file(place)
        except (CloudStoreRefusedError, StoredFileMissingError) as error:
            _LOG.warning("the store keeps a part of a record file: %s", error)
        return False

    def write_again(self, files: Iterable[SentFile]) -> None:
        """Write the local copies of forgotten files again, without the records taken back.

        Each file keeps its local name and so the time in its name in the store. The files of a
        series follow each other in order, so each names the one before it (D-581). A cut before
        a file is written loses nothing: ``remembers`` deletes the old copy, and the next packing
        carries its records (D-577).

        Args:
            files: The files that ``RecordOutbox.take_back`` forgot.
        """
        forgotten = frozenset(files)
        if not forgotten:
            return
        signer = self._signers.signer_of(self._computer.key)
        folders = {folder.folder: folder for folder in self._folders.written()}
        for path, file in sorted(self.local_files(), key=lambda local: local[1].number):
            if file not in forgotten:
                continue
            old = self.records_in(path)
            path.unlink()
            # Her answers to a folder that she writes no more wait, as new ones there do (D-929).
            folder = folders.get(file.folder)
            if folder is not None:
                waiting = {record.identifier for record in self._outbox.records_for(folder)}
                left = [record for record in old if record.identifier in waiting]
                self._outbox.write_file(folder, left, self._computer.organisation, signer, path)

    def carry_stamps(self, person: PersonId) -> int:
        """Ask the notaries for the stamps of this computer's pending files and queue them.

        A file of this computer that waits for its stamps, or counts before two stamps prove it,
        gets a ``FileStamps`` record once both notaries answer, and the next file carries it
        (D-597, D-908). A record that the outbox already holds for the file is not made twice.

        Args:
            person: The person whose act this exchange is, who authors the record.

        Returns:
            The number of records queued.
        """
        queued = 0
        written = {folder.folder for folder in self._folders.written()}
        for file in self._unstamped_files():
            if (
                file.key != self._computer.key
                or file.folder not in written
                or file.fingerprint is None
                or self._queued(file.fingerprint)
            ):
                continue
            # A file that counts from a witness keeps its bytes in the held files only.
            content = file.content or self._store.held.content_of(file.fingerprint)
            # A lone stamp of the file stays one of its two, and the list asks the next notary
            # for the second; the later of the two then fixes the arrival (UC-10 E11.2, D-597).
            held = _lone_stamps(content)
            answers = self._notary.stamp_fingerprint(file.fingerprint, frozenset(held))
            stamps: list[JsonValue] = [*held.values(), *map(encode_stamp, answers)]
            if len(stamps) < STAMPS_NEEDED:
                continue
            self._outbox.append(
                make_record(
                    self._clock,
                    record_type=FILE_STAMPS,
                    version=1,
                    author=person,
                    key=self._computer.key,
                    body={"file": file.fingerprint, "stamps": stamps},
                )
            )
            queued += 1
        return queued

    def _unstamped_files(self) -> list[ReceivedFile]:
        """List the files that wait for their stamps, and those that count before two prove them."""
        provisional = [
            file
            for file in self._store.files_in(FileState.ACCEPTED)
            if file.key == self._computer.key and file.provisional is not None
        ]
        return [*self._store.files_in(FileState.WAITING_FOR_STAMPS), *provisional]

    def _queued(self, fingerprint: Fingerprint) -> bool:
        # The stamps' record waits for the folder of its own type, which may differ from the
        # folder of the file that it names, so the search covers every written folder.
        return any(
            record.type == FILE_STAMPS and record.body.get("file") == fingerprint
            for folder in self._folders.written()
            for record in self._outbox.records_for(folder)
        )

    def _held_identifiers(self) -> set[RecordId]:
        return {
            record.identifier for path in self.waiting_files() for record in self.records_in(path)
        }


def _lone_stamps(content: bytes | None) -> dict[str, str]:
    """Give the stamps that a waiting file's last line carries, one per notary, by its name."""
    held: dict[str, str] = {}
    if content is None:
        return held
    for text in last_line_of(content).stamps:
        try:
            held.setdefault(decode_stamp(text).notary, text)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            continue
    return held


def _carries_stamps(content: bytes) -> bool:
    return bool(last_line_of(content).stamps)


def _place_in_store(path: Path, content: bytes) -> str:
    return store_path(first_line_of(content), _uploaded_at(path))


def _uploaded_at(path: Path) -> dt.datetime:
    day_and_time = path.name.split("-", 1)[0]
    return dt.datetime.strptime(day_and_time, _LOCAL_TIME).replace(tzinfo=dt.UTC)


def _token() -> str:
    return uuid.uuid4().hex[:_TOKEN_LENGTH]
