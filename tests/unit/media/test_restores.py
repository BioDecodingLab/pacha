"""The rules of a restore: the files of each medium, the place it reads and the room it needs."""

import dataclasses
import uuid
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.restores import (
    REPAIRABLE,
    RestoreMedium,
    RestorePart,
    RestoreWork,
    bytes_needed,
    leave_out_held,
    part_open_at_start,
    place_for,
    plan_restore,
    restore_parts,
)
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint

DISK_A = BackupPlaceId(uuid.UUID(int=1))
DISK_B = BackupPlaceId(uuid.UUID(int=2))
ORIGINAL = Fingerprint("a" * 64)
MEMBERS = Fingerprint("b" * 64)
SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


_PLAIN = RestoreMedium(
    id=MediaId(uuid.UUID(int=10)),
    fingerprint=ORIGINAL,
    size_bytes=1_000,
    file_state=FileState.UNREADABLE,
    carries_gps=False,
    shared_copy_fingerprint=None,
    file_name="IMG_0001.JPG",
    places=(DISK_A,),
    deployment=DeploymentId(uuid.UUID(int=31)),
    card="CAM03_R4",
    file_state_reason=None,
)
"""A damaged photo without GPS, held on the first disk."""


def _medium(**changes: Any) -> RestoreMedium:  # noqa: ANN401  # Each test changes its own fields.
    return dataclasses.replace(_PLAIN, **changes)


def _gps(**changes: Any) -> RestoreMedium:  # noqa: ANN401  # Each test changes its own fields.
    return _medium(carries_gps=True, shared_copy_fingerprint=MEMBERS, **changes)


def test_a_photo_without_gps_returns_to_the_shared_folder() -> None:
    parts = restore_parts(_medium(), with_password=True)

    assert parts == (RestorePart(ORIGINAL, locked=False, folder=SHARED),)


def test_a_photo_with_gps_returns_its_original_locked_and_its_members_copy_plain() -> None:
    parts = restore_parts(_gps(), with_password=True)

    assert parts == (
        RestorePart(ORIGINAL, locked=True, folder=COORDINATORS),
        RestorePart(MEMBERS, locked=False, folder=SHARED),
    )


def test_a_lost_password_returns_only_the_members_copy_of_a_photo_with_gps() -> None:
    parts = restore_parts(_gps(), with_password=False)

    assert parts == (RestorePart(MEMBERS, locked=False, folder=SHARED),)


def test_a_photo_with_gps_and_no_members_copy_returns_nothing_without_the_password() -> None:
    medium = _medium(carries_gps=True)

    assert not restore_parts(medium, with_password=False)


def test_an_erased_file_never_returns() -> None:
    assert not restore_parts(_gps(file_state=FileState.ERASED), with_password=True)


def test_a_retained_file_returns_to_the_coordinators_folder_only() -> None:
    plain = restore_parts(_medium(file_state=FileState.RETAINED), with_password=False)
    gps = restore_parts(_gps(file_state=FileState.RETAINED), with_password=True)

    assert plain == (RestorePart(ORIGINAL, locked=False, folder=COORDINATORS),)
    assert gps == (RestorePart(ORIGINAL, locked=True, folder=COORDINATORS),)


def test_a_retained_photo_with_gps_returns_its_members_copy_to_the_coordinators() -> None:
    parts = restore_parts(_gps(file_state=FileState.RETAINED), with_password=False)

    assert parts == (RestorePart(MEMBERS, locked=False, folder=COORDINATORS),)


@pytest.mark.parametrize(
    ("named", "places", "expected"),
    [
        (None, (DISK_A, DISK_B), DISK_A),
        (None, (), None),
        (DISK_B, (DISK_A, DISK_B), DISK_B),
        (DISK_B, (DISK_A,), None),
    ],
    ids=["first-by-name", "none-held", "named-held", "named-not-held"],
)
def test_the_restore_reads_the_named_place_or_the_first_that_holds_a_copy(
    named: BackupPlaceId | None,
    places: tuple[BackupPlaceId, ...],
    expected: BackupPlaceId | None,
) -> None:
    assert place_for(_medium(places=places), named) == expected


def test_a_damaged_file_that_no_place_holds_is_named_and_a_good_one_stays_out() -> None:
    held = _medium(id=MediaId(uuid.UUID(int=11)))
    damaged = _medium(id=MediaId(uuid.UUID(int=12)), places=())
    good = _medium(id=MediaId(uuid.UUID(int=13)), places=(), file_state=FileState.AVAILABLE)

    work, unheld = plan_restore([held, damaged, good], None, with_password=True)

    assert [item.medium for item in work] == [held]
    assert unheld == [damaged]


def test_an_erased_file_without_a_copy_is_neither_restored_nor_named() -> None:
    erased = _medium(file_state=FileState.ERASED, places=())

    assert plan_restore([erased], DISK_A, with_password=True) == ([], [])


@pytest.mark.parametrize("state", list(FileState))
def test_only_a_damaged_file_whose_original_returns_becomes_available(state: FileState) -> None:
    medium = _gps(file_state=state)
    whole = RestoreWork(medium, DISK_A, restore_parts(medium, with_password=True))
    members_only = RestoreWork(medium, DISK_A, restore_parts(medium, with_password=False))

    assert whole.becomes_available is (state in REPAIRABLE)
    assert not members_only.becomes_available


