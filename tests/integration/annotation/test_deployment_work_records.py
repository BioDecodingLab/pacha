"""What the kernel's views tell of the work on some sequences, as real records write it.

The Field register asks for these three reads before it shows or deletes a deployment (UC-13
Retrieve, E3). The unit tests of the views arrange their rows by hand. Here three annotators answer
and a coordinator cancels, so the reads stay true to the rows that Annotation derives (D-1057).
"""

import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchPeople
from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import AnswerDisposition, Role, SequenceState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchCode, PersonId
from pacha.shared_kernel.views import AnswerView, BatchView, FieldOfASequenceView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.batch_places import people_still_allowed
from tests.support.consensus import FoundedBatch
from tests.support.whole_answers import AnsweredSequence

type Work = tuple[list[SequenceStateCount], int, list[OpenBatchHold]]


def _work_of(batch: FoundedBatch) -> Work:
    """Read the states, the answers in force and the open batches of the batch's sequences."""
    own = OwnerFile.of(batch.world.folder, Module.ANNOTATION)
    sequences = batch.offer.sequences
    return (
        FieldOfASequenceView(own).state_counts(sequences),
        AnswerView(own).answer_count(sequences),
        BatchView(own).open_batch_holds(sequences),
    )


def test_the_work_on_two_sequences_follows_their_answers_until_a_cancellation_discards_them(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world, sequences=2)
        coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        voters = [batch.take() for _ in range(3)]
        batch.arrive_waiting()
        before = _work_of(batch)
        batch.answer(voters[0], "Animal", "Camina")
        batch.arrive_waiting()
        after_one = _work_of(batch)
        for voter in voters[1:]:
            batch.answer(voter, "Animal", "Camina")
        batch.arrive_waiting()
        after_three = _work_of(batch)
        world.service.cancel_batch(
            coordinator, batch.offer.batch, "a faulty model", AnswerDisposition.DISCARD
        )
        batch.arrive_waiting()
        after_the_cancellation = _work_of(batch)
        [(code,)] = world.rows("SELECT code FROM batch")

    # Each annotator answers two fields of the first sequence, and nobody answers the second one.
    held, without_the_complete_one = (
        [OpenBatchHold(batch=BatchCode(str(code)), sequence_count=count)] for count in (2, 1)
    )
    untouched = SequenceStateCount(state=SequenceState.UNANNOTATED, count=1)
    assert before == ([SequenceStateCount(state=SequenceState.UNANNOTATED, count=2)], 0, held)
    assert after_one == (
        [untouched, SequenceStateCount(state=SequenceState.OPEN, count=1)],
        2,
        held,
    )
    assert after_three == (
        [untouched, SequenceStateCount(state=SequenceState.COMPLETE, count=1)],
        6,
        without_the_complete_one,
    )
    assert after_the_cancellation == (
        [SequenceStateCount(state=SequenceState.UNANNOTATED, count=2)],
        0,
        [],
    )


@pytest.mark.parametrize(
    "first",
    [
        pytest.param(("Vacía",), id="nobody reports an animal"),
        # Her blank leaves the track's type and behaviour without an answer in force (UC-02 V10).
        pytest.param(("Animal", "Vacía"), id="the first person corrects her animal"),
    ],
)
def test_a_sequence_that_five_people_call_blank_is_complete_and_asks_nobody_more(
    tmp_path: Path, first: tuple[str, ...]
) -> None:
    with PartitionWorld.open(tmp_path, counts_places=True) as world:
        sequence = AnsweredSequence(world, tmp_path)
        asked = []
        for answers in (first, *[("Vacía",)] * 4):
            voter = sequence.batch.take()
            for kind in answers:
                sequence.save(voter, kind)
            sequence.batch.arrive_waiting()
            asked.append(people_still_allowed(sequence.batch))

        states, _answers, _holds = _work_of(sequence.batch)

    # Without a detector that finds nothing, a blank takes five annotators. Nobody answers the
    # behaviour, which the batch asks too, since a blank has no animal.
    assert asked == [4, 3, 2, 1, 0]
    assert states == [SequenceStateCount(state=SequenceState.COMPLETE, count=1)]


def test_an_animal_that_a_coordinator_discards_leaves_a_blank_sequence_complete(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        mistaken, *others = [sequence.batch.take() for _ in range(6)]
        sequence.save(mistaken, "Animal")
        for voter in others:
            sequence.save(voter, "Vacía")
        world.service.end_batch(mistaken.person, mistaken.assignment)
        sequence.batch.arrive_waiting()

        # The batch counts its places as the discard will leave them, before the discard arrives.
        places = ConsensusLimits(world.own).people_allowed(
            sequence.batch.offer.batch, BatchPeople(), sequence.answers_of(mistaken)
        )
        asked = {sequence.batch.kinds[0], sequence.batch.behaviours[0]}
        world.service.discard_assignment_answers(
            coordinator, mistaken.assignment, "a moving branch", asked
        )
        sequence.batch.arrive_waiting()

        states, _answers, _holds = _work_of(sequence.batch)

    assert places == 0
    assert states == [SequenceStateCount(state=SequenceState.COMPLETE, count=1)]
