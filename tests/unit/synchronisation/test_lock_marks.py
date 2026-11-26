"""Unit tests of LockMarkFiles, which keeps each partition lock's last mark in the cloud store.

While a coordinator's request is open, her computer marks her lock alive, and the lock lapses 10
minutes after its last mark (UC-06 main.2, D-904). Each lock has one file in the coordinators'
folder that holds the trusted time of its last mark (D-354, D-371). The tests run over a cloud
store kept in memory, behind the store's protocol (C12 of D-1066).
"""

import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import PartitionLockId
from pacha.synchronisation.adapters.lock_marks import LockMarkFiles
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import CloudStoreError
from tests.support.clock import START
from tests.support.synchronisation import FakeCloudStore

_ROOT: Final = "Shared drive/PACHA · Invented Camera Group"
_SHARED: Final = SharedFolder(folder=f"{_ROOT}/shared", shared_by="the founder")
_LOCK: Final = PartitionLockId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071a1"))
_FILE: Final = f"{_ROOT}/coordinators/partition-locks/{_LOCK}"


def _marks(store: FakeCloudStore, *folders: SharedFolder) -> LockMarkFiles:
    return LockMarkFiles(store, FolderList(folders or (_SHARED,)))


def test_a_lock_without_a_mark_file_has_no_mark() -> None:
    store = FakeCloudStore()

    marked = _marks(store).last_marked(_LOCK)

    assert marked is None


def test_one_mark_lands_in_the_coordinators_folder_in_utc() -> None:
    store = FakeCloudStore()
    at = START.astimezone(dt.timezone(dt.timedelta(hours=-5)))

    _marks(store).mark_alive(_LOCK, at)

    assert store.files == {_FILE: b"2030-01-07T09:30:00.000000+00:00"}
    assert _marks(store).last_marked(_LOCK) == START


def test_a_later_mark_replaces_the_earlier_one() -> None:
    store = FakeCloudStore()
    marks = _marks(store)
    later = START + dt.timedelta(seconds=5)

    marks.mark_alive(_LOCK, START)
    marks.mark_alive(_LOCK, later)

    assert marks.last_marked(_LOCK) == later
    assert list(store.files) == [_FILE]


@pytest.mark.parametrize(
    "content", [b"2030-01-07T14:30:00+05:00", b"2030-01-07T09:30:00.000000+00:00\n"]
)
def test_a_mark_with_another_offset_or_a_line_end_reads_as_the_same_instant_in_utc(
    content: bytes,
) -> None:
    store = FakeCloudStore(files={_FILE: content})

    marked = _marks(store).last_marked(_LOCK)

    assert marked == START
    assert marked is not None
    assert marked.tzinfo is dt.UTC


def test_each_lock_keeps_a_mark_of_its_own() -> None:
    store = FakeCloudStore()
    marks = _marks(store)
    other = PartitionLockId(uuid.uuid4())

    marks.mark_alive(_LOCK, START)

    assert marks.last_marked(other) is None


def test_the_coordinators_folder_itself_also_places_the_marks() -> None:
    store = FakeCloudStore()
    coordinators = SharedFolder(folder=f"{_ROOT}/coordinators", shared_by="the founder")

    _marks(store, coordinators).mark_alive(_LOCK, START)

    assert list(store.files) == [_FILE]


def test_an_organisation_folder_at_the_store_s_root_places_the_marks_there() -> None:
    store = FakeCloudStore()

    _marks(store, SharedFolder(folder="shared", shared_by="the founder")).mark_alive(_LOCK, START)

    assert list(store.files) == [f"coordinators/partition-locks/{_LOCK}"]


@pytest.mark.parametrize("content", [b"", b"yesterday", b"2030-01-07T09:30:00", b"\xff\xfe"])
def test_a_file_without_an_instant_and_its_offset_counts_as_no_mark(content: bytes) -> None:
    store = FakeCloudStore(files={_FILE: content})

    marked = _marks(store).last_marked(_LOCK)

    assert marked is None


def test_a_mark_without_a_time_zone_is_refused_and_nothing_is_written() -> None:
    store = FakeCloudStore()

    with pytest.raises(ValueError, match="time zone"):
        _marks(store).mark_alive(_LOCK, START.replace(tzinfo=None))

    assert not store.files


def test_a_computer_of_no_organisation_has_no_folder_for_the_marks() -> None:
    store = FakeCloudStore()
    marks = LockMarkFiles(store, FolderList(()))
    elsewhere = LockMarkFiles(store, FolderList((SharedFolder(folder="a/b", shared_by="x"),)))

    with pytest.raises(CloudStoreError, match="no folder of an organisation"):
        marks.mark_alive(_LOCK, START)
    with pytest.raises(CloudStoreError, match="no folder of an organisation"):
        elsewhere.last_marked(_LOCK)


def test_a_store_that_does_not_answer_fails_both_the_read_and_the_mark() -> None:
    store = FakeCloudStore(unreachable=True)

    with pytest.raises(CloudStoreError):
        _marks(store).last_marked(_LOCK)
    with pytest.raises(CloudStoreError):
        _marks(store).mark_alive(_LOCK, START)
