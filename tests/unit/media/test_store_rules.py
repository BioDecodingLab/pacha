"""The rules of the check of the cloud store, on values with no file and no store (UC-10 E20, E24).

A medium's fingerprint is the SHA-256 of its original, and the store reports the SHA-256 of what
lies there (D-584). Every medium here is invented.
"""

import dataclasses
import hashlib
import uuid
from collections.abc import Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.store_ports import StoredFile
from pacha.media.store_rules import Checked, Finding, StoreMedium, StoreProblem, judge
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.values import Fingerprint

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _medium(
    number: int,
    state: FileState = FileState.AVAILABLE,
    *,
    gps: bool = False,
    marked: bool = False,
    path: str | None = None,
) -> Checked:
    medium = StoreMedium(
        id=MediaId(uuid.UUID(int=100 + number)),
        fingerprint=Fingerprint(_sha(f"original {number}")),
        file_state=state,
        carries_gps=gps,
        shared_copy_fingerprint=Fingerprint(_sha(f"copy {number}")) if gps else None,
    )
    return Checked(medium, marked=marked, store_path=path)


def _held(items: Sequence[Checked]) -> set[MediaId]:
    """Name every given medium as covered by a CardUpload."""
    return {item.medium.id for item in items}


def _file(item: Checked, text: str | None = None) -> StoredFile:
    """Make the file that lies under a medium's identifier, as a brought photo's does (MA15)."""
    sha = item.medium.fingerprint if text is None else _sha(text)
    return StoredFile(str(item.medium.id), str(sha))


def test_a_store_that_matches_every_fingerprint_gives_no_finding() -> None:
    items = [_medium(1), _medium(2)]

    judgement = judge(items, {SHARED: [_file(item) for item in items]}, _held(items))

    assert not judgement.findings
    assert judgement.cleared == frozenset()


def test_a_file_with_another_sha_256_is_altered() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: [_file(item, "a puma from elsewhere")]}, _held([item]))

    assert judgement.findings == (
        Finding(StoreProblem.ALTERED, SHARED, str(item.medium.id), item.medium.id),
    )
    assert judgement.marked == {item.medium.id}


def test_a_file_that_the_store_does_not_list_is_missing() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: []}, _held([item]))

    assert judgement.findings == (
        Finding(StoreProblem.MISSING, SHARED, str(item.medium.id), item.medium.id),
    )


def test_the_store_may_write_the_hash_in_capitals() -> None:
    item = _medium(1)
    shouted = StoredFile(str(item.medium.id), str(item.medium.fingerprint).upper())

    assert not judge([item], {SHARED: [shouted]}, _held([item])).findings


def test_a_card_that_the_importing_computer_did_not_record_is_not_read() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: []}, set())

    assert not judgement.findings


def test_only_a_medium_that_went_up_is_expected_in_the_store() -> None:
    states = [FileState.UNVERIFIED, FileState.UNREADABLE, FileState.LOST]
    items = [_medium(number, state) for number, state in enumerate(states, start=1)]

    assert not judge(items, {SHARED: []}, _held(items)).findings


def test_a_medium_in_the_recycle_bin_or_retained_is_still_expected() -> None:
    bin_, kept = _medium(1, FileState.IN_THE_RECYCLE_BIN), _medium(2, FileState.RETAINED)

    judgement = judge([bin_, kept], {SHARED: [], COORDINATORS: []}, _held([bin_, kept]))

    assert {finding.medium for finding in judgement.findings} == {bin_.medium.id, kept.medium.id}


def test_a_retained_file_is_expected_in_the_coordinators_folder_alone() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [], COORDINATORS: [_file(kept)]}, _held([kept]))

    assert not judgement.findings


def test_a_retained_file_in_the_shared_folder_is_misplaced_and_not_missing() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [_file(kept)], COORDINATORS: []}, _held([kept]))

    assert not judgement.findings


def test_a_retained_file_that_lies_in_no_folder_is_missing() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [], COORDINATORS: []}, _held([kept]))

    assert [(f.problem, f.folder) for f in judgement.findings] == [
        (StoreProblem.MISSING, COORDINATORS)
    ]


def test_a_photo_with_gps_has_its_original_and_its_members_copy_checked() -> None:
    item = _medium(1, gps=True)
    original = StoredFile(str(item.medium.id), str(item.medium.fingerprint))
    members = StoredFile(str(item.medium.id), _sha("copy 1"))

    assert not judge([item], {SHARED: [members], COORDINATORS: [original]}, _held([item])).findings
    altered = judge(
        [item], {SHARED: [members], COORDINATORS: [_file(item, "other")]}, _held([item])
    )
    assert [(f.problem, f.folder) for f in altered.findings] == [
        (StoreProblem.ALTERED, COORDINATORS)
    ]
    gone = judge([item], {SHARED: [], COORDINATORS: [original]}, _held([item]))
    assert [(f.problem, f.folder) for f in gone.findings] == [(StoreProblem.MISSING, SHARED)]


