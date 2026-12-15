"""Unit tests of the arrival rule of a coordinator's act on batches, and of the batch's own rules.

The rule decides from what the file shows of each batch, so a property test states it for every
combination of sights (UC-06 V2.2, V6.2, V8.2, V9.4; D-370, D-518). The domain tests check each
refusal of a batch, a closing, a discard and a freeing, with the boundary of one and none.
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.batch_acts import ActId, ActMark, BatchAct, BatchSight, act_counts
from pacha.annotation.domain import (
    AnnotationBatch,
    Batch,
    BatchAssignment,
    BatchMembership,
    Cancellation,
    Discard,
    Freeing,
)
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AssignmentKind,
    AssignmentState,
    BatchDifficulty,
    BatchKind,
    BatchState,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ObservationId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.values import Interval
from tests.support.domain_batches import CODE, annotation_batch

_NOW = dt.datetime(2030, 2, 1, 10, 0, tzinfo=dt.UTC)
_SIGHTS = st.builds(
    BatchSight,
    open=st.booleans(),
    held=st.booleans(),
    answered=st.booleans(),
    freed_answered=st.booleans(),
    unseen_act=st.booleans(),
    unseen_holder=st.booleans(),
    unseen_answer=st.booleans(),
)
_ACTS = st.sampled_from(list(BatchAct))


def _new_batch() -> AnnotationBatch:
    return annotation_batch()


def _with_memberships(count: int) -> tuple[AnnotationBatch, list[BatchMembership]]:
    batch = _new_batch()
    members = batch.admit(
        tuple(SequenceId(uuid.uuid4()) for _ in range(count)), made_at=_NOW, label="a cut"
    )
    return batch, members


def _assignment(batch: BatchId) -> BatchAssignment:
    return BatchAssignment.create(
        PersonId(uuid.uuid4()),
        PersonId(uuid.uuid4()),
        _NOW,
        batch=batch,
        identifier=AssignmentId(uuid.uuid4()),
        kind=AssignmentKind.ANNOTATION,
        covered_sequences=frozenset({SequenceId(uuid.uuid4())}),
    )


@given(kind=_ACTS, sights=st.lists(_SIGHTS, min_size=1, max_size=4))
def test_an_act_needs_every_batch_open(kind: BatchAct, sights: list[BatchSight]) -> None:
    """An act counts only when no earlier act ended any batch it names (CE-7, D-370)."""
    if not all(sight.open for sight in sights):
        assert not act_counts(kind, sights)


@given(kind=_ACTS, sights=st.lists(_SIGHTS, min_size=1, max_size=4))
def test_an_act_loses_to_an_earlier_act_that_her_screen_had_not_shown(
    kind: BatchAct, sights: list[BatchSight]
) -> None:
    """A freeing, a take-out or a move that arrived first changes the batch the coordinator read."""
    if any(sight.unseen_act for sight in sights):
        assert not act_counts(kind, sights)


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(
                open=True, held=s.held, answered=s.answered, freed_answered=s.freed_answered
            )
        ),
        min_size=1,
    )
)
def test_a_cancellation_ignores_who_holds_the_batch(sights: list[BatchSight]) -> None:
    """A cancellation closes held batches, so a holder that the screen showed does not refuse it."""
    assert act_counts(BatchAct.CANCEL, sights)


@given(
    sights=st.lists(
        _SIGHTS.map(lambda s: BatchSight(open=True, unseen_holder=s.unseen_holder)), min_size=1
    )
)
def test_a_cancellation_loses_to_a_holder_that_her_screen_had_not_shown(
    sights: list[BatchSight],
) -> None:
    """A take that arrived first has no closing in the act, so it would stay Issued (V6.2)."""
    assert act_counts(BatchAct.CANCEL, sights) is (not any(s.unseen_holder for s in sights))


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(
                open=True, unseen_holder=s.unseen_holder, unseen_answer=s.unseen_answer
            )
        ),
        min_size=1,
    )
)
def test_a_cancellation_that_discards_loses_to_an_answer_that_her_screen_had_not_shown(
    sights: list[BatchSight],
) -> None:
    """An answer that arrived first is one that the discard could not name (UC-06 V6.2)."""
    expected = not any(s.unseen_holder or s.unseen_answer for s in sights)
    assert act_counts(BatchAct.CANCEL_AND_DISCARD, sights) is expected


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(open=True, unseen_holder=s.unseen_holder, unseen_answer=True)
        ),
        min_size=1,
    )
)
def test_a_cancellation_that_keeps_the_answers_keeps_whatever_arrived_first(
    sights: list[BatchSight],
) -> None:
    """An answer that arrived first stays counted when the coordinator keeps the answers (V6.2)."""
    assert act_counts(BatchAct.CANCEL, sights) is (not any(s.unseen_holder for s in sights))


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(
                open=True,
                held=s.held,
                answered=s.answered,
                freed_answered=s.freed_answered,
                unseen_holder=s.unseen_holder,
                unseen_answer=s.unseen_answer,
            )
        ),
        min_size=1,
    )
)
def test_a_freeing_that_cancels_loses_to_a_holder_or_to_an_answer_on_a_freed_sequence(
    sights: list[BatchSight],
) -> None:
    """The freeing cancels as V6 does, so it closes the assignments that the screen showed."""
    expected = not any(s.freed_answered or s.unseen_holder for s in sights)
    assert act_counts(BatchAct.FREE_AND_CANCEL, sights) is expected


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(
                open=True, freed_answered=s.freed_answered, unseen_holder=s.unseen_holder
            )
        ),
        min_size=1,
    )
)
def test_a_freeing_that_keeps_the_batch_ignores_a_holder_that_arrived_first(
    sights: list[BatchSight],
) -> None:
    """A take that arrived first loses its freed sequences too, so it refuses nothing."""
    assert act_counts(BatchAct.FREE, sights) is (not any(s.freed_answered for s in sights))


@given(
    kind=st.sampled_from([BatchAct.DELETE, BatchAct.CHANGE]),
    sights=st.lists(
        _SIGHTS.map(lambda s: BatchSight(open=True, held=s.held, answered=s.answered)), min_size=1
    ),
)
def test_a_deletion_or_a_change_needs_batches_nobody_holds_without_answers(
    kind: BatchAct, sights: list[BatchSight]
) -> None:
    """The batches must be unheld and unanswered when the record arrives (D-518, UC-06 V2.2)."""
    expected = not any(sight.held or sight.answered for sight in sights)
    assert act_counts(kind, sights) is expected


@given(
    sights=st.lists(
        _SIGHTS.map(
            lambda s: BatchSight(
                open=True, held=s.held, answered=s.answered, freed_answered=s.freed_answered
            )
        ),
        min_size=1,
    )
)
def test_a_freeing_loses_only_to_an_answer_on_a_freed_sequence(sights: list[BatchSight]) -> None:
    """A freeing keeps a batch that people hold, and an answer elsewhere changes nothing (V8.2)."""
    assert act_counts(BatchAct.FREE, sights) is (not any(s.freed_answered for s in sights))


@pytest.mark.parametrize("kind", list(BatchAct))
def test_an_act_that_names_no_batch_counts_for_nothing(kind: BatchAct) -> None:
    """A record without a batch has no act to judge, so it counts for nothing."""
    assert not act_counts(kind, [])


def test_the_mark_writes_every_part_of_the_act() -> None:
    """The mark carries the act, its kind, its batches, its sequences, assignments and basis."""
    batch, sequence = BatchId(uuid.uuid4()), SequenceId(uuid.uuid4())
    act = ActId(uuid.uuid4())
    assignment, earlier = AssignmentId(uuid.uuid4()), ActId(uuid.uuid4())
    answer = ObservationId(uuid.uuid4())
    mark = ActMark(act, BatchAct.FREE, (batch,), (sequence,), (assignment,), (answer,), (earlier,))
    assert mark.body() == {
        "id": str(act),
        "kind": "free",
        "batches": [str(batch)],
        "sequences": [str(sequence)],
        "assignments": [str(assignment)],
        "answers": [str(answer)],
        "seen": [str(earlier)],
    }


def test_a_batch_that_nobody_holds_is_deleted_with_its_date() -> None:
    """Deleting keeps the date, and the state Deleted follows from it (UC-06 V2, D-228)."""
    batch = _new_batch()
    batch.delete(_NOW, answered=False)
    assert (batch.state, batch.deleted_at, batch.on_offer) == (BatchState.DELETED, _NOW, False)


@pytest.mark.parametrize(("holders", "answered"), [(1, False), (0, True), (2, True)])
def test_a_held_or_answered_batch_is_not_deleted(*, holders: int, answered: bool) -> None:
    """One holder, or one answer, is enough to refuse the deletion (D-518)."""
    batch = _new_batch()
    batch.holders = {PersonId(uuid.uuid4()) for _ in range(holders)}
    with pytest.raises(ValueError, match="cannot be deleted"):
        batch.delete(_NOW, answered=answered)
    assert batch.deleted_at is None


def test_a_batch_that_is_not_open_is_not_deleted_twice() -> None:
    """Only an open batch is deleted, so a second deletion changes nothing."""
    batch = _new_batch()
    batch.delete(_NOW, answered=False)
    with pytest.raises(ValueError, match="only an open batch"):
        batch.delete(_NOW, answered=False)


def test_a_cancellation_closes_each_open_assignment_and_keeps_the_answers() -> None:
    """The coordinator keeps the answers: one closing for each assignment and no discard."""
    batch = _new_batch()
    assignments = [_assignment(batch.id), _assignment(batch.id)]
    made = batch.cancel(
        "wrong cut",
        AnswerDisposition.KEEP,
        cancelled_at=_NOW,
        open_assignments=assignments,
        answers_given=[ObservationId(uuid.uuid4())],
    )
    assert (batch.state, batch.cancel_reason) == (BatchState.CANCELLED, "wrong cut")
    assert [c.assignment for c in made.closings] == [a.id for a in assignments]
    assert made.discard is None


def test_a_cancellation_that_discards_names_each_answer() -> None:
    """The coordinator discards: the discard names every answer given in the batch, and a reason."""
    batch = _new_batch()
    given = [ObservationId(uuid.uuid4()) for _ in range(3)]
    made = batch.cancel(
        "faulty model",
        AnswerDisposition.DISCARD,
        cancelled_at=_NOW,
        open_assignments=[],
        answers_given=given,
    )
    assert made.discard is not None
    assert (made.discard.answers, made.discard.reason) == (frozenset(given), "faulty model")


def test_an_assignment_closes_once() -> None:
    """Only an assignment that is Issued or Being worked closes as cancelled."""
    taken = _assignment(BatchId(uuid.uuid4()))
    taken.state = AssignmentState.HANDED_BACK
    with pytest.raises(ValueError, match="only an open one"):
        taken.close_as_cancelled("wrong cut", _NOW)


def test_a_cancellation_writes_its_assignment_time_and_reason() -> None:
    """The cancellation's body carries what the closing rows keep (A201, C87)."""
    assignment = AssignmentId(uuid.uuid4())
    made = Cancellation.create(assignment, _NOW, "wrong cut")
    assert made.body() == {
        "assignment": str(assignment),
        "closed_at": "2030-02-01T10:00:00.000000+00:00",
        "reason": "wrong cut",
    }


