"""Unit tests of the role that an escalated answer keeps once it arrives.

An escalation goes to an expert or a specialist by name, so only the holder's grant when her answer
arrives tells the role, and with it the weight of her vote (D-270, D-371).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.box_records import FieldOfASequenceHandler
from pacha.annotation.consensus.field_states import RoleAtArrival, RoleOfLateAnswers
from pacha.annotation.late_answers import (
    LATE_ACTS_DECISION,
    LateActsDecisionHandler,
    decided_answers,
)
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AssignmentState, NotCountedReason, Role
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.answers import START
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts
from tests.support.records import sample_record
from tests.support.review_answers import ReviewScene

_ROLE_OF_HER_ANSWER = "SELECT author_role FROM answer WHERE classified_by = ?"


@pytest.mark.parametrize(
    ("granted", "kept"),
    [
        ((Role.SPECIALIST,), Role.SPECIALIST),
        ((Role.EXPERT,), Role.EXPERT),
        ((Role.SPECIALIST, Role.EXPERT), Role.EXPERT),
        ((), None),
    ],
    ids=["specialist", "expert", "both grants", "no grant"],
)
def test_an_escalated_answer_keeps_the_role_of_her_grant_at_its_arrival(
    tmp_path: Path, granted: tuple[Role, ...], kept: Role | None
) -> None:
    experts = FakeExperts()
    since = START - dt.timedelta(days=1)
    landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        experts.organisation = world.people.organisation
        scene = ReviewScene.take(world)
        holder: PersonId = scene.another_expert(Role.SPECIALIST)
        experts.grants += [(scene.expert, Role.EXPERT, since, landed)]
        experts.grants += [(holder, role, since, landed) for role in granted]
        world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text=None), holder
        )
        world.arrive(*world.outbox.appended[-1])
        before = len(world.outbox.appended)

        world.service.record_answer(holder, scene.field, scene.value_answer())
        world.arrive(*(each for batch in world.outbox.appended[before:] for each in batch))

        found = world.rows(_ROLE_OF_HER_ANSWER, str(holder))
    assert found == [(None if kept is None else kept.value,)]


@pytest.mark.parametrize(
    ("counted_by", "kept"),
    [
        (None, None),
        ("a decision that came first", Role.SPECIALIST),
        ("a later decision", Role.SPECIALIST),
        ("its copy", Role.SPECIALIST),
    ],
)
# pylint: disable-next=too-many-locals  # One scene has these parts.
def test_an_answer_that_came_after_her_role_ended_votes_in_it_only_once_a_coordinator_counts_it(
    tmp_path: Path, counted_by: str | None, kept: Role | None
) -> None:
    # She may keep another role, so the arrival check counts the answer without any decision. The
    # answer then has no specialist's vote (UC-36 V2). A coordinator who counts it gives it the
    # role that was asked (CE-7).
    experts = FakeExperts()
    since = START - dt.timedelta(days=1)
    landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        experts.organisation = world.people.organisation
        scene = ReviewScene.take(world)
        holder = scene.another_expert(Role.SPECIALIST)
        experts.grants += [(scene.expert, Role.EXPERT, since, landed)]
        experts.grants += [(holder, Role.SPECIALIST, since, landed)]
        world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text=None), holder
        )
        world.arrive(*world.outbox.appended[-1])
        ((issued,),) = world.rows("SELECT issued_at FROM assignment WHERE holder = ?", str(holder))
        before = len(world.outbox.appended)
        world.service.record_answer(holder, scene.field, scene.value_answer())
        ((answer,),) = world.rows("SELECT id FROM answer WHERE classified_by = ?", str(holder))
        ended = dt.datetime.fromisoformat(str(issued)) + dt.timedelta(microseconds=1)
        experts.remove(holder, ArrivalKey(ended, RecordId(uuid.UUID(int=0))))
        decision = _count_of(str(answer))

        if counted_by == "a decision that came first":
            world.arrive(decision)
        for record in [each for batch in world.outbox.appended[before:] for each in batch]:
            marked = counted_by == "its copy" and str(record.identifier) == answer
            world.arrive(record.model_copy(update={"counted_by_decision": marked}))
        if counted_by == "a later decision":
            _leave_uncounted(world, str(answer))
            world.arrive(decision)

        found = world.rows(_ROLE_OF_HER_ANSWER, str(holder))
    assert found == [(None if kept is None else kept.value,)]


def _count_of(answer: str) -> Record:
    """Make a coordinator's decision that counts one late answer."""
    body = {"records": [answer], "choice": "Count", "folder": "SharedFolder"}
    return sample_record(record_type=LATE_ACTS_DECISION).model_copy(update={"body": body})


def _leave_uncounted(world: PartitionWorld, answer: str) -> None:
    """Take the count of an answer away, as Annotation does with one that breaks a rule."""
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ? WHERE id = ?",
            (NotCountedReason.FAILED_THE_CONSISTENCY_RULES.value, answer),
        )


