"""The rules that shape the restore screens' reads: the plan, the result and a person's lists."""

import dataclasses
import uuid
from collections.abc import Iterable
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from pacha.media.restore_queries import (
    ImportedMedium,
    copy_plans,
    erased_mark,
    reading_place,
    restore_result,
    unsent_by_card,
)
from pacha.media.restores import RestoreMedium, RestoreRun, plan_restore
from pacha.shared_kernel.dtos import DeploymentCopyPlan, FailedFile, RestoredFile, SkippedFile
from pacha.shared_kernel.enumerations import ErasedMark, FileState, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint

DISK_A = BackupPlaceId(uuid.UUID(int=1))
DISK_B = BackupPlaceId(uuid.UUID(int=2))
NAMES = {DISK_A: "Disco A", DISK_B: "Disco B"}
CAM03 = DeploymentId(uuid.UUID(int=32))
CAM04 = DeploymentId(uuid.UUID(int=31))
"""Two deployments whose codes sort in the reverse order of their identifiers."""

_PLAIN = RestoreMedium(
    id=MediaId(uuid.UUID(int=10)),
    fingerprint=Fingerprint("a" * 64),
    size_bytes=1_000,
    file_state=FileState.AVAILABLE,
    carries_gps=False,
    shared_copy_fingerprint=None,
    file_name="IMG_0001.JPG",
    places=(DISK_A,),
    deployment=CAM03,
    card="CAM03_R4",
    file_state_reason=None,
)
"""A healthy photo without GPS, held on the first disk."""


def _medium(**changes: Any) -> RestoreMedium:  # noqa: ANN401  # Each test changes its own fields.
    return dataclasses.replace(_PLAIN, **changes)


def _run(
    *returned: tuple[RestoreMedium, FolderKind],
    failed: Iterable[RestoreMedium] = (),
    opened: bool = True,
) -> RestoreRun:
    """Make the account of a run that restored each medium into its folder and failed others."""
    return RestoreRun(
        restored={medium.id: folder for medium, folder in returned},
        failed=frozenset(medium.id for medium in failed),
        coordinators_part_opened=opened,
    )


def test_a_named_place_is_the_place_that_the_restore_reads() -> None:
    assert reading_place([_medium(places=(DISK_A,))], DISK_B, NAMES) == DISK_B


def test_without_a_named_place_the_first_place_by_name_that_holds_a_copy_is_read() -> None:
    media = [_medium(places=(DISK_B,)), _medium(places=(DISK_B, DISK_A))]

    assert reading_place(media, None, NAMES) == DISK_A


def test_two_places_of_one_name_are_told_apart_by_their_identifiers() -> None:
    names = {DISK_A: "Disco", DISK_B: "Disco"}

    assert reading_place([_medium(places=(DISK_B, DISK_A))], None, names) == DISK_A


def test_no_place_is_read_when_none_holds_a_copy_of_any_medium() -> None:
    assert reading_place([_medium(places=())], None, NAMES) is None


def test_a_plan_counts_the_photos_that_return_and_their_sizes_for_each_deployment() -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=1)), size_bytes=300),
        _medium(id=MediaId(uuid.UUID(int=2)), size_bytes=500),
        _medium(id=MediaId(uuid.UUID(int=3)), size_bytes=700, deployment=CAM04),
    ]

    plans = copy_plans(media, None, {CAM04: "CAM04", CAM03: "CAM03"})

    # The rows follow the codes, though CAM03 has the greater identifier.
    assert plans == (
        DeploymentCopyPlan(deployment=CAM03, code="CAM03", file_count=2, total_size=800),
        DeploymentCopyPlan(deployment=CAM04, code="CAM04", file_count=1, total_size=700),
    )


def test_a_plan_leaves_out_an_erased_photo_and_one_that_no_place_holds() -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=1)), size_bytes=300),
        _medium(id=MediaId(uuid.UUID(int=2)), file_state=FileState.ERASED, size_bytes=900),
        _medium(id=MediaId(uuid.UUID(int=3)), places=(), size_bytes=700),
    ]

    plans = copy_plans(media, None, {CAM03: "CAM03"})

    assert plans[0].file_count == 1
    assert plans[0].total_size == 300


def test_a_plan_counts_a_photo_with_gps_that_has_no_members_copy() -> None:
    # The plan comes before she gives the password, so it counts the original (D-881; UC-15 V5.2).
    original = _medium(carries_gps=True, shared_copy_fingerprint=None, size_bytes=400)

    plans = copy_plans([original], None, {CAM03: "CAM03"})

    assert (plans[0].file_count, plans[0].total_size) == (1, 400)