def test_a_folder_that_this_computer_did_not_list_is_not_read() -> None:
    item = _medium(1, gps=True)
    members = StoredFile(str(item.medium.id), _sha("copy 1"))

    assert not judge([item], {SHARED: [members]}, _held([item])).findings


def test_an_erased_medium_is_not_missing_and_a_file_of_it_that_returns_is_a_finding() -> None:
    gone = _medium(1, FileState.ERASED)

    assert not judge([gone], {SHARED: []}, _held([gone])).findings
    back = judge([gone], {SHARED: [_file(gone)]}, _held([gone]))
    assert back.findings == (
        Finding(StoreProblem.ERASED_AGAIN, SHARED, str(gone.medium.id), gone.medium.id),
    )
    assert back.marked == frozenset()


def test_an_erased_file_that_returns_is_found_even_before_its_card_is_recorded() -> None:
    gone = _medium(1, FileState.ERASED)

    judgement = judge([gone], {SHARED: [_file(gone)]}, set())

    assert [f.problem for f in judgement.findings] == [StoreProblem.ERASED_AGAIN]


def test_a_file_that_names_no_import_is_planted_in_any_folder() -> None:
    item = _medium(1)
    nameless = StoredFile("puma.jpg", _sha("puma"))
    unknown = StoredFile(str(uuid.UUID(int=999)), _sha("puma"))

    judgement = judge(
        [item], {SHARED: [_file(item), nameless], COORDINATORS: [unknown]}, _held([item])
    )

    assert judgement.findings == (
        Finding(StoreProblem.PLANTED, COORDINATORS, unknown.name, None),
        Finding(StoreProblem.PLANTED, SHARED, "puma.jpg", None),
    )
    assert judgement.marked == frozenset()


def test_a_planted_file_needs_no_record_of_a_whole_card() -> None:
    judgement = judge([], {SHARED: [StoredFile("puma.jpg", _sha("puma"))]}, set())

    assert [f.problem for f in judgement.findings] == [StoreProblem.PLANTED]


def test_a_marked_medium_whose_file_matches_again_is_cleared() -> None:
    item = _medium(1, marked=True)

    judgement = judge([item], {SHARED: [_file(item)]}, _held([item]))

    assert judgement.cleared == {item.medium.id}
    assert not judgement.findings


def test_a_marked_medium_that_still_fails_stays_marked_and_is_not_cleared() -> None:
    item = _medium(1, marked=True)

    judgement = judge([item], {SHARED: []}, _held([item]))

    assert judgement.cleared == frozenset()
    assert judgement.marked == {item.medium.id}


def test_a_marked_medium_that_no_card_upload_covers_is_cleared() -> None:
    item = _medium(1, marked=True)

    judgement = judge([item], {SHARED: []}, set())

    assert judgement.cleared == {item.medium.id}


def test_a_medium_that_no_card_upload_covers_is_not_missing_beside_a_covered_one() -> None:
    covered, later = _medium(1), _medium(2)

    judgement = judge([covered, later], {SHARED: [_file(covered)]}, _held([covered]))

    assert not judgement.findings


UPLOADED_AT = "CAM03_R1/DCIM/100MEDIA/IMG_0001.JPG"


def _uploaded(item: Checked, text: str | None = None) -> StoredFile:
    """Make the file that the upload of D-227 leaves at the medium's path in its card folder."""
    return dataclasses.replace(_file(item, text), name=UPLOADED_AT)


def test_a_file_at_the_path_of_the_upload_is_the_file_of_its_medium() -> None:
    item = _medium(1, path=UPLOADED_AT)

    assert not judge([item], {SHARED: [_uploaded(item)]}, _held([item])).findings
    altered = judge([item], {SHARED: [_uploaded(item, "a puma from elsewhere")]}, _held([item]))
    assert altered.findings == (Finding(StoreProblem.ALTERED, SHARED, UPLOADED_AT, item.medium.id),)


def test_a_file_at_a_path_that_no_medium_has_is_planted() -> None:
    item = _medium(1, path=UPLOADED_AT)
    stranger = dataclasses.replace(_uploaded(item), name="CAM03_R1/DCIM/100MEDIA/IMG_0002.JPG")

    judgement = judge([item], {SHARED: [stranger]}, _held([item]))

    assert [(f.problem, f.name) for f in judgement.findings] == [
        (StoreProblem.MISSING, str(item.medium.id)),
        (StoreProblem.PLANTED, stranger.name),
    ]


