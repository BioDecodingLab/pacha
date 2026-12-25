"""What the models left for a card, and the sequences that lack a result (UC-14 V13, UC-20 E3).

Each test writes the rows of the runs that it needs and sets the fake views of Media and
Annotation, then reads one query. The contract tests check the plain result of each query; these
check the rules that shape it: which runs count, which models count, and what a covered sequence
without a proposal means. Every identifier is invented (D-1082).
"""

import json
import uuid
from pathlib import Path

import pytest

from pacha.models.ports import SequenceFacts
from pacha.models.results import card_result, lacking_usual_result
from pacha.shared_kernel.dtos import SequenceLabel
from pacha.shared_kernel.identifiers import (
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    SequenceId,
)
from tests.support.models import EXPERT, PRACTITIONER, SPECIES, ModelsWorld
from tests.support.result_scene import CARD, NOBODY, OTHER_CARD, RUN, result_scene

_FIRST = SequenceId(uuid.UUID(int=1))
_SECOND = SequenceId(uuid.UUID(int=2))
_THIRD = SequenceId(uuid.UUID(int=3))
_DETECTOR = ModelId(uuid.UUID(int=10))
_OTHER_DETECTOR = ModelId(uuid.UUID(int=11))
_DEPLOYMENT = DeploymentId(uuid.UUID(int=20))


def _label(sequence: SequenceId, name: str, *, automated: bool = True) -> SequenceLabel:
    return SequenceLabel(
        sequence=sequence,
        scientific_name=name,
        model="MegaDetector",
        probability=0.9,
        automated=automated,
    )


def _facts(*sequences: SequenceId, card: CardId = CARD) -> list[SequenceFacts]:
    return [SequenceFacts(found, _DEPLOYMENT, card) for found in sequences]


def test_the_result_of_a_card_sorts_its_proposals_by_sequence_and_by_name() -> None:
    labels = [_label(_SECOND, "b"), _label(_FIRST, "z"), _label(_FIRST, "a")]

    result = card_result([_FIRST, _SECOND], frozenset({_FIRST, _SECOND}), labels)

    assert [(label.sequence, label.scientific_name) for label in result.labelled_sequences] == [
        (_FIRST, "a"),
        (_FIRST, "z"),
        (_SECOND, "b"),
    ]


def test_a_covered_sequence_with_no_proposal_is_where_the_detector_found_nothing() -> None:
    result = card_result(
        [_FIRST, _SECOND, _THIRD], frozenset({_FIRST, _SECOND}), [_label(_FIRST, "a")]
    )

    assert result.detector_found_nothing == (_SECOND,)
    assert result.without_result == (_THIRD,)


def test_a_proposal_that_the_model_does_not_automate_is_listed_apart_and_covers_its_sequence() -> (
    None
):
    result = card_result([_FIRST], frozenset({_FIRST}), [_label(_FIRST, "a", automated=False)])

    assert (result.labelled_sequences, result.detector_found_nothing) == ((), ())
    assert [label.scientific_name for label in result.listed_apart] == ["a"]


def test_a_sequence_lacks_a_result_when_any_current_model_has_not_covered_it() -> None:
    usual = {_DETECTOR: frozenset({_FIRST, _SECOND}), _OTHER_DETECTOR: frozenset({_FIRST})}

    lacking = lacking_usual_result(_facts(_FIRST, _SECOND, _THIRD), usual)

    assert [found.sequence for found in lacking] == [_SECOND, _THIRD]


def test_with_no_current_model_no_sequence_lacks_a_result() -> None:
    assert lacking_usual_result(_facts(_FIRST), {}) == []


def test_a_run_that_did_not_finish_covers_no_sequence_of_the_card(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        result_scene(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE inference_run SET state = 'Failed' WHERE id = ?", (str(RUN),)
            )

        result = world.service.get_card_model_result(PRACTITIONER, CARD)

        assert len(result.without_result) == 3
        assert (result.labelled_sequences, result.detector_found_nothing) == ((), ())


def test_a_run_over_another_card_covers_none_of_this_cards_sequences(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        result_scene(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE inference_run SET cards = ? WHERE id = ?",
                (json.dumps([str(OTHER_CARD)]), str(RUN)),
            )

        result = world.service.get_card_model_result(PRACTITIONER, CARD)

        assert len(result.without_result) == 3


def test_a_run_over_two_cards_gives_each_card_only_its_own_sequences(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = result_scene(world)
        sequences = [facts.sequence for facts in world.sequence_views.sequences]
        world.sequence_views.labels.append(
            (RUN, scene.labelled.model_copy(update={"sequence": sequences[3]}))
        )
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE inference_run SET cards = ?, covered_sequences = ? WHERE id = ?",
                (
                    json.dumps([str(CARD), str(OTHER_CARD)]),
                    json.dumps([str(sequences[0]), str(sequences[1]), str(sequences[3])]),
                    str(RUN),
                ),
            )

        result = world.service.get_card_model_result(PRACTITIONER, CARD)

        # The run also covered the other card's sequence and proposed an animal for it.
        assert result == scene.result
        assert world.service.get_card_model_result(PRACTITIONER, OTHER_CARD).without_result == ()


def test_the_runs_over_a_card_add_up_what_each_covered(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = result_scene(world)
        sequences = [facts.sequence for facts in world.sequence_views.sequences]
        world.write(
            "inference_run",
            id=str(InferenceRunId(uuid.UUID(int=7102))),
            state="Finished",
            cards=json.dumps([str(CARD)]),
            covered_sequences=json.dumps([str(sequences[2])]),
        )

        result = world.service.get_card_model_result(PRACTITIONER, CARD)

        assert result.without_result == ()
        assert set(result.detector_found_nothing) == {sequences[1], sequences[2]}
        assert result.labelled_sequences == scene.result.labelled_sequences


@pytest.mark.parametrize(("turned_on", "count"), [({SPECIES}, 4), (set(), 2)])
def test_a_current_classifier_counts_toward_a_missing_result_while_its_field_runs_models(
    tmp_path: Path, turned_on: set[ObservationFieldId], count: int
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = result_scene(world)
        world.choose_current(world.classifier(scene.detector), job=SPECIES)
        world.run_fields.turned_on = turned_on

        # The classifier never ran, so every sequence lacks its result (UC-20 E3.1, D-980).
        found = world.service.get_sequences_without_result(EXPERT, NOBODY)

        assert found.count == count


def test_with_no_current_detector_no_sequence_lacks_a_result(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        result_scene(world)
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM job_setting")

        found = world.service.get_sequences_without_result(EXPERT, NOBODY)

        assert (found.count, found.deployments, found.cards, found.batches) == (
            0,
            frozenset(),
            frozenset(),
            frozenset(),
        )


def test_a_run_with_settings_of_its_own_gives_no_usual_result(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        result_scene(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE inference_run SET uses_usual_settings = 0")

        assert world.service.get_sequences_without_result(EXPERT, NOBODY).count == 4


def test_a_sequence_lacks_a_result_when_a_second_current_detector_has_not_covered_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = result_scene(world)
        other = world.detector("Other detector", size="MDV6-mit-yolov9-e")
        world.choose_current(other, job=SPECIES)

        found = world.service.get_sequences_without_result(EXPERT, NOBODY)

        # The second detector has covered nothing, so every sequence lacks its result.
        assert (found.count, found.cards) == (4, scene.without.cards)


def test_a_current_detector_that_was_removed_no_longer_counts_toward_a_missing_result(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = result_scene(world)
        world.write("model_removal", record="removal", model=str(scene.detector), counted=1)

        assert world.service.get_sequences_without_result(EXPERT, NOBODY).count == 0
