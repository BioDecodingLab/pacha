"""Tests of the cancellation of one assignment and of the discard of its answers (UC-07 V2, V5).

The contract tests of cancel_assignment and discard_assignment_answers check their
postconditions; these tests check the rules beyond them: what each command writes, which answers
a discard names, which closing counts when two meet, and what a refusal leaves behind (D-370,
D-967, CE-7).
"""

import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import AssignmentState
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene
from tests.support.batch_acts import REASON
from tests.support.closings import ClosingScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AssignmentActScene]:
    """An annotator who answered both fields of her batch and is still working it."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield AssignmentActScene.open(world)


@pytest.fixture
def complete(tmp_path: Path) -> Iterator[AssignmentActScene]:
    """An annotator who answered both fields of her batch and ended it."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield AssignmentActScene.open(world, complete=True)


@pytest.fixture
def review(tmp_path: Path) -> Iterator[ClosingScene]:
    """A specialist named on a review batch that holds a doubtful field in each of two sequences."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield ClosingScene.open(world)


def _named_answers(discard: Record) -> list[str]:
    """Read the answers that a Discard names, in the order of their identifiers."""
    named = discard.body["answers"]
    assert isinstance(named, list)
    return sorted(str(answer) for answer in named)


def _types(scene: AssignmentActScene) -> list[str]:
    return [record.type for act in scene.world.outbox.appended[-1:] for record in act]


def test_a_cancellation_that_keeps_every_answer_writes_no_discard(
    scene: AssignmentActScene,
) -> None:
    scene.cancel()
    assert _types(scene) == ["Cancellation"]

    scene.act.land()

    assert scene.state() is AssignmentState.CANCELLED
    assert scene.counted() == {scene.listed: True, scene.number: True}
    assert scene.world.rows("SELECT id FROM discard") == []


def test_the_media_leave_the_computer_once_the_cancellation_arrives(
    scene: AssignmentActScene,
) -> None:
    # Media asks Annotation's view whether the assignment still works, and removes the batch's
    # media from the person's computer when it does not (UC-07 V2.2, D-457).
    view = AssignmentView(OwnerFile.of(scene.world.folder, Module.ANNOTATION))
    batch = scene.act.offer.batch
    assert view.is_open(scene.holder, batch)

    scene.cancel()
    assert view.is_open(scene.holder, batch)
    scene.act.land()

    assert not view.is_open(scene.holder, batch)


def test_the_assignment_stays_open_until_the_cancellation_arrives(
    scene: AssignmentActScene,
) -> None:
    scene.cancel(scene.listed)
    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.counted() == {scene.listed: True, scene.number: True}


def test_a_cancellation_discards_only_the_answers_on_the_fields_she_names(
    scene: AssignmentActScene,
) -> None:
    scene.cancel(scene.listed)
    assert sorted(_types(scene)) == ["Cancellation", "Discard"]

    scene.act.land()

    assert scene.state() is AssignmentState.CANCELLED
    assert scene.counted() == {scene.listed: False, scene.number: True}
    [discard] = (r for r in scene.world.outbox.appended[-1] if r.type == "Discard")
    assert discard.body["batch"] == str(scene.act.offer.batch)
    # The discarded answer stays in the history with her reason (CE-7).
    assert scene.world.rows("SELECT not_counted_reason FROM answer WHERE counted = 0") == [
        ("discarded by a coordinator",)
    ]
    assert len(scene.answers_on(scene.listed)) == 1


def test_a_cancellation_that_names_both_fields_discards_every_answer(
    scene: AssignmentActScene,
) -> None:
    scene.cancel(scene.listed, scene.number)
    scene.act.land()
    assert scene.counted() == {scene.listed: False, scene.number: False}


def test_a_discard_of_a_complete_assignment_leaves_it_complete_and_keeps_the_other_fields(
    complete: AssignmentActScene,
) -> None:
    complete.discard(complete.number)
    assert _types(complete) == ["Discard"]
    [discard] = complete.world.outbox.appended[-1]
    assert discard.body["batch"] == str(complete.act.offer.batch)

    complete.act.land()

    assert complete.state() is AssignmentState.COMPLETE
    assert complete.counted() == {complete.listed: True, complete.number: False}
    assert complete.world.rows("SELECT id FROM assignment_closing") == []


def test_a_discard_of_every_field_stops_every_answer_of_a_complete_assignment(
    complete: AssignmentActScene,
) -> None:
    complete.discard(complete.listed, complete.number)
    complete.act.land()
    assert complete.counted() == {complete.listed: False, complete.number: False}


def test_a_discard_that_keeps_every_field_writes_nothing(complete: AssignmentActScene) -> None:
    before = len(complete.world.outbox.appended)
    complete.discard()
    assert len(complete.world.outbox.appended) == before


def test_a_discard_names_only_the_answers_of_its_own_assignment(
    scene: AssignmentActScene,
) -> None:
    other = scene.second_annotator()
    scene.cancel(scene.listed)
    scene.act.land()
    assert scene.counted()[scene.listed] is False
    assert other.counted() == {scene.listed: True, scene.number: True}


def test_a_second_discard_names_no_answer_that_the_first_took(
    complete: AssignmentActScene,
) -> None:
    complete.discard(complete.listed)
    complete.act.land()

    complete.discard(complete.listed, complete.number)

    [discard] = complete.world.outbox.appended[-1]
    assert discard.body["answers"] == complete.answers_on(complete.number)


class _InOrder(set[ObservationFieldId]):
    """A set of fields that iterates in the order given, so a test says which is read first."""

    def __init__(self, ordered: Sequence[ObservationFieldId]) -> None:
        super().__init__(ordered)
        self._ordered = tuple(ordered)

    def __iter__(self) -> Iterator[ObservationFieldId]:
        return iter(self._ordered)


@pytest.mark.parametrize("command", ["cancel", "discard"])
@pytest.mark.parametrize("shape", ["unasked", "asked then unasked", "unasked then asked"])
def test_a_field_that_the_batch_does_not_ask_is_refused_and_writes_nothing(
    command: str, shape: str, tmp_path: Path
) -> None:
    # P3 asks that every field named be asked, so one unasked field refuses the set, whether the
    # command reads it first, last or alone.
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AssignmentActScene.open(world, complete=command == "discard")
        unasked = ObservationFieldId(uuid.uuid4())
        named = {
            "unasked": [unasked],
            "asked then unasked": [scene.listed, unasked],
            "unasked then asked": [unasked, scene.listed],
        }[shape]
        act = (
            world.service.cancel_assignment
            if command == "cancel"
            else world.service.discard_assignment_answers
        )
        written = len(world.outbox.appended)

        with pytest.raises(InvalidInputError):
            act(scene.coordinator, scene.assignment, REASON, _InOrder(named))

        assert len(world.outbox.appended) == written


def test_the_cancellation_of_a_complete_assignment_is_refused_and_writes_nothing(
    complete: AssignmentActScene,
) -> None:
    written = len(complete.world.outbox.appended)
    with pytest.raises(ValueError, match="only an open one"):
        complete.cancel(complete.listed)
    assert len(complete.world.outbox.appended) == written


def test_the_cancellation_of_an_assignment_that_closed_is_refused(
    scene: AssignmentActScene,
) -> None:
    scene.cancel()
    scene.act.land()
    written = len(scene.world.outbox.appended)
    with pytest.raises(ValueError, match="Cancelled"):
        scene.cancel(scene.listed)
    assert len(scene.world.outbox.appended) == written


def test_the_cancellation_of_an_assignment_whose_batch_is_cancelled_is_refused(
    scene: AssignmentActScene,
) -> None:
    # A take that arrived after the batch's cancellation leaves its assignment Issued, so the
    # world sets the batch's state that the cancellation's arrival would leave.
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Cancelled'")
    written = len(scene.world.outbox.appended)
    with pytest.raises(ValueError, match="batch is cancelled"):
        scene.cancel(scene.listed)
    assert len(scene.world.outbox.appended) == written


def test_the_discard_of_an_assignment_still_working_is_refused_and_writes_nothing(
    scene: AssignmentActScene,
) -> None:
    written = len(scene.world.outbox.appended)
    with pytest.raises(ValueError, match="Complete"):
        scene.discard(scene.listed)
    assert len(scene.world.outbox.appended) == written


@pytest.mark.parametrize("closing", ["hand_back", "cancel"])
def test_the_discard_of_an_assignment_that_closed_is_refused_and_writes_nothing(
    closing: str, scene: AssignmentActScene
) -> None:
    getattr(scene, closing)()
    scene.act.land()
    written = len(scene.world.outbox.appended)

    with pytest.raises(ValueError, match="Complete"):
        scene.discard(scene.listed)

    assert len(scene.world.outbox.appended) == written


@pytest.mark.parametrize("command", ["cancel", "discard"])
def test_naming_a_field_with_no_counting_answer_still_writes_the_discard(
    command: str, tmp_path: Path
) -> None:
    # Q5 of cancel_assignment and Q1 of discard_assignment_answers hold whenever she names a field,
    # so the discard exists even when its person has no answer left to name there (UC-07 V2.1).
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AssignmentActScene.open(world, complete=command == "discard")
        with world.own.transaction() as connection:
            connection.execute("UPDATE answer SET counted = 0")

        getattr(scene, command)(scene.listed)

        [discard] = (r for r in world.outbox.appended[-1] if r.type == "Discard")
        assert discard.body["answers"] == []


def test_a_cancellation_that_the_arrival_check_refused_closes_nothing(
    scene: AssignmentActScene,
) -> None:
    records = scene.elsewhere(lambda: scene.cancel(scene.listed))
    scene.world.arrive(*records, verdict=Verdict.NOT_COUNTED)
    assert scene.state() is AssignmentState.BEING_WORKED
    assert scene.world.rows("SELECT id FROM cancellation") == []


def test_a_cancellation_that_arrives_after_a_hand_back_does_not_close_the_assignment(
    scene: AssignmentActScene,
) -> None:
    cancellation = scene.elsewhere(scene.cancel)
    scene.hand_back()
    scene.act.land()
    scene.world.arrive(*cancellation)

    assert scene.state() is AssignmentState.HANDED_BACK
    assert scene.world.rows("SELECT id FROM cancellation") == []
    assert len(scene.world.rows("SELECT id FROM assignment_closing")) == 1


def test_a_hand_back_that_arrives_after_a_cancellation_does_not_close_the_assignment(
    scene: AssignmentActScene,
) -> None:
    hand_back = scene.elsewhere(scene.hand_back)
    scene.cancel()
    scene.act.land()
    scene.world.arrive(*hand_back)

    assert scene.state() is AssignmentState.CANCELLED
    assert scene.world.rows("SELECT id FROM hand_back") == []
    assert len(scene.world.rows("SELECT id FROM assignment_closing")) == 1


def test_a_discard_stands_when_the_cancellation_that_came_with_it_loses(
    scene: AssignmentActScene,
) -> None:
    # The coordinator named the answers on her screen, and the hand-back that won keeps answers,
    # so her discard still names them (D-967).
    records = scene.elsewhere(lambda: scene.cancel(scene.listed))
    scene.hand_back()
    scene.act.land()
    scene.world.arrive_in_one_file(*records)
    assert scene.counted() == {scene.listed: False, scene.number: True}


def test_the_earlier_stamp_closes_the_assignment_whichever_record_this_computer_receives_first(
    scene: AssignmentActScene,
) -> None:
    cancellation = scene.elsewhere(scene.cancel)
    hand_back = scene.elsewhere(scene.hand_back)

    scene.receive([*cancellation, *hand_back], [1, 0])

    assert scene.state() is AssignmentState.CANCELLED
    assert scene.world.rows("SELECT id FROM hand_back") == []
    assert scene.world.rows("SELECT id FROM cancellation") == [(str(cancellation[0].identifier),)]


@pytest.mark.parametrize("command", ["cancel", "discard"])
def test_a_discard_names_her_answers_on_a_field_in_every_sequence(
    command: str, tmp_path: Path
) -> None:
    # UC-07 V5.1 discards a field across every sequence of the assignment, not in one of them.
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AssignmentActScene.open(world, sequences=2, complete=command == "discard")
        both = scene.answers_on(scene.listed)
        assert len(both) == 2

        getattr(scene, command)(scene.listed)

        [discard] = (r for r in world.outbox.appended[-1] if r.type == "Discard")
        assert _named_answers(discard) == both
        scene.act.land()
        assert world.rows("SELECT id FROM answer WHERE counted = 0 ORDER BY id") == [
            (answer,) for answer in both
        ]


def test_a_cancellation_closes_an_assignment_that_was_taken_and_never_answered(
    tmp_path: Path,
) -> None:
    # P4 admits Issued and Being worked, and every other test cancels after an answer.
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AssignmentActScene.open(world, answered=False)
        assert scene.state() is AssignmentState.ISSUED

        scene.cancel()
        scene.act.land()

        assert scene.state() is AssignmentState.CANCELLED
        assert len(world.rows("SELECT id FROM cancellation")) == 1


def test_a_cancellation_does_not_count_once_its_batch_is_cancelled(tmp_path: Path) -> None:
    # A take that arrived after the batch's cancellation leaves its assignment Issued. A
    # coordinator's cancellation of it, written before the batch's cancellation landed, closes
    # nothing, and only the batch's own row says Cancelled (D-370).
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AssignmentActScene.open(world, answered=False)
        records = scene.elsewhere(scene.cancel)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(scene.act.offer.batch),)
            )

        world.arrive(*records)

        assert scene.state() is AssignmentState.ISSUED
        assert world.rows("SELECT id FROM cancellation") == []
        assert world.rows("SELECT id FROM assignment_closing") == []


def _answer_everywhere(review: ClosingScene) -> list[str]:
    """Seed the specialist's answer to the held field in each sequence of her review batch."""
    [field] = review.offer.fields
    return sorted(
        review.scene.seed_answer(review.holder, sequence, field, assignment=review.assignment)
        for sequence in review.offer.sequences
    )


