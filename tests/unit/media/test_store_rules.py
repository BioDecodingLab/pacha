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

from pacha.media.restores import RestoreMedium
from pacha.media.store_ports import StoredFile
from pacha.media.store_rules import Checked, Finding, StoreProblem, judge
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import CardId, MediaId
from pacha.shared_kernel.values import Fingerprint

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER
CARD = CardId(uuid.UUID(int=1))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _medium(
    number: int,
    state: FileState = FileState.AVAILABLE,
    *,
    gps: bool = False,
    marked: bool = False,
) -> Checked:
    medium = RestoreMedium(
        id=MediaId(uuid.UUID(int=100 + number)),
        fingerprint=Fingerprint(_sha(f"original {number}")),
        size_bytes=10,
        file_state=state,
        carries_gps=gps,
        shared_copy_fingerprint=Fingerprint(_sha(f"copy {number}")) if gps else None,
        file_name=f"IMG_{number:04}.JPG",
        places=(),
    )
    return Checked(medium, CARD, marked=marked)


def _file(item: Checked, text: str | None = None) -> StoredFile:
    sha = item.medium.fingerprint if text is None else _sha(text)
    return StoredFile(str(item.medium.id), item.medium.id, str(sha))


def test_a_store_that_matches_every_fingerprint_gives_no_finding() -> None:
    items = [_medium(1), _medium(2)]

    judgement = judge(items, {SHARED: [_file(item) for item in items]}, {CARD})

    assert not judgement.findings
    assert judgement.cleared == frozenset()


def test_a_file_with_another_sha_256_is_altered() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: [_file(item, "a puma from elsewhere")]}, {CARD})

    assert judgement.findings == (
        Finding(StoreProblem.ALTERED, SHARED, str(item.medium.id), item.medium.id),
    )
    assert judgement.marked == {item.medium.id}


def test_a_file_that_the_store_does_not_list_is_missing() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: []}, {CARD})

    assert judgement.findings == (
        Finding(StoreProblem.MISSING, SHARED, str(item.medium.id), item.medium.id),
    )


def test_the_store_may_write_the_hash_in_capitals() -> None:
    item = _medium(1)
    shouted = StoredFile(str(item.medium.id), item.medium.id, str(item.medium.fingerprint).upper())

    assert not judge([item], {SHARED: [shouted]}, {CARD}).findings


def test_a_card_that_the_importing_computer_did_not_record_is_not_read() -> None:
    item = _medium(1)

    judgement = judge([item], {SHARED: []}, set())

    assert not judgement.findings


def _brought(number: int) -> Checked:
    """Make a reference photo that an expert brought: a medium that no card holds."""
    return dataclasses.replace(_medium(number), card=None)


def test_a_brought_photo_is_expected_in_the_shared_folder_before_any_card_is_recorded() -> None:
    item = _brought(1)

    judgement = judge([item], {SHARED: []}, set())

    assert judgement.findings == (
        Finding(StoreProblem.MISSING, SHARED, str(item.medium.id), item.medium.id),
    )


def test_a_brought_photo_is_neither_planted_nor_missing_when_its_file_matches() -> None:
    item = _brought(1)

    assert not judge([item], {SHARED: [_file(item)]}, set()).findings


def test_a_brought_photo_with_another_sha_256_is_altered() -> None:
    item = _brought(1)

    judgement = judge([item], {SHARED: [_file(item, "a puma from elsewhere")]}, set())

    assert judgement.findings == (
        Finding(StoreProblem.ALTERED, SHARED, str(item.medium.id), item.medium.id),
    )
    assert judgement.marked == {item.medium.id}


def test_only_a_medium_that_went_up_is_expected_in_the_store() -> None:
    states = [FileState.UNVERIFIED, FileState.UNREADABLE, FileState.LOST]
    items = [_medium(number, state) for number, state in enumerate(states, start=1)]

    assert not judge(items, {SHARED: []}, {CARD}).findings


