"""What a freeing does to the assignments that hold the batch (UC-06 V8.2, UC-02 E10).

A freeing that leaves the batch some sequence narrows what each assignment covers and completes
the assignments that have nothing more to answer. A freeing that leaves none cancels the batch as
a cancellation does, so each open assignment closes as Cancelled (UC-06 V6.2). Each scene lands
the act's records as one file, as another computer's file would land (D-370).
"""

import json
from pathlib import Path

from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.enumerations import NotCountedReason, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import ActScene
from tests.support.bus import stamp_at


def _free(act: ActScene) -> None:
    act.world.service.free_unanswered_sequences(
        act.coordinator, act.offer.batch, "away", warning_confirmed=True
    )


def _assignments(world: PartitionWorld) -> list[tuple[str, object]]:
    return [
        (str(row[0]), row[1]) for row in world.rows("SELECT state, completed_at FROM assignment")
    ]


def _covered(world: PartitionWorld, assignment: str) -> frozenset[SequenceId]:
    (column,) = world.rows(
        "SELECT covered_sequences FROM batch_assignment WHERE id = ?", assignment
    )[0]
    return BatchAssignment.read_column(str(column))[0]


def test_a_freeing_that_leaves_no_sequence_closes_the_assignment_as_cancelled(
    tmp_path: Path,
) -> None:
    """Nobody answered, so the freeing cancels the batch and closes its holder's assignment."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        _free(act)
        act.land()

        assert act.state()[:2] == ("Cancelled", "away")
        assert world.rows("SELECT state FROM assignment") == [("Cancelled",)]
        assert len(world.rows("SELECT id FROM assignment_closing")) == 1
        assert world.rows("SELECT reason FROM cancellation") == [("away",)]


def test_a_freeing_that_cancels_keeps_the_coverage_of_a_cancelled_assignment(
    tmp_path: Path,
) -> None:
    """The assignment closes as Cancelled and keeps what it covered, not Complete with nothing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        _free(act)
        act.land()

        ((state, completed),) = _assignments(world)
        assert (state, completed) == ("Cancelled", None)
        (assignment,) = world.rows("SELECT id FROM assignment")
        assert _covered(world, str(assignment[0])) == set(act.offer.sequences)


def test_a_freeing_that_cancels_closes_every_assignment_that_her_screen_showed(
    tmp_path: Path,
) -> None:
    """Two annotators hold the batch and both takes arrived, so both close as Cancelled."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        world.arrive(act.scene.foreign_take(taker, act.offer))
        _free(act)
        act.land()

        assert act.state()[0] == "Cancelled"
        assert world.rows("SELECT DISTINCT state FROM assignment") == [("Cancelled",)]
        assert world.rows("SELECT COUNT(*) FROM assignment_closing") == [(2,)]


def test_a_freeing_that_cancels_loses_to_a_take_that_arrived_first(tmp_path: Path) -> None:
    """A take that her screen lacked has no closing in her act, so the freeing loses (V8.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        take = act.scene.foreign_take(taker, act.offer)
        _free(act)
        world.arrive(take)
        act.land()

        # The batch stays open with every sequence, so no assignment sits Issued on a Cancelled one.
        assert act.state()[0] == "Open"
        assert act.held() == set(act.offer.sequences)
        assert world.rows("SELECT DISTINCT state FROM assignment") == [("Issued",)]
        assert world.rows("SELECT counts FROM batch_act") == [(0,)]


def test_a_freeing_that_keeps_the_batch_ignores_a_take_that_arrived_first(tmp_path: Path) -> None:
    """An answer keeps the batch, so the new assignment keeps it too and the freeing counts."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        take = act.scene.foreign_take(taker, act.offer)
        _free(act)
        world.arrive(take)
        act.land()

        assert world.rows("SELECT counts FROM batch_act") == [(1,)]
        assert act.held() == {act.offer.sequences[0]}


def test_an_assignment_that_has_nothing_left_after_a_freeing_becomes_complete(
    tmp_path: Path,
) -> None:
    """The scenario of V8: she answered 1 of 3, so the freeing leaves her assignment Complete."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        _free(act)
        act.land()

        first = act.offer.sequences[0]
        ((state, completed),) = _assignments(world)
        assert state == "Complete"
        # The assignment completes at the stamp of the freeing's arrival, the last minute landed.
        assert completed == to_column(stamp_at(world.minutes))
        (assignment,) = world.rows("SELECT id FROM assignment")
        assert _covered(world, str(assignment[0])) == {first}
        assert act.state()[0] == "Open"


def test_an_assignment_whose_answers_a_coordinator_discarded_stays_open_after_a_freeing(
    tmp_path: Path,
) -> None:
    """A discarded answer counts as no answer (D-521), so a sequence is left for the annotator.

    The annotator answered 1 of 3 sequences and a coordinator discarded those answers. The freeing
    takes the other two, and the sequence that stays still needs her answer, so her assignment is
    not Complete (UC-06 V8.2; UC-07 V1, V2, V5).
    """
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        for answer in act.answer():
            act.scene.seed_discard(answer)
        # The discard's handler marks each answer it names in the same way.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET counted = 0, not_counted_reason = ?",
                (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,),
            )
        _free(act)
        act.land()

        first = act.offer.sequences[0]
        assert act.held() == {first}
        assert _assignments(world) == [("Being worked", None)]
        (assignment,) = world.rows("SELECT id FROM assignment")
        assert _covered(world, str(assignment[0])) == {first}


