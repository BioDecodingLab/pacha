"""Tests of the hand-backs of UC-05: the closing rule, the time limit and who may hand back.

The contract tests of hand_back_assignment and hand_back_overdue_assignments check their
postconditions and X1; these tests check the rules beyond them (D-370, D-511, QA-5).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.closing_records import closing_counts
from pacha.annotation.domain import BatchAssignment, HandBack
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchState,
    HandBackReason,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, PersonId, SequenceId
from pacha.shared_kernel.records import Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import REASON, ActScene
from tests.support.closings import NOTE, TIME_LIMIT, ClosingScene

ISSUED_AT = dt.datetime(2030, 1, 7, 10, 0, tzinfo=dt.UTC)
SECOND = dt.timedelta(seconds=1)


def specialist_assignment(state: AssignmentState) -> BatchAssignment:
    """Make a specialist's assignment of 14 days, issued at 10:00, in a state."""
    made = BatchAssignment(
        AssignmentId(uuid.uuid4()),
        PersonId(uuid.uuid4()),
        PersonId(uuid.uuid4()),
        ISSUED_AT,
        kind=AssignmentKind.REVIEW,
        batch=BatchId(uuid.uuid4()),
        covered_sequences=frozenset({SequenceId(uuid.uuid4())}),
        time_limit=TIME_LIMIT,
    )
    made.state = state
    return made


@pytest.mark.parametrize("assignment", list(AssignmentState))
@pytest.mark.parametrize("batch", list(BatchState))
def test_a_closing_counts_only_on_a_working_assignment_of_a_batch_not_cancelled(
    assignment: AssignmentState, batch: BatchState
) -> None:
    working = assignment in {AssignmentState.ISSUED, AssignmentState.BEING_WORKED}
    assert closing_counts(assignment, batch) is (working and batch is not BatchState.CANCELLED)


@pytest.mark.parametrize(
    ("offset", "overdue"), [(-SECOND, False), (dt.timedelta(0), False), (SECOND, True)]
)
def test_the_time_limit_passes_only_after_its_last_instant(
    offset: dt.timedelta, *, overdue: bool
) -> None:
    now = ISSUED_AT + TIME_LIMIT + offset
    assert specialist_assignment(AssignmentState.BEING_WORKED).is_overdue(now) is overdue


@pytest.mark.parametrize(
    "state", [AssignmentState.COMPLETE, AssignmentState.HANDED_BACK, AssignmentState.CANCELLED]
)
def test_an_assignment_that_no_longer_works_is_never_overdue(state: AssignmentState) -> None:
    assert not specialist_assignment(state).is_overdue(ISSUED_AT + TIME_LIMIT + SECOND)


def test_an_assignment_without_a_time_limit_is_never_overdue() -> None:
    without = specialist_assignment(AssignmentState.ISSUED)
    without.time_limit = None
    assert not without.is_overdue(ISSUED_AT + TIME_LIMIT * 10)


@pytest.mark.parametrize("note", [None, "", "  "])
def test_another_reason_without_a_note_is_refused(note: str | None) -> None:
    with pytest.raises(InvalidInputError, match="needs its note"):
        HandBack.create(
            AssignmentId(uuid.uuid4()), ISSUED_AT, HandBackReason.ANOTHER_REASON, note=note
        )


def test_another_reason_with_a_note_and_any_reason_without_one_are_taken() -> None:
    assignment = AssignmentId(uuid.uuid4())
    noted = HandBack.create(assignment, ISSUED_AT, HandBackReason.ANOTHER_REASON, note=NOTE)
    plain = HandBack.create(assignment, ISSUED_AT, HandBackReason.TOO_HARD)
    assert (noted.body()["note"], plain.body()["note"]) == (NOTE, None)


def test_a_person_cannot_give_the_reason_that_her_time_ran_out() -> None:
    with pytest.raises(InvalidInputError, match="only PACHA"):
        specialist_assignment(AssignmentState.ISSUED).hand_back(
            HandBackReason.HER_TIME_RAN_OUT, None, ISSUED_AT
        )


