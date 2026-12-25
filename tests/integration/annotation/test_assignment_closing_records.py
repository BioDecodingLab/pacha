"""The records of a cancelled assignment and of a discard, over the real SQLite file and a file.

The tests run the two commands of UC-07 through the real outbox, bus and subscriber. The records
of each act leave in a signed record file that the Rust check accepts, and a replay of the arrived
records into an empty file gives the live rows in every order that the records of one act may
reach a computer (D-581, D-1046, C52 of D-1079, D-1091). The closing of an escalation also keeps
the fields that still wait, and ``AssignmentView`` gives the Desktop shell those fields and the
expert who escalated them, through each replacement (UC-19 E10.1).
"""

import datetime as dt
import itertools
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ClosedAssignment
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.assignment_acts import AssignmentActScene
from tests.support.discards import discard_record
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes


@pytest.mark.parametrize(
    ("command", "kinds"),
    [("cancel", ["Cancellation", "Discard"]), ("discard", ["Discard"])],
)
def test_the_records_of_the_act_leave_in_a_signed_file_and_rebuild_the_live_rows(
    command: str, kinds: list[str], tmp_path: Path
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "live", key=signer.key) as world:
        scene = AssignmentActScene.open(world, complete=command == "discard", together=False)
        scene.act.together = True  # Only the last act lands as one file, as the replay expects.
        getattr(scene, command)(scene.listed)
        scene.act.land()

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

        assert checked.verdict is FileVerdict.ACCEPTED
        assert sorted(kind for kind in (r.type for r in checked.waiting) if kind in kinds) == kinds
        *earlier, last = world.outbox.appended
        before = [record for act in earlier for record in act]
        digest = database_digest(world.own.connection)
        # The records of one act share a file, and a file's records sort at random (D-1091), so
        # a replay that hands them in either order must rebuild the live rows.
        for number, order in enumerate(itertools.permutations(last)):
            fresh = tmp_path / f"replay-{number}-{uuid.uuid4()}"
            assert replayed_digest(fresh, [*before, *order], live=world, one_file=last) == digest


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world, doubts=4)


def _view(world: PartitionWorld) -> AssignmentView:
    return AssignmentView(OwnerFile.of(world.folder, Module.ANNOTATION))


def _land_act(world: PartitionWorld) -> Record:
    # The last act wrote one record, which arrives and counts.
    (record,) = world.outbox.appended[-1]
    world.arrive(record)
    return record


def _replace(queue: ReviewQueue, issued: Record, named: PersonId) -> Record:
    # A coordinator replaces the holder of the escalation that the record issued. The new
    # escalation takes the identifier of the act's own record (D-544).
    world, coordinator = queue.world, queue.scene.another_expert(Role.COORDINATOR)
    world.clock.advance(dt.timedelta(minutes=1))
    replaced = AssignmentId(issued.identifier)
    world.service.reassign_assignment(coordinator, replaced, named, "de viaje", set())
    return _land_act(world)


def test_the_closing_of_an_escalation_keeps_the_fields_that_still_wait_for_its_holder(
    queue: ReviewQueue,
) -> None:
    world, scene, votes = queue.world, queue.scene, ReviewVotes(queue)
    undoubted, answered, *waiting = scene.fields
    specialist, coordinator = map(scene.another_expert, (Role.SPECIALIST, Role.COORDINATOR))
    escalation = scene.escalation_record(specialist, *scene.fields)
    world.arrive(escalation)
    # The doubt of one field ends before she answers, so it goes back to no queue (UC-19 E7).
    flag = votes.flag(queue.flagger, "the ears are hidden", row=undoubted)
    world.arrive(votes.discard(coordinator, flag))
    world.service.record_answer(specialist, answered, scene.value_answer())
    world.arrive(*world.outbox.appended[-1])

    assignment = AssignmentId(escalation.identifier)
    world.service.cancel_assignment(coordinator, assignment, "de viaje", set())
    cancellation = _land_act(world)

    # The order of the identifiers gives every computer the same row.
    assert _view(world).closed_by(cancellation.identifier) == ClosedAssignment(
        assignment, specialist, escalation.author, fields=tuple(sorted(waiting, key=str))
    )


