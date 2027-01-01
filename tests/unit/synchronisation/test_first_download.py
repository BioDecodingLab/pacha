"""The size and the time of a new computer's first exchange (UC-10 V2.1, V2.3, D-596).

The files lie in a fake cloud store, and a control that answers «core/stats» stands in for
rclone's daemon. The integration test beside this one runs the node's own rclone (D-1119).
"""

import datetime as dt
from collections.abc import Mapping

import pytest

from pacha.shared_kernel.dtos import DiskSpace
from pacha.shared_kernel.enumerations import StorageUnit
from pacha.synchronisation.adapters.first_download import FirstDownload, RclonePace
from pacha.synchronisation.folder_paths import LoneFolders, WholeFolder
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    StoredFile,
)
from tests.support.synchronisation import FakeCloudStore

_FOLDERS = WholeFolder("PACHA · Ridge Trust")
_SHARED = "PACHA · Ridge Trust/shared"
_THIRD = "PACHA · Ridge Trust/third"
_COORDINATORS = "PACHA · Ridge Trust/coordinators"


class _Rclone:
    """Answers «core/stats» with the bytes and the seconds that a test gives."""

    def __init__(self, moved: object, seconds: float) -> None:
        self._stats = {"bytes": moved, "transferTime": seconds, "speed": 0, "eta": None}

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        assert (command, params) == ("core/stats", {})
        return dict(self._stats)


class _Stopwatch:
    """Counts two seconds between one reading and the next."""

    def __init__(self) -> None:
        self._seconds = 100.0

    def seconds(self) -> float:
        self._seconds += 2.0
        return self._seconds


class _Store(FakeCloudStore):
    """A fake store that refuses some folders, or falls silent, and notes each file it gives.

    A web storage refuses to list the files of a folder that it does not share. rclone lists those
    of a folder that a network drive denies as none, and only the listing of its folders is refused.
    """

    def __init__(
        self, refused: str | None = None, *, silent: bool = False, on_a_drive: bool = False
    ) -> None:
        super().__init__()
        self._refused = refused
        self._silent = silent
        self._on_a_drive = on_a_drive
        self.given: list[str] = []

    def list_files(self, folder: str) -> list[StoredFile]:
        if self._on_a_drive and self._refuses(folder):
            return []
        self._open(folder)
        return super().list_files(folder)

    def list_folders(self, folder: str) -> list[str]:
        self._open(folder)
        return super().list_folders(folder)

    def read_file(self, path: str) -> bytes:
        self.given.append(path)
        return super().read_file(path)

    def _open(self, folder: str) -> None:
        if self._silent:
            message = "the storage service does not answer"
            raise CloudStoreUnreachableError(message)
        if not folder.startswith(_FOLDERS.path):
            message = f"no signed-in storage holds {folder}"
            raise CloudStoreError(message)
        if self._refuses(folder):
            message = f"the account may not open {folder}"
            raise CloudStoreRefusedError(message)

    def _refuses(self, folder: str) -> bool:
        return self._refused is not None and folder.startswith(self._refused)


def _season(store: _Store) -> None:
    """Fill the store: a bundled week, and the week of 14 January 2030 that no bundle holds."""
    sizes = {
        # The bundle holds the two record files of its week, which therefore never count.
        f"{_SHARED}/bundles/2030-01-07-aaaaaaaaaaaaaaaa.zip": 4_000_000,
        f"{_SHARED}/records/2030-01-07/080000-aaaaaaaaaaaaaaaa-0001.jsonl": 3_000_000,
        f"{_SHARED}/records/2030-01-13/080000-aaaaaaaaaaaaaaaa-0002.jsonl": 2_000_000,
        f"{_SHARED}/records/2030-01-14/080000-aaaaaaaaaaaaaaaa-0003.jsonl": 500_000,
        f"{_SHARED}/records/2030-01-15/080000-aaaaaaaaaaaaaaaa-0004.jsonl": 700_000,
        # The third folder has no bundle of the first week, so its record files count.
        f"{_THIRD}/records/2030-01-08/080000-aaaaaaaaaaaaaaaa-0001.jsonl": 300_000,
        f"{_COORDINATORS}/records/2030-01-14/080000-aaaaaaaaaaaaaaaa-0001.jsonl": 90_000,
    }
    for path, size in sizes.items():
        store.write_file(path, b"x" * size)


def _measure(store: _Store, *, moved: object = 0, seconds: float = 0) -> FirstDownload:
    return FirstDownload(store, RclonePace(_Rclone(moved, seconds)), _Stopwatch())


@pytest.mark.parametrize(
    ("refused", "megabytes"),
    [(None, 5.59), (_COORDINATORS, 5.5), (_THIRD, 5.29)],
    ids=["a coordinator", "an expert", "all but the third folder"],
)
def test_the_size_sums_the_bundles_and_the_weeks_without_one_of_the_folders_that_open(
    refused: str | None, megabytes: float
) -> None:
    store = _Store(refused)
    _season(store)

    size = _measure(store).size(_FOLDERS)

    assert size == DiskSpace(amount=megabytes, unit=StorageUnit.MEGABYTE)
    assert not store.given


def test_a_folder_that_a_network_drive_denies_adds_nothing_to_the_size() -> None:
    store = _Store(_COORDINATORS, on_a_drive=True)
    _season(store)

    assert _measure(store).size(_FOLDERS) == DiskSpace(amount=5.5, unit=StorageUnit.MEGABYTE)


