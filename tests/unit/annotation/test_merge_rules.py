"""The rules of a merge and of an individual answer, which need no file (UC-48, UC-49 V1, V5).

A merge keeps one code, moves the photos and gives its characteristics and description to the
code kept. Undoing it returns both individuals as they were. Every rule here reads values only.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    Appearance,
    Individual,
    Merge,
    ReferencePhoto,
    refuse_unfit_individual_answer,
)
from pacha.shared_kernel.dtos import IndividualAnswer, ViewFlank
from pacha.shared_kernel.enumerations import (
    Flank,
    IndividualAnswerKind,
    IndividualState,
    MergeRefusalReason,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from tests.support.identification import marked_in_turn

_AT = dt.datetime(2030, 3, 1, 9, 0, tzinfo=dt.UTC)
_LATER = _AT + dt.timedelta(minutes=5)
_SPECIES = SpeciesId(uuid.UUID(int=1))
_MARKS = CharacteristicId(uuid.UUID(int=21))
_EAR = CharacteristicId(uuid.UUID(int=22))
_SEQUENCE = SequenceId(uuid.UUID(int=31))
_OTHER_SEQUENCE = SequenceId(uuid.UUID(int=32))
_FIRST_TRACK = TrackId(uuid.UUID(int=41))
_SECOND_TRACK = TrackId(uuid.UUID(int=42))


def _bear(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An invented individual has six parts, each with its own default.
    code: str = "Bear 1",
    *,
    species: SpeciesId = _SPECIES,
    characteristics: frozenset[CharacteristicId] = frozenset({_MARKS}),
    description: str | None = "a pale band",
    appearances: frozenset[Appearance] = frozenset(),
    flanks: tuple[Flank, ...] = (),
) -> Individual:
    made = Individual.create(species, code, description, set(characteristics), made_at=_AT)
    photos = tuple(
        ReferencePhoto.create(made.id, flank, _AT, act=made.record, file=f"{flank.value}.jpg")
        for flank in flanks
    )
    return dataclasses.replace(made, appearances=appearances, photos=photos)


def _on(sequence: SequenceId, track: TrackId | None) -> frozenset[Appearance]:
    return frozenset({Appearance(sequence, track)})


def test_an_individual_with_no_code_is_only_proposed() -> None:
    proposed = Individual.create(_SPECIES, None, None, set(), made_at=_AT)

    assert (proposed.state, proposed.confirmed) == (IndividualState.PROPOSED, False)


def test_an_individual_with_a_code_is_in_the_catalogue() -> None:
    assert (_bear().state, _bear().confirmed) == (IndividualState.CONFIRMED, True)


def test_individuals_of_two_species_may_not_merge() -> None:
    other = _bear("Bear 2", species=SpeciesId(uuid.UUID(int=2)))

    refusal = _bear().refusal_with(other)

    assert refusal is not None
    assert (refusal.reason, refusal.sequence) == (MergeRefusalReason.DIFFERENT_SPECIES, None)


def test_individuals_that_share_no_sequence_may_merge() -> None:
    kept = _bear(appearances=_on(_SEQUENCE, _FIRST_TRACK))
    absorbed = _bear("Bear 2", appearances=_on(_OTHER_SEQUENCE, _SECOND_TRACK))

    assert kept.refusal_with(absorbed) is None


def test_individuals_on_two_tracks_of_one_sequence_may_not_merge() -> None:
    kept = _bear(appearances=_on(_SEQUENCE, _FIRST_TRACK))
    absorbed = _bear("Bear 2", appearances=_on(_SEQUENCE, _SECOND_TRACK))

    refusal = kept.refusal_with(absorbed)

    assert refusal is not None
    assert (refusal.reason, refusal.sequence) == (
        MergeRefusalReason.TOGETHER_IN_ONE_SEQUENCE,
        _SEQUENCE,
    )


def test_individuals_on_one_track_may_merge_since_the_merge_settles_them() -> None:
    kept = _bear(appearances=_on(_SEQUENCE, _FIRST_TRACK))
    absorbed = _bear("Bear 2", appearances=_on(_SEQUENCE, _FIRST_TRACK))

    assert kept.refusal_with(absorbed) is None


def test_a_field_of_the_whole_sequence_compares_with_no_track() -> None:
    kept = _bear(appearances=_on(_SEQUENCE, None))
    absorbed = _bear("Bear 2", appearances=_on(_SEQUENCE, _SECOND_TRACK))

    assert kept.refusal_with(absorbed) is None


def test_the_refusal_names_the_same_sequence_on_every_computer() -> None:
    both = frozenset(
        {Appearance(_OTHER_SEQUENCE, _FIRST_TRACK), Appearance(_SEQUENCE, _FIRST_TRACK)}
    )
    kept = _bear(appearances=both)
    absorbed = _bear(
        "Bear 2",
        appearances=frozenset(
            {Appearance(_OTHER_SEQUENCE, _SECOND_TRACK), Appearance(_SEQUENCE, _SECOND_TRACK)}
        ),
    )

    refusal = kept.refusal_with(absorbed)

    assert refusal is not None
    assert refusal.sequence == min(_SEQUENCE, _OTHER_SEQUENCE, key=str)


_APPEARANCES = st.frozensets(
    st.builds(
        Appearance,
        st.sampled_from([_SEQUENCE, _OTHER_SEQUENCE]),
        st.sampled_from([_FIRST_TRACK, _SECOND_TRACK, None]),
    )
)


@given(_APPEARANCES, _APPEARANCES)
def test_a_refusal_never_depends_on_which_individual_is_kept(
    first: frozenset[Appearance], second: frozenset[Appearance]
) -> None:
    kept, absorbed = _bear(appearances=first), _bear("Bear 2", appearances=second)

    assert kept.refusal_with(absorbed) == absorbed.refusal_with(kept)


def test_a_merge_remembers_both_individuals_and_the_photos_it_moves() -> None:
    kept = _bear(characteristics=frozenset({_MARKS}), description="a pale band")
    absorbed = _bear(
        "Bear 2", characteristics=frozenset({_EAR}), description=None, flanks=(Flank.LEFT,)
    )

    merge = kept.merge_with(absorbed, made_at=_AT)

    assert (merge.kept, merge.absorbed, merge.merged_at) == (kept.id, absorbed.id, _AT)
    assert (merge.kept_before.characteristics, merge.kept_before.description) == (
        frozenset({_MARKS}),
        "a pale band",
    )
    assert (merge.absorbed_before.characteristics, merge.absorbed_before.description) == (
        frozenset({_EAR}),
        None,
    )
    assert merge.moved == {photo.id for photo in absorbed.photos}
    assert (merge.undone_at, merge.version, merge.supersedes) == (None, 1, None)


def test_the_photos_of_the_absorbed_individual_move_to_the_version_that_keeps_the_code() -> None:
    kept, absorbed = _bear(), _bear("Bear 2", flanks=(Flank.LEFT, Flank.RIGHT))
    merge = kept.merge_with(absorbed, made_at=_AT)
    revised = kept.revise({_MARKS}, None, made_at=_AT)

    moved = absorbed.move_photos_to(revised, merge=merge, made_at=_AT)

    assert [photo.individual for photo in moved] == [kept.id, kept.id]
    assert {photo.act for photo in moved} == {revised.record}
    assert [photo.supersedes for photo in moved] == [photo.record for photo in absorbed.photos]
    assert {photo.moved_by for photo in moved} == {merge.id}


def test_an_individual_with_no_photo_moves_none() -> None:
    kept, absorbed = _bear(), _bear("Bear 2")

    moved = absorbed.move_photos_to(kept, merge=kept.merge_with(absorbed, made_at=_AT), made_at=_AT)

    assert moved == []


def test_a_photo_record_names_the_merge_only_when_a_merge_moved_it() -> None:
    kept, absorbed = _bear(), _bear("Bear 2", flanks=(Flank.LEFT,))
    (photo,) = absorbed.photos
    merge = kept.merge_with(absorbed, made_at=_AT)

    (moved,) = absorbed.move_photos_to(kept, merge=merge, made_at=_AT)

    assert "moved_by" not in photo.body()
    assert moved.body()["moved_by"] == str(merge.id)
    assert moved.mark_best(best=True, made_at=_LATER, act=kept.record).moved_by is None


def test_undoing_a_merge_makes_the_next_version_and_keeps_the_merge() -> None:
    merge = _bear().merge_with(_bear("Bear 2"), made_at=_AT)

    undone = merge.undo(at=_LATER)

    assert (undone.id, undone.kept, undone.absorbed) == (merge.id, merge.kept, merge.absorbed)
    assert (undone.undone_at, undone.version) == (_LATER, 2)
    assert undone.supersedes == merge.record != undone.record


def test_undoing_a_merge_gives_each_individual_its_earlier_characteristics_and_description() -> (
    None
):
    kept = _bear(characteristics=frozenset({_MARKS}), description=None)
    absorbed = _bear(
        "Bear 2", characteristics=frozenset({_EAR}), description=None, flanks=(Flank.RIGHT,)
    )
    merge = kept.merge_with(absorbed, made_at=_AT)
    merged_kept = kept.revise({_MARKS, _EAR}, "a pale band and a torn ear", made_at=_AT)
    merged_photos = tuple(absorbed.move_photos_to(merged_kept, merge=merge, made_at=_AT))

    restored = merge.restore_individuals(
        dataclasses.replace(merged_kept, photos=merged_photos),
        absorbed,
        shown=merged_photos,
        made_at=_LATER,
    )

    assert (restored.kept.characteristics, restored.kept.description) == (
        frozenset({_MARKS}),
        None,
    )
    assert (restored.absorbed.characteristics, restored.absorbed.description) == (
        frozenset({_EAR}),
        None,
    )
    assert [photo.individual for photo in restored.photos] == [absorbed.id]
    assert {photo.act for photo in restored.photos} == {restored.absorbed.record}
    assert (restored.kept.version, restored.absorbed.version) == (3, 2)


def test_a_photo_that_the_catalogue_no_longer_shows_does_not_come_back() -> None:
    kept = _bear()
    absorbed = _bear("Bear 2", flanks=(Flank.LEFT,))
    merge = kept.merge_with(absorbed, made_at=_AT)

    restored = merge.restore_individuals(kept, absorbed, shown=(), made_at=_LATER)

    assert restored.photos == ()


def test_a_photo_that_the_merge_did_not_move_does_not_come_back() -> None:
    kept = _bear()
    absorbed = _bear("Bear 2", flanks=(Flank.LEFT,))
    merge = kept.merge_with(absorbed, made_at=_AT)
    added_later = _bear("Bear 1", flanks=(Flank.RIGHT,))

    restored = merge.restore_individuals(kept, absorbed, shown=added_later.photos, made_at=_LATER)

    assert restored.photos == ()


def test_a_merge_read_from_its_record_is_the_merge_that_wrote_it() -> None:
    merge = _bear().merge_with(_bear("Bear 2", flanks=(Flank.LEFT,)), made_at=_AT).undo(at=_LATER)

    read = Merge.read(merge.body(), record=merge.record, supersedes=merge.supersedes)

    assert read == merge


_CHARACTERISTICS = st.frozensets(st.uuids().map(CharacteristicId), max_size=3)
_DESCRIPTIONS = st.none() | st.text(min_size=1, max_size=20)


@given(
    kept_marks=_CHARACTERISTICS,
    kept_note=_DESCRIPTIONS,
    absorbed_marks=_CHARACTERISTICS,
    absorbed_note=_DESCRIPTIONS,
    undone=st.booleans(),
)
def test_any_merge_survives_its_record(
    *,
    kept_marks: frozenset[CharacteristicId],
    kept_note: str | None,
    absorbed_marks: frozenset[CharacteristicId],
    absorbed_note: str | None,
    undone: bool,
) -> None:
    kept = _bear(characteristics=kept_marks, description=kept_note)
    absorbed = _bear("Bear 2", characteristics=absorbed_marks, description=absorbed_note)
    merge = kept.merge_with(absorbed, made_at=_AT)
    merge = merge.undo(at=_LATER) if undone else merge

    assert Merge.read(merge.body(), record=merge.record, supersedes=merge.supersedes) == merge


_VIEW: Final = MediaId(uuid.UUID(int=6))
_BESIDE: Final = MediaId(uuid.UUID(int=7))


@pytest.mark.parametrize(
    ("kind", "named", "views", "fits"),
    [
        (IndividualAnswerKind.CATALOGUE_INDIVIDUAL, True, False, True),
        (IndividualAnswerKind.CATALOGUE_INDIVIDUAL, True, True, True),
        (IndividualAnswerKind.CATALOGUE_INDIVIDUAL, False, False, False),
        (IndividualAnswerKind.NEW_INDIVIDUAL, False, True, True),
        (IndividualAnswerKind.NEW_INDIVIDUAL, False, False, False),
        (IndividualAnswerKind.NEW_INDIVIDUAL, True, True, False),
        (IndividualAnswerKind.NOT_IDENTIFIABLE, False, False, True),
        (IndividualAnswerKind.NOT_IDENTIFIABLE, True, False, False),
    ],
)
def test_the_parts_of_an_answer_must_fit_its_kind(
    kind: IndividualAnswerKind, *, named: bool, views: bool, fits: bool
) -> None:
    picked = frozenset({_VIEW}) if views else frozenset()
    answer = IndividualAnswer(
        kind=kind,
        individual=IndividualId(uuid.UUID(int=5)) if named else None,
        views=picked,
        flanks=marked_in_turn(picked),
    )

    if fits:
        refuse_unfit_individual_answer(answer)
    else:
        with pytest.raises(InvalidInputError):
            refuse_unfit_individual_answer(answer)


@pytest.mark.parametrize(
    ("marks", "fits"),
    [
        pytest.param([(_VIEW, Flank.LEFT)], True, id="the picked view has its flank"),
        pytest.param(
            [(_VIEW, Flank.LEFT), (_BESIDE, Flank.RIGHT)], True, id="a view beside it has one too"
        ),
        pytest.param([], False, id="no view has a flank"),
        pytest.param([(_BESIDE, Flank.RIGHT)], False, id="only a view beside it has a flank"),
        pytest.param(
            [(_VIEW, Flank.LEFT), (_VIEW, Flank.RIGHT)], False, id="the picked view has two flanks"
        ),
    ],
)
def test_each_view_that_she_picks_has_one_flank(
    marks: list[tuple[MediaId, Flank]], *, fits: bool
) -> None:
    answer = IndividualAnswer(
        kind=IndividualAnswerKind.NEW_INDIVIDUAL,
        individual=None,
        views=frozenset({_VIEW}),
        flanks=frozenset(ViewFlank(medium=medium, flank=flank) for medium, flank in marks),
    )

    if fits:
        refuse_unfit_individual_answer(answer)
    else:
        with pytest.raises(InvalidInputError):
            refuse_unfit_individual_answer(answer)
