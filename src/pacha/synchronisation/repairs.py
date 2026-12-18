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
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass

from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.file_parts import first_line_of, record_lines_of, store_path
from pacha.synchronisation.held_files import HeldFile
from pacha.synchronisation.ports import CloudStore, StoredFile, StoredFileMissingError


@dataclass(frozen=True, slots=True)
class Repaired:
    """What one repair did.

    Attributes:
        uploaded: The number of files uploaded again.
        altered: The accepted paths whose copy changed, which the receiving half judges again;
            a whole copy already counts each file's records in their place.
        still_altered: The changed paths whose copy is no whole copy and that no judgement
            took, such as the copy of a file whose upload waits for room; they stay named changed.
    """

    uploaded: int
    altered: tuple[str, ...]
    still_altered: frozenset[str] = frozenset()


class StoreRepair:
    """Uploads again each held record file of which the cloud store keeps no whole copy."""

    def __init__(
        self, *, store: ExchangeStore, cloud: CloudStore, folders: FolderPlan, clock: TrustedClock
    ) -> None:
        """Set the repair over the services that the receiving half shares with it.

        Args:
            store: The exchange's rows and the held files' bytes.
            cloud: The cloud store's files.
            folders: The folders that this computer reads and writes.
            clock: The trusted clock, which names each upload's day and time (D-371, D-582).
        """
        self._store = store
        self._cloud = cloud
        self._folders = folders
        self._clock = clock

    def repair(
        self,
        listed: Mapping[str, StoredFile],
        sends: Callable[[Sequence[Record]], bool],
        changed: Collection[str] = frozenset(),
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

        Returns:
            The number of uploads, the altered copies to judge again, and the changed paths that
            the next repair must read again.

        Raises:
            CloudStoreError: When the store did not answer. A file named missing stays named, and
                the next exchange uploads it (D-590).
        """
        readable = {folder.folder for folder in self._folders.readable()}
        written = {folder.folder for folder in self._folders.written()}
        uploaded = 0
        altered: list[str] = []
        still_altered: set[str] = set()
        for held in self._store.held_files():
            # A folder that this computer no longer reads lists nothing, which tells nothing of
            # its files, so the computer judges none of them: UC-10 E14.1 names only a file that
            # the store lost.
            if held.folder not in readable:
                continue
            whole = [
                path
                for path in held.paths
                if _has_size(listed.get(path), held.size)
                and (path not in changed or self._holds_bytes(path, held))
            ]
            altered_here = [path for path in held.accepted if path in listed and path not in whole]
            if whole and held.missing:
                self._store.held.mark_missing(held.fingerprint, missing=False)
            if not whole:
                if not held.missing:
                    self._store.held.mark_missing(held.fingerprint, missing=True)
                # A computer uploads only into a folder that it writes, as its own files go
                # (UC-10 main.2); in any other folder the file stays named missing (E14.1).
                upload = self._upload(held, sends) if held.folder in written else None
                if upload is not None:
                    whole.append(upload)
                    uploaded += 1
            # The altered copy is judged only once a whole copy counts the file's records, since
            # the judgement takes its accepted row away (E13.1).
            judged = altered_here if whole else []
            if judged:
                if not any(path in held.accepted for path in whole):
                    self._store.accept_copy(held.fingerprint, whole[0], self._clock.now())
                altered.extend(judged)
            # Once its mark of change is gone, an altered copy of the same size would pass for a
            # whole one, so the mark stays until a judgement takes the copy (UC-10 E13.1, E13.2).
            still_altered.update(
                path
                for path in held.paths
                if path in changed and path not in whole and path not in judged
            )
        return Repaired(
            uploaded=uploaded, altered=tuple(altered), still_altered=frozenset(still_altered)
        )

    def _holds_bytes(self, path: str, held: HeldFile) -> bool:
        """Tell whether the copy at a changed path still holds the held bytes.

        A copy written again with the same bytes changes its time alone, so it stays a whole
        copy, and only a copy with other bytes is altered (UC-10 E13).
        """
        content = self._store.held.content_of(held.fingerprint)
        if content is None:
            # Without the bytes, the size alone decides, as for a path that did not change.
            return True
        try:
            return self._cloud.read_file(path) == content
        except StoredFileMissingError:
            return False

    def _upload(self, held: HeldFile, sends: Callable[[Sequence[Record]], bool]) -> str | None:
        """Upload a held file under the name that D-582 gives an upload now; return its path.

        Returns None, and uploads nothing, when this computer lacks the bytes or ``sends``
        refuses the file's records.
        """
        content = self._store.held.content_of(held.fingerprint)
        if content is None:
            return None
        # While only the reserve is left, the store counts as full for every other act, and its
        # room and items stay for removing roles, ending access and revoking keys. A file without
        # such an act therefore stays named missing and goes up at the first exchange with room,
        # as a file that waits to be sent does (D-891, UC-10 E3.1, E14.1).
        if not sends([decode_record(line) for line in record_lines_of(content)]):
            return None
        path = store_path(first_line_of(content), self._clock.now())
        self._cloud.write_file(path, content)
        return path


def _has_size(stored: StoredFile | None, size: int) -> bool:
    """Tell whether a listed copy has a held file's size; a copy of another size was altered."""
    return stored is not None and stored.size == size
