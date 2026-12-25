"""The folder of releases over a store: what it reads, how it copies, and when it gives up."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.domain import LARGEST_RECORD
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.local_api.release_files import NO_RELEASE_FOLDER, RECORD_ENDING, StoreReleaseFiles
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.folder_paths import LoneFolders, WholeFolder
from pacha.synchronisation.ports import CloudStoreError, StoredFile, StoredFileMissingError
from tools.release_sign import RECORD_SUFFIX

_ORGANISATION: Final = "mnt/office/PACHA · Invented Ridge Group"
_FOLDER: Final = f"{_ORGANISATION}/shared/releases"
_ACCOUNT: Final = StorageAccountId("invented-account")


@dataclass
class _Store:
    """A store in memory, with each file at its path from the store's root.

    Attributes:
        files: Each file's bytes by its path.
        sizes: A size that the listing gives in place of a file's own, by its path.
        gone: Paths that the listing names and no read finds, as a file removed in between.
        silent: Whether every call fails, as for a store that does not answer.
        chunk: How many bytes each chunk holds.
        chunks_read: How many chunks the copies took.
        closed: How many reads in chunks have closed.
    """

    files: dict[str, bytes] = field(default_factory=dict)
    sizes: dict[str, int] = field(default_factory=dict)
    gone: set[str] = field(default_factory=set)
    silent: bool = False
    chunk: int = 4
    chunks_read: int = 0
    closed: int = 0

    def put(self, name: str, content: bytes) -> None:
        self.files[f"{_FOLDER}/{name}"] = content

    def list_files(self, folder: str) -> list[StoredFile]:
        self._answer()
        return [
            StoredFile(path, self.sizes.get(path, len(content)))
            for path, content in sorted(self.files.items())
            if path.startswith(f"{folder}/")
        ]

    def read_file(self, path: str) -> bytes:
        self._answer()
        if path in self.gone or path not in self.files:
            message = f"no file lies at {path}"
            raise StoredFileMissingError(message)
        return self.files[path]

    @contextmanager
    def reading_in_chunks(self, path: str) -> Iterator[Iterator[bytes]]:
        content = self.read_file(path)
        try:
            yield self._chunks_of(content)
        finally:
            self.closed += 1

    def _chunks_of(self, content: bytes) -> Iterator[bytes]:
        for start in range(0, len(content), self.chunk):
            self.chunks_read += 1
            yield content[start : start + self.chunk]

    def _answer(self) -> None:
        if self.silent:
            message = "the store answers nothing"
            raise CloudStoreError(message)


def _kept() -> WholeFolder:
    return WholeFolder(_ORGANISATION)


def test_the_folder_reads_the_records_that_the_release_job_names() -> None:
    assert RECORD_ENDING == RECORD_SUFFIX


@pytest.mark.parametrize("account", [None, _ACCOUNT], ids=["own", "account"])
def test_the_records_of_the_releases_folder_are_read_and_no_other_file(
    account: StorageAccountId | None,
) -> None:
    store = _Store()
    store.put(f"PACHA-1.1.AppImage{RECORD_ENDING}", b"first record")
    store.put("PACHA-1.1.AppImage", b"an installer")
    store.put("notes.json", b"{}")
    store.put(f"old/PACHA-1.0.AppImage{RECORD_ENDING}", b"a record in a subfolder")
    store.files[f"{_ORGANISATION}/shared/models/PACHA-0.9{RECORD_ENDING}"] = b"a record elsewhere"

    records = StoreReleaseFiles(store, _kept).version_records(account)

    assert records == [b"first record"]


def test_a_member_whom_the_storage_gives_the_shared_folder_alone_reads_its_releases() -> None:
    store = _Store({f"drive/1AbC/releases/PACHA-1.1{RECORD_ENDING}": b"{}"})

    records = StoreReleaseFiles(store, lambda: LoneFolders("drive/1AbC")).version_records(None)

    assert records == [b"{}"]


def test_a_folder_that_does_not_exist_holds_no_record() -> None:
    assert not StoreReleaseFiles(_Store(), _kept).version_records(None)


@pytest.mark.parametrize(
    ("size", "read"),
    [(LARGEST_RECORD, True), (LARGEST_RECORD + 1, False)],
    ids=["at the largest size", "one byte larger"],
)
def test_a_file_under_a_record_s_name_is_read_only_up_to_the_largest_record(
    caplog: pytest.LogCaptureFixture, size: int, *, read: bool
) -> None:
    store = _Store()
    store.put(f"big{RECORD_ENDING}", b"record")
    store.sizes[f"{_FOLDER}/big{RECORD_ENDING}"] = size

    records = StoreReleaseFiles(store, _kept).version_records(None)

    assert records == ([b"record"] if read else [])
    assert ("too large to be a record" in caplog.text) is not read


def test_a_record_removed_between_the_listing_and_the_read_leaves_the_others() -> None:
    store = _Store()
    store.put(f"a{RECORD_ENDING}", b"removed")
    store.put(f"b{RECORD_ENDING}", b"kept")
    store.gone.add(f"{_FOLDER}/a{RECORD_ENDING}")

    records = StoreReleaseFiles(store, _kept).version_records(None)

    assert records == [b"kept"]


@pytest.mark.parametrize("account", [None, _ACCOUNT], ids=["own", "account"])
def test_a_store_that_does_not_answer_makes_the_folder_unreachable(
    account: StorageAccountId | None,
) -> None:
    files = StoreReleaseFiles(_Store(silent=True), _kept)

    with pytest.raises(ReleaseFolderUnreachableError, match="did not give the version records"):
        files.version_records(account)


def test_a_computer_without_an_organisation_s_folder_reaches_no_release(tmp_path: Path) -> None:
    store = _Store()
    store.put(f"a{RECORD_ENDING}", b"record")
    files = StoreReleaseFiles(store, lambda: None)

    with pytest.raises(ReleaseFolderUnreachableError, match="no organisation's folder"):
        files.version_records(None)
    with pytest.raises(ReleaseFolderUnreachableError, match="no organisation's folder"):
        files.copy_package("a", tmp_path / "a", lambda done: done > 0)


def test_a_core_composed_without_a_store_reaches_no_release() -> None:
    with pytest.raises(ReleaseFolderUnreachableError):
        NO_RELEASE_FOLDER.version_records(None)


def test_a_package_arrives_whole_with_the_bytes_reported_after_each_chunk(
    tmp_path: Path,
) -> None:
    store = _Store()
    store.put("PACHA-1.1.AppImage", b"0123456789")
    destination = tmp_path / "part"
    reports: list[int] = []

    def report(done: int) -> bool:
        reports.append(done)
        return True

    arrived = StoreReleaseFiles(store, _kept).copy_package(
        "PACHA-1.1.AppImage", destination, report
    )

    assert arrived
    assert destination.read_bytes() == b"0123456789"
    assert reports == [4, 8, 10]


def test_a_report_that_answers_false_stops_the_copy_at_once(tmp_path: Path) -> None:
    store = _Store()
    store.put("PACHA-1.1.AppImage", b"0123456789")
    destination = tmp_path / "part"

    arrived = StoreReleaseFiles(store, _kept).copy_package(
        "PACHA-1.1.AppImage", destination, lambda done: done < 1
    )

    assert not arrived
    assert store.chunks_read == 1
    assert store.closed == 1
    assert destination.read_bytes() == b"0123"


@pytest.mark.parametrize("silent", [True, False], ids=["silent store", "package gone"])
def test_a_package_that_the_store_does_not_give_makes_the_folder_unreachable(
    tmp_path: Path, *, silent: bool
) -> None:
    files = StoreReleaseFiles(_Store(silent=silent), _kept)

    with pytest.raises(ReleaseFolderUnreachableError, match="did not give the package"):
        files.copy_package("PACHA-1.1.AppImage", tmp_path / "part", lambda done: done > 0)