def test_the_closing_of_a_review_batch_keeps_none_of_the_fields_that_wait_in_it(
    queue: ReviewQueue,
) -> None:
    world, scene = queue.world, queue.scene
    coordinator = scene.another_expert(Role.COORDINATOR)

    world.service.cancel_assignment(coordinator, scene.assignment, "de viaje", set())
    cancellation = _land_act(world)

    # Nobody escalated the batch's fields, so its notice names the batch alone (UC-16 E8.1).
    assert _view(world).closed_by(cancellation.identifier) == ClosedAssignment(
        scene.assignment, scene.expert, escalating_expert=None
    )


def test_each_replacement_of_an_escalation_names_the_expert_who_escalated_and_the_fields_handed_on(
    queue: ReviewQueue,
) -> None:
    world, scene = queue.world, queue.scene
    votes = ReviewVotes(queue)
    flags = [votes.flag(queue.flagger, "the ears are hidden", row=row) for row in scene.fields]
    holders = [scene.another_expert(Role.SPECIALIST) for _ in range(3)]
    escalated = scene.escalation_record(holders[0], *scene.fields)
    world.arrive(escalated)

    acts = [escalated]
    for named in holders[1:]:
        acts.append(_replace(queue, acts[-1], named))
    settling = discard_record(world, scene.another_expert(Role.COORDINATOR), *flags)
    world.arrive(settling)

    view, escalations = _view(world), [AssignmentId(each.identifier) for each in acts]
    handed_on = tuple(sorted(scene.fields, key=str))
    # The coordinator issued the second and the third, and the expert escalated all of them.
    for number, closing in enumerate(acts[1:]):
        assert view.closed_by(closing.identifier) == ClosedAssignment(
            assignment=escalations[number],
            holder=holders[number],
            escalating_expert=escalated.author,
            fields=handed_on,
            successor=escalations[number + 1],
            successor_holder=holders[number + 1],
            successor_fields=handed_on,
        )
    assert view.escalating_expert(escalations[-1]) == escalated.author
    assert view.settled_by(settling.identifier) == (
        ClosedAssignment(escalations[-1], holders[-1], escalated.author),
    )


def test_a_replacement_names_only_the_fields_that_the_person_named_receives(
    queue: ReviewQueue,
) -> None:
    world, scene = queue.world, queue.scene
    answered, flagged, *others = scene.fields
    replaced, named = (scene.another_expert(Role.SPECIALIST) for _ in range(2))
    escalated = scene.escalation_record(replaced, *scene.fields)
    world.arrive(escalated)
    world.service.record_answer(replaced, answered, scene.value_answer())
    world.arrive(*world.outbox.appended[-1])
    ReviewVotes(queue).flag(named, "the tail is hidden", row=flagged)

    closing = _replace(queue, escalated, named)

    closed = _view(world).closed_by(closing.identifier)
    assert closed is not None
    # The flagged field still waited for the person replaced, but the person who flagged it
    # receives the other two alone (UC-19 E6, E10.1).
    assert closed.fields == tuple(sorted([flagged, *others], key=str))
    assert closed.successor_fields == tuple(sorted(others, key=str))


def test_a_replacement_that_arrives_after_the_doubt_ended_settles_the_escalation_it_issues(
    queue: ReviewQueue,
) -> None:
    world, scene, votes = queue.world, queue.scene, ReviewVotes(queue)
    doubted, flagged, *_ = scene.fields
    replaced, named = (scene.another_expert(Role.SPECIALIST) for _ in range(2))
    coordinator = scene.another_expert(Role.COORDINATOR)
    escalated = scene.escalation_record(replaced, doubted, flagged)
    world.arrive(escalated)
    flag = votes.flag(queue.flagger, "the ears are hidden", row=doubted)
    # The person named flagged the second field, so she receives the first alone (UC-19 E6). The
    # second still waits for the person replaced, which keeps the escalation open to replace.
    votes.flag(named, "the tail is hidden", row=flagged)
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.reassign_assignment(
        coordinator, AssignmentId(escalated.identifier), named, "de viaje", set()
    )
    (replacement,) = world.outbox.appended[-1]

    world.arrive(votes.discard(coordinator, flag), replacement)

    # The replacement arrives last, so it tells the person named and the expert (UC-19 E7.1).
    assert _view(world).settled_by(replacement.identifier) == (
        ClosedAssignment(AssignmentId(replacement.identifier), named, escalated.author),
    )