def test_a_plan_counts_only_the_photos_that_the_named_place_holds() -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=1)), places=(DISK_A,)),
        _medium(id=MediaId(uuid.UUID(int=2)), places=(DISK_B,)),
    ]

    plans = copy_plans(media, DISK_B, {CAM03: "CAM03"})

    assert plans[0].file_count == 1


def test_a_deployment_with_no_photo_to_return_still_shows_with_no_file() -> None:
    plans = copy_plans([_medium(file_state=FileState.ERASED)], None, {CAM03: "CAM03"})

    assert plans == (
        DeploymentCopyPlan(deployment=CAM03, code="CAM03", file_count=0, total_size=0),
    )


def test_a_photo_in_papelera_returns_there_and_a_retained_one_to_the_coordinators() -> None:
    binned = _medium(
        id=MediaId(uuid.UUID(int=1)),
        file_name="IMG_0001.JPG",
        file_state=FileState.IN_THE_RECYCLE_BIN,
    )
    kept = _medium(
        id=MediaId(uuid.UUID(int=2)), file_name="IMG_0002.JPG", file_state=FileState.RETAINED
    )
    run = _run((binned, FolderKind.SHARED_FOLDER), (kept, FolderKind.COORDINATORS_FOLDER))

    result = restore_result([binned, kept], None, run)

    assert result.restored == (
        RestoredFile(
            file_name="IMG_0001.JPG", folder=FolderKind.SHARED_FOLDER.value, in_recycle_bin=True
        ),
        RestoredFile(
            file_name="IMG_0002.JPG",
            folder=FolderKind.COORDINATORS_FOLDER.value,
            in_recycle_bin=False,
        ),
    )


def test_a_restored_photo_shows_the_folder_that_its_run_returned_it_to() -> None:
    gps = _medium(id=MediaId(uuid.UUID(int=3)), file_name="IMG_0003.JPG", carries_gps=True)
    plain = _medium(id=MediaId(uuid.UUID(int=4)), file_name="IMG_0004.JPG")
    run = _run((gps, FolderKind.COORDINATORS_FOLDER), (plain, FolderKind.SHARED_FOLDER))

    result = restore_result([gps, plain], None, run)

    assert [(r.file_name, r.folder) for r in result.restored] == [
        ("IMG_0003.JPG", FolderKind.COORDINATORS_FOLDER.value),
        ("IMG_0004.JPG", FolderKind.SHARED_FOLDER.value),
    ]


def test_a_healthy_photo_that_its_run_restored_is_a_restored_photo() -> None:
    healthy = _medium(file_state=FileState.AVAILABLE)

    result = restore_result([healthy], None, _run((healthy, FolderKind.SHARED_FOLDER)))

    assert [r.file_name for r in result.restored] == ["IMG_0001.JPG"]


def test_a_photo_that_its_run_left_out_is_not_a_restored_photo() -> None:
    restored = _medium(id=MediaId(uuid.UUID(int=1)), file_name="IMG_0001.JPG")
    left_out = _medium(id=MediaId(uuid.UUID(int=2)), file_name="IMG_0002.JPG")

    result = restore_result([restored, left_out], None, _run((restored, FolderKind.SHARED_FOLDER)))

    assert [r.file_name for r in result.restored] == ["IMG_0001.JPG"]


def test_a_request_that_no_run_served_lists_nothing_restored() -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=1)), file_state=FileState.IN_THE_RECYCLE_BIN),
        _medium(id=MediaId(uuid.UUID(int=2)), file_state=FileState.RETAINED),
        _medium(id=MediaId(uuid.UUID(int=3)), file_state=FileState.AVAILABLE),
    ]

    assert not restore_result(media, None, None).restored


def test_an_erased_photo_that_the_place_still_holds_is_skipped_with_its_mark() -> None:
    erased = _medium(file_state=FileState.ERASED, file_name="IMG_0002.JPG")

    result = restore_result([erased], None, None)

    assert result.skipped_erased == (
        SkippedFile(file_name="IMG_0002.JPG", erased_mark=ErasedMark.RECYCLE_BIN_EMPTIED),
    )


def test_an_erased_photo_that_no_place_holds_is_not_listed() -> None:
    erased = _medium(file_state=FileState.ERASED, places=())

    assert not restore_result([erased], None, None).skipped_erased


