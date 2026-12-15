"""What a freeing leaves of an assignment whose record arrives after it (UC-06 V8.2).

A freeing narrows the assignments that arrived before it. An assignment whose record arrives later
covers only the sequences of its record that no counted freeing took before, and it becomes
Complete at its own stamp when nothing is left for its person to answer. A take and an assignment
by a coordinator are judged alike, and a second handling of either record changes no row (C52 of
D-1079).
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.annotation.batch_records import FREEING, FreeingHandler
from pacha.annotation.domain import BatchAssignment
from pacha.annotation.subscriber import BatchAssignmentHandler, assignment_handler
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind, FieldState, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import ActScene, batch_change
from tests.support.bus import stamp_at

_Issue = Callable[[ActScene, PersonId], None]


def _taken_by_herself(act: ActScene, person: PersonId) -> None:
    act.world.service.take_batch(person, act.offer.batch)


def _issued_by_the_coordinator(act: ActScene, person: PersonId) -> None:
    named = frozenset({NamedPerson(person=person, time_limit=None)})
    act.world.service.assign_batch(
        act.coordinator, {BatchNaming(batch=act.offer.batch, people=named)}
    )


_WAYS = pytest.mark.parametrize(
    "issue",
    [_taken_by_herself, _issued_by_the_coordinator],
    ids=["a take", "an assignment by a coordinator"],
)


def _second_assignment_waits(act: ActScene, issue: _Issue) -> tuple[PersonId, int]:
    """Let a second annotator hold the batch, with her record waiting in the outbox.

    Returns:
        The annotator and the position of her record in the outbox.
    """
    person = act.scene.person("second annotator", Role.ANNOTATOR)
    written = len(act.world.outbox.appended)
    issue(act, person)
    return person, written


def _free(act: ActScene) -> None:
    act.world.service.free_unanswered_sequences(
        act.coordinator, act.offer.batch, "away", warning_confirmed=True
    )


def _final(world: PartitionWorld, sequence: SequenceId) -> None:
    # The world has no consensus rule, so a field that the answers made Final is seeded.
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = ? WHERE sequence = ?",
            (FieldState.FINAL.value, str(sequence)),
        )


def _row(world: PartitionWorld, person: PersonId) -> tuple[str, object, frozenset[SequenceId]]:
    ((state, completed, column),) = world.rows(
        "SELECT a.state, a.completed_at, b.covered_sequences FROM assignment a"
        " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ?",
        str(person),
    )
    return str(state), completed, BatchAssignment.read_column(str(column))[0]


@_WAYS
def test_an_assignment_that_arrives_after_a_freeing_covers_the_sequence_left(
    tmp_path: Path, issue: _Issue
) -> None:
    """The freeing took the 2 sequences that nobody answered and arrived before the take."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        person, written = _second_assignment_waits(act, issue)
        _free(act)
        act.land(written + 1)

        # While the take waits, the annotator's computer shows the whole batch that was taken.
        assert _row(world, person)[2] == set(act.offer.sequences)

        act.land(written)

        first = act.offer.sequences[0]
        # The annotator has not answered the sequence that stays, and it is not Final, so the
        # assignment goes on.
        assert _row(world, person) == ("Issued", None, frozenset({first}))
        assert act.held() == {first}


@_WAYS
def test_an_assignment_that_arrives_after_a_freeing_completes_when_nothing_is_left_for_her(
    tmp_path: Path, issue: _Issue
) -> None:
    """The sequence that stays became Final, so the assignment completes at its own stamp."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        first = act.offer.sequences[0]
        person, written = _second_assignment_waits(act, issue)
        _final(world, first)
        _free(act)
        act.land(written + 1)
        act.land(written)

        state, completed, covered = _row(world, person)
        assert (state, covered) == ("Complete", frozenset({first}))
        # The stamp is the take's arrival, the last minute landed, not the freeing's.
        assert completed == to_column(stamp_at(world.minutes))


def test_an_assignment_of_only_freed_sequences_completes_with_its_own_coverage(
    tmp_path: Path,
) -> None:
    """An assignment of nothing is no assignment, so it keeps its coverage and completes (C9)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        person = act.scene.person("second annotator", Role.ANNOTATOR)
        # A take written when the first sequence was complete covers only the other two.
        rest = frozenset(act.offer.sequences[1:])
        take = act.scene.foreign_take(person, act.offer, covering=rest)
        written = len(world.outbox.appended)
        _free(act)
        act.land(written)
        world.arrive(take)

        state, completed, covered = _row(world, person)
        assert (state, covered) == ("Complete", rest)
        assert completed == to_column(stamp_at(world.minutes))


def test_a_sequence_moved_out_of_another_batch_stays_in_the_take_that_arrives_later(
    tmp_path: Path,
) -> None:
    """The move freed the sequence from its old batch, and the new batch's take still covers it."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        moved = act.offer.sequences[0]
        person = act.scene.person("second annotator", Role.ANNOTATOR)
        covering = frozenset({*other.sequences, moved})
        take = act.scene.foreign_take(person, other, covering=covering)
        change = batch_change(
            ChangeKind.MOVE, (act.offer.batch, other.batch), sequences=(moved,), reason="a card"
        )
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        world.arrive(take)

        assert _row(world, person) == ("Issued", None, covering)


@pytest.mark.parametrize("arrives_after", [True, False], ids=["after", "before"])
def test_a_second_handling_of_the_take_or_the_freeing_changes_no_row(
    tmp_path: Path, *, arrives_after: bool
) -> None:
    """A restart that hands the records again, the later first, leaves every row as it was."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        person, written = _second_assignment_waits(act, _taken_by_herself)
        _final(world, act.offer.sequences[0])
        _free(act)
        if arrives_after:
            act.land(written + 1)
            act.land(written)
        else:
            act.land(written)
            act.land(written + 1)
        before = database_digest(world.own.connection)
        completed = _row(world, person)

        assignments = assignment_handler(world.own, world.limits)
        freeings = FreeingHandler(world.own)
        with world.own.transaction():
            for key in sorted(world.history.arrivals, reverse=True):
                judged = world.history.arrivals[key]
                if judged.record.type == BatchAssignment.record_type:
                    assignments.handle(judged.record, judged.key)
                elif judged.record.type == FREEING:
                    freeings.handle(judged.record, judged.key)

        assert database_digest(world.own.connection) == before
        assert completed[0] == "Complete"


def test_a_take_judged_once_keeps_its_rows_when_a_cancellation_came_after_it(
    tmp_path: Path,
) -> None:
    """The cancellation closed the assignment, and handing the take again does not forget it."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, "wrong cut", AnswerDisposition.KEEP
        )
        act.land()
        assert world.rows("SELECT state FROM assignment") == [("Cancelled",)]
        before = database_digest(world.own.connection)

        assert act.answers is not None
        judged = next(
            item
            for item in world.history.arrivals.values()
            if item.record.identifier == act.answers.assignment
        )
        with world.own.transaction():
            BatchAssignmentHandler(world.own, world.limits).handle(judged.record, judged.key)

        assert database_digest(world.own.connection) == before
