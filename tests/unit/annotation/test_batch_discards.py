"""A discard makes the consensus rule judge the discarded answers' fields again (UC-06 V6.2, V10.2).

The tests run in a world that holds the founding rule, under which three annotators who agree
make a field Final (D-691), so the rule's reaction to a discard shows in the field's state.
The act shows only once its records arrive as the earliest, and the answers stay in the history
with their reason (CE-7, D-943).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import AnswerDisposition
from pacha.shared_kernel.identifiers import PersonId
from tests.support.annotation import PartitionWorld
from tests.support.consensus import VoteScene

_FINAL = ("Final", 4.158882, 0, None)
_REOPENED = ("Unannotated", 0.0, 3, None)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A founded organisation whose batch has three annotators who agree on both of its fields."""
    with PartitionWorld.open(tmp_path / "world") as world:
        # Nobody answers the second sequence, so the batch stays open.
        made = VoteScene.found(world, sequences=2)
        for voter in (made.first, made.annotator(), made.annotator()):
            made.answer(voter)
        made.arrive_written()
        assert made.state() == _FINAL
        assert made.state(count=True)[0] == "Final"
        yield made


def test_a_cancellation_that_discards_turns_final_fields_back_to_unannotated(
    scene: VoteScene,
) -> None:
    """The field no longer meets the rule once its answers stop counting, so it reopens (V6.2)."""
    scene.world.service.cancel_batch(
        PersonId(uuid.uuid4()),
        scene.answers.offer.batch,
        "a faulty model",
        AnswerDisposition.DISCARD,
    )
    # The act shows only once its record arrived as the earliest, so the field is Final until then.
    assert scene.state() == _FINAL
    scene.arrive_written()
    assert scene.state() == _REOPENED
    assert scene.state(count=True) == _REOPENED


def test_a_discard_removes_the_values_that_the_final_field_took(scene: VoteScene) -> None:
    """The values follow the field's state, so a reopened field names none (V6.2, D-184)."""
    final_values = "SELECT COUNT(*) FROM field_of_a_sequence_final_values"
    assert scene.world.rows(final_values) == [(1,)]

    scene.world.service.cancel_batch(
        PersonId(uuid.uuid4()),
        scene.answers.offer.batch,
        "a faulty model",
        AnswerDisposition.DISCARD,
    )
    scene.arrive_written()

    assert scene.world.rows(final_values) == [(0,)]


def test_a_cancellation_that_keeps_the_answers_leaves_the_fields_final(scene: VoteScene) -> None:
    """The coordinator keeps the answers, so PACHA keeps using them and the fields stay Final."""
    scene.world.service.cancel_batch(
        PersonId(uuid.uuid4()), scene.answers.offer.batch, "cut by card", AnswerDisposition.KEEP
    )
    scene.arrive_written()
    assert scene.state() == _FINAL
    assert scene.state(count=True)[0] == "Final"


def test_discarding_the_answers_of_a_complete_batch_turns_final_fields_back(
    scene: VoteScene,
) -> None:
    """The scenario of V10: the answers of the batch are discarded and its fields reopen."""
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Complete'")
    scene.world.service.discard_batch_answers(
        PersonId(uuid.uuid4()), scene.answers.offer.batch, "the box tool was used wrongly"
    )
    assert scene.state() == _FINAL
    scene.arrive_written()
    assert scene.state() == _REOPENED
    assert scene.state(count=True) == _REOPENED
    assert scene.world.rows("SELECT DISTINCT counted FROM answer") == [(0,)]


def test_a_second_discard_of_the_same_batch_names_no_answer_that_the_first_took(
    scene: VoteScene,
) -> None:
    """Two coordinators discard one complete batch before either record arrives (V10.2, CE-7).

    The first record to arrive stops each answer from counting and names it. The second discard
    stays in the history with its reason, and it names nothing, so the history never names two
    discards for one answer.
    """
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Complete'")
    batch = scene.answers.offer.batch
    scene.world.service.discard_batch_answers(PersonId(uuid.uuid4()), batch, "the first reason")
    scene.world.service.discard_batch_answers(PersonId(uuid.uuid4()), batch, "the second reason")
    first, second = (act[0] for act in scene.world.outbox.appended[-2:])
    scene.arrive_written()

    answers = scene.world.rows("SELECT COUNT(*) FROM answer")
    named = scene.world.rows(
        "SELECT discard, COUNT(*) FROM discard_discarded_answers GROUP BY discard"
    )
    kept = scene.world.rows("SELECT id, reason FROM discard ORDER BY reason")
    assert answers != [(0,)]
    assert named == [(str(first.identifier), *answers[0])]
    assert kept == [
        (str(first.identifier), "the first reason"),
        (str(second.identifier), "the second reason"),
    ]
