"""Moves the file of a medium marked «retener» to the coordinators' folder (UC-10 V7.2, D-956).

The law may require PACHA to keep a file that only the coordinators read. The computer that signed
the mark copies the file into the coordinators' folder, checks the copy's SHA-256, and only then
removes the shared one, so a stop between the two steps loses no file (D-1114). An original that
already lies in the coordinators' folder stays, and only its shared copy leaves. A file marked
before its upload reaches that folder from the computer that imported it, whose upload sends it
there alone once the mark passes its arrival check. Every computer without the coordinator role
deletes its own copy at its next synchronisation.

Two imports may give two media one path. The move never writes over the file of another medium,
and the deletion of a local copy never takes another medium's file (SC22 in docs/design/media.md).
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Final, cast

from pacha.media.card_files import fingerprint_of
from pacha.media.file_changes import erased_media, retained_media
from pacha.media.ports import CloudStore, MediaPorts
from pacha.media.store_check import coordinator_here
from pacha.media.store_deletion import StoreDeletion
from pacha.media.store_ports import CloudReach, StoreListing
from pacha.media.tables import CardMediumRow, CoveredMediumRow, MediaRow, RowRecordRow
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.work import ThreadApart, WorkApart, answer_of

if TYPE_CHECKING:
    from collections.abc import Iterable

RETENTION_WORK: Final = "retained files"
"""The name under which the move runs apart from the core's thread, once at a time."""

_LOG: Final = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Stores:
    """The cloud store as the thread apart reaches it, fixed on the core's thread.

    Attributes:
        cloud: Copies the files and reads them.
        listing: Lists and deletes the files.
    """

    cloud: CloudStore
    listing: StoreListing


@dataclass(frozen=True, slots=True)
class _Retained:
    """A retained medium as the move and the deletion of local copies read it.

    Attributes:
        medium: The medium.
        name: The file's name in both folders of the cloud store.
        fingerprint: The SHA-256 of the original file.
        shared_copy: The SHA-256 of the copy without GPS tags, or None for a file without one.
        others: The SHA-256 of each other medium, not erased, whose file lies at the same path.
    """

    medium: MediaId
    name: str
    fingerprint: Fingerprint
    shared_copy: Fingerprint | None
    others: frozenset[str]

    def is_its_own(self, sha256: str) -> bool:
        """Tell whether a file is this medium's, so that the move may take it away."""
        return sha256 in {self.fingerprint, self.shared_copy}


