"""Unit tests of the completion of an assignment that a record leaves with nothing to answer.

Other people's answers, a new version of the rule or a discard may end every wait that a review
batch or an escalation holds (UC-16 V14, UC-19 E7). The holder's own answer never completes her
review batch, which ends by her choice (UC-16 V6).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.emptied import EmptiedAssignments
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AssignmentState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import KEY, PartitionWorld
from tests.support.answers import START
from tests.support.consensus import FakeExperts
from tests.support.records import sample_record
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

_STATE_OF = "SELECT state, completed_at FROM assignment WHERE holder = ?"
_ARRIVAL = ArrivalKey(START + dt.timedelta(days=3), RecordId(uuid.UUID(int=7)))


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world, doubts=2)


@pytest.mark.parametrize(
    ("still", "state"),
    [
        (None, AssignmentState.COMPLETE),
        ("waiting", AssignmentState.ISSUED),
        ("in repair", AssignmentState.ISSUED),
        ("answered by her, not arrived", AssignmentState.BEING_WORKED),
        ("flagged by her, not arrived", AssignmentState.BEING_WORKED),
    ],
    ids=[
        "nothing left",
        "a field waits",
        "a field in repair",
        "her answer still waits",
        "her flag still waits",
    ],
)
def test_a_record_that_takes_the_last_field_completes_the_review_batch(
    queue: ReviewQueue, still: str | None, state: AssignmentState
) -> None:
    world, scene = queue.world, queue.scene
    with world.own.transaction() as connection:
        emptied = EmptiedAssignments(connection)
        working = emptied.with_work_left(scene.fields)
        kept = None if still is None else str(scene.fields[1])
        hers = still is not None and still.endswith("by her, not arrived")
        connection.execute(
            "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence IS NOT ?",
            (kept if still == "waiting" or hers else None,),
        )
        if still == "in repair":
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 1 WHERE field_of_a_sequence = ?", (kept,)
            )
            connection.execute(
                "INSERT INTO sequence_repair (sequence, in_repair, returned_at)"
                " VALUES (?, 1, NULL)",
                (str(scene.offer.sequences[1]),),
            )
    if still is not None and still.endswith("by her, not arrived"):
        world.service.record_answer(scene.expert, scene.fields[1], scene.value_answer())
    if still == "flagged by her, not arrived":
        with world.own.transaction() as connection:
            connection.execute("UPDATE answer SET flagged = 1")

    with world.own.transaction() as connection:
        record = world.outbox.appended[-1][-1]
        EmptiedAssignments(connection).complete(working, record, _ARRIVAL)

    ((found, completed_at),) = world.rows(_STATE_OF, str(scene.expert))
    assert found == state.value
    stamp = to_column(_ARRIVAL.stamp) if state is AssignmentState.COMPLETE else None
    assert completed_at == stamp


def test_her_own_answers_to_the_last_fields_leave_the_review_batch_open(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world, doubts=1)
        scene = queue.scene

        world.service.record_answer(scene.expert, scene.field, scene.value_answer())
        world.arrive(*world.outbox.appended[-1])

        ((found, _),) = world.rows(_STATE_OF, str(scene.expert))
    assert found != AssignmentState.COMPLETE.value


def _escalated(
    world: PartitionWorld, experts: FakeExperts, fields: int = 1, role: Role = Role.SPECIALIST
) -> tuple[ReviewQueue, PersonId]:
    # The expert escalates the first doubtful fields to a specialist, or to another expert; the
    # record waits.
    experts.organisation = world.people.organisation
    queue = ReviewQueue.take(world, doubts=2)
    scene = queue.scene
    specialist = scene.another_expert(role)
    world.service.escalate_fields(
        scene.expert, set(scene.fields[:fields]), Doubt(reason=None, text=None), specialist
    )
    return queue, specialist


def _discard(world: PartitionWorld, coordinator: PersonId, flag: object) -> Record:
    # A coordinator discards an annotator's flag, which made its field doubtful.
    return make_record(
        world.clock,
        record_type="Discard",
        version=1,
        author=coordinator,
        key=KEY,
        body={
            "answers": [str(flag)],
            "discarded_at": str(to_column(world.clock.now())),
            "reason": "the card was mislabelled",
        },
    )


@pytest.mark.parametrize(
    "arrives", ["before", "after"], ids=["a discard after", "a discard before"]
)
def test_an_escalation_whose_doubt_ends_completes_in_either_order_of_arrival(
    tmp_path: Path, arrives: str
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, specialist = _escalated(world, experts)
        scene = queue.scene
        escalation = world.outbox.appended[-1]
        coordinator = scene.another_expert(Role.COORDINATOR)
        flag = ReviewVotes(queue).flag(queue.flagger, "the ears are hidden", row=scene.field)
        if arrives == "before":
            world.arrive(*escalation)
        world.arrive(_discard(world, coordinator, flag))
        if arrives == "after":
            world.arrive(*escalation)

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
    assert found == AssignmentState.COMPLETE.value


@pytest.mark.parametrize(
    ("arrived", "state"),
    [(True, AssignmentState.COMPLETE), (False, AssignmentState.ISSUED)],
    ids=["arrived", "waiting in her outbox"],
)
def test_other_answers_complete_an_escalation_only_once_it_arrived(
    tmp_path: Path, *, arrived: bool, state: AssignmentState
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, specialist = _escalated(world, experts)
        scene = queue.scene
        if arrived:
            world.arrive(*world.outbox.appended[-1])

        with world.own.transaction() as connection:
            emptied = EmptiedAssignments(connection)
            # The judge reads both sets, the second for a record that the holder herself wrote.
            working = emptied.with_work_left([scene.field])
            working |= emptied.escalations_with_work(specialist)
            # Other people's answers end the wait of the escalated field.
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                (str(scene.field),),
            )
            emptied.complete(working, sample_record(), _ARRIVAL)

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
    assert found == state.value


@pytest.mark.parametrize("act", ["answers", "gives back", "escalates on"])
@pytest.mark.parametrize("discard_first", [True, False], ids=["discard first", "her act first"])
def test_her_act_on_the_one_field_that_still_waits_completes_her_escalation(
    tmp_path: Path, *, discard_first: bool, act: str
) -> None:
    experts = FakeExperts()
    # Only an expert escalates a field on; a specialist answers or gives back (UC-19 QA-5).
    role = Role.EXPERT if act == "escalates on" else Role.SPECIALIST
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _escalated(world, experts, fields=2, role=role)
        scene = queue.scene
        world.arrive(*world.outbox.appended[-1])
        flag = ReviewVotes(queue).flag(queue.flagger, "the ears are hidden", row=scene.field)
        discard = _discard(world, scene.another_expert(Role.COORDINATOR), flag)
        if discard_first:
            world.arrive(discard)
        world.clock.advance(dt.timedelta(hours=1))

        if act == "answers":
            world.service.record_answer(holder, scene.fields[1], scene.value_answer())
        elif act == "gives back":
            world.service.give_back_field(holder, scene.fields[1], "the tail is hidden")
        else:
            doubt = Doubt(reason=None, text=None)
            named = scene.another_expert(Role.SPECIALIST)
            world.service.escalate_fields(holder, {scene.fields[1]}, doubt, named)
        world.arrive(*world.outbox.appended[-1])
        if not discard_first:
            world.arrive(discard)

        ((found, _),) = world.rows(_STATE_OF, str(holder))
    # She did not give back every field, so the escalation is Complete (UC-19 E8.2).
    assert found == AssignmentState.COMPLETE.value


@pytest.mark.parametrize(
    ("act", "role", "state"),
    [
        ("gives back", Role.SPECIALIST, AssignmentState.HANDED_BACK),
        ("escalates on", Role.EXPERT, AssignmentState.COMPLETE),
    ],
    ids=["gives back", "escalates on"],
)
def test_her_act_on_every_field_closes_her_escalation_as_the_act_says(
    tmp_path: Path, *, act: str, role: Role, state: AssignmentState
) -> None:
    # The field still waits in the queue before her act, so the judge reads her escalation as one
    # with work left.
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _escalated(world, experts, role=role)
        scene = queue.scene
        world.arrive(*world.outbox.appended[-1])
        world.clock.advance(dt.timedelta(hours=1))
        made_at = world.clock.now()

        if act == "gives back":
            world.service.give_back_field(holder, scene.field, "the tail is hidden")
        else:
            doubt = Doubt(reason=None, text=None)
            named = scene.another_expert(Role.SPECIALIST)
            world.service.escalate_fields(holder, {scene.field}, doubt, named)
        world.arrive(*world.outbox.appended[-1])

        ((found, completed_at),) = world.rows(_STATE_OF, str(holder))
    # A give-back of every field leaves no stamp, and an escalation on keeps the act's time.
    stamp = to_column(made_at) if state is AssignmentState.COMPLETE else None
    assert (found, completed_at) == (state.value, stamp)


def test_her_escalation_on_that_still_waits_leaves_her_escalation_open(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world, doubts=1)
        scene = queue.scene
        holder, specialist = scene.another_expert(), scene.another_expert(Role.SPECIALIST)
        doubt = Doubt(reason=None, text=None)
        world.service.escalate_fields(scene.expert, {scene.field}, doubt, holder)
        world.arrive(*world.outbox.appended[-1])
        with world.own.transaction() as connection:
            working = EmptiedAssignments(connection).with_work_left([scene.field])
        world.clock.advance(dt.timedelta(hours=1))
        # She escalates the field on, and the record waits on her computer alone (C52 of D-1079).
        world.service.escalate_fields(holder, {scene.field}, doubt, specialist)

        with world.own.transaction() as connection:
            EmptiedAssignments(connection).complete(working, sample_record(), _ARRIVAL)

        ((found, _),) = world.rows(_STATE_OF, str(holder))
    assert found == AssignmentState.ISSUED.value


def test_each_of_her_escalations_completes_over_its_own_fields_alone(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _escalated(world, experts)
        scene = queue.scene
        world.arrive(*world.outbox.appended[-1])
        doubt = Doubt(reason=None, text=None)
        world.service.escalate_fields(scene.expert, {scene.fields[1]}, doubt, holder)
        world.arrive(*world.outbox.appended[-1])
        flag = ReviewVotes(queue).flag(queue.flagger, "the ears are hidden", row=scene.field)

        world.arrive(_discard(world, scene.another_expert(Role.COORDINATOR), flag))

        states = sorted(str(state) for state, _ in world.rows(_STATE_OF, str(holder)))
    # The field of the other escalation still waits, which leaves the first one complete.
    assert states == [AssignmentState.COMPLETE.value, AssignmentState.ISSUED.value]


def test_her_escalation_with_a_field_that_has_not_arrived_stays_open(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, specialist = _escalated(world, experts, fields=2)
        scene = queue.scene
        world.arrive(*world.outbox.appended[-1])
        with world.own.transaction() as connection:
            # The record of the second field has not arrived on this computer (C52 of D-1079).
            connection.execute(
                "DELETE FROM field_of_a_sequence WHERE id = ?", (str(scene.fields[1]),)
            )

        world.service.record_answer(specialist, scene.field, scene.value_answer())
        world.arrive(*world.outbox.appended[-1])

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
    assert found == AssignmentState.BEING_WORKED.value


@pytest.mark.parametrize("flagged", [False, True], ids=["an answer", "a flagged answer"])
def test_her_answer_that_is_not_counted_leaves_her_escalation_open(
    tmp_path: Path, *, flagged: bool
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, specialist = _escalated(world, experts)
        scene = queue.scene
        # A flag stands only while an expert is on hand when it arrives (D-273), so the doubt of
        # the field outlives the judgement of her answer.
        experts.grant(Role.EXPERT, START - dt.timedelta(days=1))
        annotator = scene.another_expert(Role.ANNOTATOR)
        ReviewVotes(queue).flag(annotator, "unsure", row=scene.field)
        world.arrive(*world.outbox.appended[-1])

        world.service.record_answer(specialist, scene.field, scene.value_answer())
        if flagged:
            # No answer through an escalation carries a flag, so the scene sets it by hand.
            with world.own.transaction() as connection:
                connection.execute("UPDATE answer SET flagged = 1")
        for record in world.outbox.appended[-1]:
            world.arrive(record, verdict=Verdict.NOT_COUNTED)

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
    assert found == AssignmentState.ISSUED.value