def test_a_reason_kept_with_an_erased_photo_marks_it_erased_with_borrar_el_archivo() -> None:
    assert erased_mark("solicitud de la persona fotografiada") is ErasedMark.ERASED_WITH_DELETE_FILE
    assert erased_mark("") is ErasedMark.RECYCLE_BIN_EMPTIED
    assert erased_mark(None) is ErasedMark.RECYCLE_BIN_EMPTIED


def test_a_damaged_photo_fails_whether_or_not_a_place_holds_its_copy() -> None:
    held = _medium(file_state=FileState.UNVERIFIED, file_name="IMG_0001.JPG")
    unheld = _medium(file_state=FileState.UNREADABLE, file_name="IMG_0002.JPG", places=())

    result = restore_result([held, unheld], None, None)

    assert result.failed == (
        FailedFile(file_name="IMG_0001.JPG", card="CAM03_R4"),
        FailedFile(file_name="IMG_0002.JPG", card="CAM03_R4"),
    )


def test_a_healthy_photo_that_the_run_failed_to_restore_fails_by_name_and_card() -> None:
    healthy = _medium(file_state=FileState.AVAILABLE)

    result = restore_result([healthy], None, _run(failed=[healthy]))

    # A healthy photo keeps its state when its restore fails, so only the run's note shows it.
    assert result.failed == (FailedFile(file_name="IMG_0001.JPG", card="CAM03_R4"),)
    assert not result.restored


def test_a_photo_in_papelera_that_the_run_failed_is_a_failure_and_no_restored_file() -> None:
    binned = _medium(file_state=FileState.IN_THE_RECYCLE_BIN)

    result = restore_result([binned], None, _run(failed=[binned]))

    assert [f.file_name for f in result.failed] == ["IMG_0001.JPG"]
    assert not result.restored


def test_a_damaged_photo_that_the_run_also_failed_is_listed_once() -> None:
    damaged = _medium(file_state=FileState.UNREADABLE)

    result = restore_result([damaged], None, _run(failed=[damaged]))

    assert [f.file_name for f in result.failed] == ["IMG_0001.JPG"]


def test_a_photo_that_the_run_restored_is_no_failure() -> None:
    healthy = _medium()
    other = _medium(id=MediaId(uuid.UUID(int=11)), file_name="IMG_0002.JPG")

    result = restore_result(
        [healthy, other], None, _run((healthy, FolderKind.SHARED_FOLDER), failed=[other])
    )

    assert [r.file_name for r in result.restored] == ["IMG_0001.JPG"]
    assert [f.file_name for f in result.failed] == ["IMG_0002.JPG"]


def test_a_request_that_no_run_served_fails_only_the_damaged_photos() -> None:
    healthy = _medium()
    damaged = _medium(
        id=MediaId(uuid.UUID(int=11)), file_name="IMG_0002.JPG", file_state=FileState.UNVERIFIED
    )

    result = restore_result([healthy, damaged], None, None)

    assert [f.file_name for f in result.failed] == ["IMG_0002.JPG"]


def test_a_lost_photo_is_no_failure_of_the_restore() -> None:
    assert not restore_result([_medium(file_state=FileState.LOST, places=())], None, None).failed


def test_the_coordinators_part_is_restored_when_the_password_opened_it_in_the_run() -> None:
    gps = _medium(carries_gps=True)
    run = _run((gps, FolderKind.COORDINATORS_FOLDER), opened=True)

    assert restore_result([gps], None, run).coordinators_part_restored


def test_the_coordinators_part_is_left_out_when_the_password_did_not_open_it_in_the_run() -> None:
    gps = _medium(carries_gps=True)
    run = _run((gps, FolderKind.SHARED_FOLDER), opened=False)

    assert not restore_result([gps], None, run).coordinators_part_restored


def test_a_run_that_restored_healthy_originals_without_the_password_left_the_part_out() -> None:
    healthy = _medium(file_state=FileState.AVAILABLE, carries_gps=True)
    run = _run((healthy, FolderKind.SHARED_FOLDER), opened=False)

    result = restore_result([healthy], None, run)

    assert [r.folder for r in result.restored] == [FolderKind.SHARED_FOLDER.value]
    assert not result.coordinators_part_restored


def test_the_coordinators_part_is_not_restored_when_no_run_served_the_request() -> None:
    assert not restore_result([_medium(carries_gps=True)], None, None).coordinators_part_restored


def test_a_damaged_original_that_stays_damaged_leaves_the_part_open_and_fails_by_name() -> None:
    gps = _medium(file_state=FileState.UNREADABLE, carries_gps=True)

    result = restore_result([gps], None, _run(opened=True))

    assert result.coordinators_part_restored
    assert [f.file_name for f in result.failed] == ["IMG_0001.JPG"]