def test_a_medium_in_the_recycle_bin_or_retained_is_still_expected() -> None:
    bin_, kept = _medium(1, FileState.IN_THE_RECYCLE_BIN), _medium(2, FileState.RETAINED)

    judgement = judge([bin_, kept], {SHARED: [], COORDINATORS: []}, {CARD})

    assert {finding.medium for finding in judgement.findings} == {bin_.medium.id, kept.medium.id}


def test_a_retained_file_is_expected_in_the_coordinators_folder_alone() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [], COORDINATORS: [_file(kept)]}, {CARD})

    assert not judgement.findings


def test_a_retained_file_in_the_shared_folder_is_misplaced_and_not_missing() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [_file(kept)], COORDINATORS: []}, {CARD})

    assert not judgement.findings


def test_a_retained_file_that_lies_in_no_folder_is_missing() -> None:
    kept = _medium(1, FileState.RETAINED)

    judgement = judge([kept], {SHARED: [], COORDINATORS: []}, {CARD})

    assert [(f.problem, f.folder) for f in judgement.findings] == [
        (StoreProblem.MISSING, COORDINATORS)
    ]


def test_a_photo_with_gps_has_its_original_and_its_members_copy_checked() -> None:
    item = _medium(1, gps=True)
    original = StoredFile(str(item.medium.id), item.medium.id, str(item.medium.fingerprint))
    members = StoredFile(str(item.medium.id), item.medium.id, _sha("copy 1"))

    assert not judge([item], {SHARED: [members], COORDINATORS: [original]}, {CARD}).findings
    altered = judge([item], {SHARED: [members], COORDINATORS: [_file(item, "other")]}, {CARD})
    assert [(f.problem, f.folder) for f in altered.findings] == [
        (StoreProblem.ALTERED, COORDINATORS)
    ]
    gone = judge([item], {SHARED: [], COORDINATORS: [original]}, {CARD})
    assert [(f.problem, f.folder) for f in gone.findings] == [(StoreProblem.MISSING, SHARED)]


def test_a_folder_that_this_computer_did_not_list_is_not_read() -> None:
    item = _medium(1, gps=True)
    members = StoredFile(str(item.medium.id), item.medium.id, _sha("copy 1"))

    assert not judge([item], {SHARED: [members]}, {CARD}).findings


def test_an_erased_medium_is_not_missing_and_a_file_of_it_that_returns_is_a_finding() -> None:
    gone = _medium(1, FileState.ERASED)

    assert not judge([gone], {SHARED: []}, {CARD}).findings
    back = judge([gone], {SHARED: [_file(gone)]}, {CARD})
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

    judgement = judge([item], {SHARED: [_file(item), nameless], COORDINATORS: [unknown]}, {CARD})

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

    judgement = judge([item], {SHARED: [_file(item)]}, {CARD})

    assert judgement.cleared == {item.medium.id}
    assert not judgement.findings


def test_a_marked_medium_that_still_fails_stays_marked_and_is_not_cleared() -> None:
    item = _medium(1, marked=True)

    judgement = judge([item], {SHARED: []}, {CARD})

    assert judgement.cleared == frozenset()
    assert judgement.marked == {item.medium.id}


def test_a_marked_medium_of_a_card_that_is_not_recorded_whole_is_cleared() -> None:
    item = _medium(1, marked=True)

    judgement = judge([item], {SHARED: []}, set())

    assert judgement.cleared == {item.medium.id}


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

    judgement = judge(items, {SHARED: listed}, {CARD})

    failing = {
        item.medium.id for item, outcome in zip(items, outcomes, strict=True) if outcome != "ok"
    }
    assert judgement.marked == failing
    assert {f.name for f in judgement.findings if f.problem is StoreProblem.PLANTED} == {
        f"x-{name}" for name in planted
    }
    assert judge(items, {SHARED: listed}, set()).marked == frozenset()