def test_a_discard_of_no_answer_is_still_a_discard() -> None:
    """A discard with no answer is legal: the history records that the coordinator chose it."""
    made = Discard.create([], _NOW, "nothing to count")
    assert made.body()["answers"] == []


def test_a_freeing_takes_sequences_out_of_one_batch_only() -> None:
    """A freeing ends memberships of one batch, never of two (A233)."""
    _, first = _with_memberships(1)
    _, second = _with_memberships(1)
    mixed = {*first, *second}
    with pytest.raises(ValueError, match="of one batch"):
        Freeing.create(mixed, _NOW, "mixed")
    with pytest.raises(ValueError, match="of one batch"):
        Freeing.create(set(), _NOW, "none")


def test_freeing_the_unanswered_keeps_the_answered_and_the_batch_open() -> None:
    """The sequences with an answer stay, and the batch is not cancelled (UC-06 V8, main case)."""
    batch, members = _with_memberships(3)
    answered = members[0].sequence
    freed = batch.free_unanswered(
        "away",
        freed_at=_NOW,
        memberships=members,
        answered={answered},
        open_assignments=[_assignment(batch.id)],
    )
    assert not freed.cancelled
    assert freed.closings == ()
    assert {m.sequence for m in freed.freeing.memberships} == {m.sequence for m in members[1:]}
    assert batch.sequences == {answered}
    assert batch.state is BatchState.OPEN


