"""Tests of the domain's side of a reassignment: what a batch assignment makes (UC-07 V1).

The rules here need no world: an assignment that works, its batch and the trusted time that the
service reads (D-371). The service tests check the records that reach the file.
"""

import datetime as dt
import uuid

import pytest

from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState
from pacha.shared_kernel.identifiers import AssignmentId, ObservationId, PersonId, SequenceId
from tests.support.domain_batches import annotation_batch

NOW = dt.datetime(2026, 11, 20, 9, 30, tzinfo=dt.UTC)
"""The trusted time of every reassignment here."""


def _assignment(
    batch_sequences: frozenset[SequenceId], state: AssignmentState = AssignmentState.BEING_WORKED
) -> tuple[BatchAssignment, PersonId]:
    batch = annotation_batch(batch_sequences)
    holder = PersonId(uuid.uuid4())
    working = BatchAssignment(
        AssignmentId(uuid.uuid4()),
        holder,
        PersonId(uuid.uuid4()),
        NOW - dt.timedelta(days=3),
        kind=AssignmentKind.ANNOTATION,
        batch=batch.id,
        covered_sequences=batch_sequences,
    )
    working.state = state
    return working, holder


def test_the_reassignment_names_the_new_assignment_that_replaces_hers() -> None:
    sequences = frozenset({SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())})
    batch = annotation_batch(sequences)
    working, _ = _assignment(sequences)
    working.batch = batch.id
    new_holder, coordinator = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    new_id = AssignmentId(uuid.uuid4())

    made = working.reassign(
        batch,
        new_holder,
        coordinator,
        "she stopped",
        reassigned_at=NOW,
        identifier=new_id,
        answers=None,
    )

    assert made.closing.assignment == working.id
    assert made.closing.replacement == new_id
    assert (made.closing.closed_at, made.closing.reason) == (NOW, "she stopped")
    assert made.assignment.id == new_id
    assert (made.assignment.holder, made.assignment.assigned_by) == (new_holder, coordinator)
    assert made.assignment.covered_sequences == sequences
    assert made.assignment.state is AssignmentState.ISSUED
    assert made.assignment.batch == batch.id
    assert made.discard is None


def test_the_batch_holds_the_new_assignment_and_its_person() -> None:
    sequences = frozenset({SequenceId(uuid.uuid4())})
    batch = annotation_batch(sequences)
    working, _ = _assignment(sequences)
    working.batch = batch.id
    new_holder = PersonId(uuid.uuid4())

    made = working.reassign(
        batch,
        new_holder,
        PersonId(uuid.uuid4()),
        "she stopped",
        reassigned_at=NOW,
        identifier=AssignmentId(uuid.uuid4()),
        answers=None,
    )

    assert made.assignment.id in batch.assignments
    assert new_holder in batch.holders
    assert new_holder in batch.people.holders


@pytest.mark.parametrize("answers", [[], [ObservationId(uuid.uuid4())]])
def test_a_discard_names_the_answers_that_the_caller_read_even_when_there_are_none(
    answers: list[ObservationId],
) -> None:
    sequences = frozenset({SequenceId(uuid.uuid4())})
    batch = annotation_batch(sequences)
    working, _ = _assignment(sequences)
    working.batch = batch.id

    made = working.reassign(
        batch,
        PersonId(uuid.uuid4()),
        PersonId(uuid.uuid4()),
        "wrong photos",
        reassigned_at=NOW,
        identifier=AssignmentId(uuid.uuid4()),
        answers=answers,
    )

    assert made.discard is not None
    assert made.discard.answers == frozenset(answers)
    assert (made.discard.discarded_at, made.discard.reason) == (NOW, "wrong photos")
    assert made.discard.batch == batch.id


@pytest.mark.parametrize(
    "state", [AssignmentState.COMPLETE, AssignmentState.HANDED_BACK, AssignmentState.REASSIGNED]
)
def test_an_assignment_that_no_longer_works_is_not_reassigned(state: AssignmentState) -> None:
    sequences = frozenset({SequenceId(uuid.uuid4())})
    batch = annotation_batch(sequences)
    closed, _ = _assignment(sequences, state)

    with pytest.raises(
        ValueError, match=f"is {state.value}, and only an open one is closed or replaced"
    ):
        closed.reassign(
            batch,
            PersonId(uuid.uuid4()),
            PersonId(uuid.uuid4()),
            "she stopped",
            reassigned_at=NOW,
            identifier=AssignmentId(uuid.uuid4()),
            answers=None,
        )

    assert not batch.assignments
