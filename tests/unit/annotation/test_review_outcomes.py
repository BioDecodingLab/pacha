"""What the review queries show an expert after her answer: the outcome and the answered field.

The tests read the vote's standing, the answers still needed, the queue, the earlier answers, the
proposals and the conversation that her answer opens, over the review batch of tests/support/
review_queries.py (UC-16 main.4, E6, D-235). The file is the module's own SQLite file, opened by
the test.
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.rule import Rule, points_of
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.dtos import MediaReference
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    MediaId,
    ModelId,
)
from tests.support.annotation import PartitionWorld
from tests.support.review_queries import FIRST_ENTRY, ReviewQueue
from tests.support.review_votes import ReviewVotes

_RULE = Rule.of(DEFAULT_RULE)


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> object:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world)


# The outcome after her answer.


def _answered_and_waiting(queue: ReviewQueue) -> FieldOfASequenceId:
    # Her answer lets the rule derive the entries that the answers give. No answer gives this
    # reason, so its entry stays.
    row = queue.scene.fields[1]
    queue.queue(row, ReviewReason.DOUBTED_IN_AN_ANALYSIS)
    queue.answer(row=row)
    return row


def test_the_outcome_names_the_vote_the_lead_asked_and_the_answers_still_needed(
    queue: ReviewQueue,
) -> None:
    row = _answered_and_waiting(queue)

    outcome = queue.world.service.get_field_outcome(queue.scene.expert, row)

    assert outcome.field == row
    assert outcome.state is FieldState.OPEN
    assert [
        (each.value, each.points, each.agreeing_people) for each in outcome.standing.options
    ] == [(str(queue.scene.values[0]), points_of(0.97), 2)]
    assert outcome.standing.retirement_threshold == _RULE.target
    assert outcome.standing.agreeing_people == 2
    assert [(each.experts_or_specialists, each.annotators) for each in outcome.answers_needed] == [
        (0, 1),
        (1, 0),
    ]
    assert (outcome.in_review_queue, outcome.waits_for_another_expert) == (True, False)
    assert outcome.was_final_when_answered is False


def test_the_outcome_says_a_field_left_the_queue_once_no_entry_of_it_waits(
    queue: ReviewQueue,
) -> None:
    row = _answered_and_waiting(queue)
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?", (str(row),)
        )

    outcome = queue.world.service.get_field_outcome(queue.scene.expert, row)

    assert outcome.in_review_queue is False


def test_the_outcome_gives_her_answer_with_her_points_and_name(queue: ReviewQueue) -> None:
    queue.world.people.names[queue.scene.expert] = "Greta"
    queue.answer()

    answer = queue.world.service.get_field_outcome(queue.scene.expert, queue.scene.field).answer

    assert (answer.author, answer.author_role, answer.kind) == (
        "Greta",
        Role.EXPERT,
        AnswerKind.VALUE,
    )
    assert (answer.counted_as_vote, answer.points) == (True, points_of(0.97))
    assert answer.value == str(queue.scene.values[0])


def test_the_outcome_of_a_field_she_did_not_answer_names_nothing(queue: ReviewQueue) -> None:
    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_field_outcome(queue.scene.expert, queue.scene.field)


def test_the_outcome_of_a_field_that_does_not_exist_names_nothing(queue: ReviewQueue) -> None:
    with pytest.raises(UnknownIdentifierError):
        queue.world.service.get_field_outcome(queue.scene.expert, FieldOfASequenceId(uuid.uuid4()))


def test_after_she_answers_the_earlier_answers_the_proposals_and_the_conversation_show(
    queue: ReviewQueue,
) -> None:
    annotator = queue.other_answer()
    queue.world.people.names[annotator] = "Oskar"
    model = ModelId(uuid.uuid4())
    queue.propose(model, 0.54)
    queue.write_message(annotator, "the tail looks long")
    queue.write_message(annotator, "for Nadia only", addressed_to=queue.flagger)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.author for each in shown.earlier_answers] == ["Oskar"]
    assert [
        (each.model, each.probability, each.detection_threshold, each.untested)
        for each in shown.proposals
    ] == [(model, 0.54, 0.2, False)]
    assert [
        (each.text, each.text_erased, each.waiting_to_be_sent) for each in shown.conversation
    ] == [("the tail looks long", False, False)]
    assert shown.sequences_left == tuple(queue.scene.offer.sequences[1:])
    assert shown.outcome.field == queue.scene.field


@pytest.mark.parametrize(
    ("beside", "left"),
    [(Role.EXPERT, slice(2, None)), (Role.SPECIALIST, slice(1, None))],
    ids=["another expert is active", "she is the only expert"],
)
def test_the_sequences_left_hold_a_field_that_she_showed_only_while_no_other_expert_is_active(
    queue: ReviewQueue, beside: Role, left: slice
) -> None:
    scene = queue.scene
    scene.another_expert(beside)
    queue.world.service.open_field_answers(scene.expert, {scene.fields[1]})
    queue.answer()

    shown = queue.world.service.get_answered_field(scene.expert, scene.field)

    assert shown.sequences_left == tuple(scene.offer.sequences[left])


def test_her_record_of_a_review_batch_counts_the_sequences_whose_doubt_waits_for_her(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.answer()

    summary = queue.world.service.get_assignment(scene.expert, scene.assignment)

    assert summary.sequences_left == len(scene.offer.sequences) - 1


def test_the_sequences_left_leave_out_the_answered_sequence_though_another_row_of_it_waits(
    queue: ReviewQueue,
) -> None:
    # A second animal of the same sequence still waits for her, yet the screen lists the
    # sequences left after this one (UC-16 main.4).
    scene = queue.scene
    queue.queue(scene.add_animal(), ReviewReason.ANSWERS_DISAGREE)
    queue.answer()

    shown = queue.world.service.get_answered_field(scene.expert, scene.field)

    assert shown.sequences_left == tuple(scene.offer.sequences[1:])


def test_the_earlier_answers_leave_out_one_that_a_coordinator_discarded(
    queue: ReviewQueue,
) -> None:
    annotator = queue.other_answer()
    queue.discard_answers_of(annotator)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert shown.earlier_answers == ()


def test_an_earlier_answer_without_a_flag_shows_its_comment_and_its_points_and_no_doubt(
    queue: ReviewQueue,
) -> None:
    annotator = queue.scene.scene.person("annotator", Role.ANNOTATOR)
    ReviewVotes(queue).cast(
        annotator, queue.scene.values[1], role=Role.ANNOTATOR, comment="the tail looks long"
    )
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    (earlier,) = shown.earlier_answers
    assert (earlier.comment, earlier.counted_as_vote, earlier.points) == (
        "the tail looks long",
        True,
        _RULE.annotator,
    )
    assert earlier.doubt is None


def test_an_earlier_answer_under_a_doubt_shows_the_words_of_the_doubt(queue: ReviewQueue) -> None:
    ReviewVotes(queue).flag(queue.flagger, "tigrillo or margay")
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    (earlier,) = shown.earlier_answers
    assert earlier.flagged is True
    assert earlier.doubt is not None
    assert earlier.doubt.text == "tigrillo or margay"


def test_an_earlier_answer_that_flags_a_genus_keeps_the_words_of_its_own_doubt(
    queue: ReviewQueue,
) -> None:
    votes = ReviewVotes(queue)
    votes.cast(
        queue.flagger,
        votes.add_genus(),
        role=Role.ANNOTATOR,
        flagged=True,
        doubt="the head is hidden",
    )
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    # PACHA adds its ready doubt only to a coarser answer that flags nothing (UC-02 V3).
    (earlier,) = shown.earlier_answers
    assert earlier.doubt is not None
    assert earlier.doubt.text == "the head is hidden"


def test_an_earlier_answer_flagged_with_no_words_shows_a_doubt_with_no_text(
    queue: ReviewQueue,
) -> None:
    ReviewVotes(queue).cast(
        queue.flagger,
        None,
        role=Role.ANNOTATOR,
        kind=AnswerKind.UNKNOWN,
        flagged=True,
    )
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    (earlier,) = shown.earlier_answers
    assert earlier.doubt is not None
    assert earlier.doubt.text is None


def test_a_message_addressed_to_her_is_read_by_her_and_marked(queue: ReviewQueue) -> None:
    annotator = queue.other_answer()
    queue.write_message(annotator, "for Greta", addressed_to=queue.scene.expert)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [(each.text, each.addressed_to_me) for each in shown.conversation] == [
        ("for Greta", True)
    ]


def test_an_erased_message_shows_its_author_and_role_and_none_of_its_words(
    queue: ReviewQueue,
) -> None:
    # The seeded row keeps its words, so the test sees that the view itself holds them back: a
    # phone number that a coordinator erased must never reach the screen (D-957, UC-45 V7.2).
    expert = queue.scene.scene.person("Ilse", Role.EXPERT)
    queue.world.people.names[expert] = "Ilse"
    written = queue.write_message(expert, "call 0991234567", role=Role.EXPERT, erased=True)
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    (message,) = shown.conversation
    assert (message.message, message.written_at) == (written, FIRST_ENTRY)
    assert (message.author, message.author_role) == ("Ilse", Role.EXPERT)
    assert (message.text, message.text_erased) == (None, True)


def test_a_message_that_points_to_a_moment_of_a_clip_shows_the_medium_and_the_moment(
    queue: ReviewQueue,
) -> None:
    annotator = queue.other_answer()
    clip = MediaId(uuid.uuid4())
    queue.write_message(
        annotator, "see the tail", points_to=clip, instant=dt.timedelta(seconds=3.5)
    )
    queue.write_message(annotator, "no clip")
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    # The two messages share one instant, so the test finds each by its words.
    by_words = {each.text: each for each in shown.conversation}
    assert by_words["see the tail"].reference == MediaReference(
        medium=clip, instant=dt.timedelta(seconds=3.5)
    )
    assert by_words["no clip"].reference is None


def test_a_message_that_arrived_refused_stays_out_of_the_conversation(queue: ReviewQueue) -> None:
    annotator = queue.other_answer()
    queue.write_message(annotator, "refused words", counted=False)
    queue.write_message(annotator, "counted words")
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.text for each in shown.conversation] == ["counted words"]


def test_the_conversation_comes_oldest_first(queue: ReviewQueue) -> None:
    annotator = queue.other_answer()
    queue.write_message(annotator, "the later words")
    queue.write_message(annotator, "the earlier words")
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE message SET written_at = ? WHERE text = ?",
            ("2030-01-07T10:30:00.000000+00:00", "the later words"),
        )
    queue.answer()

    shown = queue.world.service.get_answered_field(queue.scene.expert, queue.scene.field)

    assert [each.text for each in shown.conversation] == ["the earlier words", "the later words"]