def test_a_late_answer_that_a_coordinator_counts_completes_its_escalation(tmp_path: Path) -> None:
    # Annotation kept the answer as not counted, so her escalation still waited for it.
    experts = FakeExperts()
    since = START - dt.timedelta(days=1)
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        experts.organisation = world.people.organisation
        scene = ReviewScene.take(world)
        holder = scene.another_expert(Role.SPECIALIST)
        landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
        experts.grants += [(scene.expert, Role.EXPERT, since, landed)]
        experts.grants += [(holder, Role.SPECIALIST, since, landed)]
        reason = Doubt(reason=None, text=None)
        world.service.escalate_fields(scene.expert, {scene.field}, reason, holder)
        world.service.record_answer(holder, scene.field, scene.value_answer())
        world.arrive(*(each for batch in world.outbox.appended[-2:] for each in batch))
        ((answer, assignment),) = world.rows(
            "SELECT id, assignment FROM answer WHERE classified_by = ?", str(holder)
        )
        _leave_uncounted(world, str(answer))
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ? WHERE id = ?",
                (AssignmentState.BEING_WORKED.value, assignment),
            )

        world.arrive(_count_of(str(answer)))

        state = world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
    assert state == [(AssignmentState.COMPLETE.value,)]


def test_an_answer_that_a_decision_counts_again_keeps_the_role_of_its_arrival(
    tmp_path: Path,
) -> None:
    # She answered in time as a specialist and became an expert afterwards. A coordinator discarded
    # the answer and then counted it. It keeps the role that she held when it arrived (D-270).
    experts = FakeExperts()
    since = START - dt.timedelta(days=1)
    first = RecordId(uuid.UUID(int=0))
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        experts.organisation = world.people.organisation
        scene = ReviewScene.take(world)
        holder = scene.another_expert(Role.SPECIALIST)
        experts.grants += [
            (scene.expert, Role.EXPERT, since, ArrivalKey(since, first)),
            (holder, Role.SPECIALIST, since, ArrivalKey(since, first)),
        ]
        reason = Doubt(reason=None, text=None)
        world.service.escalate_fields(scene.expert, {scene.field}, reason, holder)
        world.service.record_answer(holder, scene.field, scene.value_answer())
        world.arrive(*(each for batch in world.outbox.appended[-2:] for each in batch))
        ((answer,),) = world.rows("SELECT id FROM answer WHERE classified_by = ?", str(holder))
        granted = stamp_at(world.minutes)
        experts.grants += [(holder, Role.EXPERT, granted, ArrivalKey(granted, first))]
        _leave_uncounted(world, str(answer))

        world.arrive(_count_of(str(answer)))

        found = world.rows(_ROLE_OF_HER_ANSWER, str(holder))
        counted = world.rows("SELECT counted FROM answer WHERE id = ?", str(answer))
    assert (found, counted) == ([(Role.SPECIALIST.value,)], [(1,)])


def test_a_grant_that_arrives_after_the_answer_gives_the_answer_no_role(tmp_path: Path) -> None:
    experts = FakeExperts()
    since = START - dt.timedelta(days=1)
    later = START + dt.timedelta(days=30)
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        experts.organisation = world.people.organisation
        scene = ReviewScene.take(world)
        holder = scene.another_expert(Role.SPECIALIST)
        experts.grants += [
            (scene.expert, Role.EXPERT, since, ArrivalKey(since, RecordId(uuid.UUID(int=0)))),
            (holder, Role.SPECIALIST, since, ArrivalKey(later, RecordId(uuid.UUID(int=0)))),
        ]
        world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text=None), holder
        )
        world.arrive(*world.outbox.appended[-1])
        before = len(world.outbox.appended)

        world.service.record_answer(holder, scene.field, scene.value_answer())
        world.arrive(*(each for batch in world.outbox.appended[before:] for each in batch))

        found = world.rows(_ROLE_OF_HER_ANSWER, str(holder))
    assert found == [(None,)]


def test_the_reaction_names_the_role_that_an_escalated_answer_keeps(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        step = RoleAtArrival.over(FieldOfASequenceHandler, world.own)

        reaction = step.reaction

    # A file kept by a release without this role replays every record once, by this name.
    assert reaction == (
        "pacha.annotation.box_records.FieldOfASequenceHandler judging"
        " pacha.annotation.restricted_answers.refuse_restricted_answers with"
        " pacha.annotation.consensus.field_states.RoleAtArrival,"
        " an escalated answer in the role of its holder's grant,"
        " or at its issue once a decision counts it"
    )


def test_the_reaction_of_a_decision_names_the_handler_that_counts_its_answers(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        step = RoleOfLateAnswers(LateActsDecisionHandler(world.own), world.own, decided_answers)

        reaction = step.reaction

    # A release that counts an answer in another way replaces the handler, and every file replays.
    assert reaction == (
        "pacha.annotation.late_answers.LateActsDecisionHandler with"
        " pacha.annotation.consensus.field_states.RoleOfLateAnswers over decided_answers"
    )