def test_a_hand_back_changes_nothing_while_its_record_waits(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        scene.hand_back()
        assert (scene.state(), scene.closings()) == ("Issued", [])


def test_a_hand_back_that_the_arrival_check_refuses_changes_nothing(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        records = scene.elsewhere(scene.hand_back)
        world.arrive(*records, verdict=Verdict.NOT_COUNTED)
        assert (scene.state(), scene.closings()) == ("Issued", [])


def test_her_hand_back_that_arrives_after_the_batchs_cancellation_leaves_it_cancelled(
    tmp_path: Path,
) -> None:
    """The second scene of UC-05 E2: her hand-back stays in the history, not counted (E2.1)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        assert act.answers is not None
        assignment = act.answers.assignment
        cancellation = act.cancel_elsewhere(REASON)
        world.service.hand_back_assignment(
            act.answers.holder, assignment, HandBackReason.NO_TIME, None
        )
        world.arrive_in_one_file(*cancellation)
        act.land()

        state = world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
        assert (state, world.rows("SELECT id FROM hand_back")) == ([("Cancelled",)], [])


def test_a_hand_back_does_not_count_once_its_batch_is_cancelled(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        [hers] = scene.elsewhere(scene.hand_back)
        # Only the batch's row says Cancelled, so the closing must read its batch's state.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(scene.offer.batch),)
            )
        scene.arrive(hers)
        assert (scene.state(), scene.closings()) == ("Issued", [])


@pytest.mark.parametrize("unknown", ["keys", "assignment"])
def test_a_hand_back_that_names_no_assignment_here_changes_no_row_and_holds_back_no_record(
    tmp_path: Path, unknown: str
) -> None:
    # The arrival check reads a record's signature and its author's right, not its body, and an
    # assignment whose take lost on arrival leaves no row here (D-370).
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        [hers] = scene.elsewhere(scene.hand_back)
        body = (
            {"assignment": str(scene.assignment)}
            if unknown == "keys"
            else {**hers.body, "assignment": str(uuid.uuid4())}
        )
        scene.arrive(hers.model_copy(update={"identifier": uuid.uuid4(), "body": body}))
        assert (scene.state(), scene.closings()) == ("Issued", [])

        scene.arrive(hers)
        assert [row[0] for row in scene.closings()] == [str(hers.identifier)]


def test_a_hand_back_that_another_person_wrote_does_not_count(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        [hers] = scene.elsewhere(scene.hand_back)
        scene.arrive(hers.model_copy(update={"author": scene.coordinator}))
        assert (scene.state(), scene.closings()) == ("Issued", [])


def test_the_holder_cannot_hand_back_another_persons_assignment(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        with pytest.raises(InvalidInputError, match="another person"):
            world.service.hand_back_assignment(
                scene.coordinator, scene.assignment, HandBackReason.NO_TIME, None
            )
        assert len(world.outbox.appended) == scene.landed


def test_pachas_hand_back_names_the_person_of_this_computer(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        world.service.hand_back_overdue_assignments(scene.overdue_at(SECOND))
        [record] = world.outbox.appended[-1]
        assert (record.author, record.body["note"]) == (scene.coordinator, None)


def test_pacha_hands_back_nothing_before_this_computers_key_has_a_person(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        world.service.hand_back_overdue_assignments(scene.overdue_at(SECOND))
        assert len(world.outbox.appended) == scene.landed


def test_pacha_hands_back_nothing_at_the_limits_last_instant(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        world.service.hand_back_overdue_assignments(scene.overdue_at(dt.timedelta(0)))
        assert len(world.outbox.appended) == scene.landed


def test_pachas_hand_back_that_arrives_before_the_limit_does_not_count(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        moment = scene.overdue_at(SECOND)
        records = scene.elsewhere(lambda: world.service.hand_back_overdue_assignments(moment))
        # The world's own arrivals keep minutes after the start, so the stamp lies 14 days before
        # the limit, as a forged record dated past the limit would arrive.
        world.arrive(*records)
        assert (scene.state(), scene.closings()) == ("Issued", [])


def test_pachas_hand_back_stamped_at_the_limits_last_instant_does_not_count(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        moment = scene.overdue_at(SECOND)
        [overdue] = scene.elsewhere(lambda: world.service.hand_back_overdue_assignments(moment))
        # The notaries stamp the record at the limit's last instant, which is still her time.
        stamp = ArrivalKey(scene.issued_at + TIME_LIMIT, overdue.identifier)
        counted = overdue.model_copy(update={"verdict": Verdict.COUNTS})
        world.history.land(Arrival(stamp, counted, fingerprint_of(encode_record(overdue))))
        world.bus.catch_up()
        assert (scene.state(), scene.closings()) == ("Issued", [])


def test_pachas_hand_back_of_an_assignment_without_a_limit_does_not_count(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "limited") as limited:
        source = ClosingScene.open(limited)
        source.this_computer_belongs_to(source.coordinator)
        limited.service.hand_back_overdue_assignments(source.overdue_at(SECOND))
        [overdue] = limited.outbox.appended[-1]
    with PartitionWorld.open(tmp_path / "unlimited") as world:
        scene = ClosingScene.open(world, time_limit=None)
        body = {**overdue.body, "assignment": str(scene.assignment)}
        scene.arrive(overdue.model_copy(update={"author": scene.coordinator, "body": body}))
        assert (scene.state(), scene.closings()) == ("Issued", [])
