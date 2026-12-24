"""Integration tests of the rules that shape what the annotation screen shows (UC-02).

Each test arranges rows in Annotation's real SQLite file that no merged command writes yet, such
as a coordinator's discard, a reassignment, a freeing or a model's proposal, and reads the result
through the query. A test fails when the rule it names is removed from the query.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.answering import COUNT_ABOVE_TRACKS, COUNT_COLUMN, SPECIES_COLUMN
from pacha.shared_kernel.dtos import AssignmentNotice, RaisedCount, TrackAnswer, TrackProposalView
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldProgress,
    FieldReaders,
    NotCountedReason,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import MediaId, ModelId, ObservationFieldId
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, given_value
from tests.support.take import Scene

_REASON = "a wrong camera clock"
"""The coordinator's reason for a closing or a freeing."""


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        yield scene


def _discard_her_answers(scene: AnswerScene) -> None:
    # A coordinator's discard marks each answer as not counted (D-521); the discard's own
    # command has no body yet, so the test writes its effect on the rows.
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET not_counted_reason = ?, counted = 0 WHERE classified_by = ?",
            (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, str(scene.holder)),
        )


def test_a_discarded_answer_counts_as_none_so_the_sequence_comes_back(
    scene: AnswerScene,
) -> None:
    scene.record()
    service = scene.world.service
    before = service.count_sequences_left(scene.holder, scene.assignment)

    _discard_her_answers(scene)

    after = service.get_next_sequence(scene.holder, scene.assignment)
    assert before == 0
    assert after is not None
    assert after.sequence == scene.sequence
    assert service.count_sequences_left(scene.holder, scene.assignment) == 1


def test_another_annotators_answer_leaves_her_sequence_to_answer(scene: AnswerScene) -> None:
    other = Scene(scene.world).person("another annotator", Role.ANNOTATOR)
    Scene(scene.world).seed_answer(other, scene.sequence, scene.listed)

    left = scene.world.service.count_sequences_left(scene.holder, scene.assignment)

    assert left == 1


def test_a_field_answered_per_animal_needs_the_most_answers_of_its_tracks(
    scene: AnswerScene,
) -> None:
    second = scene.add_track()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET answers_still_needed = 2 WHERE track = ? AND field = ?",
            (str(second), str(scene.listed)),
        )

    needs = scene.world.service.list_field_needs(scene.holder, scene.sequence)

    assert {need.field: need.answers_still_needed for need in needs}[scene.listed] == 2


def test_the_sequences_she_answered_come_latest_first(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world, sequences=2)
        later = scene.offer.sequences[1]
        track = scene.add_track(later)
        scene.record()
        world.clock.advance(dt.timedelta(minutes=5))
        given = (scene.chose(scene.values[0]), given_value(scene.number, "1"))
        scene.record(scene.answer_tracks({track: given}, sequence=later), sequence=later)

        answered = world.service.list_sequences_answered_in_assignment(
            scene.holder, scene.assignment
        )

        assert answered == [later, scene.sequence]


def _close_by_reassignment(scene: AnswerScene) -> None:
    closing = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.REASSIGNED.value, str(scene.assignment)),
        )
        connection.execute(
            "INSERT INTO assignment_closing (id, closed_at, assignment) VALUES (?, ?, ?)",
            (closing, "2030-01-07T10:00:00.000000+00:00", str(scene.assignment)),
        )
        connection.execute(
            "INSERT INTO reassignment (id, reason, replacement) VALUES (?, ?, ?)",
            (closing, _REASON, str(uuid.uuid4())),
        )


def test_a_replaced_holder_whose_answers_were_discarded_reads_the_coordinators_reason(
    scene: AnswerScene,
) -> None:
    scene.record()
    _close_by_reassignment(scene)
    _discard_her_answers(scene)

    notice = scene.world.service.get_assignment_notice(scene.holder, scene.assignment)

    assert notice == AssignmentNotice(
        assignment=scene.assignment,
        kind=NoticeKind.REPLACED,
        reason=_REASON,
        sequences_left=1,
        answers_counted=False,
    )