def test_a_restore_states_no_time_since_no_port_measures_one() -> None:
    assert restore_result([_medium()], None, _run()).estimated_time is None


def _imported(
    number: int, card: str, file_state: FileState = FileState.AVAILABLE
) -> ImportedMedium:
    return ImportedMedium(id=MediaId(uuid.UUID(int=number)), card=card, file_state=file_state)


def test_unsent_media_count_for_each_card_what_the_cloud_store_lacks() -> None:
    media = [_imported(n, "ST07_R2" if n % 2 else "ST03_R5") for n in range(1, 6)]
    held = {MediaId(uuid.UUID(int=1)), MediaId(uuid.UUID(int=2))}

    unsent = unsent_by_card(media, held)

    assert [(u.card, u.media_count) for u in unsent] == [("ST03_R5", 1), ("ST07_R2", 2)]


def test_a_card_whose_media_the_cloud_store_holds_is_not_listed() -> None:
    media = [_imported(1, "ST03_R5")]

    assert not unsent_by_card(media, {MediaId(uuid.UUID(int=1))})


@given(
    states=st.lists(
        st.sampled_from([FileState.AVAILABLE, FileState.ERASED, FileState.UNREADABLE]),
        max_size=12,
    ),
    held=st.booleans(),
)
def test_a_plan_never_counts_more_photos_than_the_restore_brings_back(
    states: list[FileState], *, held: bool
) -> None:
    media = [
        _medium(
            id=MediaId(uuid.UUID(int=index)),
            file_state=state,
            places=(DISK_A,) if held else (),
        )
        for index, state in enumerate(states, start=1)
    ]

    plans = copy_plans(media, None, {CAM03: "CAM03"})
    work, _ = plan_restore(media, None, with_password=True)

    assert plans[0].file_count == len(work)
    assert plans[0].total_size == sum(item.medium.size_bytes for item in work)


@given(
    drawn=st.lists(
        st.tuples(
            st.sampled_from(["ST03_R5", "ST07_R2", "ST09_R1"]),
            st.sampled_from(
                [
                    FileState.AVAILABLE,
                    FileState.UNVERIFIED,
                    FileState.UNREADABLE,
                    FileState.IN_THE_RECYCLE_BIN,
                    FileState.RETAINED,
                ]
            ),
            st.booleans(),
        ),
        max_size=15,
    )
)
def test_the_unsent_counts_add_up_to_the_media_the_cloud_store_lacks(
    drawn: list[tuple[str, FileState, bool]],
) -> None:
    media = [_imported(n, card, state) for n, (card, state, _) in enumerate(drawn)]
    covered = {
        medium.id for medium, (*_, is_covered) in zip(media, drawn, strict=True) if is_covered
    }

    unsent = unsent_by_card(media, covered)

    damaged = (FileState.UNVERIFIED, FileState.UNREADABLE)
    lacking = [card for card, state, is_covered in drawn if not is_covered or state in damaged]
    assert sum(item.media_count for item in unsent) == len(lacking)
    assert [item.card for item in unsent] == sorted(set(lacking))


@given(
    restored=st.sets(st.integers(min_value=1, max_value=8)),
    folder=st.sampled_from(list(FolderKind)),
)
def test_the_files_restored_are_those_of_the_run_in_the_order_of_the_media(
    restored: set[int], folder: FolderKind
) -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=index)), file_name=f"IMG_{index:04d}.JPG")
        for index in range(1, 9)
    ]
    run = _run(
        *((medium, folder) for index, medium in enumerate(media, start=1) if index in restored)
    )

    result = restore_result(media, None, run)

    assert [r.file_name for r in result.restored] == [f"IMG_{i:04d}.JPG" for i in sorted(restored)]
    assert {r.folder for r in result.restored} <= {folder.value}


@given(failed=st.sets(st.integers(min_value=1, max_value=8)))
def test_the_files_failed_are_those_of_the_run_in_the_order_of_the_media(failed: set[int]) -> None:
    media = [
        _medium(id=MediaId(uuid.UUID(int=index)), file_name=f"IMG_{index:04d}.JPG")
        for index in range(1, 9)
    ]
    run = _run(failed=(medium for index, medium in enumerate(media, start=1) if index in failed))

    result = restore_result(media, None, run)

    assert [f.file_name for f in result.failed] == [f"IMG_{i:04d}.JPG" for i in sorted(failed)]
    assert not result.restored