def test_freeing_every_sequence_cancels_the_batch_and_closes_each_open_assignment() -> None:
    """When nobody answered, the freeing frees all, cancels the batch and closes holders (V8.2)."""
    batch, members = _with_memberships(2)
    assignments = [_assignment(batch.id), _assignment(batch.id)]
    freed = batch.free_unanswered(
        "nobody came",
        freed_at=_NOW,
        memberships=members,
        answered=set(),
        open_assignments=assignments,
    )
    assert freed.cancelled
    assert len(freed.freeing.memberships) == len(members)
    assert (batch.state, batch.cancel_reason) == (BatchState.CANCELLED, "nobody came")
    assert [c.assignment for c in freed.closings] == [a.id for a in assignments]
    assert {c.reason for c in freed.closings} == {"nobody came"}


def test_freeing_every_sequence_of_a_batch_nobody_holds_closes_nothing() -> None:
    """A batch with no open assignment is cancelled with no closing."""
    batch, members = _with_memberships(1)
    freed = batch.free_unanswered(
        "idle", freed_at=_NOW, memberships=members, answered=set(), open_assignments=[]
    )
    assert (freed.cancelled, freed.closings) == (True, ())


def test_a_freeing_that_cancels_closes_only_an_assignment_that_is_open() -> None:
    """A closed assignment keeps its own closing, so the batch refuses to close it again."""
    batch, members = _with_memberships(1)
    taken = _assignment(batch.id)
    taken.state = AssignmentState.HANDED_BACK
    with pytest.raises(ValueError, match="only an open one"):
        batch.free_unanswered(
            "idle", freed_at=_NOW, memberships=members, answered=set(), open_assignments=[taken]
        )


