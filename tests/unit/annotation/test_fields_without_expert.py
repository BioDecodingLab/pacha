"""Unit tests of the mark «necesita otro experto o un especialista» after an escalation (D-941).

An expert who passes a field to nobody cannot take it again, so the field needs another expert
while no other one is active (UC-19 V4). A field that went to a person is with that person, and a
new grant of the expert role gives the passed field an expert again.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.annotation.consensus.field_states import ExpertsLeft
from pacha.annotation.domain import Message
from pacha.annotation.doubt_reads import DoubtKey, DoubtRows, RowInReview, passed_to_nobody
from pacha.annotation.subscriber import HeldFieldHandler, ended_holding_rows
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import FieldReaders, FieldState, ReviewReason, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MessageId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, insert_row
from tests.support.consensus import ActivityAwareExperts, FakeExperts, queue_as_disagreeing
from tests.support.offer_scene import OfferScene
from tests.support.review_answers import ReviewScene

if TYPE_CHECKING:
    from pydantic import JsonValue

_MARK = "SELECT needs_another_expert FROM field_of_a_sequence WHERE id = ?"


def _grant(experts: FakeExperts, person: PersonId, role: Role) -> None:
    since = START - dt.timedelta(days=1)
    experts.grants.append((person, role, since, ArrivalKey(since, RecordId(uuid.UUID(int=0)))))


def _scene(world: PartitionWorld, experts: FakeExperts) -> ReviewScene:
    # A review batch whose expert is the one expert on hand, under the first rule of the
    # organisation that the batch's field belongs to.
    scene = ReviewScene.take(world, doubts=1)
    ((found,),) = world.rows(
        "SELECT organisation FROM observation_field WHERE id = ?", str(scene.observation_field)
    )
    organisation = OrganisationId(uuid.UUID(str(found)))
    experts.organisation = organisation
    world.arrive(founding_record(world.clock, organisation=organisation))
    _grant(experts, scene.expert, Role.EXPERT)
    return scene


@pytest.mark.parametrize("last", ["Message", "HeldField"])
@pytest.mark.parametrize(
    ("to_a_person", "marked"),
    [(False, 1), (True, 0)],
    ids=["passed to nobody", "with the person named"],
)
def test_a_field_needs_another_expert_only_once_its_holder_passes_it_to_nobody(
    tmp_path: Path, *, to_a_person: bool, marked: int, last: str
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        named = scene.another_expert(Role.SPECIALIST) if to_a_person else None

        # She escalates on another computer. One file carries her doubt and the end of the
        # holding, which arrive here in either order (D-1091).
        with world.outbox.held() as written:
            world.service.escalate_fields(
                scene.expert, {scene.field}, Doubt(reason=None, text="the tail is hidden"), named
            )
        world.arrive(*sorted(written, key=lambda each: each.type == last))

        ((found,),) = world.rows(_MARK, str(scene.field))
    assert found == marked


def _pass_on(
    world: PartitionWorld,
    scene: ReviewScene,
    *fields: FieldOfASequenceId,
    passer: PersonId | None = None,
) -> None:
    # An expert, the scene's one when none is given, passes fields to nobody, and her records
    # arrive.
    world.service.escalate_fields(
        passer or scene.expert,
        set(fields or (scene.field,)),
        Doubt(reason=None, text="the tail is hidden"),
        None,
    )
    world.arrive(*world.outbox.appended[-1])


def _passers(world: PartitionWorld, field: FieldOfASequenceId) -> frozenset[PersonId]:
    with world.own.transaction() as connection:
        return passed_to_nobody(connection, field)


def _next_batch(world: PartitionWorld, scene: ReviewScene) -> BatchId:
    # A coordinator cuts a new review batch over the scene's field.
    offer = scene.scene.review_batch_over(
        ((scene.sequence, scene.observation_field),), ReviewReason.ANSWERS_DISAGREE
    )
    world.media.sizes[offer.batch] = 1_000
    OfferScene(scene.scene).describe([scene.sequence])
    return offer.batch


def _offered(world: PartitionWorld, expert: PersonId) -> dict[BatchId, int | None]:
    listed = world.service.list_offered_review_batches(expert, local_media_only=False)
    return {each.batch: each.fields_left for each in listed}


def _note(
    world: PartitionWorld, scene: ReviewScene, row: FieldOfASequenceId, author: PersonId
) -> None:
    # A message in the row's conversation that explains no escalation.
    note = Message(
        id=MessageId(new_record_id(world.clock.now())),
        text="the ears look short",
        written_at=world.clock.now(),
        author_role=Role.EXPERT,
        instant=None,
        erased=False,
        sequence=scene.sequence,
        author=author,
        addressed_to=None,
        points_to=None,
        field_of_a_sequence=row,
        field=scene.observation_field,
        flagged_answer=None,
        replies_to=None,
        escalation=None,
    )
    world.arrive(
        make_record(
            world.clock,
            record_type="Message",
            version=1,
            author=author,
            key=KEY,
            body=note.body(),
        )
    )


def _people_record(
    world: PartitionWorld,
    scene: ReviewScene,
    record_type: str,
    person: PersonId,
    role: Role = Role.EXPERT,
) -> Record:
    # A record about a person: a grant of a role, the person's own record or her removal.
    # Only a grant's record names a role.
    named = {"role": role.value} if record_type == "RoleGrant" else {}
    body: dict[str, JsonValue] = {"person": str(person), **named}
    return make_record(
        world.clock, record_type=record_type, version=1, author=scene.expert, key=KEY, body=body
    )


@pytest.mark.parametrize(
    ("role", "marked_after"),
    [(Role.EXPERT, 0), (Role.ANNOTATOR, 1)],
    ids=["an expert's grant", "an annotator's grant"],
)
def test_only_a_grant_of_the_expert_role_judges_a_passed_field_again(
    tmp_path: Path, role: Role, marked_after: int
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        _pass_on(world, scene)
        marked = world.rows(_MARK, str(scene.field))
        second = PersonId(uuid.uuid4())
        _grant(experts, second, Role.EXPERT)

        world.arrive(_people_record(world, scene, "RoleGrant", second, role))

        assert (marked, world.rows(_MARK, str(scene.field))) == ([(1,)], [(marked_after,)])


def test_an_expert_counts_for_a_passed_field_only_while_she_is_active(tmp_path: Path) -> None:
    experts = ActivityAwareExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        second = PersonId(uuid.uuid4())
        _grant(experts, second, Role.EXPERT)
        experts.inactive.add(second)
        _pass_on(world, scene)
        marked = world.rows(_MARK, str(scene.field))
        experts.inactive.clear()

        world.arrive(_people_record(world, scene, "Person", second))

        assert (marked, world.rows(_MARK, str(scene.field))) == ([(1,)], [(0,)])


@pytest.mark.parametrize("record_type", ["RoleGrant", "PersonRemoval"])
def test_a_passed_field_is_listed_once_the_last_other_expert_is_gone(
    tmp_path: Path, record_type: str
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        # A held field reaches a review batch through the queue, whose waiting entry PACHA reads.
        queue_as_disagreeing(world, [scene.field])
        second = PersonId(uuid.uuid4())
        _grant(experts, second, Role.EXPERT)
        _pass_on(world, scene)
        marked = world.rows(_MARK, str(scene.field))
        experts.grants[:] = [each for each in experts.grants if each[0] != second]

        world.arrive(_people_record(world, scene, record_type, second))

        assert (marked, world.rows(_MARK, str(scene.field))) == ([(0,)], [(1,)])


def test_a_passed_field_stays_out_of_the_reach_of_the_one_who_passed_it(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        _grant(experts, PersonId(uuid.uuid4()), Role.EXPERT)
        _pass_on(world, scene)
        ((sequence, field, state),) = world.rows(
            "SELECT sequence, field, state FROM field_of_a_sequence WHERE id = ?", str(scene.field)
        )
        doubt = DoubtKey(
            SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field)))
        )
        row = RowInReview(
            scene.field,
            doubt,
            FieldState(str(state)),
            0,
            needs_another_expert=False,
            waits_in_queue=False,
        )

        with world.own.transaction() as connection:
            work = DoubtRows(connection).work_on([row])

    # The other expert has no escalation of it, so a review batch may offer it to that one.
    assert work[doubt].escalations == frozenset({(scene.field, scene.expert)})


def test_a_refused_end_of_a_holding_forgets_who_passed_the_field(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        holding = "SELECT held, passed_by FROM held_field"
        world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text="the tail is hidden"), None
        )
        while_it_waits = world.rows(holding)

        world.arrive(*world.outbox.appended[-1], verdict=Verdict.NOT_COUNTED)

        assert (while_it_waits, world.rows(holding)) == (
            [(0, str(scene.expert))],
            [(1, None)],
        )


def test_passing_the_field_of_one_animal_passes_no_other_animal(tmp_path: Path) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        second = scene.add_animal()
        _pass_on(world, scene)
        # The answers on the second animal disagree only after her pass, and a new batch holds
        # the field (UC-16 V4).
        queue_as_disagreeing(world, [second])
        scene.close(scene.assignment, "Complete")
        batch = _next_batch(world, scene)

        offered = _offered(world, scene.expert)

    assert offered == {batch: 1}


@pytest.mark.parametrize(
    ("by_herself", "wait"),
    [(True, dt.timedelta(hours=1)), (False, dt.timedelta())],
    ids=["hers, an hour before the pass", "another's, at the instant of the pass"],
)
def test_a_message_beside_her_pass_passes_no_animal_of_its_own(
    tmp_path: Path, wait: dt.timedelta, *, by_herself: bool
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        second = scene.add_animal()
        _note(world, scene, second, scene.expert if by_herself else scene.another_expert())
        world.clock.advance(wait)

        _pass_on(world, scene)

        passed = (_passers(world, scene.field), _passers(world, second))
    assert passed == (frozenset({scene.expert}), frozenset())


@pytest.mark.parametrize("same_sequence", [True, False], ids=["another field", "another sequence"])
def test_a_field_escalated_to_her_and_passed_with_a_held_one_stays_with_her(
    tmp_path: Path, *, same_sequence: bool
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        other_field = ObservationFieldId(uuid.uuid4())
        if same_sequence:
            world.give_field(other_field, FieldReaders.EVERY_MEMBER)
        other = (
            scene.add_row(other_field, None)
            if same_sequence
            else insert_row(world, SequenceId(uuid.uuid4()), scene.observation_field, None)
        )
        scene.escalate_to(scene.expert, other)

        _pass_on(world, scene, scene.field, other)

        passed = (_passers(world, scene.field), _passers(world, other))
    assert passed == (frozenset({scene.expert}), frozenset())


@pytest.mark.parametrize("passed_by_the_first", [True, False], ids=["by her", "by another expert"])
def test_a_pass_counts_after_an_earlier_escalation_of_the_field(
    tmp_path: Path, *, passed_by_the_first: bool
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        specialist = scene.another_expert(Role.SPECIALIST)
        passer = scene.expert if passed_by_the_first else scene.another_expert()
        doubt = Doubt(reason=None, text="the tail is hidden")
        world.service.escalate_fields(scene.expert, {scene.field}, doubt, specialist)
        world.arrive(*world.outbox.appended[-1])
        world.service.give_back_field(specialist, scene.field, "the tail is hidden")
        world.arrive(*world.outbox.appended[-1])
        world.clock.advance(dt.timedelta(hours=1))
        scene.close(scene.assignment, "Complete")
        world.service.take_batch(passer, _next_batch(world, scene))
        taken = AssignmentId(scene.scene.written()[-1].identifier)

        _pass_on(world, scene, passer=passer)

        scene.close(taken, "Complete")
        later = _next_batch(world, scene)
        passed = (_passers(world, scene.field), later in _offered(world, passer))
    assert passed == (frozenset({passer}), False)


def test_the_reaction_names_the_completion_and_the_rows_that_it_marks(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        step = ExpertsLeft.over(HeldFieldHandler, ended_holding_rows, world.own)

        reaction = step.reaction

    # A file kept by a release without this step replays every record once, by this name.
    assert reaction == (
        "pacha.annotation.subscriber.HeldFieldHandler then"
        " pacha.annotation.consensus.field_states.ExpertsLeft corrected by"
        " pacha.annotation.consensus.corrections.CorrectionQueue completing by"
        " pacha.annotation.emptied.EmptiedAssignments over ended_holding_rows"
    )


def _hand_back_overdue(world: PartitionWorld, _: AssignmentId) -> None:
    # A coordinator's computer reads the limit after it passed and hands the escalation back.
    world.people.keys[KEY] = PersonId(uuid.uuid4())
    moment = world.clock.advance(dt.timedelta(days=8))
    world.minutes = (moment - START) // dt.timedelta(minutes=1)
    world.service.hand_back_overdue_assignments(moment)


def _cancel(world: PartitionWorld, assignment: AssignmentId) -> None:
    world.service.cancel_assignment(PersonId(uuid.uuid4()), assignment, "de viaje", set())


def _replace(world: PartitionWorld, assignment: AssignmentId) -> None:
    named = world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    world.service.reassign_assignment(PersonId(uuid.uuid4()), assignment, named, "de viaje", set())


@pytest.mark.parametrize(
    "close", [_hand_back_overdue, _cancel, _replace], ids=["time limit", "cancel", "replace"]
)
def test_a_closing_of_an_escalation_lists_a_passed_field_that_nobody_is_left_for(
    tmp_path: Path, close: Callable[[PartitionWorld, AssignmentId], None]
) -> None:
    """PACHA judges again who can take the field after each closing (D-941)."""
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _scene(world, experts)
        # A replacement hands on a field only while it waits in the review queue.
        queue_as_disagreeing(world, [scene.field])
        second = PersonId(uuid.uuid4())
        _grant(experts, second, Role.EXPERT)
        _pass_on(world, scene)
        specialist = scene.another_expert(Role.SPECIALIST)
        escalation = scene.escalate_to(specialist, scene.field, time_limit=dt.timedelta(days=7))
        # The other expert leaves with no record that judges the passed field again.
        experts.grants[:] = [each for each in experts.grants if each[0] != second]
        before = world.rows(_MARK, str(scene.field))

        close(world, escalation)
        world.arrive(*world.outbox.appended[-1])

        assert (before, world.rows(_MARK, str(scene.field))) == ([(0,)], [(1,)])