class RetainedFiles:
    """Moves each retained file, and drops the copies of computers that may not keep it."""

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Keep Media's file and ports.

        Args:
            own: The module's own file.
            ports: Media's ports: the cloud store, the local store and the people.
        """
        self._own = own
        self._ports = ports
        # The media that this session moved, so that the next exchange asks the store nothing.
        self._moved: set[MediaId] = set()
        # The media whose path here holds another medium's file, so that no exchange of this
        # session reads a video again on the core's thread (D-1059).
        self._replaced_here: set[MediaId] = set()

    def start(
        self, apart: WorkApart, reach: CloudReach, listing_now: Callable[[], StoreListing]
    ) -> bool:
        """Drop the copies this computer may not keep, and move the files that it marked.

        The core calls it after each exchange. The move runs apart from the core's thread, since
        a video takes minutes to copy. A move that fails, or that a stop cuts short, starts
        again at a later call.

        Args:
            apart: Runs the move apart from the core's thread.
            reach: Fixes the cloud store that copies the files, for the thread apart.
            listing_now: Gives the cloud store that lists and deletes the files now.

        Returns:
            Whether a move started.
        """
        self._drop_local_copies()
        if self._ports.computers.person_of(self._ports.key) is None or apart.runs(RETENTION_WORK):
            return False
        with self._own.bound():
            owed = sorted(retained_media(self._ports.key) - self._moved, key=str)
        if not owed:
            return False
        try:
            cloud, listing = reach.cloud_for(owed), listing_now()
        except ConnectionError:
            return False
        stores = _Stores(cloud, listing)
        return apart.run_apart(RETENTION_WORK, partial(self._move_apart, stores, owed))

    def _drop_local_copies(self) -> None:
        """Delete this computer's copy of each retained file, unless a coordinator uses it.

        Only the coordinators' computers keep a retained file (UC-10 V7.2, D-956). A file that
        this computer imported and that no CardUpload record covers yet may be the only copy, so
        it stays until that record arrives. A file that the system refuses to delete stays for
        the next exchange.
        """
        computers = self._ports.computers
        # A computer keeps its copies while its person is unknown, because she may be a
        # coordinator.
        if computers.person_of(self._ports.key) is None or coordinator_here(self._ports):
            return
        with self._own.bound():
            marked = retained_media() - self._replaced_here
        here = self._ports.store.held_among(marked)
        # The read of the imports joins every medium with its records, most of a second over a
        # season, and runs at each arrival on the core's thread (QA-6).
        if not here:
            return
        with self._own.bound():
            leaving = here - self._imported_and_not_sent()
        for medium in leaving:
            self._drop_copy(medium)

    def _drop_copy(self, medium: MediaId) -> None:
        """Delete one local copy, unless the file at its path is another medium's."""
        retained = self._read(medium)
        if retained is None:
            return
        try:
            # At a shared path only the SHA-256 tells whose file lies there (GF13, SC22).
            if retained.others and not retained.is_its_own(
                fingerprint_of(self._ports.store.read(medium))
            ):
                self._replaced_here.add(medium)
                return
            self._ports.store.remove_file(medium)
        except OSError as error:
            # The name of the error tells the cause, and a path could name a person (QA-0).
            _LOG.warning("a copy of a retained file stays here: %s", type(error).__name__)

    def _imported_and_not_sent(self) -> frozenset[MediaId]:
        """Name the media that this computer imported and that no CardUpload record covers.

        Call it inside ``with own.bound():``.
        """
        recorded = RowRecordRow.select(RowRecordRow.row).where(
            RowRecordRow.keeps_row
            & ~RowRecordRow.discarded
            & (RowRecordRow.computer == str(self._ports.key))
        )
        covered = CoveredMediumRow.select(CoveredMediumRow.id)
        query = CardMediumRow.select(CardMediumRow.id).where(
            CardMediumRow.id.in_(recorded) & CardMediumRow.id.not_in(covered)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return frozenset(MediaId(uuid.UUID(row.id)) for row in query)

    # The next methods run on the thread apart, which only calls the cloud store. Each read of
    # Media's file and of the local store is a step of the core's thread.

    def _move_apart(self, stores: _Stores, owed: list[MediaId], apart: ThreadApart) -> None:
        deletion = StoreDeletion(stores.listing)
        for medium in owed:
            try:
                retained = answer_of(apart, partial(self._read, medium))
                if retained is not None and self._keep_a_copy(stores.cloud, retained, apart):
                    removed = deletion.delete(
                        FolderKind.SHARED_FOLDER, retained.name, only_if=retained.is_its_own
                    )
                    if removed:
                        apart.hand_back(partial(self._moved.add, medium))
            # A store that does not answer, a folder this computer lost or a file that the system
            # refuses to read leaves the shared file where it is, and the files behind it still
            # move. The next call tries again. The name of the error holds no path (QA-0).
            except OSError as error:
                _LOG.warning("a retained file stays where it is: %s", type(error).__name__)

    def _keep_a_copy(self, cloud: CloudStore, retained: _Retained, apart: ThreadApart) -> bool:
        """Put the original into the coordinators' folder, unless it lies there already.

        Returns:
            Whether the folder now holds the original, with the SHA-256 recorded at import.
        """
        found: str | None
        try:
            found = cloud.hash_of(retained.medium, FolderKind.COORDINATORS_FOLDER)
        except FileNotFoundError:
            found = None
        if found == retained.fingerprint:
            return True
        # The write replaces what lies at the path, and another medium's file there may be its
        # only copy in the store (SC22, SC24).
        if found in retained.others:
            _LOG.warning("a retained file stays shared, since another medium's file is in its way")
            return False
        content = self._original(cloud, retained, apart)
        if content is None:
            _LOG.warning("a retained file stays where it is: no copy of its original is in reach")
            return False
        copied = cloud.restore_file(retained.medium, content, FolderKind.COORDINATORS_FOLDER)
        if not copied:
            _LOG.warning("a retained file stays shared, since its copy failed the check")
        return copied

    def _original(self, cloud: CloudStore, retained: _Retained, apart: ThreadApart) -> bytes | None:
        """Give the original's bytes from the shared folder, else from this computer's store.

        The coordinators' folder has been judged already, so a damaged file there hides no good
        one elsewhere. The shared copy of a photo with GPS has other bytes, so it never stands in
        for the original.
        """
        for read in (
            partial(cloud.fetch_from, retained.medium, FolderKind.SHARED_FOLDER),
            partial(answer_of, apart, partial(self._ports.store.read, retained.medium)),
        ):
            try:
                content = read()
            except FileNotFoundError:
                continue
            if fingerprint_of(content) == retained.fingerprint:
                return content
        return None

    # The following step runs on the core's thread.

    def _read(self, medium: MediaId) -> _Retained | None:
        with self._own.bound():
            columns = (
                CardMediumRow.store_path,
                MediaRow.fingerprint,
                CardMediumRow.shared_copy_fingerprint,
            )
            media = CardMediumRow.select(*columns).join(
                MediaRow, on=MediaRow.id == CardMediumRow.id
            )
            found = media.where(CardMediumRow.id == str(medium)).tuples().first()
            if found is None:
                return None
            store_path, fingerprint, shared = found
            beside = (
                CardMediumRow.select(CardMediumRow.id, MediaRow.fingerprint)
                .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
                .where((CardMediumRow.store_path == store_path) & (CardMediumRow.id != str(medium)))
                .tuples()
            )
            erased = erased_media()
            # Peewee's stubs type a query of tuples as a query of rows, so the cast says what
            # it gives.
            others = {
                MediaId(uuid.UUID(other)): sha256
                for other, sha256 in cast("Iterable[tuple[str, str]]", beside)
            }
        return _Retained(
            medium=medium,
            name=str(PurePosixPath(store_path)),
            fingerprint=Fingerprint(fingerprint),
            shared_copy=None if shared is None else Fingerprint(shared),
            others=frozenset(sha for other, sha in others.items() if other not in erased),
        )
