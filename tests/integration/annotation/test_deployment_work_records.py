"""What the kernel's views tell of the work on some sequences, as real records write it.

The Field register asks for these three reads before it shows or deletes a deployment (UC-13
Retrieve, E3). The unit tests of the views arrange their rows by hand. Here three annotators answer
and a coordinator cancels, so the reads stay true to the rows that Annotation derives (D-1057).
"""

import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import AnswerDisposition, Role, SequenceState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchCode, PersonId
from pacha.shared_kernel.views import AnswerView, BatchView, FieldOfASequenceView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.consensus import FoundedBatch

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
    held = [OpenBatchHold(batch=BatchCode(str(code)), sequence_count=2)]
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
        held,
    )
    assert after_the_cancellation == (
        [SequenceStateCount(state=SequenceState.UNANNOTATED, count=2)],
        0,
        [],
    )
