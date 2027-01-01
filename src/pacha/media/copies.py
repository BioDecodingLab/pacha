"""The two ways that the import copies the files of one card into the local store.

The import records each file right after its copy, so another computer that imports the same
card skips the files already recorded (UC-14 main.4, E16). Recording a file takes about as long
as copying the next one, and the copy waits on the disk and on the Rust digest, which both release
Python's interpreter lock. CopyAhead therefore copies the next file on a thread of its own while
the import records the file before it, and the import keeps the order of its records. A copy made
ahead waits under a hidden name until the import asks for its file.
OneAtATime copies each file when the import asks for it, which a test's fake store uses so that
its hooks run where the import stands (C12 of D-1066). Both serve the protocol CardCopier.
"""

from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import TracebackType
from typing import Final, Protocol, Self

from pacha.media.card_files import CardFile
from pacha.shared_kernel.paths import inside

COPIES_AHEAD: Final = 3
"""The most files that CopyAhead copies ahead of the import, one thread each.

Three threads beside the import's own use the four cores of the reference laptop (TC-4), and
they hold fewer files in memory than the four that the reading of a card holds at once. On 26
November 2026, one, two and three threads imported 24 files of 10 MB in 2.75, 1.90 and 1.75 s on
four busy cores of the node, against 2.82 s for one copy at a time.
"""


class StagedCopy(Protocol):
    """A checked copy of one file that reached the disk under a hidden name.

    The store shows a copy under its final name only once the import asks for its file, so a power
    cut or a stop leaves no copy under a name that no medium holds (UC-14 V15.2, E16.1; QA-4).
    """

    def keep(self, path: PurePosixPath) -> None:
        """Give the copy its final name.

        Args:
            path: The path that the import chose for the file, in the folder of the hidden copy.

        Raises:
            OSError: When the store cannot rename the copy, which then leaves the store.
        """

    def drop(self) -> None:
        """Remove the copy, which never took its final name."""


@dataclass(frozen=True, slots=True)
class HiddenCopy:
    """A checked copy in the local store that reached the disk and waits for its final name.

    Attributes:
        partial: The copy's hidden place, in the folder of its final one.
        root: The folder of the local store.
    """

    partial: Path
    root: Path

    def keep(self, path: PurePosixPath) -> None:
        """Give the copy its final name.

        Args:
            path: The path inside the store that the import chose and records with the medium.

        Raises:
            OSError: When the store cannot rename the copy, which then leaves the store.
            ValueError: When this computer reads the path outside the store.
        """
        try:
            self.partial.replace(inside(self.root, path))
        finally:
            # A copy that took its name is hidden no more, so this removes only one that failed.
            self.partial.unlink(missing_ok=True)

    def drop(self) -> None:
        """Remove the hidden copy, which never took its final name."""
        self.partial.unlink(missing_ok=True)


class OneAtATime:
    """Copies each file of a card when the import asks for it, and never works ahead."""

    def __init__(self, copy: Callable[[CardFile, PurePosixPath], bool]) -> None:
        """Keep the store's copy of one file.

        Args:
            copy: Copies one file of the card folder to a path of the store and checks the copy.
        """
        self._copy = copy

    def __enter__(self) -> Self:
        """Open the copier, which holds nothing to close.

        Returns:
            The copier.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the copier, which leaves no copy running."""

    def copy(self, file: CardFile, path: PurePosixPath, then: Sequence[CardFile]) -> bool:
        """Copy a file into the store and check the copy (D-584).

        Args:
            file: The file to copy now.
            path: The path that the import chose for its copy.
            then: The files that the import expects to ask for next, which this copier ignores.

        Returns:
            True when the copy's fingerprint equals the file's.
        """
        del then  # This copier works on the import's thread only, one file at a time.
        return self._copy(file, path)


class CopyAhead:
    """Copies the next files of a card on threads of their own while the import records this one.

    A thread copies a file under a hidden name, checks it and brings it to the disk. The copy takes
    its final name only when the import asks for its file, right before the import records it, as
    one copy at a time does (QA-4, D-584). A file that the import never asks for, because another
    computer recorded it or the import stopped, has its hidden copy removed. A power cut leaves at
    most the hidden copies, so the store holds no copy under a name that no medium holds (UC-14
    V15.2, E16.1).
    """

    def __init__(
        self, stage: Callable[[CardFile], StagedCopy | None], ahead: int = COPIES_AHEAD
    ) -> None:
        """Keep the store's staging of one file, and start the copying threads.

        Args:
            stage: Copies one file of the card folder under a hidden name and checks the copy;
                None when the copy's bytes differ from the file's, so nothing was written.
            ahead: The most files copied ahead of the import, each on a thread of its own.
        """
        self._stage = stage
        self._ahead = ahead
        self._threads = ThreadPoolExecutor(max_workers=ahead, thread_name_prefix="pacha-copy")
        self._running: dict[CardFile, Future[StagedCopy | None]] = {}

    def __enter__(self) -> Self:
        """Open the copier.

        Returns:
            The copier.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Remove the hidden copies of the files that the import never asked for, then stop."""
        try:
            self._drop_all_but(())
        finally:
            self._threads.shutdown(wait=True)

    def copy(self, file: CardFile, path: PurePosixPath, then: Sequence[CardFile]) -> bool:
        """Copy a file into the store and check the copy, then start the copies of the next files.

        A copy made ahead waits for its path, because the import can choose the path of a file only
        once it has recorded the files before it (MR9 in docs/design/media.md).

        Args:
            file: The file to copy now, or whose copy started ahead.
            path: The path that the import chose for its copy.
            then: The files that the import expects to ask for next, in order; the copier starts
                the first of them that it has not started yet.

        Returns:
            True when the copy's fingerprint equals the file's, and the copy took its final name.

        Raises:
            OSError: When the card or the store failed while the file was copied.
        """
        copying = self._running.pop(file, None)
        # A file started ahead and no longer expected was recorded meanwhile by another computer,
        # so its hidden copy leaves the store (UC-14 E16.1).
        self._drop_all_but(then)
        if copying is None:
            copying = self._threads.submit(self._stage, file)
        for following in then[: self._ahead]:
            if following not in self._running:
                self._running[following] = self._threads.submit(self._stage, following)
        staged = copying.result()
        if staged is None:
            return False
        # The import records the file right after this call, so the copy takes its final name on
        # the import's turn and never sooner (UC-14 V15.2).
        staged.keep(path)
        return True

    def _drop_all_but(self, kept: Sequence[CardFile]) -> None:
        """Wait for each copy of a file not kept, and remove its hidden copy from the store."""
        for file in [started for started in self._running if started not in kept]:
            copying = self._running.pop(file)
            try:
                staged = copying.result()
            except OSError:
                # A copy that failed removed its own hidden file, so nothing is left to remove.
                continue
            if staged is not None:
                staged.drop()