def test_a_folder_whose_path_this_computer_does_not_know_is_left_out() -> None:
    # A storage that shares the folders one by one shares only the first one with an annotator.
    store = _Store()
    _season(store)

    annotator = _measure(store).size(LoneFolders(shared=_SHARED))
    coordinator = _measure(store).size(LoneFolders(shared=_SHARED, coordinators=_COORDINATORS))

    assert annotator == DiskSpace(amount=5.2, unit=StorageUnit.MEGABYTE)
    assert coordinator == DiskSpace(amount=5.29, unit=StorageUnit.MEGABYTE)


def test_a_week_that_two_computers_packed_counts_once_by_its_larger_bundle() -> None:
    store = _Store()
    for key, size in (("a" * 16, 2_000_000), ("b" * 16, 3_000_000), ("c" * 16, 1_000_000)):
        store.write_file(f"{_SHARED}/bundles/2030-01-07-{key}.zip", b"x" * size)

    assert _measure(store).size(_FOLDERS).amount == 3


def test_a_file_whose_name_or_folder_gives_no_day_is_left_out() -> None:
    # The storage lists both strays before the week's own bundle and record file.
    store = _Store()
    for path, size in (
        (f"{_SHARED}/bundles/.DS_Store", 1_000_000),
        (f"{_SHARED}/bundles/2030-01-07-{'a' * 16}.zip", 2_000_000),
        (f"{_SHARED}/records/.old/080000-{'a' * 16}-0001.jsonl", 1_000_000),
        (f"{_SHARED}/records/2030-01-14/080000-{'a' * 16}-0002.jsonl", 3_000_000),
    ):
        store.write_file(path, b"x" * size)

    assert _measure(store).size(_FOLDERS).amount == 5


def test_a_size_of_a_gigabyte_is_given_in_gigabytes(monkeypatch: pytest.MonkeyPatch) -> None:
    store = _Store()
    bundle = StoredFile(f"{_SHARED}/bundles/2030-01-07-{'a' * 16}.zip", 1_000_000_000)
    monkeypatch.setattr(
        store, "list_files", lambda folder: [bundle] if folder == f"{_SHARED}/bundles" else []
    )

    assert _measure(store).size(_FOLDERS) == DiskSpace(amount=1, unit=StorageUnit.GIGABYTE)


def test_the_time_divides_the_size_by_the_speed_that_rclone_measured() -> None:
    store = _Store()
    _season(store)

    # rclone moved 1,000,000 bytes in 10 seconds, so 5,590,000 bytes take 55.9 seconds.
    time = _measure(store, moved=1_000_000, seconds=10).time(_FOLDERS)

    assert time == dt.timedelta(seconds=56)
    assert not store.given


@pytest.mark.parametrize(
    "rclone",
    [None, _Rclone(0, 0), _Rclone(0, 4.0), _Rclone(200, 0)],
    ids=["no rclone", "nothing moved", "no byte", "no second"],
)
def test_a_start_with_no_measured_download_times_one_record_file(rclone: _Rclone | None) -> None:
    store = _Store()
    _season(store)

    # The largest record file of the plan holds 700,000 bytes and takes 2 seconds, so 5,590,000
    # bytes take 15.97 seconds.
    time = FirstDownload(store, RclonePace(rclone), _Stopwatch()).time(_FOLDERS)

    assert time == dt.timedelta(seconds=16)
    assert store.given == [f"{_SHARED}/records/2030-01-15/080000-aaaaaaaaaaaaaaaa-0004.jsonl"]


def test_a_season_whose_weeks_are_all_bundled_times_its_smallest_bundle() -> None:
    store = _Store()
    for monday, size in (("2030-01-07", 1_000_000), ("2030-01-14", 3_000_000)):
        store.write_file(f"{_SHARED}/bundles/{monday}-{'a' * 16}.zip", b"x" * size)

    assert _measure(store).time(_FOLDERS) == dt.timedelta(seconds=8)
    assert store.given == [f"{_SHARED}/bundles/2030-01-07-{'a' * 16}.zip"]


def test_an_empty_record_file_is_never_the_one_that_is_timed() -> None:
    # An upload cut at its start left a record file of no bytes, which gives no speed.
    store = _Store()
    bundle = f"{_SHARED}/bundles/2030-01-07-{'a' * 16}.zip"
    store.write_file(bundle, b"x" * 1_000_000)
    store.write_file(f"{_SHARED}/records/2030-01-14/080000-{'a' * 16}-0001.jsonl", b"")

    assert _measure(store).time(_FOLDERS) == dt.timedelta(seconds=2)
    assert store.given == [bundle]


def test_a_week_whose_bundle_is_empty_counts_by_its_record_files() -> None:
    store = _Store()
    store.write_file(f"{_SHARED}/bundles/2030-01-07-{'a' * 16}.zip", b"")
    store.write_file(f"{_SHARED}/records/2030-01-08/080000-{'a' * 16}-0001.jsonl", b"x" * 1_000_000)

    assert _measure(store).size(_FOLDERS).amount == 1


def test_an_empty_organisation_takes_no_time_and_reads_nothing() -> None:
    store = _Store()

    assert _measure(store).time(_FOLDERS) == dt.timedelta()
    assert not store.given


def test_a_store_that_does_not_answer_gives_no_size() -> None:
    with pytest.raises(CloudStoreUnreachableError):
        _measure(_Store(silent=True)).size(_FOLDERS)


def test_an_answer_of_rclone_in_another_form_gives_no_time() -> None:
    store = _Store()
    _season(store)

    with pytest.raises(CloudStoreError, match="form PACHA does not read"):
        _measure(store, moved="many").time(_FOLDERS)
