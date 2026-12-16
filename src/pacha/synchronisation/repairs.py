"""The repair of the record files that the cloud store lost or altered (D-267, UC-10 E13 to E16).

Every computer keeps the bytes of each record file that it accepted (``held_files``). After each
receiving turn, the exchange compares the turn's listing with the files that this computer holds,
and the listing alone decides, so the check downloads nothing. A held file has a whole copy when
one of the paths where this computer found it whole still lies in the store with the same size.
A held file without a whole copy is named missing (UC-10 E14.1), and this computer uploads its
copy again (E13.2, E14.2, E16.1). While only the store's reserve is left, only a file that holds
an act of the reserve goes up, and the others wait for room as the files that wait to be sent do
(D-891). A change that keeps the size shows only once the store's listing of changes hands the
changed paths to this check (task S2-LIST).

The upload takes the name that D-582 gives every upload, with the day and time of the new upload.
An altered copy keeps its own name and place, and every computer reads a file's key and number
from its signed first line, so the two never clash (UC-10 E21). Each other computer receives the
upload as a new file. One that lacked the file checks it and applies it in its place, and one
that holds it marks the upload repeated (E17.1, D-601), so two holders that repair at once add
nothing.

The copy at the accepted path is judged again when its size changed, so a holder marks it
rejected with the reason of its check, as a computer that lacked the file does (E13.1, E16.1).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.file_parts import first_line_of, record_lines_of, store_path
from pacha.synchronisation.held_files import HeldFile
from pacha.synchronisation.ports import CloudStore, StoredFile


@dataclass(frozen=True, slots=True)
class Repaired:
    """What one repair did.

    Attributes:
        uploaded: The number of files uploaded again.
        altered: The accepted paths whose copy changed size, which the receiving half judges
            again; a whole copy already counts each file's records in their place.
    """

    uploaded: int
    altered: tuple[str, ...]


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
        self, listed: Mapping[str, StoredFile], sends: Callable[[Sequence[Record]], bool]
    ) -> Repaired:
        """Compare the store's listing with the held files, and upload again what the store lost.

        Args:
            listed: Each record file of the readable folders, by path, as the receiving turn
                listed them.
            sends: The test that the exchange puts each waiting file through, given the file's
                records. A held file that it refuses stays named missing and waits for an
                exchange that it passes, as a waiting file does (D-891).

        Returns:
            The number of uploads, and the altered copies to judge again.

        Raises:
            CloudStoreError: When the store did not answer. A file named missing stays named, and
                the next exchange uploads it (D-590).
        """
        readable = {folder.folder for folder in self._folders.readable()}
        written = {folder.folder for folder in self._folders.written()}
        uploaded = 0
        altered: list[str] = []
        for held in self._store.held_files():
            # A folder that this computer no longer reads lists nothing, which tells nothing of
            # its files, so the computer judges none of them: UC-10 E14.1 names only a file that
            # the store lost.
            if held.folder not in readable:
                continue
            whole = [path for path in held.paths if _has_size(listed.get(path), held.size)]
            changed = [
                path
                for path in held.accepted
                if path in listed and not _has_size(listed[path], held.size)
            ]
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
            if changed and whole:
                if not any(path in held.accepted for path in whole):
                    self._store.accept_copy(held.fingerprint, whole[0], self._clock.now())
                altered.extend(changed)
        return Repaired(uploaded=uploaded, altered=tuple(altered))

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