def test_a_replaced_holder_whose_answers_stand_reads_them_counted(scene: AnswerScene) -> None:
    scene.record()
    _close_by_reassignment(scene)

    notice = scene.world.service.get_assignment_notice(scene.holder, scene.assignment)

    assert (notice.kind, notice.answers_counted) == (NoticeKind.REPLACED, True)


def test_a_batch_with_freed_sequences_tells_the_freeing_and_its_reason(scene: AnswerScene) -> None:
    freeing = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO freeing (id, freed_at, reason, arrived_stamp) VALUES (?, ?, ?, ?)",
            (freeing, "2031-01-07T10:00:00.000000+00:00", _REASON, "2031-01-07T10:00:01+00:00"),
        )
        connection.execute(
            "UPDATE batch_membership SET freeing = ? WHERE batch = ?",
            (freeing, str(scene.offer.batch)),
        )

    notice = scene.world.service.get_assignment_notice(scene.holder, scene.assignment)

    assert (notice.kind, notice.reason) == (NoticeKind.SEQUENCES_FREED, _REASON)


def test_a_replaced_holder_reads_the_reason_of_her_replacement_after_a_freeing(
    scene: AnswerScene,
) -> None:
    freeing = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO freeing (id, freed_at, reason, arrived_stamp) VALUES (?, ?, ?, ?)",
            (freeing, "2031-01-07T10:00:00.000000+00:00", "another", "2031-01-07T10:00:01+00:00"),
        )
        connection.execute("UPDATE batch_membership SET freeing = ?", (freeing,))
    _close_by_reassignment(scene)

    notice = scene.world.service.get_assignment_notice(scene.holder, scene.assignment)

    assert (notice.kind, notice.reason) == (NoticeKind.REPLACED, _REASON)


def test_a_final_field_shows_done_and_the_work_she_set_aside_shows_answered(
    scene: AnswerScene,
) -> None:
    Scene(scene.world).finalise(scene.sequence, scene.listed)
    kept = TrackAnswer(
        track=scene.track,
        field_answers=(given_value(scene.number, "2"),),
        behaviour_spans=(),
    )
    partial = scene.answer_tracks({kept.track: kept.field_answers})
    service = scene.world.service
    service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)

    shown = service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert {status.field: status.progress for status in shown.fields} == {
        scene.listed: FieldProgress.DONE,
        scene.number: FieldProgress.ANSWERED,
    }
    assert shown.tracks[0].field_answers == kept.field_answers


def test_a_blind_batch_shows_its_sequence_blind(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE annotation_batch SET blind = 1 WHERE id = ?", (str(scene.offer.batch),)
        )

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.blind


def test_the_proposals_show_on_their_track_the_surest_first(scene: AnswerScene) -> None:
    model = ModelId(uuid.uuid4())
    scene.propose(scene.values[1], 0.4, model)
    scene.propose(scene.values[0], 0.6, model)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.proposals == tuple(
        TrackProposalView(
            track=scene.track,
            field=scene.listed,
            value=str(value),
            probability=probability,
            models=frozenset({model}),
        )
        for value, probability in ((scene.values[0], 0.6), (scene.values[1], 0.4))
    )


def test_the_best_view_is_the_medium_of_the_box_the_detector_was_surest_of(
    scene: AnswerScene,
) -> None:
    with scene.world.own.transaction() as connection:
        for medium, score in zip(scene.media, (0.9, 0.3), strict=True):
            connection.execute(
                "UPDATE bounding_box SET score = ? WHERE medium = ?", (score, str(medium))
            )

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    best: MediaId = shown.tracks[0].best_view
    assert best == scene.media[0]


def test_her_comment_reads_back_with_her_answer(scene: AnswerScene) -> None:
    scene.record(scene.answer(comment="the tail looks long"))

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)

    assert current is not None
    assert current.comment == "the tail looks long"


