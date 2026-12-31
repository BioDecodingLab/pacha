"""The repair of the record files that the cloud store lost or altered (D-267, UC-10 E13 to E16).

Every computer keeps the bytes of each record file that it accepted (``held_files``). After each
receiving turn, the exchange compares the turn's listing with the files that this computer holds,
and the listing alone decides, so the check downloads nothing. A held file has a whole copy when
one of the paths where this computer found it whole still lies in the store with the same size.
A held file without a whole copy is named missing (UC-10 E14.1), and this computer uploads its
copy again (E13.2, E14.2, E16.1). While only the store's reserve is left, only a file that holds
an act of the reserve goes up, and the others wait for room as the files that wait to be sent do
(D-891). The store's list of changes names a path whose content changed while its size stayed,
and the check reads that one copy: a copy whose bytes differ from the held ones is no whole copy
(``listings``, UC-10 E13). Such a copy stays named changed until the receiving half judges it
again, so a held file whose upload waits for room is found altered at the next exchange too.

The upload takes the name that D-582 gives every upload, with the day and time of the new upload.
An altered copy keeps its own name and place, and every computer reads a file's key and number
from its signed first line, so the two never clash (UC-10 E21). Each other computer receives the
upload as a new file. One that lacked the file checks it and applies it in its place, and one
that holds it marks the upload repeated (E17.1, D-601), so two holders that repair at once add
nothing.

The copy at the accepted path is judged again when its size changed, so a holder marks it
rejected with the reason of its check, as a computer that lacked the file does (E13.1, E16.1).

A coordinator's act may take the body of a record (D-953), and each computer blanks its own copy
once the act counts (``blankings``). A copy in the store that differs from the held one in blanked
lines alone is therefore handled apart:

- When the store's copy still holds a text that an act took, a coordinator's computer writes the
  copy again without the text, at the same path (UC-10 V7, V8). When the file arrived after the act,
  it brought the text back, so the computer also signs a removal record, which tells the
  coordinators (E17.3; the arbiter's ruling of 25 December 2026 under D-1114). A further copy beside
  the file leaves the store as a misplaced copy does (``misplaced_copies``). Every other computer
  leaves both where they lie.
- A rejected copy of a file of the same key that still holds such a text leaves in the same way,
  whatever made the arrival check reject it (E17.3, D-987).
- When the store's copy lacks a text that no act took, the copy waits a day for its act, since the
  act may still wait for a key (D-987). After that day the copy counts as altered. No original goes
  up while a copy of the file waits, in its own place or under another name (V7.5).
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto

from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.blanked_lines import blank_records, difference_of
from pacha.synchronisation.blankings import WAITS_FOR_ACT, Blankings, NamedRecords
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import HOLDS_TAKEN_TEXT, ExchangeStore, FileState
from pacha.synchronisation.file_parts import (
    first_line_of,
    folder_of_path,
    record_lines_of,
    store_path,
)
from pacha.synchronisation.held_files import HeldFile
from pacha.synchronisation.misplaced_copies import CopyRemoval
from pacha.synchronisation.ports import CloudStore, StoredFile, StoredFileMissingError


class _Copy(Enum):
    """What the store holds at a path where this computer once found a file whole."""

    WHOLE = auto()
    """The held bytes, or the held file with other lines blanked by an act."""
    WAITS = auto()
    """The held file without a text that no act took yet, for less than a day."""
    ALTERED = auto()
    """Other bytes, or no file."""


@dataclass(frozen=True, slots=True)
class _TakenTexts:
    """The texts that a copy in the store still holds although an act took them.

    Attributes:
        records: The records of the texts.
        without: The copy's bytes without the texts.
    """

    records: tuple[Record, ...]
    without: bytes


@dataclass(frozen=True, slots=True)
class _Look:
    """What one look at a copy in the store found and did.

    Attributes:
        copy: What the store holds at the path.
        signed_removal: Whether the look signed a removal record, because the file brought a text
            back after its act.
    """

    copy: _Copy
    signed_removal: bool = False


@dataclass(frozen=True, slots=True)
class Repaired:
    """What one repair did.

    Attributes:
        uploaded: The number of files uploaded again.
        altered: The accepted paths whose copy changed, which the receiving half judges again;
            a whole copy already counts each file's records in their place.
        still_altered: The changed paths whose copy is no whole copy and that no judgement
            took, such as the copy of a file whose upload waits for room; they stay named changed.
        removals: The number of removal records signed, each for a file that brought back a text
            after its act. They wait in the outbox, and the exchange sends them at once.
    """

    uploaded: int
    altered: tuple[str, ...]
    still_altered: frozenset[str] = frozenset()
    removals: int = 0


@dataclass(frozen=True, slots=True)
class _Turn:  # pylint: disable=too-many-instance-attributes  # One field per fact that one repair reads.
    """What one repair works from.

    Attributes:
        listed: Each record file of the readable folders, by path.
        changed: The listed paths whose content changed since the last repair.
        sends: The test that a file passes before it goes up, given its records (D-891).
        written: The folders that this computer writes.
        coordinator: The person whose computer writes the blanked copies over the store's, or None
            on a computer that writes none.
        named: The records that the counted acts name, or None on a computer that blanks nothing.
        waiting: The files of which a listed copy waits for its act (UC-10 V7.5).
        seen_blanked: The paths whose copy this computer once saw blanked without an act.
    """

    listed: Mapping[str, StoredFile]
    changed: Collection[str]
    sends: Callable[[Sequence[Record]], bool]
    written: frozenset[str]
    coordinator: PersonId | None
    named: NamedRecords | None
    waiting: frozenset[Fingerprint | None]
    seen_blanked: frozenset[str]


class StoreRepair:
    """Uploads again each held record file of which the cloud store keeps no whole copy."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The repair needs each of these services, none twice.
        self,
        *,
        store: ExchangeStore,
        cloud: CloudStore,
        folders: FolderPlan,
        clock: TrustedClock,
        blankings: Blankings | None = None,
        copies: CopyRemoval | None = None,
    ) -> None:
        """Set the repair over the services that the receiving half shares with it.

        Args:
            store: The exchange's rows and the held files' bytes.
            cloud: The cloud store's files.
            folders: The folders that this computer reads and writes.
            clock: The trusted clock, which names each upload's day and time (D-371, D-582).
            blankings: The acts that take a record's body (D-953); None takes every changed copy
                for an altered one.
            copies: The writer of the removal records, which tell the coordinators of a text that
                came back; None tells nobody.
        """
        self._blankings = blankings
        self._copies = copies
        self._store = store
        self._cloud = cloud
        self._folders = folders
        self._clock = clock

    def repair(
        self,
        listed: Mapping[str, StoredFile],
        sends: Callable[[Sequence[Record]], bool],
        changed: Collection[str] = frozenset(),
        *,
        coordinator: PersonId | None = None,
    ) -> Repaired:
        """Compare the store's listing with the held files, and upload again what the store lost.

        Args:
            listed: Each record file of the readable folders, by path, as the receiving turn
                listed them.
            sends: The test that the exchange puts each waiting file through, given the file's
                records. A held file that it refuses stays named missing and waits for an
                exchange that it passes, as a waiting file does (D-891).
            changed: The listed paths whose content changed since the last repair, as the
                store's list of changes names them; a whole listing names none.
            coordinator: The person of this computer when they coordinate. Such a computer alone
                writes the blanked copies over the store's (UC-10 V7, V8).

        Returns:
            The number of uploads, the altered copies to judge again, the changed paths that the
            next repair must read again, and the number of removal records that wait to be sent.

        Raises:
            CloudStoreError: When the store did not answer. A file named missing stays named, and
                the next exchange uploads it (D-590).
        """
        turn = _Turn(
            listed=listed,
            changed=changed,
            sends=sends,
            written=frozenset(folder.folder for folder in self._folders.written()),
            coordinator=coordinator,
            named=None if self._blankings is None else self._blankings.named(),
            waiting=frozenset(
                file.fingerprint
                for file in self._store.files_in(FileState.WAITING_FOR_ACT)
                if file.path in listed
            ),
            seen_blanked=self._store.copies_seen_blanked(),
        )
        # A folder that this computer no longer reads lists nothing, which tells nothing of its
        # files, so the computer judges none of them: UC-10 E14.1 names only a file that the
        # store lost.
        readable = {folder.folder for folder in self._folders.readable()}
        mended = [
            self._mend(held, turn) for held in self._store.held_files() if held.folder in readable
        ]
        self._find_taken_texts(turn)
        return Repaired(
            uploaded=sum(one.uploaded for one in mended),
            altered=tuple(path for one in mended for path in one.altered),
            still_altered=frozenset(path for one in mended for path in one.still_altered),
            removals=sum(one.removals for one in mended),
        )

    def _mend(self, held: HeldFile, turn: _Turn) -> Repaired:
        """Compare the store's copies of one held file with it, and upload it when none is whole."""
        looks = {
            path: self._look_at(path, held, turn) for path in held.paths if path in turn.listed
        }
        found = {path: look.copy for path, look in looks.items()}
        whole = [path for path, copy in found.items() if copy is _Copy.WHOLE]
        upload = None
        if whole:
            if held.missing:
                self._store.held.mark_missing(held.fingerprint, missing=False)
        elif _Copy.WAITS not in found.values() and held.fingerprint not in turn.waiting:
            # A copy that waits for its act may be the blanked one that every computer will hold,
            # so an upload now could bring back a text that a coordinator took away (E14).
            if not held.missing:
                self._store.held.mark_missing(held.fingerprint, missing=True)
            # A computer uploads only into a folder that it writes, as its own files go (UC-10
            # main.2); in any other folder the file stays named missing (E14.1).
            upload = self._upload(held, turn) if held.folder in turn.written else None
        if upload is not None:
            whole.append(upload)
        # The altered copy is judged only once a whole copy counts the file's records, since the
        # judgement takes its accepted row away (E13.1).
        judged = [path for path in held.accepted if whole and found.get(path) is _Copy.ALTERED]
        if judged and not any(path in held.accepted for path in whole):
            self._store.accept_copy(held.fingerprint, whole[0], self._clock.now())
        # Once its mark of change is gone, an altered copy of the same size would pass for a whole
        # one, so the mark stays until a judgement takes the copy (UC-10 E13.1, E13.2).
        still_altered = frozenset(
            path
            for path in held.paths
            if path in turn.changed and path not in whole and path not in judged
        )
        return Repaired(
            uploaded=0 if upload is None else 1,
            altered=tuple(judged),
            still_altered=still_altered,
            removals=sum(look.signed_removal for look in looks.values()),
        )

    def _look_at(self, path: str, held: HeldFile, turn: _Turn) -> _Look:
        """Say what the store holds at a path, and forget the first sight of a copy now whole.

        A text that someone blanks later at the same path waits a day of its own for its act, so
        this computer never uploads that text while the act may still arrive (UC-10 V7.5).
        """
        look = self._judge_copy(path, held, turn)
        if look.copy is _Copy.WHOLE and path in turn.seen_blanked:
            self._store.forget_first_sight([path])
        return look

    def _judge_copy(self, path: str, held: HeldFile, turn: _Turn) -> _Look:
        """Compare the store's copy at a path with the held file.

        A copy written again with the same bytes changes its time alone, so it stays a whole
        copy, and only a copy with other bytes is altered (UC-10 E13).
        """
        same_size = turn.listed[path].size == held.size
        if same_size and path not in turn.changed:
            return _Look(_Copy.WHOLE)
        content = self._store.held.content_of(held.fingerprint)
        if content is None:
            # Without the bytes, the size alone decides, as for a path that did not change.
            return _Look(_Copy.WHOLE if same_size else _Copy.ALTERED)
        try:
            found = self._cloud.read_file(path) if same_size or turn.named is not None else None
        except StoredFileMissingError:
            found = None
        if found == content:
            return _Look(_Copy.WHOLE)
        if found is None or turn.named is None:
            return _Look(_Copy.ALTERED)
        copy, taken = self._compare(path, content, found, turn.named)
        return _Look(copy) if taken is None else self._take_out(path, held, taken, turn)

    def _take_out(self, path: str, held: HeldFile, taken: _TakenTexts, turn: _Turn) -> _Look:
        """See that a copy which holds a taken text loses it, on a coordinator's computer alone."""
        if turn.coordinator is None or held.folder not in turn.written:
            return _Look(_Copy.WHOLE)
        if path in held.accepted:
            self._cloud.write_file(path, taken.without)
            signed = self._tell_of_return(held.fingerprint, taken.records, turn.coordinator)
            return _Look(_Copy.WHOLE, signed_removal=signed)
        # The file counts from its accepted path, so this further copy only shows the text again.
        # The removal of the misplaced copies takes it out later in this exchange, and its record
        # tells the coordinators (UC-10 E17.3, remove_misplaced_copy P3).
        self._store.reject_copy(path, HOLDS_TAKEN_TEXT)
        return _Look(_Copy.ALTERED)

    def _tell_of_return(
        self, fingerprint: Fingerprint, records: Sequence[Record], coordinator: PersonId
    ) -> bool:
        """Sign the removal record of a file that brought a text back after an act took the text.

        A file that arrived before the act tells nobody, since the act itself asked for the removal
        (UC-10 V7.4). The next coordinator's computer finds the copy without the text, so it signs
        nothing.

        Returns:
            True when the record now waits in the outbox.
        """
        file = self._store.accepted_with(fingerprint)
        if self._copies is None or self._blankings is None or file is None:
            return False
        if file.arrived_at is None or file.key is None or file.number is None:
            return False
        if not any(map(self._blankings.named_before(file.arrived_at).names, records)):
            return False
        named = RecordFileRef(computer_key=file.key, folder=str(file.folder), number=file.number)
        self._copies.record_returned_text(coordinator, named)
        return True

    def _compare(
        self, path: str, content: bytes, found: bytes, named: NamedRecords
    ) -> tuple[_Copy, _TakenTexts | None]:
        """Say what a copy with other bytes than the held ones is, by the acts that count.

        Returns:
            What the copy is, and the texts that an act took when the copy still holds one.
        """
        difference = difference_of(content, found)
        if difference is None:
            return _Copy.ALTERED, None
        if not all(map(named.names, difference.blanked_there)):
            now = self._clock.now()
            waited = now - self._store.first_seen_blanked(path, now)
            return _Copy.ALTERED if waited >= WAITS_FOR_ACT else _Copy.WAITS, None
        taken = tuple(filter(named.names, difference.blanked_here))
        if not taken:
            return _Copy.WHOLE, None
        gone = {record.identifier for record in taken}
        without = blank_records(found, lambda record: record.identifier in gone)
        return _Copy.WHOLE, _TakenTexts(taken, without)

    def _find_taken_texts(self, turn: _Turn) -> None:
        """Mark each rejected copy that holds a text which an act took, so that it leaves (E17.3).

        The arrival check rejected the copy for its stamps, its folder or an edit, and its other
        texts lie in the store all the same. A computer keeps no line of a rejected copy, so a
        coordinator's computer reads each one from the store at every exchange. Few copies are
        rejected, and most of them name a key whose files lost no text.
        """
        if turn.named is None or turn.coordinator is None:
            return
        for copy in self._store.rejected_copies_of_blanked_files():
            folder = folder_of_path(copy.path)
            if copy.path not in turn.listed or folder not in turn.written:
                continue
            try:
                content = self._cloud.read_file(copy.path)
            except StoredFileMissingError:
                continue
            if _holds_taken_text(content, folder, turn.named):
                self._store.reject_copy(copy.path, HOLDS_TAKEN_TEXT)

    def _upload(self, held: HeldFile, turn: _Turn) -> str | None:
        """Upload a held file under the name that D-582 gives an upload now; return its path.

        Returns None, and uploads nothing, when this computer lacks the bytes or ``turn.sends``
        refuses the file's records.
        """
        content = self._store.held.content_of(held.fingerprint)
        if content is None:
            return None
        named = turn.named
        if named is not None:
            # This computer may still keep a text that waits for its copy (``blankings``), and no
            # upload may bring that text back to the store (UC-10 E14, D-953).
            content = blank_records(content, lambda record: named.keeps_out(record, held.folder))
        # While only the reserve is left, the store counts as full for every other act, and its
        # room and items stay for removing roles, ending access and revoking keys. A file without
        # such an act therefore stays named missing and goes up at the first exchange with room,
        # as a file that waits to be sent does (D-891, UC-10 E3.1, E14.1).
        if not turn.sends([decode_record(line) for line in record_lines_of(content)]):
            return None
        path = store_path(first_line_of(content), self._clock.now())
        self._cloud.write_file(path, content)
        return path


def _holds_taken_text(content: bytes, folder: str, named: NamedRecords) -> bool:
    """Tell whether a rejected copy still holds the body of a record that an act took."""
    for line in content.splitlines():
        try:
            record = decode_record(line)
        except ValueError:
            # The first and the last line are no records, and an edit may have broken another
            # one, so every line that reads as a record is still looked at.
            continue
        if record.body and named.takes(record, folder):
            return True
    return False