def test_a_card_s_photo_moved_from_its_recorded_path_to_its_identifier_is_missing() -> None:
    item = _medium(1, path=UPLOADED_AT)

    judgement = judge([item], {SHARED: [_file(item)]}, _held([item]))

    # The copy there is whole, yet no computer would download it, so the coordinator must restore
    # the photo (UC-10 E20.1) and learn of the file that lies out of place (UC-10 E24.1).
    assert judgement.findings == (
        Finding(StoreProblem.MISSING, SHARED, str(item.medium.id), item.medium.id),
        Finding(StoreProblem.PLANTED, SHARED, str(item.medium.id), None),
    )


def test_a_file_under_a_card_medium_s_identifier_beside_the_right_one_is_planted() -> None:
    item = _medium(1, path=UPLOADED_AT)
    beside = _file(item, "a puma from elsewhere")

    judgement = judge([item], {SHARED: [_uploaded(item), beside]}, _held([item]))

    assert judgement.findings == (Finding(StoreProblem.PLANTED, SHARED, beside.name, None),)
    assert judgement.marked == frozenset()


def test_of_two_photos_with_one_recorded_path_only_the_one_overwritten_there_is_altered() -> None:
    # A second import of the card brought another IMG_0001.JPG, and its upload replaced the first.
    first, second = _medium(1, path=UPLOADED_AT), _medium(2, path=UPLOADED_AT)
    altered = Finding(StoreProblem.ALTERED, SHARED, UPLOADED_AT, first.medium.id)

    for items in ([first, second], [second, first]):
        judgement = judge(items, {SHARED: [_uploaded(second)]}, _held(items))

        assert judgement.findings == (altered,)


def test_an_erased_photo_is_found_again_under_both_its_names_in_each_folder() -> None:
    erased = _medium(1, FileState.ERASED, path=UPLOADED_AT)
    medium = erased.medium.id
    folders = (COORDINATORS, SHARED)

    judgement = judge(
        [erased], {folder: [_file(erased), _uploaded(erased)] for folder in folders}, set()
    )

    # Someone may copy the media folder of a backup into a folder of the store, and a backup
    # names each file by its medium's identifier (UC-10 E20.1).
    assert judgement.findings == tuple(
        Finding(StoreProblem.ERASED_AGAIN, folder, name, medium)
        for folder in folders
        for name in (str(medium), UPLOADED_AT)
    )


@pytest.mark.parametrize("state", [state for state in FileState if state is not FileState.ERASED])
def test_an_erased_photo_never_deletes_the_file_of_another_photo_with_its_recorded_path(
    state: FileState,
) -> None:
    erased = _medium(1, FileState.ERASED, path=UPLOADED_AT)
    kept = _medium(2, state, path=UPLOADED_AT)
    listed = {SHARED: [_uploaded(kept), _file(erased)]}
    returned = Finding(StoreProblem.ERASED_AGAIN, SHARED, str(erased.medium.id), erased.medium.id)

    # The file belongs to the other photo before a CardUpload covers it, too.
    for held in (_held([erased, kept]), set()):
        for items in ([erased, kept], [kept, erased]):
            assert judge(items, listed, held).findings == (returned,)


_OUTCOMES = st.sampled_from(["ok", "altered", "missing"])


@given(
    outcomes=st.lists(_OUTCOMES, min_size=1, max_size=8),
    planted=st.lists(st.text("abcdef.", min_size=1, max_size=8), max_size=4, unique=True),
)
def test_exactly_the_altered_and_missing_media_are_marked_and_every_planted_file_is_found(
    outcomes: Sequence[str], planted: Sequence[str]
) -> None:
    items = [_medium(number) for number, _ in enumerate(outcomes, start=1)]
    listed = [
        _file(item, "spoiled" if outcome == "altered" else None)
        for item, outcome in zip(items, outcomes, strict=True)
        if outcome != "missing"
    ]
    listed.extend(StoredFile(f"x-{name}", _sha(name)) for name in planted)

    judgement = judge(items, {SHARED: listed}, _held(items))

    failing = {
        item.medium.id for item, outcome in zip(items, outcomes, strict=True) if outcome != "ok"
    }
    assert judgement.marked == failing
    assert {f.name for f in judgement.findings if f.problem is StoreProblem.PLANTED} == {
        f"x-{name}" for name in planted
    }
    assert judge(items, {SHARED: listed}, set()).marked == frozenset()
