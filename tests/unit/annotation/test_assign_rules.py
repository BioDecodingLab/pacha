"""Unit tests of the rules that decide what a coordinator reads to assign batches (UC-07, UC-52 V8).

Each test builds the coordinator's world of tests/support/assign_queries.py and changes one fact:
an assignment's state or coverage, a discard, a grant that ended. It then reads the rule through
the lowest layer that reaches it, such as the open load of ``DistributionReads`` or the refusals
of ``list_refused_people``. The tests of test_assign_queries.py read each query's result; these
tests hold the order and the boundaries that the results hide.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.distribution_reads import DistributionReads
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    ExclusionReason,
    FieldReaders,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.support.assign_queries import AssignScene, seed_vote
from tests.support.consensus import queue_as_disagreeing


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AssignScene]:
    with AssignScene.open(tmp_path / "rules") as made:
        yield made


def _state(scene: AssignScene, assignment: AssignmentId, state: AssignmentState) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?", (state.value, str(assignment))
        )


def _loads(scene: AssignScene) -> dict[PersonId, int]:
    return DistributionReads(scene.world.own.connection).open_loads()


def _refused(
    scene: AssignScene, batch: BatchId, person: PersonId
) -> list[tuple[RefusalReason, object]]:
    offer = next(
        each for each in (scene.answered, scene.fresh, scene.review) if each.batch == batch
    )
    refused = scene.world.service.list_refused_people(
        scene.coordinator, {scene.naming(offer, person)}, None
    )
    return [(each.reason, each.restricted_field) for each in refused]


# --- The open load of a person (UC-07 main.2)


def test_a_take_whose_record_has_not_arrived_adds_no_open_load(scene: AssignScene) -> None:
    before = _loads(scene)

    scene.world.service.take_batch(scene.zoe, scene.answered.batch)

    assert (_loads(scene), scene.zoe in before) == (before, False)


def test_an_assignment_adds_load_while_it_is_issued_or_being_worked_and_no_longer(
    scene: AssignScene,
) -> None:
    # Wanda, Iker and Greta hold the answered batch, and Iker holds the fresh one too.
    _state(scene, scene.assignments["wanda"], AssignmentState.BEING_WORKED)
    _state(scene, scene.assignments["iker"], AssignmentState.CANCELLED)
    _state(scene, scene.assignments["greta"], AssignmentState.COMPLETE)

    assert _loads(scene) == {scene.wanda: 1, scene.iker: 1}


def test_an_escalation_adds_load_as_an_assignment_that_no_batch_holds(scene: AssignScene) -> None:
    selma = scene.offers.expert("selma")
    scene.offers.escalate_to(scene.petra, selma, scene.review.sequences[0], scene.review.fields[0])

    assert _loads(scene)[selma] == 1


# --- The people whom a batch still takes (UC-07 main.2, D-541)


def test_a_person_whose_assignment_is_complete_still_fills_a_place_on_the_batch(
    scene: AssignScene,
) -> None:
    service = scene.world.service
    (before,) = service.list_batch_needs(scene.coordinator, {scene.fresh.batch})
    for name in ("wanda", "zoe"):
        scene.offers.take(scene.scene.people[name], scene.fresh)
    (full,) = service.list_batch_needs(scene.coordinator, {scene.fresh.batch})
    _state(scene, scene.fresh_assignment, AssignmentState.COMPLETE)
    (after,) = service.list_batch_needs(scene.coordinator, {scene.fresh.batch})

    # Iker completes his assignment, and his place stays filled: nobody else gains one.
    assert (before.more_people_allowed, full.more_people_allowed) == (2, 0)
    assert after.more_people_allowed == full.more_people_allowed


def test_annotators_who_answered_a_doubtful_field_fill_no_place_on_its_review_batch(
    scene: AssignScene,
) -> None:
    # Three annotators answered the doubtful fields before they went to the experts, and the
    # review batch still takes the two experts that the rule asks (D-545).
    for name in ("wanda", "iker", "greta"):
        for sequence in scene.review.sequences:
            seed_vote(
                scene.scene,
                scene.scene.people[name],
                sequence,
                scene.review.fields[0],
                None,
                assignment=None,
            )

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    assert need.more_people_allowed == 2


def test_an_expert_who_answered_a_doubtful_field_leaves_free_the_places_it_still_needs(
    scene: AssignScene,
) -> None:
    scene.expert_answers_the_review(scene.petra)

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    # Petra names no value, so each field still needs two experts. She holds the batch and will
    # answer no field again, so both places are free. Counted as one who will answer, she would
    # leave one.
    assert need.more_people_allowed == 2


def test_a_specialist_who_answered_without_holding_the_batch_adds_no_place_to_it(
    scene: AssignScene,
) -> None:
    # A specialist answers a doubtful field as an expert does (D-545). Her answers stand on both
    # sequences of the batch, and she holds no assignment of it, so she fills none of its places.
    specialist = scene.scene.person("sara", Role.SPECIALIST)
    for sequence in scene.review.sequences:
        seed_vote(
            scene.scene,
            specialist,
            sequence,
            scene.review.fields[0],
            None,
            assignment=None,
            role=Role.SPECIALIST,
        )

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    # Each field still needs two experts beside her, so the batch takes two.
    assert need.more_people_allowed == 2


def test_an_annotators_answer_fills_no_place_for_the_expert_answers_she_gave_elsewhere(
    scene: AssignScene,
) -> None:
    # Wanda answered the doubtful field as an annotator. She later answered another field of the
    # same sequence, and the same field on another sequence, as an expert; neither answer makes
    # the first one an expert's.
    wanda = scene.wanda
    first = scene.review.sequences[0]
    field = scene.review.fields[0]
    seed_vote(scene.scene, wanda, first, field, None, assignment=None)
    other_field = ObservationFieldId(uuid.uuid4())
    other_sequence = SequenceId(uuid.uuid4())
    for sequence, observation_field in ((first, other_field), (other_sequence, field)):
        seed_vote(
            scene.scene, wanda, sequence, observation_field, None, assignment=None, role=Role.EXPERT
        )

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    # Her annotator answer fills no place, so the batch still takes the two that the rule asks.
    assert need.more_people_allowed == 2


@pytest.mark.parametrize("ending", ["discarded", "superseded"])
def test_an_expert_whose_answers_no_longer_stand_fills_no_place_by_answering(
    scene: AssignScene, ending: str
) -> None:
    rows = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ?", str(scene.review.fields[0])
    )
    queue_as_disagreeing(scene.world, [FieldOfASequenceId(uuid.UUID(str(row))) for (row,) in rows])
    scene.expert_answers_the_review(scene.petra)
    if ending == "superseded":
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET state = 'Superseded' WHERE classified_by = ?",
                (str(scene.petra),),
            )
    else:
        for answer in scene.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(scene.petra)
        ):
            scene.scene.seed_discard(str(answer[0]))

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    # Petra still holds her place on the batch, but no answer of hers stands, so the batch takes
    # the two experts that the rule asks and one of them is she.
    assert need.more_people_allowed == 1


# --- The batches whose holders all answered what they can (UC-07 V8.1, D-547)


def test_a_holder_whose_assignment_does_not_cover_a_later_sequence_has_nothing_left_there(
    scene: AssignScene,
) -> None:
    service = scene.world.service
    first, second, _ = scene.answered.sequences
    before = service.list_batches_with_open_fields(scene.coordinator)

    # Wanda answered the first two sequences and the third waits for her, but her assignment
    # covers only the first two, so she has answered all she can.
    scene.cover_only(scene.assignments["wanda"], first, second)
    after = service.list_batches_with_open_fields(scene.coordinator)

    assert (before, [each.batch for each in after]) == ([], [scene.answered.batch])


def test_a_person_who_completed_with_discarded_answers_has_answered_all_she_can(
    scene: AssignScene,
) -> None:
    service = scene.world.service
    for name in ("wanda", "greta"):
        _state(scene, scene.assignments[name], AssignmentState.COMPLETE)
    scene.answer(scene.wanda, scene.answered.sequences[2], 0)
    before = service.list_batches_with_open_fields(scene.coordinator)

    # The discard makes every field of Greta wait for her again, and her assignment stays Complete.
    scene.discard_answers_of(scene.greta)
    after = service.list_batches_with_open_fields(scene.coordinator)

    assert [each.batch for each in before] == [each.batch for each in after]
    assert [each.batch for each in after] == [scene.answered.batch]


# --- The fields that fall short of the rule (UC-07 main.1)


def test_a_field_whose_stored_row_needs_no_answer_is_no_short_field(scene: AssignScene) -> None:
    first, second, third = scene.answered.sequences
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET answers_still_needed = 0 WHERE id = ?",
            (scene.row_of(first),),
        )

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    # The row of the first sequence is Open and needs nothing, so only the other two fall short.
    assert {str(each) for each in shown.short_fields} == {
        scene.row_of(second),
        scene.row_of(third),
    }


# --- The minutes still needed (UC-07 main.1)


def test_the_minutes_still_needed_count_a_sequence_time_once_for_the_answers_given_on_it(
    scene: AssignScene,
) -> None:
    # Zoe answered two fields on each of three sequences in 44 seconds, 22 seconds for each answer.
    scene.offers.timed(scene.zoe, count=3, seconds=44, proposals=False, fields=2)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.fresh.batch)

    assert shown.answers_needed > 0
    assert shown.expected_minutes == shown.answers_needed * dt.timedelta(seconds=22)


def _take_seconds(scene: AssignScene, answer: str, seconds: int) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET time_taken = ? WHERE id = ?", (seconds * 1_000_000, answer)
        )


def test_the_time_of_a_sequence_is_the_longest_among_the_answers_of_one_person_on_it(
    scene: AssignScene,
) -> None:
    # Zoe answered two fields of one sequence, and the second answer kept the screen 50 seconds.
    answers = scene.offers.timed(scene.zoe, count=1, seconds=30, proposals=False, fields=2)
    _take_seconds(scene, answers[1], 50)

    times = DistributionReads(scene.world.own.connection).answer_times()

    assert times == [(dt.timedelta(seconds=50), 2)]


def test_two_people_who_answered_one_sequence_keep_the_time_that_each_took(
    scene: AssignScene,
) -> None:
    (zoe,) = scene.offers.timed(scene.zoe, count=1, seconds=30, proposals=False)
    ((sequence, observation_field),) = scene.world.rows(
        "SELECT o.sequence, f.field FROM observation o JOIN field_of_a_sequence f"
        " ON f.id = o.field_of_a_sequence WHERE o.id = ?",
        zoe,
    )
    iker = scene.scene.seed_answer(
        scene.iker,
        SequenceId(uuid.UUID(str(sequence))),
        ObservationFieldId(uuid.UUID(str(observation_field))),
    )
    _take_seconds(scene, iker, 50)

    times = DistributionReads(scene.world.own.connection).answer_times()

    assert sorted(times) == [(dt.timedelta(seconds=30), 1), (dt.timedelta(seconds=50), 1)]


def _no_longer_counts(scene: AssignScene, answers: list[str]) -> None:
    # The first half of the answers were replaced by a newer answer of their author (D-241), and
    # the second half were discarded by a coordinator (D-521).
    middle = len(answers) // 2
    with scene.world.own.transaction() as connection:
        for answer in answers[:middle]:
            connection.execute("UPDATE answer SET state = 'Superseded' WHERE id = ?", (answer,))
    for answer in answers[middle:]:
        scene.scene.seed_discard(answer)


def test_an_answer_that_was_replaced_or_discarded_takes_no_part_of_the_time_of_its_sequence(
    scene: AssignScene,
) -> None:
    # Zoe answered two fields on each of two sequences in 44 seconds, then revised one answer of
    # the first sequence, and a coordinator discarded one answer of the second.
    first = scene.offers.timed(scene.zoe, count=1, seconds=44, proposals=False, fields=2)
    second = scene.offers.timed(scene.zoe, count=1, seconds=44, proposals=False, fields=2)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET state = 'Superseded' WHERE id = ?", (first[0],))
    scene.scene.seed_discard(second[0])

    times = DistributionReads(scene.world.own.connection).answer_times()

    # Each sequence keeps its time and the one answer of Zoe that still counts.
    assert times == [(dt.timedelta(seconds=44), 1)] * 2


def test_an_answer_that_no_longer_counts_adds_no_time_to_the_median_of_the_organisation(
    scene: AssignScene,
) -> None:
    # Three counted sequences of 30, 40 and 50 seconds give a median of 40 seconds. Two replaced
    # answers and two discarded ones carry 1000 seconds each, which would move the median to 50.
    for seconds in (30, 40, 50):
        scene.offers.timed(scene.zoe, count=1, seconds=seconds, proposals=False)
    long = scene.offers.timed(scene.zoe, count=4, seconds=1000, proposals=False)
    _no_longer_counts(scene, long)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.fresh.batch)

    assert shown.answers_needed > 0
    assert shown.expected_minutes == shown.answers_needed * dt.timedelta(seconds=40)


# --- What hides the answers of others from a coordinator (UC-52 step 4, D-1018)


def test_a_coordinator_reads_the_answers_on_a_review_batch_that_she_holds(
    scene: AssignScene,
) -> None:
    # The hiding of D-1018 guards the independence of her own annotation work. A specialist who
    # coordinates holds a review assignment, whose fields never hide an expert's answer from her.
    scene.world.people.give(scene.coordinator, Role.COORDINATOR, Role.SPECIALIST)
    scene.world.service.assign_batch(
        scene.coordinator, {scene.naming(scene.review, scene.coordinator)}
    )
    scene.world.arrive(*scene.scene.written()[-1:])
    scene.expert_answers_the_review(scene.petra)

    shown = scene.world.service.list_person_answers(scene.coordinator, scene.petra, None)

    assert len(shown) == len(scene.review.sequences)


def test_a_coordinator_is_blind_only_on_the_sequences_that_her_assignment_covers(
    scene: AssignScene,
) -> None:
    scene.world.people.give(scene.coordinator, Role.COORDINATOR, Role.ANNOTATOR)
    held = AssignmentId(scene.offers.take(scene.coordinator, scene.answered).identifier)
    first, second, _ = scene.answered.sequences
    service = scene.world.service
    before = service.list_person_answers(scene.coordinator, scene.wanda, None)

    # Wanda answered the first two sequences. The assignment of the coordinator covers the first
    # one only, so the second stays open to her reading.
    scene.cover_only(held, first)
    after = service.list_person_answers(scene.coordinator, scene.wanda, None)

    assert before == []
    assert [str(each.sequence_field) for each in after] == [scene.row_of(second)]


# --- The people whom the rules refuse, in the order of the command (UC-07 E2, E3, E6)


def test_a_holder_who_may_not_see_a_restricted_field_is_refused_for_the_field_first(
    scene: AssignScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?",
            (FieldReaders.COORDINATORS_ONLY.value, str(scene.fresh.fields[0])),
        )

    assert _refused(scene, scene.fresh.batch, scene.iker) == [
        (RefusalReason.FIELD_NOT_VISIBLE, scene.fresh.fields[0])
    ]


def test_a_holder_with_nothing_left_to_answer_is_refused_as_a_holder_first(
    scene: AssignScene,
) -> None:
    # Iker holds the answered batch and has a counted answer on every field it still asks.
    assert _refused(scene, scene.answered.batch, scene.iker) == [
        (RefusalReason.ALREADY_HOLDS_BATCH, None)
    ]


def test_a_specialist_whose_access_ended_is_refused_for_it_on_a_review_batch(
    scene: AssignScene,
) -> None:
    specialist = scene.scene.person("specialist")
    scene.world.people.lost_access.add(specialist)

    assert _refused(scene, scene.review.batch, specialist) == [(RefusalReason.ACCESS_ENDED, None)]


def test_a_person_who_never_held_the_role_or_whose_lost_role_the_batch_does_not_take_lacks_it(
    scene: AssignScene,
) -> None:
    stranger = scene.scene.person("stranger")
    lost = scene.scene.person("lost")
    scene.world.people.lost_access.add(lost)

    assert _refused(scene, scene.review.batch, stranger) == [(RefusalReason.ROLE_MISSING, None)]
    assert _refused(scene, scene.answered.batch, lost) == [(RefusalReason.ROLE_MISSING, None)]


# --- The batches that leave the distribution (UC-07 E4, E5)


def test_a_deleted_batch_is_excluded_as_deleted_even_when_a_lock_covers_it(
    scene: AssignScene,
) -> None:
    scene.scene.lock_level(scene.fresh)
    deleted = scene.world.clock.now()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = 'Deleted', deleted_at = ? WHERE id = ?",
            (deleted.isoformat(), str(scene.fresh.batch)),
        )

    (excluded,) = scene.world.service.list_excluded_batches(scene.coordinator, {scene.fresh.batch})

    # The deletion is read before the lock, so the batch shows when it was deleted and names no
    # coordinator, although the lock names one.
    assert (excluded.reason, excluded.changed_by, excluded.since) == (
        ExclusionReason.BATCH_DELETED,
        None,
        deleted,
    )
