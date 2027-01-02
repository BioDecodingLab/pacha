"""Unit tests of the rules that shape what a coordinator reads to assign batches (UC-07, UC-52 V8).

Each test builds the coordinator's world of tests/support/assign_queries.py: three annotators who
answered a batch of three sequences, a fresh batch that one of them holds and a review batch of two
doubtful fields. A test then changes one fact, such as a role, a date or a mark, and reads the query
that the fact shapes. The contract tests check each query's result in the plain scene.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest

from pacha.annotation import errors
from pacha.annotation.domain import ROOM_FLOOR_BYTES
from pacha.shared_kernel.dtos import HeldOffBatch
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchKind,
    DiscardSuggestion,
    ExclusionReason,
    FieldReaders,
    FinalKind,
    HandBackReason,
    PersonStatus,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
)
from tests.support.annotation import KEY
from tests.support.assign_queries import DAY, AssignScene, seed_vote
from tests.support.offer_scene import MEDIA_BYTES


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AssignScene]:
    with AssignScene.open(tmp_path / "assign") as made:
        yield made


# --- Answers and their summary (UC-07 V1.1, UC-52 V8)


def test_a_review_assignment_is_compared_only_with_the_other_experts(scene: AssignScene) -> None:
    # Petra, Selma and two annotators answer the same doubtful field. The annotators agree with each
    # other against Petra, but Selma agrees with Petra, so against the experts alone she matches.
    selma = scene.scene.person("selma", Role.EXPERT)
    taken = AssignmentId(scene.offers.take(scene.petra, scene.review).identifier)
    row = scene.review_rows()[0]
    ((sequence, observation_field),) = scene.world.rows(
        "SELECT sequence, field FROM field_of_a_sequence WHERE id = ?", row
    )
    for person, value, role in (
        (scene.petra, 0, Role.EXPERT),
        (selma, 0, Role.EXPERT),
        (scene.wanda, 1, Role.ANNOTATOR),
        (scene.iker, 1, Role.ANNOTATOR),
    ):
        answer = scene.scene.seed_answer(
            person,
            SequenceId(UUID(str(sequence))),
            ObservationFieldId(UUID(str(observation_field))),
            assignment=taken if person == scene.petra else None,
        )
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (answer, str(scene.values[value])),
            )
            connection.execute(
                "UPDATE answer SET author_role = ? WHERE id = ?", (role.value, answer)
            )

    summary = scene.world.service.get_answer_summary(scene.coordinator, taken)

    (agreement,) = summary.fields
    assert (agreement.person_match, agreement.others_match) == (1.0, None)
    assert agreement.suggestion is DiscardSuggestion.CANNOT_JUDGE_YET


def test_a_person_whom_nobody_else_answered_with_matches_none_and_cannot_be_judged(
    scene: AssignScene,
) -> None:
    seed_vote(
        scene.scene,
        scene.iker,
        scene.fresh.sequences[0],
        scene.fresh.fields[0],
        scene.values[0],
        assignment=scene.fresh_assignment,
    )

    summary = scene.world.service.get_answer_summary(scene.coordinator, scene.fresh_assignment)

    (agreement,) = summary.fields
    assert (summary.answer_count, agreement.person_match, agreement.others_match) == (1, 0.0, None)
    assert agreement.suggestion is DiscardSuggestion.CANNOT_JUDGE_YET


def test_an_unknown_assignment_is_an_unknown_identifier(scene: AssignScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_answer_summary(scene.coordinator, AssignmentId(uuid.uuid4()))


def test_an_expert_coordinator_reads_the_answers_of_a_field_only_after_it_is_final_or_shown(
    scene: AssignScene,
) -> None:
    scene.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
    service = scene.world.service
    first, second, _ = scene.answered.sequences

    hidden = service.list_person_answers(scene.coordinator, scene.wanda, None)
    scene.make_final(scene.row_of(first), waits_on_coordinators=False)
    final = service.list_person_answers(scene.coordinator, scene.wanda, None)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET shown_by = ? WHERE id = ?",
            (f'["{scene.coordinator}"]', scene.row_of(second)),
        )
    shown = service.list_person_answers(scene.coordinator, scene.wanda, None)

    assert (len(hidden), len(final), len(shown)) == (0, 1, 2)


def test_a_coordinator_who_holds_the_batch_reads_nothing_on_a_sequence_she_still_has_to_answer(
    scene: AssignScene,
) -> None:
    scene.world.people.give(scene.coordinator, Role.COORDINATOR, Role.ANNOTATOR)
    scene.offers.take(scene.coordinator, scene.answered)
    service = scene.world.service
    first, second, third = scene.answered.sequences

    before = service.list_person_answers(scene.coordinator, scene.wanda, None)
    scene.answer(scene.coordinator, first, 0, assignment=scene.assignments["wanda"])
    after_one = service.list_person_answers(scene.coordinator, scene.wanda, None)
    scene.answer(scene.coordinator, second, 0, assignment=scene.assignments["wanda"])
    scene.answer(scene.coordinator, third, 0, assignment=scene.assignments["wanda"])
    after_all = service.list_person_answers(scene.coordinator, scene.wanda, None)

    assert (len(before), len(after_one), len(after_all)) == (0, 1, 2)


def test_a_coordinator_always_reads_her_own_answers(scene: AssignScene) -> None:
    scene.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT, Role.ANNOTATOR)
    scene.offers.take(scene.coordinator, scene.answered)
    scene.answer(
        scene.coordinator,
        scene.answered.sequences[0],
        0,
        assignment=scene.assignments["wanda"],
    )

    found = scene.world.service.list_person_answers(scene.coordinator, scene.coordinator, None)

    assert len(found) == 1


def test_a_final_field_names_its_value_beside_each_answer(scene: AssignScene) -> None:
    first = scene.answered.sequences[0]
    row = scene.row_of(first)
    scene.make_final(row, waits_on_coordinators=False)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            (row, str(scene.values[1])),
        )

    found = scene.world.service.list_person_answers(scene.coordinator, scene.wanda, None)

    assert {each.final_value for each in found} == {"deer", None}


@pytest.mark.parametrize(
    ("kind", "shown"),
    [(FinalKind.VALUE, None), (FinalKind.NOT_VISIBLE, FinalKind.NOT_VISIBLE.value)],
)
def test_a_field_final_without_a_value_of_the_list_shows_only_the_kind_that_closed_it(
    scene: AssignScene, kind: FinalKind, shown: str | None
) -> None:
    # Three annotators may agree on the genus with two species of it (D-293), and the list then
    # holds no value that the coordinator could read. A field Final as not visible says so.
    row = scene.row_of(scene.answered.sequences[0])
    scene.make_final(row, waits_on_coordinators=False)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET final_kind = ? WHERE id = ?", (kind.value, row)
        )

    found = scene.world.service.list_person_answers(scene.coordinator, scene.wanda, None)

    assert {each.final_value for each in found} == {None, shown}


def test_the_answers_of_one_assignment_leave_out_the_others_of_the_person(
    scene: AssignScene,
) -> None:
    found = scene.world.service.list_person_answers(
        scene.coordinator, scene.iker, scene.fresh_assignment
    )

    assert found == []


def test_an_assignment_that_another_person_holds_is_refused(scene: AssignScene) -> None:
    with pytest.raises(ValueError, match="does not hold"):
        scene.world.service.list_person_answers(
            scene.coordinator, scene.wanda, scene.assignments["iker"]
        )


def test_an_answer_that_a_newer_one_replaced_or_that_does_not_count_is_not_read(
    scene: AssignScene,
) -> None:
    # Wanda answered two sequences. Three more answers of hers stand beside them: one that her
    # newer answer replaced, one that a coordinator discarded and one that does not count.
    held = scene.assignments["wanda"]
    field = scene.answered.fields[0]
    first, second, third = scene.answered.sequences
    scene.scene.seed_answer(scene.wanda, first, field, state="Superseded", assignment=held)
    discarded = scene.scene.seed_answer(scene.wanda, second, field, assignment=held)
    scene.scene.seed_discard(discarded)
    late = scene.scene.seed_answer(scene.wanda, third, field, assignment=held)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET counted = 0 WHERE id = ?", (late,))

    found = scene.world.service.list_person_answers(scene.coordinator, scene.wanda, None)
    summary = scene.world.service.get_answer_summary(scene.coordinator, held)

    assert (len(found), summary.answer_count) == (2, 2)


def test_an_answer_that_does_not_count_adds_nothing_to_the_leading_answer(
    scene: AssignScene,
) -> None:
    # On the third sequence Iker and Greta answered the tapir and Wanda the deer. Two answers of
    # the deer that arrived after their assignment closed do not count, so the tapir still leads.
    third = scene.answered.sequences[2]
    scene.answer(scene.wanda, third, 1)
    for person in (scene.zoe, scene.petra):
        late = scene.answer(person, third, 1, assignment=scene.assignments["wanda"])
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE answer SET counted = 0 WHERE id = ?", (late,))

    found = scene.world.service.list_person_answers(scene.coordinator, scene.wanda, None)

    (on_third,) = [each for each in found if str(each.sequence_field) == scene.row_of(third)]
    assert (on_third.answer_value, on_third.leading_answer, on_third.differs) == (
        "deer",
        "tapir",
        True,
    )


def test_a_tie_among_the_others_names_no_leading_answer(scene: AssignScene) -> None:
    # Iker answers the tapir and Greta the deer on the third sequence, so Wanda has no answer to
    # differ from.
    third = scene.answered.sequences[2]
    scene.answer(scene.wanda, third, 0)
    answer = scene.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ? AND o.sequence = ?",
        str(scene.greta),
        str(third),
    )[0][0]
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_values SET field_value = ? WHERE observation = ?",
            (str(scene.values[1]), answer),
        )

    found = scene.world.service.list_person_answers(scene.coordinator, scene.wanda, None)

    on_third = [each for each in found if str(each.sequence_field) == scene.row_of(third)]
    assert [(each.leading_answer, each.differs) for each in on_third] == [(None, False)]


# --- The notice of a silent assignment (UC-07 V6, V7)


def test_the_days_of_the_notice_decide_which_assignments_are_silent(scene: AssignScene) -> None:
    service = scene.world.service
    service.set_assignment_idle_days(scene.coordinator, 30)
    (record,) = scene.world.outbox.appended[-1]
    scene.world.arrive(record)

    long = service.list_silent_assignments(scene.coordinator)

    service.set_assignment_idle_days(scene.coordinator, 2)
    (record,) = scene.world.outbox.appended[-1]
    scene.world.arrive(record)
    short = service.list_silent_assignments(scene.coordinator)
    last = service.get_last_answer(scene.coordinator, scene.assignments["wanda"])

    assert (long, {each.assignment for each in short}, last.within_notice_days) == (
        [],
        {scene.fresh_assignment, scene.assignments["greta"], scene.assignments["wanda"]},
        False,
    )


def test_a_batch_shows_only_the_silent_assignments_that_it_holds(scene: AssignScene) -> None:
    # Greta last answered the answered batch 15 days ago, and Iker never answered the fresh batch
    # since its issue 20 days ago, so a silent assignment waits on each batch.
    service = scene.world.service

    answered = service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)
    fresh = service.get_batch_to_distribute(scene.coordinator, scene.fresh.batch)

    assert [each.assignment for each in answered.silent_assignments] == [scene.assignments["greta"]]
    assert [each.assignment for each in fresh.silent_assignments] == [scene.fresh_assignment]


def test_an_assignment_that_waits_for_its_arrival_is_not_silent(scene: AssignScene) -> None:
    zoe = scene.scene.people["zoe"]
    scene.world.service.take_batch(zoe, scene.answered.batch)
    waiting = AssignmentId(scene.scene.written()[-1].identifier)
    scene.age(waiting, issued_days_ago=60)

    silent = scene.world.service.list_silent_assignments(scene.coordinator)

    assert waiting not in {each.assignment for each in silent}


def test_an_assignment_being_worked_is_silent_when_its_person_stopped_answering(
    scene: AssignScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.BEING_WORKED.value, str(scene.assignments["greta"])),
        )

    silent = scene.world.service.list_silent_assignments(scene.coordinator)

    assert scene.assignments["greta"] in {each.assignment for each in silent}


def test_an_assignment_that_is_no_longer_open_is_not_silent(scene: AssignScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.COMPLETE.value, str(scene.assignments["greta"])),
        )

    silent = scene.world.service.list_silent_assignments(scene.coordinator)

    assert [each.assignment for each in silent] == [scene.fresh_assignment]


def test_a_person_who_never_answered_has_no_last_answer(scene: AssignScene) -> None:
    last = scene.world.service.get_last_answer(scene.coordinator, scene.fresh_assignment)

    assert (last.answered_at, last.within_notice_days) == (None, False)


# --- The list of batches to distribute (UC-07 main.1, V8, V9)


def _hand_back(scene: AssignScene, reason: HandBackReason, *, held: bool) -> None:
    now = to_column(scene.world.clock.now())
    closing = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO assignment_closing (id, closed_at, assignment) VALUES (?, ?, ?)",
            (closing, now, str(scene.assignments["wanda"])),
        )
        connection.execute(
            "INSERT INTO hand_back (id, reason, note, arrived_at) VALUES (?, ?, ?, ?)",
            (closing, reason.value, "the photos of a card show the wrong time", now),
        )
        connection.execute(
            "UPDATE annotation_batch SET held_off_offer = ? WHERE id = ?",
            (int(held), str(scene.answered.batch)),
        )


def test_a_batch_held_off_after_a_media_problem_names_who_handed_it_back(
    scene: AssignScene,
) -> None:
    _hand_back(scene, HandBackReason.A_PROBLEM_WITH_THE_MEDIA, held=True)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    assert shown.held_off == HeldOffBatch(
        person=scene.wanda, note="the photos of a card show the wrong time"
    )
    assert shown.was_handed_back


@pytest.mark.parametrize(
    ("reason", "held"),
    [
        (HandBackReason.NO_TIME, True),
        (HandBackReason.A_PROBLEM_WITH_THE_MEDIA, False),
    ],
    ids=["another reason", "a batch released since"],
)
def test_a_hand_back_that_holds_nothing_off_the_offer_shows_no_hold(
    scene: AssignScene, reason: HandBackReason, *, held: bool
) -> None:
    _hand_back(scene, reason, held=held)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    assert (shown.held_off, shown.was_handed_back) == (None, True)


def test_the_list_leaves_out_a_batch_with_nothing_left_to_answer_and_a_cancelled_one(
    scene: AssignScene,
) -> None:
    for row in scene.review_rows():
        scene.make_final(row, waits_on_coordinators=False)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(scene.fresh.batch),)
        )

    listed = scene.world.service.list_batches_to_distribute(scene.coordinator)

    assert [each.batch for each in listed] == [scene.answered.batch]


def test_a_review_batch_shows_its_fields_and_no_proposals_or_hold(scene: AssignScene) -> None:
    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.review.batch)

    assert (shown.kind, shown.held_off, shown.open_fields, shown.holders) == (
        BatchKind.REVIEW,
        None,
        frozenset(),
        frozenset(),
    )


def test_the_minutes_still_needed_are_the_answers_needed_at_the_organisations_median_time(
    scene: AssignScene,
) -> None:
    # Three answered sequences of 30, 40 and 50 seconds give a median of 40 seconds.
    for seconds in (30, 40, 50):
        scene.offers.timed(scene.zoe, count=1, seconds=seconds, proposals=False)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.review.batch)

    assert shown.expected_minutes == shown.answers_needed * dt.timedelta(seconds=40)
    assert shown.answers_needed == 2


def test_the_surveys_of_a_batch_are_those_of_its_sequences_and_its_own(scene: AssignScene) -> None:
    other = SurveyId(uuid.uuid4())
    first = scene.answered.sequences[0]
    scene.world.reads.facts[first] = replace(scene.world.reads.facts[first], survey=other)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    assert other in shown.surveys
    assert len(shown.surveys) == 2


def test_a_field_that_became_final_needs_no_more_answers(scene: AssignScene) -> None:
    scene.make_final(scene.row_of(scene.answered.sequences[0]), waits_on_coordinators=False)

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    assert (shown.answers_needed, len(shown.short_fields)) == (2, 2)


def test_a_field_answered_per_animal_counts_only_the_rows_that_are_not_final(
    scene: AssignScene,
) -> None:
    # A second animal gives the first sequence a second row, and the first row is Final although
    # it kept the need that it had before it became Final.
    first = scene.answered.sequences[0]
    scene.scene.finalise(first, scene.answered.fields[0])
    scene.world.give_field_of_a_sequence(first, scene.answered.fields[0])

    shown = scene.world.service.get_batch_to_distribute(scene.coordinator, scene.answered.batch)

    assert shown.answers_needed == 3


def test_a_review_batch_takes_experts_and_no_annotators(scene: AssignScene) -> None:
    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.review.batch})

    # An ordinary species takes three annotators or two experts; nobody holds the review batch.
    assert need.more_people_allowed == 2


def test_an_unknown_batch_is_an_unknown_identifier(scene: AssignScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_batch_to_distribute(scene.coordinator, BatchId(uuid.uuid4()))


def test_a_batch_is_marked_when_everyone_who_holds_it_answered_all_they_can(
    scene: AssignScene,
) -> None:
    service = scene.world.service
    first = service.list_batches_with_open_fields(scene.coordinator)
    # Wanda's assignment completes without her answering the third sequence, as a person's does
    # when she hands in all she can; her assignment no longer holds the batch.
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.COMPLETE.value, str(scene.assignments["wanda"])),
        )
    scene.answer(scene.wanda, scene.answered.sequences[2], 0)
    second = service.list_batches_with_open_fields(scene.coordinator)

    assert (first, [each.people for each in second]) == (
        [],
        [frozenset({scene.wanda, scene.iker, scene.greta})],
    )


def test_a_batch_that_nobody_holds_is_not_marked(scene: AssignScene) -> None:
    empty = scene.scene.annotation_batch(sequences=1)
    scene.world.give_field_of_a_sequence(empty.sequences[0], empty.fields[0])

    assert scene.world.service.list_batches_with_open_fields(scene.coordinator) == []


def test_an_open_field_that_needs_no_more_answers_is_not_marked(scene: AssignScene) -> None:
    scene.answer(scene.wanda, scene.answered.sequences[2], 0)
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE field_of_a_sequence SET answers_still_needed = 0")

    assert scene.world.service.list_batches_with_open_fields(scene.coordinator) == []


def test_a_review_batch_that_its_experts_answered_is_not_marked(scene: AssignScene) -> None:
    scene.expert_answers_the_review(scene.petra)

    assert scene.world.service.list_batches_with_open_fields(scene.coordinator) == []


def test_a_batch_whose_fields_are_all_final_is_not_marked(scene: AssignScene) -> None:
    scene.answer(scene.wanda, scene.answered.sequences[2], 0)
    for sequence in scene.answered.sequences:
        scene.make_final(scene.row_of(sequence), waits_on_coordinators=False)

    assert scene.world.service.list_batches_with_open_fields(scene.coordinator) == []


# --- What each batch still needs (UC-07 main.2, V3.1)


def test_a_batch_that_is_no_longer_open_needs_nobody(scene: AssignScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(scene.fresh.batch),)
        )

    needs = scene.world.service.list_batch_needs(scene.coordinator, {scene.fresh.batch})

    assert needs == []


def test_a_batch_with_more_people_than_its_rule_allows_has_no_place_left(
    scene: AssignScene,
) -> None:
    for name in ("wanda", "greta", "zoe"):
        scene.offers.take(scene.scene.people[name], scene.fresh)

    (need,) = scene.world.service.list_batch_needs(scene.coordinator, {scene.fresh.batch})

    # Four people hold it and the rule takes three for an ordinary species.
    assert need.more_people_allowed == 0


def test_the_field_needs_of_an_annotation_batch_are_refused(scene: AssignScene) -> None:
    with pytest.raises(ValueError, match="no review batch"):
        scene.world.service.list_batch_field_needs(scene.coordinator, scene.answered.batch)


def test_the_field_needs_of_a_batch_with_a_field_left_name_each_field(scene: AssignScene) -> None:
    first, _ = scene.review_rows()
    scene.make_final(first, waits_on_coordinators=False)

    needs = scene.world.service.list_batch_field_needs(scene.coordinator, scene.review.batch)

    assert {str(each.sequence_field): each.agreeing_answers_needed for each in needs} == {
        first: 0,
        scene.review_rows()[1]: 1,
    }


def test_a_naming_that_gives_a_review_batch_no_final_field_warns_of_nothing(
    scene: AssignScene,
) -> None:
    warnings = scene.world.service.list_finality_warnings(
        scene.coordinator, scene.naming(scene.review, scene.petra)
    )

    assert warnings == []


def test_a_finality_warning_names_a_person_who_does_not_exist(scene: AssignScene) -> None:
    ghost = PersonId(uuid.uuid4())

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_finality_warnings(
            scene.coordinator, scene.naming(scene.review, ghost)
        )


# --- The batches that cannot be assigned (UC-07 E4, E5)


def test_a_batch_that_a_coordinator_is_changing_names_her_and_the_time(scene: AssignScene) -> None:
    scene.scene.lock_level(scene.fresh)
    (holder, scope) = scene.world.rows("SELECT holder, scope FROM partition_lock")[0]

    (excluded,) = scene.world.service.list_excluded_batches(
        scene.coordinator, {scene.fresh.batch, scene.answered.batch}
    )

    assert (excluded.reason, str(excluded.changed_by), excluded.since) == (
        ExclusionReason.BATCH_BEING_CHANGED,
        holder,
        scene.world.clock.now(),
    )
    assert scope


def test_a_review_batch_whose_fields_are_final_holds_nothing_to_review(scene: AssignScene) -> None:
    for row in scene.review_rows():
        scene.make_final(row, waits_on_coordinators=False)

    (excluded,) = scene.world.service.list_excluded_batches(
        scene.coordinator, {scene.review.batch, scene.answered.batch}
    )

    assert (excluded.batch, excluded.reason) == (
        scene.review.batch,
        ExclusionReason.NOTHING_LEFT_TO_REVIEW,
    )


def test_a_cancelled_batch_is_excluded_as_cancelled_even_when_a_lock_covers_it(
    scene: AssignScene,
) -> None:
    scene.scene.lock_level(scene.fresh)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(scene.fresh.batch),)
        )

    (excluded,) = scene.world.service.list_excluded_batches(scene.coordinator, {scene.fresh.batch})

    assert excluded.reason is ExclusionReason.BATCH_CANCELLED


def test_an_annotation_batch_with_every_field_final_is_not_excluded(scene: AssignScene) -> None:
    for sequence in scene.answered.sequences:
        scene.make_final(scene.row_of(sequence), waits_on_coordinators=False)

    assert (
        scene.world.service.list_excluded_batches(scene.coordinator, {scene.answered.batch}) == []
    )


def test_a_batch_that_nobody_changes_is_not_excluded(scene: AssignScene) -> None:
    assert (
        scene.world.service.list_excluded_batches(scene.coordinator, {scene.answered.batch}) == []
    )


# --- The people whom the rules refuse (UC-07 E2, E3, E6, E7)


def _refusals(
    scene: AssignScene, batch: BatchId, *people: PersonId, replaced: bool = False
) -> dict[PersonId, tuple[RefusalReason, ObservationFieldId | None]]:
    offer = next(
        each for each in (scene.answered, scene.fresh, scene.review) if each.batch == batch
    )
    refused = scene.world.service.list_refused_people(
        scene.coordinator,
        {scene.naming(offer, *people)},
        scene.fresh_assignment if replaced else None,
    )
    return {each.person: (each.reason, each.restricted_field) for each in refused}


def test_a_person_who_may_not_see_a_restricted_field_is_refused_with_that_field(
    scene: AssignScene,
) -> None:
    restricted = scene.scene.annotation_batch(readers=FieldReaders.COORDINATORS_ONLY)
    zoe = scene.scene.people["zoe"]

    refused = scene.world.service.list_refused_people(
        scene.coordinator, {scene.naming(restricted, zoe)}, None
    )

    assert [(each.person, each.reason, each.restricted_field) for each in refused] == [
        (zoe, RefusalReason.FIELD_NOT_VISIBLE, restricted.fields[0])
    ]


def test_an_expert_is_refused_a_review_batch_of_a_field_kept_to_the_coordinators(
    scene: AssignScene,
) -> None:
    kept = scene.offers.review(readers=FieldReaders.COORDINATORS_ONLY)

    refused = scene.world.service.list_refused_people(
        scene.coordinator, {scene.naming(kept, scene.petra)}, None
    )

    assert [(each.person, each.reason, each.restricted_field) for each in refused] == [
        (scene.petra, RefusalReason.FIELD_NOT_VISIBLE, kept.fields[0])
    ]


def test_a_person_with_a_counted_answer_on_every_open_field_has_nothing_left_to_answer(
    scene: AssignScene,
) -> None:
    zoe = scene.scene.people["zoe"]
    for sequence in scene.answered.sequences:
        scene.answer(zoe, sequence, 0, assignment=scene.assignments["wanda"])

    refused = _refusals(scene, scene.answered.batch, zoe)

    assert refused == {zoe: (RefusalReason.NOTHING_LEFT_TO_ANSWER, None)}


def test_the_people_named_after_the_last_place_are_refused_for_the_rule(scene: AssignScene) -> None:
    scene.world.limits.allowed[scene.fresh.batch] = 2
    names = sorted((scene.scene.people["zoe"], scene.scene.people["greta"]), key=str)

    refused = _refusals(scene, scene.fresh.batch, *names)

    # Iker holds the batch, the first person named takes the second place, the next has none.
    assert refused == {names[1]: (RefusalReason.RULE_NEEDS_NO_MORE_PEOPLE, None)}


def test_the_replaced_person_gives_her_place_to_the_replacement(scene: AssignScene) -> None:
    scene.world.limits.allowed[scene.fresh.batch] = 1
    zoe = scene.scene.people["zoe"]

    kept = _refusals(scene, scene.fresh.batch, zoe)
    freed = _refusals(scene, scene.fresh.batch, zoe, replaced=True)

    assert (kept, freed) == ({zoe: (RefusalReason.RULE_NEEDS_NO_MORE_PEOPLE, None)}, {})


def test_a_naming_that_nothing_refuses_leaves_the_list_empty(scene: AssignScene) -> None:
    assert _refusals(scene, scene.answered.batch, scene.scene.people["zoe"]) == {}


# --- The room of the computers (UC-07 main.3, E8, D-593)


@pytest.mark.parametrize(
    ("spare", "warned"),
    [(MEDIA_BYTES, False), (MEDIA_BYTES - 1, True)],
    ids=["exactly the room needed", "a byte short"],
)
def test_a_computer_is_warned_only_when_its_room_above_the_floor_is_less_than_the_media(
    scene: AssignScene, spare: int, *, warned: bool
) -> None:
    scene.world.people.keys[KEY] = scene.iker
    scene.world.store.free = ROOM_FLOOR_BYTES + spare

    found = scene.world.service.list_room_warnings(
        scene.coordinator, {scene.naming(scene.fresh, scene.iker)}
    )

    assert bool(found) is warned


def test_a_disk_below_the_floor_has_no_room_at_all(scene: AssignScene) -> None:
    scene.world.people.keys[KEY] = scene.iker
    scene.world.store.free = ROOM_FLOOR_BYTES // 2

    (found,) = scene.world.service.list_room_warnings(
        scene.coordinator, {scene.naming(scene.fresh, scene.iker)}
    )

    assert (found.free_room, found.room_above_floor) == (ROOM_FLOOR_BYTES // 2, 0)


def test_a_computer_whose_person_is_not_known_gives_no_warning(scene: AssignScene) -> None:
    scene.world.store.free = 0

    found = scene.world.service.list_room_warnings(
        scene.coordinator, {scene.naming(scene.fresh, scene.iker)}
    )

    assert found == []


# --- The assignments issued and the people who may take the batches (UC-07 main.2, main.4)


def test_the_assignments_issued_leave_out_those_that_work_began_or_that_wait(
    scene: AssignScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.BEING_WORKED.value, str(scene.assignments["wanda"])),
        )
    scene.world.service.take_batch(scene.scene.people["zoe"], scene.answered.batch)
    waiting = scene.scene.written()[-1].identifier

    issued = scene.world.service.list_issued_assignments(scene.coordinator, {scene.answered.batch})

    assert {each.assignment for each in issued} == {
        scene.assignments["iker"],
        scene.assignments["greta"],
    }
    assert waiting not in {each.assignment for each in issued}


def test_a_review_batch_takes_experts_and_specialists(scene: AssignScene) -> None:
    specialist = scene.scene.person("specialist", Role.SPECIALIST)
    ends = scene.world.clock.now().date() + 30 * DAY
    scene.world.people.access_ends[specialist] = ends
    scene.world.people.time_limits[specialist] = 3 * DAY

    people = scene.world.service.list_assignable_people(scene.coordinator, {scene.review.batch})

    found = {each.person: each for each in people}
    assert set(found) == {scene.petra, specialist}
    assert (found[specialist].access_end, found[specialist].time_limit) == (ends, 3 * DAY)
    assert found[scene.petra].access_end is None


def test_batches_of_both_kinds_need_a_person_who_may_take_each(scene: AssignScene) -> None:
    both = scene.scene.person("both", Role.ANNOTATOR, Role.EXPERT)

    people = scene.world.service.list_assignable_people(
        scene.coordinator, {scene.answered.batch, scene.review.batch}
    )

    assert [each.person for each in people] == [both]


def test_batches_of_both_kinds_list_nobody_when_no_one_holds_both_roles(
    scene: AssignScene,
) -> None:
    # Annotators and an expert are active, so the error of X1 stays out, but no person holds a role
    # of each kind, so the list names nobody.
    people = scene.world.service.list_assignable_people(
        scene.coordinator, {scene.answered.batch, scene.review.batch}
    )

    assert people == []


def test_batches_of_both_kinds_list_nobody_when_only_annotators_are_active(
    scene: AssignScene,
) -> None:
    # No expert or specialist is active, but the annotators may take the annotation batch, so X1
    # of the contract holds back its error and the list names nobody.
    scene.world.people.give(scene.petra, Role.EXPERT, status=PersonStatus.INACTIVE)

    people = scene.world.service.list_assignable_people(
        scene.coordinator, {scene.answered.batch, scene.review.batch}
    )

    assert people == []


def test_batches_of_both_kinds_list_nobody_when_only_an_expert_is_active(
    scene: AssignScene,
) -> None:
    # No annotator is active, but the expert may take the review batch, so X1 holds back its error.
    for name in ("wanda", "iker", "greta", "zoe"):
        person = scene.scene.people[name]
        scene.world.people.give(person, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    people = scene.world.service.list_assignable_people(
        scene.coordinator, {scene.answered.batch, scene.review.batch}
    )

    assert people == []


def test_nobody_active_with_a_role_that_the_batches_take_raises_nobody_can_take(
    scene: AssignScene,
) -> None:
    scene.world.people.give(scene.petra, Role.EXPERT, status=PersonStatus.INACTIVE)

    with pytest.raises(errors.NobodyCanTakeBatches):
        scene.world.service.list_assignable_people(scene.coordinator, {scene.review.batch})


def test_a_person_who_was_never_given_load_shows_none(scene: AssignScene) -> None:
    people = scene.world.service.list_assignable_people(scene.coordinator, {scene.answered.batch})

    found = {each.person: each.open_load for each in people}

    assert found[scene.scene.people["zoe"]] == 0
    assert scene.scene.people["nora"] not in found