def test_an_assignment_that_still_has_an_answer_to_give_stays_open(tmp_path: Path) -> None:
    """A second annotator has not answered the sequence that stays, so her assignment goes on."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        world.arrive(act.scene.foreign_take(taker, act.offer))
        act.answer()
        _free(act)
        act.land()

        first = act.offer.sequences[0]
        assert act.answers is not None
        states = {
            str(holder): (str(state), completed)
            for holder, state, completed in world.rows(
                "SELECT holder, state, completed_at FROM assignment"
            )
        }
        assert states[str(act.answers.holder)][0] == "Complete"
        assert states[str(taker)] == ("Issued", None)
        for (column,) in world.rows("SELECT covered_sequences FROM batch_assignment"):
            assert BatchAssignment.read_column(str(column))[0] == {first}


def test_an_assignment_that_covered_only_freed_sequences_completes_with_its_coverage(
    tmp_path: Path,
) -> None:
    """An assignment of nothing is no assignment, so it keeps its coverage and completes (C9)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        rest = act.offer.sequences[1:]
        # A take made after the first sequence was complete covers only the other two.
        with world.own.transaction() as connection:
            (assignment, column) = connection.execute(
                "SELECT id, covered_sequences FROM batch_assignment"
            ).fetchone()
            kept = json.loads(column)
            kept["sequences"] = sorted(str(sequence) for sequence in rest)
            connection.execute(
                "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
                (json.dumps(kept, sort_keys=True, separators=(",", ":")), assignment),
            )
        _free(act)
        act.land()

        assert world.rows("SELECT state FROM assignment") == [("Complete",)]
        assert _covered(world, str(assignment)) == set(rest)


def test_an_assignment_that_covers_no_freed_sequence_keeps_its_state(tmp_path: Path) -> None:
    """The freeing completes the assignments it narrows, not one that it leaves as it was (V8.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        first = act.offer.sequences[0]
        # A take made when the batch held only the first sequence covers none that the freeing ends.
        with world.own.transaction() as connection:
            (assignment, column) = connection.execute(
                "SELECT id, covered_sequences FROM batch_assignment"
            ).fetchone()
            kept = json.loads(column)
            kept["sequences"] = [str(first)]
            connection.execute(
                "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
                (json.dumps(kept, sort_keys=True, separators=(",", ":")), assignment),
            )
        before = _assignments(world)
        _free(act)
        act.land()

        assert before == [("Being worked", None)]
        assert _assignments(world) == before
        assert act.held() == {first}


def test_a_take_that_still_waits_is_no_assignment_that_the_freeing_found(tmp_path: Path) -> None:
    """Her computer keeps a take at once, but only the takes that arrived are judged (D-370)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        written = len(world.outbox.appended)
        world.service.take_batch(taker, act.offer.batch)
        _free(act)
        act.land(written + 1)

        waiting = world.rows(
            "SELECT a.state, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ?",
            str(taker),
        )
        ((state, column),) = waiting
        assert state == "Issued"
        assert BatchAssignment.read_column(str(column))[0] == set(act.offer.sequences)
