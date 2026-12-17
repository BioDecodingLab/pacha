"""The rules of the check of the cloud store, on values with no file and no store (UC-10 E20, E24).

A medium's fingerprint is the SHA-256 of its original, and the store reports the SHA-256 of what
lies there (D-584). Every medium here is invented.
"""

import dataclasses
import hashlib
import uuid
from collections.abc import Sequence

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
    sha = item.medium.fingerprint if text is None else _sha(text)
    return StoredFile(str(item.medium.id), item.medium.id, str(sha))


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
    shouted = StoredFile(str(item.medium.id), item.medium.id, str(item.medium.fingerprint).upper())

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
    original = StoredFile(str(item.medium.id), item.medium.id, str(item.medium.fingerprint))
    members = StoredFile(str(item.medium.id), item.medium.id, _sha("copy 1"))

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
    members = StoredFile(str(item.medium.id), item.medium.id, _sha("copy 1"))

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
    nameless = StoredFile("puma.jpg", None, _sha("puma"))
    unknown = StoredFile(str(uuid.UUID(int=999)), MediaId(uuid.UUID(int=999)), _sha("puma"))

    judgement = judge(
        [item], {SHARED: [_file(item), nameless], COORDINATORS: [unknown]}, _held([item])
    )

    assert judgement.findings == (
        Finding(StoreProblem.PLANTED, COORDINATORS, str(unknown.medium), None),
        Finding(StoreProblem.PLANTED, SHARED, "puma.jpg", None),
    )
    assert judgement.marked == frozenset()


def test_a_planted_file_needs_no_record_of_a_whole_card() -> None:
    judgement = judge([], {SHARED: [StoredFile("puma.jpg", None, _sha("puma"))]}, set())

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
    return dataclasses.replace(_file(item, text), name=UPLOADED_AT, medium=None)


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


def test_the_file_at_the_medium_s_own_name_counts_when_the_path_holds_another() -> None:
    item = _medium(1, path=UPLOADED_AT)
    restored, spoiled = _file(item), _uploaded(item, "a puma from elsewhere")

    assert not judge([item], {SHARED: [spoiled, restored]}, _held([item])).findings
    assert not judge([item], {SHARED: [restored, spoiled]}, _held([item])).findings
    altered = judge([item], {SHARED: [_uploaded(item), _file(item, "another")]}, _held([item]))
    assert [(f.problem, f.name) for f in altered.findings] == [
        (StoreProblem.ALTERED, str(item.medium.id))
    ]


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
    listed.extend(StoredFile(f"x-{name}", None, _sha(name)) for name in planted)

    judgement = judge(items, {SHARED: listed}, _held(items))

    failing = {
        item.medium.id for item, outcome in zip(items, outcomes, strict=True) if outcome != "ok"
    }
    assert judgement.marked == failing
    assert {f.name for f in judgement.findings if f.problem is StoreProblem.PLANTED} == {
        f"x-{name}" for name in planted
    }
    assert judge(items, {SHARED: listed}, set()).marked == frozenset()