def test_a_cancellation_discards_the_answers_of_a_review_assignment_on_the_field_it_holds(
    review: ClosingScene,
) -> None:
    # The model gives askedFields to annotation batches only, so the batch's fields are those of
    # the doubtful fields it holds (UC-07 V2.1; D-1114).
    [field] = review.offer.fields
    answers = _answer_everywhere(review)
    review.world.service.cancel_assignment(review.coordinator, review.assignment, REASON, {field})
    [discard] = (r for r in review.world.outbox.appended[-1] if r.type == "Discard")
    assert _named_answers(discard) == answers

    review.land()

    assert review.state() == "Cancelled"
    assert review.world.rows("SELECT id FROM answer WHERE counted = 1") == []


def test_the_answers_of_a_complete_review_assignment_are_discarded_on_the_field_it_holds(
    review: ClosingScene,
) -> None:
    [field] = review.offer.fields
    answers = _answer_everywhere(review)
    review.world.service.end_batch(review.holder, review.assignment)
    review.land()
    assert review.state() == "Complete"

    review.world.service.discard_assignment_answers(
        review.coordinator, review.assignment, REASON, {field}
    )
    review.land()

    assert review.state() == "Complete"
    assert review.world.rows("SELECT id FROM answer WHERE counted = 0 ORDER BY id") == [
        (answer,) for answer in answers
    ]


def test_a_review_batch_still_asks_the_field_of_a_doubtful_field_that_left_it(
    review: ClosingScene,
) -> None:
    # A sequence that left the batch keeps the answers its person gave, so a coordinator may
    # still discard them by their field (UC-06 V6.2).
    [field] = review.offer.fields
    answers = _answer_everywhere(review)
    with review.world.own.transaction() as connection:
        connection.execute("UPDATE held_field SET held = 0")

    review.world.service.cancel_assignment(review.coordinator, review.assignment, REASON, {field})

    [discard] = (r for r in review.world.outbox.appended[-1] if r.type == "Discard")
    assert _named_answers(discard) == answers


def test_a_field_that_only_another_review_batch_holds_is_refused(review: ClosingScene) -> None:
    [other] = review.scene.review_batch().fields
    written = len(review.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        review.world.service.cancel_assignment(
            review.coordinator, review.assignment, REASON, {other}
        )

    assert len(review.world.outbox.appended) == written


def test_a_field_that_only_another_annotation_batch_asks_is_refused(
    scene: AssignmentActScene,
) -> None:
    [other] = scene.act.another_batch(same_fields=False).fields
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.cancel(other)

    assert len(scene.world.outbox.appended) == written