def test_a_batch_answered_everywhere_has_nothing_to_free() -> None:
    """With an answer on every sequence, the freeing refuses, since it would free none."""
    batch, members = _with_memberships(2)
    with pytest.raises(ValueError, match="none is left to free"):
        batch.free_unanswered(
            "none",
            freed_at=_NOW,
            memberships=members,
            answered={m.sequence for m in members},
            open_assignments=[],
        )


def test_a_freeing_refuses_a_sequence_the_batch_does_not_hold() -> None:
    """A sequence that the batch does not hold is no sequence to free."""
    batch, members = _with_memberships(2)
    with pytest.raises(ValueError, match="does not hold each"):
        batch.free([SequenceId(uuid.uuid4())], "stranger", freed_at=_NOW, memberships=members)


def test_a_membership_keeps_its_rank_when_a_change_admits_it_again() -> None:
    """A batch cut from a prioritised set keeps the rank of each sequence (UC-06 V3.2, Q10)."""
    batch = _new_batch()
    first, second = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    admitted = batch.admit((first, second), made_at=_NOW, label="a cut", ranks={second: 7})
    assert [m.rank for m in admitted] == [None, 7]
    assert all(m.period == Interval(_NOW, None) for m in admitted)


def test_the_batch_base_class_marks_cancelled_and_deleted_alike() -> None:
    """A review batch is cancelled and deleted as an annotation batch is (C11 of D-1066)."""
    plain = Batch(
        BatchId(uuid.uuid4()),
        CODE,
        None,
        BatchDifficulty.HARD,
        kind=BatchKind.REVIEW,
    )
    plain.mark_cancelled("a reason")
    assert (plain.state, plain.cancel_reason) == (BatchState.CANCELLED, "a reason")
