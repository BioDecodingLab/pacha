"""The rules of merge_individuals and undo_merge that the contract tests leave out (UC-49 V1, V5).

The scene is a catalogue of invented bears (tests/support/identification.py). Each test names one
rule, and a refusal writes nothing.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.shared_kernel.dtos import IndividualMerge, PhotoUpload
from pacha.shared_kernel.enumerations import Flank
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, MergeId
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, RIVAL_EXPERT
from tests.support.identification import IdentificationScene, left_and_right


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[IdentificationScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield IdentificationScene.take(world)


def _acts(scene: IdentificationScene) -> int:
    return len(scene.world.outbox.appended)


def _state(scene: IdentificationScene, individual: IndividualId) -> object:
    return scene.world.rows("SELECT state FROM individual WHERE id = ?", str(individual))[0][0]


def _photos(scene: IdentificationScene, individual: IndividualId) -> int:
    return len(
        scene.world.rows("SELECT 1 FROM reference_photo WHERE individual = ?", str(individual))
    )


def _merge_id(scene: IdentificationScene) -> MergeId:
    (row,) = scene.world.rows("SELECT id FROM merge")
    return MergeId(uuid.UUID(str(row[0])))


def _merged(scene: IdentificationScene) -> tuple[IndividualId, IndividualId]:
    kept = scene.individual("Bear 1", flanks=left_and_right()[:1])
    absorbed = scene.individual("Bear 2", flanks=left_and_right()[1:])
    scene.merge(kept, absorbed)
    return kept, absorbed


def test_a_merge_writes_the_merge_the_photos_and_the_version_that_keeps_the_code(
    scene: IdentificationScene,
) -> None:
    _merged(scene)

    types = [record.type for record in scene.world.outbox.appended[-1]]

    assert types == ["Merge", "ReferencePhoto", "Individual"]


def test_the_photos_move_with_the_version_of_the_individual_that_keeps_the_code(
    scene: IdentificationScene,
) -> None:
    _merged(scene)

    act = scene.world.outbox.appended[-1]

    (photo,) = [record for record in act if record.type == "ReferencePhoto"]
    (revised,) = [record for record in act if record.type == "Individual"]
    assert photo.body["act"] == str(revised.identifier)


def test_the_absorbed_individual_is_merged_and_keeps_its_code(scene: IdentificationScene) -> None:
    kept, absorbed = _merged(scene)

    assert (_state(scene, kept), _state(scene, absorbed)) == ("Confirmed", "Merged")
    assert scene.world.rows("SELECT code FROM individual WHERE id = ?", str(absorbed)) == [
        ("Bear 2",)
    ]


def test_every_photo_shows_under_the_code_kept(scene: IdentificationScene) -> None:
    kept, absorbed = _merged(scene)

    assert (_photos(scene, kept), _photos(scene, absorbed)) == (2, 0)


def test_a_description_left_empty_keeps_the_description_of_the_code_kept(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")

    scene.merge(kept, absorbed, description="")

    assert scene.world.rows("SELECT description FROM individual WHERE id = ?", str(kept)) == [
        ("a pale band on its chest",)
    ]


def test_two_individuals_that_counting_answers_put_on_two_tracks_of_a_sequence_do_not_merge(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    scene.named_by_answer(kept, scene.track)
    scene.named_by_answer(absorbed, scene.second_track)
    acts = _acts(scene)

    with pytest.raises(errors.IndividualsCannotMerge):
        scene.merge(kept, absorbed)

    assert _acts(scene) == acts


def test_an_answer_that_no_longer_counts_puts_no_individual_on_a_track(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    scene.appear(kept, scene.track)
    scene.named_by_answer(absorbed, scene.second_track, counted=False)

    scene.merge(kept, absorbed)

    assert _state(scene, absorbed) == "Merged"


def test_a_sighting_of_an_absorbed_code_counts_for_the_code_kept_when_two_individuals_merge(
    scene: IdentificationScene,
) -> None:
    first, second, third = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    scene.merge(first, third)
    scene.appear(third, scene.track)
    scene.appear(second, scene.second_track)

    with pytest.raises(errors.IndividualsCannotMerge):
        scene.merge(first, second)


def test_an_answer_that_names_an_absorbed_code_counts_for_the_code_kept_when_two_individuals_merge(
    scene: IdentificationScene,
) -> None:
    first, second, third = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    scene.merge(first, third)
    scene.named_by_answer(third, scene.track)
    scene.named_by_answer(second, scene.second_track)

    with pytest.raises(errors.IndividualsCannotMerge):
        scene.merge(first, second)


def test_an_individual_cannot_be_merged_with_itself(scene: IdentificationScene) -> None:
    bear = scene.individual("Bear 1")
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.merge(bear, bear)

    assert _acts(scene) == acts


def test_the_characteristics_she_keeps_come_from_the_two_individuals(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.merge(kept, absorbed, characteristics=frozenset({CharacteristicId(uuid.uuid4())}))

    assert _acts(scene) == acts


def test_two_individuals_of_two_species_are_refused(scene: IdentificationScene) -> None:
    other = scene.another_species()
    kept = scene.individual("Bear 1")
    stranger = scene.catalogue.individual(
        scene.catalogue.draft("Bear 2").model_copy(update={"species": other})
    )
    acts = _acts(scene)

    with pytest.raises(errors.IndividualsCannotMerge):
        scene.merge(kept, stranger)

    assert _acts(scene) == acts


@pytest.mark.parametrize("absorbed_first", [True, False])
def test_an_individual_that_a_merge_absorbed_joins_no_second_merge(
    scene: IdentificationScene, *, absorbed_first: bool
) -> None:
    _, absorbed = _merged(scene)
    third = scene.individual("Bear 3")
    acts = _acts(scene)

    with pytest.raises(errors.IndividualMergedOrDeleted):
        scene.merge(*((third, absorbed) if absorbed_first else (absorbed, third)))

    assert _acts(scene) == acts


def test_the_code_kept_may_absorb_a_second_individual(scene: IdentificationScene) -> None:
    kept, _ = _merged(scene)
    third = scene.individual("Bear 3", flanks=left_and_right()[:1])

    scene.merge(kept, third)

    assert (_photos(scene, kept), _state(scene, third)) == (3, "Merged")


def test_an_answer_that_names_the_absorbed_code_keeps_the_code_kept_from_deletion(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = _merged(scene)
    scene.catalogue.answer(absorbed, counted=True, arrived_at="2030-01-07T09:00:00+00:00")

    with pytest.raises(errors.IndividualStillCounted):
        scene.world.service.delete_individual(EXPERT, kept)


def test_a_sighting_of_the_absorbed_code_keeps_the_code_kept_from_deletion(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = _merged(scene)
    scene.appear(absorbed, scene.track)

    with pytest.raises(errors.IndividualStillCounted):
        scene.world.service.delete_individual(EXPERT, kept)


def test_the_code_kept_is_deletable_again_once_the_merge_is_undone(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = _merged(scene)
    scene.catalogue.answer(absorbed, counted=True, arrived_at="2030-01-07T09:00:00+00:00")
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    scene.world.service.delete_individual(EXPERT, kept)
    with pytest.raises(errors.IndividualStillCounted):
        scene.world.service.delete_individual(EXPERT, absorbed)


def test_undoing_a_merge_brings_the_code_and_the_photos_back_and_keeps_the_merge(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = _merged(scene)

    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    assert (_state(scene, absorbed), _photos(scene, kept), _photos(scene, absorbed)) == (
        "Confirmed",
        1,
        1,
    )
    assert len(scene.world.rows("SELECT 1 FROM merge WHERE undone_at IS NOT NULL")) == 1


def test_a_merge_that_was_undone_cannot_be_undone_again(scene: IdentificationScene) -> None:
    _merged(scene)
    merge = _merge_id(scene)
    scene.world.service.undo_merge(EXPERT, merge)
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.undo_merge(RIVAL_EXPERT, merge)

    assert _acts(scene) == acts


def test_a_merge_that_does_not_exist_is_unknown(scene: IdentificationScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.undo_merge(EXPERT, MergeId(uuid.uuid4()))


def test_two_merges_in_a_row_undo_one_at_a_time(scene: IdentificationScene) -> None:
    first, second = scene.individual("Bear 1"), scene.individual("Bear 2", flanks=left_and_right())
    third = scene.individual("Bear 3", flanks=left_and_right()[:1])
    (photo,) = [row[0] for row in scene.catalogue.photos_of(third)]
    scene.merge(second, third)
    scene.merge(first, second)
    inner = scene.world.rows("SELECT id FROM merge WHERE kept = ?", str(second))
    assert [_photos(scene, each) for each in (first, second, third)] == [3, 0, 0]

    scene.world.service.undo_merge(EXPERT, MergeId(uuid.UUID(str(inner[0][0]))))

    assert [_photos(scene, each) for each in (first, second, third)] == [2, 0, 1]
    assert _state(scene, third) == "Confirmed"
    # The photo shows under Bear 1 when the inner merge is undone, since Bear 2 joined Bear 1, so
    # its next version replaces the version that the outer merge made and goes back to Bear 3.
    act = scene.world.outbox.appended[-1]
    versions = [
        record
        for earlier in scene.world.outbox.appended[:-1]
        for record in earlier
        if record.type == "ReferencePhoto" and record.body["photo"] == str(photo)
    ]
    (back,) = [record for record in act if record.type == "ReferencePhoto"]
    assert (back.body["individual"], back.superseded_record) == (
        str(third),
        versions[-1].identifier,
    )


def test_the_photos_that_come_back_are_written_in_the_order_of_their_identifiers(
    scene: IdentificationScene,
) -> None:
    flanks = tuple(
        PhotoUpload(file=f"flank-{number}.jpg", flank=flank)
        for number, flank in enumerate((Flank.LEFT, Flank.RIGHT, Flank.LEFT, Flank.RIGHT))
    )
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2", flanks=flanks)
    scene.merge(kept, absorbed)

    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    photos = [
        str(r.body["photo"]) for r in scene.world.outbox.appended[-1] if r.type == "ReferencePhoto"
    ]
    assert (len(photos), photos == sorted(photos)) == (4, True)


def test_an_undone_merge_returns_the_characteristics_it_took(scene: IdentificationScene) -> None:
    marks = scene.catalogue.characteristic("pale chest band")
    ear = scene.catalogue.characteristic("torn left ear")
    kept = scene.catalogue.individual(
        scene.catalogue.draft("Bear 1", characteristics=frozenset({marks}))
    )
    absorbed = scene.catalogue.individual(
        scene.catalogue.draft("Bear 2", characteristics=frozenset({ear}))
    )
    scene.world.service.merge_individuals(
        EXPERT,
        IndividualMerge(
            kept=kept, absorbed=absorbed, characteristics=frozenset({marks, ear}), description=""
        ),
    )

    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    assert scene.world.rows(
        "SELECT characteristic FROM individual_characteristics WHERE individual = ?", str(kept)
    ) == [(str(marks),)]


def test_the_merge_record_keeps_the_photos_it_moved(scene: IdentificationScene) -> None:
    kept = scene.individual("Bear 1", flanks=left_and_right()[:1])
    absorbed = scene.individual("Bear 2", flanks=left_and_right()[1:])
    photos = [photo[0] for photo in scene.catalogue.photos_of(absorbed)]

    scene.merge(kept, absorbed)

    (merge,) = [r for r in scene.world.outbox.appended[-1] if r.type == "Merge"]
    assert merge.body["moved"] == photos
    assert merge.body["kept_before"] == {
        "characteristics": [],
        "description": "a pale band on its chest",
    }


def test_the_photo_that_comes_back_replaces_the_version_that_the_merge_made(
    scene: IdentificationScene,
) -> None:
    kept = scene.individual("Bear 1")
    absorbed = scene.individual("Bear 2", flanks=left_and_right()[:1])
    (photo,) = [row[0] for row in scene.catalogue.photos_of(absorbed)]
    scene.merge(kept, absorbed)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    versions = [
        record
        for act in scene.world.outbox.appended
        for record in act
        if record.type == "ReferencePhoto" and record.body["photo"] == photo
    ]

    added, moved, back = versions
    assert (moved.superseded_record, back.superseded_record) == (added.identifier, moved.identifier)
    assert (moved.body["individual"], back.body["individual"]) == (str(kept), str(absorbed))


def test_an_individual_with_no_photo_is_merged_and_comes_back_all_the_same(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")

    scene.merge(kept, absorbed)
    merged = _state(scene, absorbed)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    assert (merged, _state(scene, absorbed)) == ("Merged", "Confirmed")
