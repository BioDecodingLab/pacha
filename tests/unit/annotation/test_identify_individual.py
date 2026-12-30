"""The rules of record_individual_answer that the contract tests leave out (UC-48).

The scene is an expert who holds a review batch whose animal has its species Final on a species
identified individually (tests/support/identification.py). Each test names one rule of the
operation, and a refusal writes nothing.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.subscriber import REBUILT
from pacha.shared_kernel.bus import EVERY_ROW
from pacha.shared_kernel.enumerations import IndividualAnswerKind
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import MediaId, TrackId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import RIVAL_EXPERT
from tests.support.consensus import land_waiting
from tests.support.identification import IdentificationScene, left_and_right, marked_in_turn

_CATALOGUE = IndividualAnswerKind.CATALOGUE_INDIVIDUAL
_NEW = IndividualAnswerKind.NEW_INDIVIDUAL
_NONE = IndividualAnswerKind.NOT_IDENTIFIABLE


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[IdentificationScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield IdentificationScene.take(world)


def _last_act(scene: IdentificationScene) -> tuple[Record, ...]:
    return scene.world.outbox.appended[-1]


def _acts(scene: IdentificationScene) -> int:
    return len(scene.world.outbox.appended)


def test_an_answer_that_names_a_catalogue_individual_writes_one_answer_record(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1", flanks=left_and_right())
    views = scene.name(_CATALOGUE, bear, scene.views)

    scene.world.service.record_individual_answer(scene.expert, scene.track, views)

    (answer,) = _last_act(scene)
    assert answer.type == "Answer"
    assert answer.body["named_individual"] == str(bear)
    assert answer.body["picked_views"] == sorted(str(view) for view in scene.views)
    # The body lists the marks by their media, so one answer always gives one body (D-1092).
    first, second = scene.views
    assert answer.body["view_flanks"] == sorted(
        [{"medium": str(first), "flank": "left"}, {"medium": str(second), "flank": "right"}],
        key=lambda mark: mark["medium"],
    )
    assert answer.body["answer_kind"] == "value"


def test_not_identifiable_is_an_unknown_that_names_nothing(scene: IdentificationScene) -> None:
    scene.world.service.record_individual_answer(scene.expert, scene.track, scene.name(_NONE))

    (answer,) = _last_act(scene)
    assert answer.body["answer_kind"] == "unknown"
    assert "named_individual" not in answer.body
    assert "picked_views" not in answer.body
    assert "view_flanks" not in answer.body


def test_a_new_individual_is_proposed_in_the_species_of_the_animal_before_the_answer(
    scene: IdentificationScene,
) -> None:
    scene.world.service.record_individual_answer(
        scene.expert, scene.track, scene.name(_NEW, None, scene.views)
    )

    proposed, answer = _last_act(scene)
    assert (proposed.type, answer.type) == ("Individual", "Answer")
    assert proposed.body["code"] is None
    assert proposed.body["species"] == str(scene.catalogue.species)
    assert answer.body["named_individual"] == proposed.body["individual"]
    assert scene.world.rows("SELECT state, confirmed FROM individual WHERE code IS NULL") == [
        ("Proposed", 0)
    ]


def test_a_proposal_waits_until_the_species_field_is_final(scene: IdentificationScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Open' WHERE field = ? AND track = ?",
            (str(scene.species_field), str(scene.track)),
        )
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(
            scene.expert, scene.track, scene.name(_NEW, None, scene.views)
        )

    assert _acts(scene) == acts


def test_a_proposal_needs_a_species_that_the_organisation_identifies_individually(
    scene: IdentificationScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE species SET identified_individually = 0")
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(
            scene.expert, scene.track, scene.name(_NEW, None, scene.views)
        )

    assert _acts(scene) == acts


def test_a_proposal_needs_one_species_where_the_species_field_is_final_on_two(
    scene: IdentificationScene,
) -> None:
    second = scene.another_species()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
            " SELECT field_of_a_sequence, ? FROM field_of_a_sequence_final_values",
            (str(second),),
        )
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(
            scene.expert, scene.track, scene.name(_NEW, None, scene.views)
        )

    assert _acts(scene) == acts


def test_an_answer_that_names_a_catalogue_individual_is_saved_while_the_species_is_open(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Open' WHERE track = ?", (str(scene.track),)
        )

    scene.answer(bear)

    assert _last_act(scene)[0].type == "Answer"


@pytest.mark.parametrize(
    "unfit",
    [
        pytest.param((_CATALOGUE, False, False), id="a catalogue answer that names nobody"),
        pytest.param((_NEW, False, False), id="a proposal that picks no view"),
        pytest.param((_NONE, True, False), id="not identifiable that names an individual"),
    ],
)
def test_an_answer_whose_parts_do_not_fit_its_kind_writes_nothing(
    scene: IdentificationScene, unfit: tuple[IndividualAnswerKind, bool, bool]
) -> None:
    kind, named, _ = unfit
    bear = scene.individual("Bear 1")
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(
            scene.expert, scene.track, scene.name(kind, bear if named else None)
        )

    assert _acts(scene) == acts


def test_a_view_that_is_no_medium_of_the_sequence_is_refused(scene: IdentificationScene) -> None:
    bear = scene.individual("Bear 1")
    stranger = MediaId(uuid.uuid4())
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(
            scene.expert, scene.track, scene.name(_CATALOGUE, bear, {stranger})
        )

    assert _acts(scene) == acts


def test_a_mark_on_a_medium_outside_the_sequence_is_refused(scene: IdentificationScene) -> None:
    bear = scene.individual("Bear 1")
    answer = scene.name(_CATALOGUE, bear).model_copy(
        update={"flanks": marked_in_turn([MediaId(uuid.uuid4())])}
    )
    acts = _acts(scene)

    with pytest.raises(InvalidInputError):
        scene.world.service.record_individual_answer(scene.expert, scene.track, answer)

    assert _acts(scene) == acts


def test_a_replay_clears_the_flanks_of_the_views_before_it_writes_them_again() -> None:
    # Only the answer's handler writes these rows, so a replay may clear them all (C52 of D-1079).
    assert REBUILT["answer_view_flank"] is EVERY_ROW


def test_a_track_without_an_individual_field_is_unknown(scene: IdentificationScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.record_individual_answer(
            scene.expert, TrackId(uuid.uuid4()), scene.name(_NONE)
        )


def test_an_expert_who_holds_the_animal_through_no_open_assignment_is_refused(
    scene: IdentificationScene,
) -> None:
    scene.review.close(scene.review.assignment, "Handed back")
    acts = _acts(scene)

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.record_individual_answer(scene.expert, scene.track, scene.name(_NONE))

    assert _acts(scene) == acts


def test_the_answer_names_the_assignment_that_holds_the_animal(scene: IdentificationScene) -> None:
    scene.world.service.record_individual_answer(scene.expert, scene.track, scene.name(_NONE))

    (answer,) = _last_act(scene)
    assert answer.body["assignment"] == str(scene.review.assignment)


def test_a_merged_individual_is_refused_and_a_deleted_one_too(scene: IdentificationScene) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    deleted = scene.individual("Bear 3")
    scene.merge(kept, absorbed)
    scene.world.service.delete_individual(RIVAL_EXPERT, deleted)
    acts = _acts(scene)

    for gone in (absorbed, deleted):
        with pytest.raises(errors.IndividualMergedOrDeleted):
            scene.answer(gone)

    assert _acts(scene) == acts


def test_an_individual_is_on_one_track_of_a_sequence_in_her_own_answers(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")
    scene.answer(bear)

    with pytest.raises(errors.IndividualOnTwoTracks):
        scene.answer(bear, track=scene.second_track)


def test_two_codes_that_a_merge_joins_are_one_individual_for_that_rule(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    scene.answer(absorbed)
    scene.merge(kept, absorbed)

    with pytest.raises(errors.IndividualOnTwoTracks):
        scene.answer(kept, track=scene.second_track)


def test_she_may_answer_the_same_track_again(scene: IdentificationScene) -> None:
    bear = scene.individual("Bear 1")
    scene.answer(bear)

    scene.answer(bear)

    assert (
        len(scene.world.rows("SELECT 1 FROM observation WHERE named_individual = ?", str(bear)))
        == 2
    )


def test_only_her_own_current_answers_keep_an_individual_off_a_second_track(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")
    rival = scene.review.another_expert()
    scene.world.service.take_batch(rival, scene.review.offer.batch)
    land_waiting(scene.world)
    scene.world.service.record_individual_answer(rival, scene.track, scene.name(_CATALOGUE, bear))
    scene.answer(bear, track=scene.second_track)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET state = 'Superseded' WHERE classified_by = ?", (str(scene.expert),)
        )

    scene.answer(bear)

    assert _last_act(scene)[0].body["named_individual"] == str(bear)


def test_the_same_individual_may_be_on_a_track_of_another_sequence(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")
    scene.answered_elsewhere(bear)

    scene.answer(bear)

    assert _last_act(scene)[0].body["named_individual"] == str(bear)