def _name_the_columns(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        for observation_field, column in (
            (scene.listed, SPECIES_COLUMN),
            (scene.number, COUNT_COLUMN),
        ):
            connection.execute(
                "UPDATE observation_field SET camtrap_column = ? WHERE id = ?",
                (column, str(observation_field)),
            )


def test_a_count_above_the_tracks_of_its_species_reads_back_raised(scene: AnswerScene) -> None:
    _name_the_columns(scene)
    scene.record(scene.answer(number="7"))

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)

    assert current is not None
    assert current.raised_counts == (RaisedCount(species=str(scene.values[0]), count=7),)


def test_a_count_equal_to_the_tracks_of_its_species_is_not_raised(scene: AnswerScene) -> None:
    _name_the_columns(scene)
    scene.record(scene.answer(number="1"))

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)

    assert current is not None
    assert current.raised_counts == ()


def test_a_deer_count_of_2_beside_two_tapirs_asks_for_a_second_look(scene: AnswerScene) -> None:
    # The clip holds three tracks, so only the deer's one track puts its count of 2 above.
    _name_the_columns(scene)
    tapirs, deer = (scene.add_track(), scene.add_track()), scene.add_track()
    tapir_answer = (scene.chose(scene.values[0]), given_value(scene.number, "2"))
    answer = scene.answer_tracks(
        {
            **dict.fromkeys(tapirs, tapir_answer),
            deer: (scene.chose(scene.values[1]), given_value(scene.number, "2")),
        }
    )

    found = scene.world.service.list_rule_violations(scene.holder, scene.sequence, answer)

    assert [(v.rule, v.track, v.field) for v in found] == [(COUNT_ABOVE_TRACKS, deer, scene.number)]


def _ask_a_distance(scene: AnswerScene) -> ObservationFieldId:
    # Her answers come ordered by field, and this field's identifier sorts after every other, so
    # its number is read after the count and would replace the count if any number counted.
    distance = ObservationFieldId(uuid.UUID(int=2**128 - 1))
    scene.world.give_field(distance, FieldReaders.EVERY_MEMBER)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'number' WHERE id = ?", (str(distance),)
        )
        connection.execute(
            "INSERT INTO annotation_batch_asked_fields (annotation_batch, observation_field)"
            " VALUES (?, ?)",
            (str(scene.offer.batch), str(distance)),
        )
    scene.give_row(distance, scene.track, scene.sequence)
    return distance


def test_a_number_field_outside_the_count_column_is_never_raised(scene: AnswerScene) -> None:
    _name_the_columns(scene)
    distance = _ask_a_distance(scene)
    scene.record(
        scene.answer(scene.chose(scene.values[0]), given_value(distance, "12"), number="1")
    )

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)

    assert current is not None
    assert current.raised_counts == ()


def test_a_count_listed_before_its_species_still_measures_the_tracks_of_that_species(
    scene: AnswerScene,
) -> None:
    # The window may send a track's count before its species, so the species comes from its
    # column alone: read as the first value given, every track would join the species «2».
    _name_the_columns(scene)
    tapirs, deer = (scene.add_track(), scene.add_track()), scene.add_track()
    tapir_answer = (given_value(scene.number, "2"), scene.chose(scene.values[0]))
    answer = scene.answer_tracks(
        {
            **dict.fromkeys(tapirs, tapir_answer),
            deer: (given_value(scene.number, "2"), scene.chose(scene.values[1])),
        }
    )

    found = scene.world.service.list_rule_violations(scene.holder, scene.sequence, answer)

    assert [(v.rule, v.track, v.field) for v in found] == [(COUNT_ABOVE_TRACKS, deer, scene.number)]


def test_a_distance_of_12_on_one_fox_asks_for_no_second_look(scene: AnswerScene) -> None:
    # Only the field of the column count holds a count, so another number field on a single
    # track never warns, whatever its size (UC-02 E5.1).
    _name_the_columns(scene)
    distance = _ask_a_distance(scene)
    answer = scene.answer(scene.chose(scene.values[0]), given_value(distance, "12"), number="1")

    found = scene.world.service.list_rule_violations(scene.holder, scene.sequence, answer)

    assert found == []
