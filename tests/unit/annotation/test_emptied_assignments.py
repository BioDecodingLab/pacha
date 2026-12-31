"""Unit tests of the completion of an assignment that a record leaves with nothing to answer.

Other people's answers, a new version of the rule or a discard may end every wait that a review
batch or an escalation holds (UC-16 V14, UC-19 E7). The holder's own answer never completes her
review batch, which ends by her choice (UC-16 V6).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.emptied import EmptiedAssignments
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AssignmentState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.answers import START
from tests.support.consensus import ActivityAwareExperts, FakeExperts
from tests.support.records import sample_record
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

_STATE_OF = "SELECT state, completed_at FROM assignment WHERE holder = ?"
_SETTLED_BY = (
    "SELECT e.settled_by FROM escalation e JOIN assignment a ON a.id = e.id WHERE a.holder = ?"
)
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
        working = emptied.with_work_left(scene.fields, _ARRIVAL)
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
        EmptiedAssignments(connection).complete(working, record, _ARRIVAL, hers=())

    ((found, completed_at),) = world.rows(_STATE_OF, str(scene.expert))
    assert found == state.value
    stamp = to_column(_ARRIVAL.stamp) if state is AssignmentState.COMPLETE else None
    assert completed_at == stamp


_BEFORE = START - dt.timedelta(days=1)
"""The start of the grants of a scene, whose records arrived before every other record."""
_GRANTED = ArrivalKey(_BEFORE, RecordId(uuid.UUID(int=0)))


@dataclass(frozen=True)
class _Colleague:
    """The person who shares the reviews with the expert of a scene.

    Attributes:
        role: The role that she holds.
        joined: The first instant of her role, when its record arrived too.
        is_active: Whether no coordinator set her inactive; an inactive person keeps her role.
    """

    role: Role = Role.EXPERT
    joined: dt.datetime = _BEFORE
    is_active: bool = True


@pytest.mark.parametrize(
    ("beside", "show_arrives", "state"),
    [
        (_Colleague(role=Role.SPECIALIST), True, AssignmentState.ISSUED),
        (_Colleague(), True, AssignmentState.COMPLETE),
        (_Colleague(), False, AssignmentState.ISSUED),
        (_Colleague(joined=START + dt.timedelta(days=9)), True, AssignmentState.ISSUED),
        (_Colleague(is_active=False), True, AssignmentState.ISSUED),
    ],
    ids=[
        "she is the only expert, beside a specialist",
        "another expert is active",
        "another expert is active, and her show still waits",
        "another expert joins after the discard arrived",
        "the other expert is inactive",
    ],
)
def test_a_field_that_she_showed_keeps_her_review_batch_open_while_she_is_the_only_expert(
    tmp_path: Path, beside: _Colleague, *, show_arrives: bool, state: AssignmentState
) -> None:
    experts = ActivityAwareExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue = ReviewQueue.take(world, doubts=2)
        scene, votes = queue.scene, ReviewVotes(queue)
        flagged, showed = scene.fields
        experts.organisation = world.people.organisation
        experts.grants.append((scene.expert, Role.EXPERT, _BEFORE, _GRANTED))
        colleague = experts.grant(beside.role, beside.joined)
        if not beside.is_active:
            experts.inactive.add(colleague)
        coordinator = scene.another_expert(Role.COORDINATOR)
        flag = votes.flag(queue.flagger, "the ears are hidden", row=flagged)
        world.service.open_field_answers(scene.expert, {showed})
        if show_arrives:
            world.arrive(*world.outbox.appended[-1])

        world.arrive(votes.discard(coordinator, flag))

        ((found, _),) = world.rows(_STATE_OF, str(scene.expert))
    assert found == state.value


def test_the_end_of_the_wait_on_a_field_that_she_showed_completes_the_batch_of_the_only_expert(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue = ReviewQueue.take(world, doubts=1)
        scene, votes = queue.scene, ReviewVotes(queue)
        experts.organisation = world.people.organisation
        experts.grants.append((scene.expert, Role.EXPERT, _BEFORE, _GRANTED))
        coordinator = scene.another_expert(Role.COORDINATOR)
        flag = votes.flag(queue.flagger, "the ears are hidden")
        world.service.open_field_answers(scene.expert, {scene.field})
        world.arrive(*world.outbox.appended[-1])

        world.arrive(votes.discard(coordinator, flag))

        ((found, _),) = world.rows(_STATE_OF, str(scene.expert))
    assert found == AssignmentState.COMPLETE.value


@pytest.mark.parametrize(
    "read_experts",
    [lambda: None, FakeExperts],
    ids=["no reader of the experts is wired", "no record that names her has arrived"],
)
def test_a_field_that_she_showed_keeps_no_batch_open_while_pacha_cannot_tell_who_is_an_expert(
    queue: ReviewQueue, read_experts: Callable[[], FakeExperts | None]
) -> None:
    world, scene = queue.world, queue.scene
    doubted, showed = scene.fields
    world.service.open_field_answers(scene.expert, {showed})
    world.arrive(*world.outbox.appended[-1])

    with world.own.transaction() as connection:
        emptied = EmptiedAssignments(connection, read_experts())
        working = emptied.with_work_left([doubted], _ARRIVAL)
        connection.execute(
            "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
            (str(doubted),),
        )
        emptied.complete(working, sample_record(), _ARRIVAL, hers=())

    ((found, _),) = world.rows(_STATE_OF, str(scene.expert))
    assert found == AssignmentState.COMPLETE.value


def test_other_answers_leave_a_review_batch_open_while_the_take_waits(queue: ReviewQueue) -> None:
    # Only the taker's computer holds the row of a take that waits, so a completion there would
    # part it from every other computer (C52 of D-1079).
    world, scene = queue.world, queue.scene
    taker = scene.another_expert()
    world.service.take_batch(taker, scene.offer.batch)

    with world.own.transaction() as connection:
        emptied = EmptiedAssignments(connection)
        working = emptied.with_work_left(scene.fields, _ARRIVAL)
        connection.execute("UPDATE review_queue_entry SET waiting = 0")
        emptied.complete(working, sample_record(), _ARRIVAL, hers=())

    assert world.rows(_STATE_OF, str(taker)) == [(AssignmentState.ISSUED.value, None)]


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
        discard = ReviewVotes(queue).discard(coordinator, flag)
        world.arrive(discard)
        if arrives == "after":
            world.arrive(*escalation)

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
        settled_by = world.rows(_SETTLED_BY, str(specialist))
    (issued,) = (record for record in escalation if record.type == "Escalation")
    last = discard if arrives == "before" else issued
    assert found == AssignmentState.COMPLETE.value
    # The record that arrives last tells the person named and the expert (UC-19 E7.1).
    assert settled_by == [(str(last.identifier),)]


@pytest.mark.parametrize(
    ("arrived", "state"),
    [(True, AssignmentState.COMPLETE), (False, AssignmentState.ISSUED)],
    ids=["arrived", "waiting in her outbox"],
)
def test_other_answers_settle_an_escalation_only_once_it_arrived(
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
            working = emptied.with_work_left([scene.field], _ARRIVAL)
            hers = emptied.escalations_with_work(specialist, _ARRIVAL)
            # Other people's answers end the wait of the escalated field.
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                (str(scene.field),),
            )
            settling = sample_record()
            emptied.complete(working, settling, _ARRIVAL, hers=hers)

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
        settled_by = world.rows(_SETTLED_BY, str(specialist))
    assert found == state.value
    # The shell tells her and the expert by this record that no answer is needed (UC-19 E7.1).
    assert settled_by == [(str(settling.identifier) if arrived else None,)]


def test_an_escalation_that_closed_before_its_last_field_settles_by_no_record(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, specialist = _escalated(world, experts)
        world.arrive(*world.outbox.appended[-1])
        with world.own.transaction() as connection:
            emptied = EmptiedAssignments(connection)
            working = emptied.with_work_left([queue.scene.field], _ARRIVAL)
            # The record's own handler closed the escalation, and took its last field with it.
            connection.execute(
                "UPDATE assignment SET state = ? WHERE holder = ?",
                (AssignmentState.CANCELLED.value, str(specialist)),
            )
            connection.execute("UPDATE review_queue_entry SET waiting = 0")
            emptied.complete(working, sample_record(), _ARRIVAL, hers=())

        ((found, _),) = world.rows(_STATE_OF, str(specialist))
        settled_by = world.rows(_SETTLED_BY, str(specialist))
    # The closing tells her in its own words, so she hears of the escalation once.
    assert (found, settled_by) == (AssignmentState.CANCELLED.value, [(None,)])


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
        discard = ReviewVotes(queue).discard(scene.another_expert(Role.COORDINATOR), flag)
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
        settled_by = world.rows(_SETTLED_BY, str(holder))
    # She did not give back every field, so the escalation is Complete (UC-19 E8.2).
    assert found == AssignmentState.COMPLETE.value
    # The discard settles what is left when it comes last. Her own act tells her nothing new.
    assert settled_by == [(None if discard_first else str(discard.identifier),)]


def test_a_holder_who_ends_the_doubt_as_a_coordinator_settles_her_escalation(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _escalated(world, experts)
        world.arrive(*world.outbox.appended[-1])
        world.people.give(holder, Role.SPECIALIST, Role.COORDINATOR)
        votes = ReviewVotes(queue)
        flag = votes.flag(queue.flagger, "the ears are hidden", row=queue.scene.field)
        discard = votes.discard(holder, flag)

        world.arrive(discard)

        ((found, _),) = world.rows(_STATE_OF, str(holder))
        settled_by = world.rows(_SETTLED_BY, str(holder))
    # She answered nothing, so she and the expert are told as after anyone's discard (UC-19 E7.1).
    assert (found, settled_by) == (AssignmentState.COMPLETE.value, [(str(discard.identifier),)])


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


def _show_the_second_escalated_field(
    world: PartitionWorld, experts: FakeExperts
) -> tuple[ReviewQueue, PersonId]:
    # The expert who holds an escalation of two fields is a coordinator too, and the only expert.
    queue, holder = _escalated(world, experts, fields=2, role=Role.EXPERT)
    world.arrive(*world.outbox.appended[-1])
    experts.grants.append((holder, Role.EXPERT, _BEFORE, _GRANTED))
    world.people.give(holder, Role.EXPERT, Role.COORDINATOR)
    world.service.open_field_answers(holder, {queue.scene.fields[1]})
    world.arrive(*world.outbox.appended[-1])
    world.clock.advance(dt.timedelta(hours=1))
    return queue, holder


@pytest.mark.parametrize("act", ["answers", "gives back"])
def test_the_only_expert_completes_her_escalation_by_her_act_on_the_last_field_which_she_showed(
    tmp_path: Path, act: str
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _show_the_second_escalated_field(world, experts)
        scene, votes = queue.scene, ReviewVotes(queue)
        coordinator = scene.another_expert(Role.COORDINATOR)
        flag = votes.flag(queue.flagger, "the ears are hidden", row=scene.fields[0])
        world.arrive(votes.discard(coordinator, flag))
        ((before, _),) = world.rows(_STATE_OF, str(holder))

        if act == "answers":
            world.service.record_answer(holder, scene.fields[1], scene.value_answer())
        else:
            world.service.give_back_field(holder, scene.fields[1], "the tail is hidden")
        world.arrive(*world.outbox.appended[-1])

        ((after, _),) = world.rows(_STATE_OF, str(holder))
    assert (before, after) == (AssignmentState.ISSUED.value, AssignmentState.COMPLETE.value)


def test_a_replacement_leaves_out_a_field_that_the_only_expert_showed(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        queue, holder = _show_the_second_escalated_field(world, experts)
        ((held,),) = world.rows("SELECT id FROM assignment WHERE holder = ?", str(holder))

        with world.own.transaction() as connection:
            emptied = EmptiedAssignments(connection, experts)
            handed_on = emptied.waiting_fields(AssignmentId(uuid.UUID(str(held))), holder)

    assert handed_on == {queue.scene.fields[0]}


def test_her_escalation_on_that_still_waits_leaves_her_escalation_open(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world, doubts=1)
        scene = queue.scene
        holder, specialist = scene.another_expert(), scene.another_expert(Role.SPECIALIST)
        doubt = Doubt(reason=None, text=None)
        world.service.escalate_fields(scene.expert, {scene.field}, doubt, holder)
        world.arrive(*world.outbox.appended[-1])
        with world.own.transaction() as connection:
            working = EmptiedAssignments(connection).with_work_left([scene.field], _ARRIVAL)
        world.clock.advance(dt.timedelta(hours=1))
        # She escalates the field on, and the record waits on her computer alone (C52 of D-1079).
        world.service.escalate_fields(holder, {scene.field}, doubt, specialist)

        with world.own.transaction() as connection:
            EmptiedAssignments(connection).complete(working, sample_record(), _ARRIVAL, hers=())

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

        world.arrive(ReviewVotes(queue).discard(scene.another_expert(Role.COORDINATOR), flag))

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
