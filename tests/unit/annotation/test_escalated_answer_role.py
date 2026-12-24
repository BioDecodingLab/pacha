"""Unit tests of the role that an escalated answer keeps once it arrives.

An escalation goes to an expert or a specialist by name, so only the holder's grant when her answer
arrives tells the role, and with it the weight of her vote (D-270, D-371).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.box_records import FieldOfASequenceHandler
from pacha.annotation.consensus.field_states import RoleAtArrival
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.answers import START
from tests.support.consensus import FakeExperts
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
        " an escalated answer in the role of its holder's grant"
    )
