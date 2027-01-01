"""Who reads a sequence's conversation, and what the queries of UC-45 show of it.

The contract tests check each query against its contract, and the scenarios of UC-45 walk its
flows. The tests here check the rules that neither of them reaches: the privacy of a field's
messages for every mix of roles, a restricted field, the locality's name, a message that waits or
was erased or does not count, and the doubts of an annotator.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.conversation_access import (
    ConversationAccess,
    ConversationReader,
    MeetingRowStanding,
    access_to,
)
from pacha.annotation.domain import FieldHolders, HeldField
from pacha.annotation.errors import ConversationNotReadable
from pacha.shared_kernel.dtos import ConversationView
from pacha.shared_kernel.enumerations import FieldReaders, PersonStatus, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import Interval
from tests.support.annotation import PartitionWorld
from tests.support.consult_scene import describe
from tests.support.conversation import STATION_CODE, ConversationScene
from tests.support.take import COORDINATOR

_HER = PersonId(uuid.UUID(int=1))


@pytest.fixture(name="world")
def fixture_world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as world:
        yield world


def _holders(
    readers: FieldReaders, *, answered: bool, named: str, final_flagger: bool
) -> FieldHolders:
    # «named» says how a specialist was called to the field, if at all.
    her = frozenset({_HER})
    none: frozenset[PersonId] = frozenset()
    held = None
    if named == "review batch":
        held = (_HER, _held_field())
    return FieldHolders(
        answerers=her if answered else none,
        escalated_to=her if named == "escalation" else none,
        flaggers=her if final_flagger else none,
        final_flaggers=her if final_flagger else none,
        locked_by=her if named == "lock" else none,
        closed_answerers=none,
        readers=readers,
        review_holds=() if held is None else (held,),
    )


def _held_field() -> HeldField:
    return HeldField(
        RecordId(uuid.UUID(int=2)),
        BatchId(uuid.UUID(int=3)),
        SequenceId(uuid.UUID(int=4)),
        ObservationFieldId(uuid.UUID(int=5)),
        Interval(dt.datetime(2030, 1, 7, tzinfo=dt.UTC), None),
    )


_ROLES = st.frozensets(st.sampled_from(list(Role)))
_CALLS = st.sampled_from(["none", "escalation", "review batch", "lock"])


@given(
    roles=_ROLES,
    readers=st.sampled_from(list(FieldReaders)),
    answered=st.booleans(),
    named=_CALLS,
    final_flagger=st.booleans(),
    standing=st.builds(MeetingRowStanding, st.booleans(), st.booleans(), st.booleans()),
)
# pylint: disable-next=too-many-arguments  # One argument for each fact that the rule reads.
def test_no_one_reads_a_field_that_her_role_has_not_earned(  # noqa: PLR0913  # One per fact.
    roles: frozenset[Role],
    readers: FieldReaders,
    *,
    answered: bool,
    named: str,
    final_flagger: bool,
    standing: MeetingRowStanding,
) -> None:
    holders = _holders(readers, answered=answered, named=named, final_flagger=final_flagger)

    access = access_to(ConversationReader(_HER, roles), holders, standing)

    admitted = bool(roles) and may_answer(readers, roles)
    assert (access is ConversationAccess.KEPT_FROM_HER) is not admitted
    if access is ConversationAccess.ONCE_REPLIED:
        assert Role.ANNOTATOR in roles
        assert final_flagger
    if access is ConversationAccess.EVERY_MESSAGE and Role.COORDINATOR not in roles:
        assert answered
        assert Role.EXPERT in roles or (Role.SPECIALIST in roles and named != "none")


@given(
    named=_CALLS,
    standing=st.builds(MeetingRowStanding, st.booleans(), st.booleans(), st.booleans()),
)
def test_an_expert_who_answered_reads_every_message_and_a_specialist_one_who_was_called(
    named: str, standing: MeetingRowStanding
) -> None:
    holders = _holders(FieldReaders.EVERY_MEMBER, answered=True, named=named, final_flagger=False)

    expert = access_to(ConversationReader(_HER, frozenset({Role.EXPERT})), holders, standing)
    specialist = access_to(
        ConversationReader(_HER, frozenset({Role.SPECIALIST})), holders, standing
    )

    assert expert is ConversationAccess.EVERY_MESSAGE
    assert (specialist is ConversationAccess.EVERY_MESSAGE) is (named != "none")


def test_a_restricted_fields_messages_are_neither_shown_nor_counted_to_a_person_it_is_kept_from(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world, readers=FieldReaders.COORDINATORS_ONLY)
    scene.write(scene.coordinator, scene.draft("the collar reads 17"))
    open_field = scene.add_field()
    scene.answer(scene.expert, open_field)
    scene.write(scene.coordinator, scene.draft().model_copy(update={"field": open_field}))

    view = world.service.get_conversation(scene.expert, scene.sequence)

    assert [each.text for each in view.messages] == ["the trunk in photo 2 is a tapir's"]
    assert view.hidden_message_counts == ()


def test_only_a_coordinator_reads_the_name_of_the_locality(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    scene.answer(scene.expert)

    hers = world.service.get_conversation(scene.coordinator, scene.sequence).sequence
    experts = world.service.get_conversation(scene.expert, scene.sequence).sequence

    assert hers.locality_name is not None
    assert experts.locality_name is None


def test_a_message_waits_until_its_record_arrives_and_keeps_no_text_once_erased(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    message = scene.write(scene.coordinator)
    waiting = world.service.get_message(scene.coordinator, message)
    record = world.outbox.appended[-1]
    world.arrive(*record)
    # A waiting copy that is handed on late keeps the mark of arrival (C52 of D-1079).
    world.bus.hand_on_waiting(record)
    arrived = world.service.get_message(scene.coordinator, message)

    world.service.erase_message_text(scene.coordinator, message, "a phone number")
    unsent = scene.write(scene.coordinator)
    world.service.erase_message_text(scene.coordinator, unsent, "a name")

    erased = world.service.get_message(scene.coordinator, message)
    # Only a connected computer erases, so an erased message no longer waits (D-370).
    assert not world.service.get_message(scene.coordinator, unsent).waiting_to_be_sent
    assert (waiting.waiting_to_be_sent, arrived.waiting_to_be_sent) == (True, False)
    assert (erased.text, erased.text_erased, erased.waiting_to_be_sent) == (None, True, False)


def test_a_message_that_does_not_count_stays_with_its_author_alone(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    scene.answer(scene.expert)
    message = scene.write(scene.coordinator)
    world.arrive(*world.outbox.appended[-1], verdict=Verdict.NOT_COUNTED)

    hers = world.service.get_last_message(scene.coordinator, scene.sequence)

    assert hers.message == message
    assert world.service.get_conversation(scene.coordinator, scene.sequence).messages == ()
    with pytest.raises(ConversationNotReadable):
        world.service.get_message(scene.expert, message)


def test_an_author_reads_her_message_on_a_field_that_she_has_not_answered(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    other = scene.scene.person("another expert", Role.EXPERT)
    message = scene.write(scene.expert)

    hers = world.service.get_message(scene.expert, message)

    assert hers.text == "the trunk in photo 2 is a tapir's"
    with pytest.raises(ConversationNotReadable):
        world.service.get_message(other, message)


def _execute(scene: ConversationScene, statement: str, *values: object) -> None:
    # Seeds what no operation of this task writes.
    with scene.world.own.transaction() as connection:
        connection.execute(statement, tuple(str(value) for value in values))


def _second_row(scene: ConversationScene) -> FieldOfASequenceId:
    # A field answered for each animal has one row for each animal on the sequence. The row has a
    # track, so the scene's own row stays the one where the messages meet.
    row = FieldOfASequenceId(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        columns = [
            name for _, name, *_ in connection.execute("PRAGMA table_info(field_of_a_sequence)")
        ]
        others = ", ".join(name for name in columns if name != "id")
        connection.execute(
            f"INSERT INTO field_of_a_sequence (id, {others})"  # noqa: S608  # The file's own columns.
            f" SELECT ?, {others} FROM field_of_a_sequence WHERE id = ?",
            (str(row), str(scene.row)),
        )
    _execute(scene, "UPDATE field_of_a_sequence SET track = ? WHERE id = ?", uuid.uuid4(), row)
    return row


def _other_sequence(
    scene: ConversationScene, *, station: str = STATION_CODE, sequence: uuid.UUID | None = None
) -> SequenceId:
    # A second sequence of another deployment, which holds the scene's field.
    other = SequenceId(sequence or uuid.uuid4())
    deployment = DeploymentId(uuid.uuid4())
    scene.world.give_field_of_a_sequence(other, scene.field)
    scene.world.media.orders[other] = (scene.medium,)
    scene.world.consult.descriptions[other] = replace(describe(other, 2), deployment=deployment)
    scene.world.reads.stations[deployment] = station
    return other


def _coordinating_expert(scene: ConversationScene, name: str = "both") -> PersonId:
    return scene.scene.person(name, Role.COORDINATOR, Role.EXPERT)


def _texts(view: ConversationView) -> list[str]:
    return sorted(each.text or "" for each in view.messages)


@pytest.mark.parametrize("animal_row_final", [False, True])
def test_a_coordinator_shows_an_animals_doubt_by_showing_the_field(
    world: PartitionWorld, *, animal_row_final: bool
) -> None:
    scene = ConversationScene.open(world)
    both = _coordinating_expert(scene)
    second = _second_row(scene)
    scene.flag(row=second)
    if animal_row_final:
        _execute(scene, "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", second)
    before = world.service.get_conversation(both, scene.sequence)

    world.service.open_field_messages(both, scene.sequence, scene.field)

    after = world.service.get_conversation(both, scene.sequence)
    assert (before.messages, [each.messages for each in before.hidden_message_counts]) == ((), [1])
    assert (_texts(after), after.hidden_message_counts) == (["two or three?"], ())


def test_a_coordinator_reads_an_animals_doubt_once_the_row_of_the_messages_is_final(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    both = _coordinating_expert(scene)
    scene.flag(row=_second_row(scene))
    scene.become_final()

    view = world.service.get_conversation(both, scene.sequence)

    assert (_texts(view), view.hidden_message_counts) == (["two or three?"], ())


def test_a_field_that_one_coordinator_showed_stays_hidden_from_another(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    first, second = _coordinating_expert(scene, "first"), _coordinating_expert(scene, "second")
    scene.write(scene.coordinator)
    world.service.open_field_messages(first, scene.sequence, scene.field)

    view = world.service.get_conversation(second, scene.sequence)

    assert view.messages == ()


def test_a_batch_of_another_sequence_hides_nothing_of_this_one(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    world.people.give(COORDINATOR, Role.COORDINATOR)
    both = scene.scene.person("both", Role.COORDINATOR, Role.ANNOTATOR)
    scene.write(scene.coordinator)
    offer = scene.scene.annotation_batch(
        sequences=1, founded=(scene.field,), held=(_other_sequence(scene),)
    )
    world.service.take_batch(both, offer.batch)
    world.arrive(*world.outbox.appended[-1])

    view = world.service.get_conversation(both, scene.sequence)

    assert len(view.messages) == 1


def test_an_expert_who_answered_one_animal_reads_the_fields_messages(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    second = _second_row(scene)
    scene.answer(scene.expert)
    _execute(scene, "UPDATE observation SET field_of_a_sequence = ?", second)
    scene.write(scene.coordinator)

    view = world.service.get_conversation(scene.expert, scene.sequence)

    assert len(view.messages) == 1


def test_a_specialist_learns_how_many_messages_each_hidden_field_holds_none_included(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    specialist = scene.scene.person("specialist", Role.SPECIALIST)
    scene.answer(specialist)
    # The lock shows that she was asked about the field, so she reads it.
    _execute(scene, "UPDATE answer SET locked = 1 WHERE classified_by = ?", specialist)
    spoken, silent = scene.add_field(), scene.add_field()
    scene.write(scene.coordinator, scene.draft().model_copy(update={"field": spoken}))

    view = world.service.get_conversation(specialist, scene.sequence)

    counts = {each.field: each.messages for each in view.hidden_message_counts}
    assert counts == {str(spoken): 1, str(silent): 0}


def test_a_person_who_is_no_longer_active_reads_nothing_though_she_keeps_her_roles(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    scene.answer(scene.expert)
    world.people.give(scene.expert, Role.EXPERT, status=PersonStatus.INACTIVE)

    with pytest.raises(ConversationNotReadable):
        world.service.get_conversation(scene.expert, scene.sequence)


def test_only_its_addressee_sees_a_message_as_addressed_to_her(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    scene.answer(scene.expert)
    message = scene.write(scene.coordinator, scene.draft(addressed_to=scene.expert))

    experts = world.service.get_message(scene.expert, message)
    authors = world.service.get_message(scene.coordinator, message)

    assert (experts.addressed_to_me, authors.addressed_to_me) == (True, False)


def test_the_last_message_is_the_authors_own(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    hers = scene.write(scene.coordinator)
    world.clock.advance(dt.timedelta(minutes=1))
    scene.write(scene.expert)

    last = world.service.get_last_message(scene.coordinator, scene.sequence)

    assert last.message == hers


def test_the_notice_waits_for_the_answer_of_an_expert_or_a_specialist(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    specialist = scene.scene.person("specialist", Role.SPECIALIST)
    scene.answer(scene.expert)
    notice = partial(
        world.service.get_addressee_notice, scene.coordinator, scene.sequence, scene.field
    )

    experts, specialists = notice(scene.expert), notice(specialist)

    assert experts is None
    assert specialists is not None


def test_no_barrier_is_given_for_a_person_whom_nothing_stops(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)

    with pytest.raises(InvalidInputError, match="nothing stops her"):
        world.service.get_reading_barrier(
            scene.coordinator, scene.expert, scene.sequence, scene.field
        )


def test_only_her_current_flag_on_that_field_of_that_sequence_waits_for_a_reply(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    scene.flag()
    scene.become_final()
    # Another annotator's flag, an answer that she did not flag, a flag that she replaced and
    # one that she removed add no doubt.
    theirs, plain = scene.add_field(), scene.add_field()
    replaced, removed = scene.add_field(), scene.add_field()
    scene.flag(scene.scene.person("another annotator", Role.ANNOTATOR), field=theirs)
    scene.answer(scene.annotator, plain)
    _execute(
        scene, "UPDATE answer SET state = 'Superseded' WHERE id = ?", scene.flag(field=replaced)
    )
    _execute(
        scene,
        "INSERT INTO removal_record (id, removed) VALUES (?, ?)",
        uuid.uuid4(),
        scene.flag(field=removed),
    )
    for each in (theirs, plain, replaced, removed):
        scene.scene.finalise(scene.sequence, each)
    # None of these answers her doubt: a message about another field, one on another sequence
    # and the words of an escalation.
    other = _other_sequence(scene)
    scene.write(scene.coordinator, scene.draft().model_copy(update={"field": plain}))
    scene.write(scene.coordinator, scene.draft().model_copy(update={"sequence": other}))
    escalated = scene.write(scene.coordinator)
    _execute(scene, "UPDATE message SET escalation = ? WHERE id = ?", uuid.uuid4(), escalated)

    waiting = world.service.list_unreplied_final_doubts(scene.annotator)

    assert [each.sequence for each in waiting] == [scene.sequence]
    assert world.service.list_answered_doubts(scene.annotator) == []
    assert world.service.get_conversation(scene.annotator, scene.sequence).messages == ()


def test_a_reply_about_one_flagged_field_opens_that_field_alone(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    count = scene.add_field()
    scene.flag()
    scene.flag(field=count)
    scene.become_final()
    scene.scene.finalise(scene.sequence, count)
    scene.write(scene.coordinator)

    view = world.service.get_conversation(scene.annotator, scene.sequence)

    assert _texts(view) == ["the trunk in photo 2 is a tapir's", "two or three?"]
    # She only annotates, so she never learns what was said about other fields (D-275).
    assert view.hidden_message_counts == ()


def test_a_reply_stays_hidden_while_a_row_that_she_flagged_is_open(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    scene.flag()
    scene.flag(row=_second_row(scene))
    scene.become_final()
    scene.write(scene.coordinator)

    with pytest.raises(ConversationNotReadable):
        world.service.get_conversation(scene.annotator, scene.sequence)


def test_the_doubts_come_by_station_and_a_field_that_has_not_arrived_has_no_name(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    # The highest identifier would come last, but its station comes first.
    other = _other_sequence(scene, station="AAA01", sequence=uuid.UUID(int=2**128 - 1))
    scene.flag()
    scene.become_final()
    replace(scene, sequence=other).flag()
    scene.scene.finalise(other, scene.field)
    _execute(scene, "DELETE FROM observation_field WHERE id = ?", scene.field)

    doubts = world.service.list_unreplied_final_doubts(scene.annotator)

    assert [(each.station_code, each.field) for each in doubts] == [
        ("AAA01", ""),
        (STATION_CODE, ""),
    ]


def test_two_flagged_animals_of_one_field_make_one_doubt_once_both_rows_are_final(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    second = _second_row(scene)
    scene.flag()
    scene.flag(row=second)
    scene.become_final()
    one_row_final = world.service.list_unreplied_final_doubts(scene.annotator)

    scene.scene.finalise(scene.sequence, scene.field)

    assert one_row_final == []
    assert len(world.service.list_unreplied_final_doubts(scene.annotator)) == 1


def test_a_discarded_flag_and_a_field_now_kept_from_her_leave_no_doubt(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    kept = scene.add_field(FieldReaders.COORDINATORS_ONLY)
    scene.flag(field=kept)
    scene.scene.finalise(scene.sequence, kept)
    discarded = scene.flag()
    scene.become_final()
    scene.scene.seed_discard(discarded)

    assert world.service.list_unreplied_final_doubts(scene.annotator) == []
    assert world.service.list_answered_doubts(scene.annotator) == []


def test_a_coordinator_who_reads_no_field_yet_learns_how_many_messages_each_holds(
    world: PartitionWorld,
) -> None:
    # She is an expert too, so an Open field's messages stay hidden until she shows them.
    scene = ConversationScene.open(world)
    both = scene.scene.person("both", Role.COORDINATOR, Role.EXPERT)
    scene.write(scene.coordinator)

    view = world.service.get_conversation(both, scene.sequence)

    assert view.messages == ()
    assert [each.messages for each in view.hidden_message_counts] == [1]


def test_a_coordinator_who_still_has_to_answer_the_sequence_reads_no_open_fields_message(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)
    world.people.give(COORDINATOR, Role.COORDINATOR)
    both = scene.scene.person("both", Role.COORDINATOR, Role.ANNOTATOR)
    scene.write(scene.coordinator)
    before = world.service.get_conversation(both, scene.sequence)
    offer = scene.scene.annotation_batch(
        sequences=1, founded=(scene.field,), held=(scene.sequence,)
    )
    world.service.take_batch(both, offer.batch)
    # Her assignment counts once its record arrives.
    world.arrive(*world.outbox.appended[-1])

    after = world.service.get_conversation(both, scene.sequence)

    assert len(before.messages) == 1
    assert after.messages == ()
    assert [each.messages for each in after.hidden_message_counts] == [1]


def test_a_person_whose_roles_ended_reads_not_even_her_own_message(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    message = scene.write(scene.expert)
    world.people.give(scene.expert)

    with pytest.raises(ConversationNotReadable):
        world.service.get_message(scene.expert, message)


def test_an_addressee_who_is_neither_expert_nor_specialist_gets_no_notice_of_waiting(
    world: PartitionWorld,
) -> None:
    scene = ConversationScene.open(world)

    notice = world.service.get_addressee_notice(
        scene.coordinator, scene.sequence, scene.field, scene.coordinator
    )

    assert notice is None


def test_only_a_counted_reply_answers_a_doubt(world: PartitionWorld) -> None:
    scene = ConversationScene.open(world)
    scene.flag()
    scene.become_final()
    scene.write(scene.coordinator)
    world.arrive(*world.outbox.appended[-1], verdict=Verdict.NOT_COUNTED)
    unanswered = world.service.list_unreplied_final_doubts(scene.annotator)
    unopened = world.service.get_conversation(scene.annotator, scene.sequence)

    world.clock.advance(dt.timedelta(minutes=1))
    scene.write(scene.coordinator)

    assert (len(unanswered), unopened.messages) == (1, ())
    assert world.service.list_unreplied_final_doubts(scene.annotator) == []
    assert len(world.service.list_answered_doubts(scene.annotator)) == 1