def test_the_room_counts_a_photo_with_gps_twice() -> None:
    work, _ = plan_restore([_medium(), _gps()], DISK_A, with_password=True)

    assert bytes_needed(work) == 3_000


def test_a_file_that_the_cloud_store_holds_is_marked_and_takes_no_room() -> None:
    gps = _gps(file_state=FileState.AVAILABLE)
    work, _ = plan_restore([gps], DISK_A, with_password=True)

    left = leave_out_held(work, {(gps.id, COORDINATORS)})

    assert [part.held for part in left[0].parts] == [True, False]
    assert bytes_needed(left) == 1_000


def test_a_whole_file_held_leaves_the_work_unless_its_record_still_changes() -> None:
    done = _medium(id=MediaId(uuid.UUID(int=11)), file_state=FileState.AVAILABLE)
    damaged = _medium(id=MediaId(uuid.UUID(int=12)))
    work, _ = plan_restore([done, damaged], DISK_A, with_password=True)

    left = leave_out_held(work, {(done.id, SHARED), (damaged.id, SHARED)})

    assert [item.medium for item in left] == [damaged]
    assert left[0].becomes_available
    assert bytes_needed(left) == 0


def test_a_run_reads_the_locked_part_only_for_an_original_that_the_cloud_store_lacks() -> None:
    gps = _gps(file_state=FileState.AVAILABLE)
    work, _ = plan_restore([gps], DISK_A, with_password=True)

    lacking = work[0]
    held = leave_out_held(work, {(gps.id, COORDINATORS)})[0]

    assert lacking.reads_locked_part
    assert not held.reads_locked_part


def test_a_password_opens_the_part_from_the_start_when_the_run_has_no_file_in_it() -> None:
    work, _ = plan_restore([_medium(), _gps()], DISK_A, with_password=False)

    assert part_open_at_start(work, with_password=True)


def test_a_password_opens_the_part_only_once_a_file_of_it_returns() -> None:
    work, _ = plan_restore([_medium(), _gps()], DISK_A, with_password=True)

    assert not part_open_at_start(work, with_password=True)


def test_the_part_is_never_open_without_a_password() -> None:
    work, _ = plan_restore([_medium()], DISK_A, with_password=False)

    assert not part_open_at_start(work, with_password=False)


_MEDIA = st.builds(
    _medium,
    size_bytes=st.integers(min_value=0, max_value=10**9),
    file_state=st.sampled_from(list(FileState)),
    carries_gps=st.booleans(),
    shared_copy_fingerprint=st.sampled_from([None, MEMBERS]),
    places=st.sampled_from([(), (DISK_A,), (DISK_B,), (DISK_A, DISK_B)]),
)


@given(medium=_MEDIA, with_password=st.booleans())
def test_a_locked_part_needs_the_password_and_returns_to_the_coordinators(
    medium: RestoreMedium,
    with_password: bool,  # noqa: FBT001  # Hypothesis passes each drawn value by keyword.
) -> None:
    parts = restore_parts(medium, with_password=with_password)

    assert all(part.folder is COORDINATORS for part in parts if part.locked)
    assert with_password or not any(part.locked for part in parts)
    assert len(parts) <= 2


@given(media=st.lists(_MEDIA, max_size=8), named=st.sampled_from([None, DISK_A, DISK_B]))
def test_every_medium_of_the_work_is_read_from_a_place_that_holds_it(
    media: list[RestoreMedium], named: BackupPlaceId | None
) -> None:
    work, unheld = plan_restore(media, named, with_password=True)

    assert all(item.place in item.medium.places and item.parts for item in work)
    assert all(medium.file_state in REPAIRABLE for medium in unheld)


def _without_members_copy(item: RestoreWork) -> RestoreWork:
    originals = tuple(p for p in item.parts if p.fingerprint == item.medium.fingerprint)
    return dataclasses.replace(item, parts=originals)


@given(media=st.lists(_MEDIA, max_size=8), with_password=st.booleans())
def test_the_room_holds_each_original_and_grows_by_its_size_for_each_members_copy(
    media: list[RestoreMedium],
    with_password: bool,  # noqa: FBT001  # Hypothesis passes each drawn value by keyword.
) -> None:
    work, _ = plan_restore(media, None, with_password=with_password)
    needed = bytes_needed(work)

    originals = [i for i in work if any(p.fingerprint == i.medium.fingerprint for p in i.parts)]
    assert needed >= sum(item.medium.size_bytes for item in originals)
    for index, item in enumerate(work):
        if any(part.fingerprint != item.medium.fingerprint for part in item.parts):
            fewer = [*work[:index], _without_members_copy(item), *work[index + 1 :]]
            assert bytes_needed(fewer) == needed - item.medium.size_bytes


@given(media=st.lists(_MEDIA, max_size=8), with_password=st.booleans())
def test_a_file_held_in_the_cloud_store_frees_its_room_and_a_whole_hold_needs_none(
    media: list[RestoreMedium],
    with_password: bool,  # noqa: FBT001  # Hypothesis passes each drawn value by keyword.
) -> None:
    work, _ = plan_restore(media, None, with_password=with_password)
    every = {(item.medium.id, part.folder) for item in work for part in item.parts}

    left = leave_out_held(work, every)

    assert bytes_needed(left) == 0
    assert all(item.becomes_available for item in left)
    assert leave_out_held(work, set()) == work
