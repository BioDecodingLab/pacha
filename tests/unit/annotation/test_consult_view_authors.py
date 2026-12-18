"""Unit tests of who the view of a sequence names among those who answered it (UC-52 step 4).

A coordinator who also holds the expert role reads a field not yet Final blind, and one who still
has to answer the sequence in a batch she holds reads it independently (D-744, D-1018). Each test
builds a sequence that two annotators answered, through the real service and bus, and reads the
history that ``get_sequence_view`` gives the coordinator.
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.errors import ConversationNotReadable
from pacha.shared_kernel.dtos import SequenceView
from pacha.shared_kernel.enumerations import HistoryEvent, Role
from pacha.shared_kernel.identifiers import PersonId
from tests.support.annotation import PartitionWorld
from tests.support.consult_scene import add_message, describe
from tests.support.shown_fields import ShownScene

_REPLY: dt.datetime = dt.datetime(2030, 1, 8, 9, 0, tzinfo=dt.UTC)
_WRITERS = (HistoryEvent.ANSWER_ARRIVED, HistoryEvent.ANNOTATOR_OPENED_REPLY)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _view(scene: ShownScene) -> SequenceView:
    scene.world.consult.descriptions[scene.sequence] = describe(scene.sequence, 1)
    return scene.world.service.get_sequence_view(scene.coordinator, scene.sequence)


def _persons(view: SequenceView) -> list[PersonId | None]:
    """Give the person of each answer and each opened reply of the history, in its order."""
    return [entry.person for entry in view.history if entry.event in _WRITERS]


def _open_a_reply(scene: ShownScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET reply_opened_at = ? WHERE classified_by = ?",
            (_REPLY.isoformat(), str(scene.first.person)),
        )


def test_a_coordinator_without_the_expert_role_reads_who_answered_and_who_opened_a_reply(
    world: PartitionWorld,
) -> None:
    scene = ShownScene.found(world)
    _open_a_reply(scene)

    persons = _persons(_view(scene))

    assert set(persons) == {scene.first.person, scene.second.person}
    # Each annotator answered the list and the count, and the first opened both of her replies.
    assert persons.count(scene.first.person) == 4
    assert persons.count(scene.second.person) == 2


def test_a_coordinator_who_is_also_an_expert_reads_nobody_in_the_history_of_a_field_not_final(
    world: PartitionWorld,
) -> None:
    scene = ShownScene.found(world, roles=(Role.COORDINATOR, Role.EXPERT))
    _open_a_reply(scene)

    view = _view(scene)

    assert {each.answers for each in view.fields} == {None}
    assert set(_persons(view)) == {None}
    assert len(_persons(view)) == 6  # The entries stay: four answers and two replies, unnamed.


def test_the_history_names_the_authors_of_the_fields_that_she_showed_and_of_no_other(
    world: PartitionWorld,
) -> None:
    scene = ShownScene.found(world, roles=(Role.COORDINATOR, Role.EXPERT))
    world.service.open_field_answers(scene.coordinator, {scene.listed_field})

    persons = _persons(_view(scene))

    assert sorted(str(each) for each in persons if each is not None) == sorted(
        [str(scene.first.person), str(scene.second.person)]
    )
    assert persons.count(None) == 2  # The two answers on the count, which she did not show.


def test_a_coordinator_who_still_has_to_answer_reads_nobody_until_she_answers(
    world: PartitionWorld,
) -> None:
    scene = ShownScene.found(world, roles=(Role.COORDINATOR,), answering=True)
    _open_a_reply(scene)

    hidden = _persons(_view(scene))
    scene.answer_as_herself(scene.votes.answers.values[0])
    answered = _persons(_view(scene))

    assert set(hidden) == {None}
    assert {scene.first.person, scene.second.person} <= set(answered)


def test_a_coordinator_who_still_has_to_answer_reads_no_message_of_the_sequence_until_she_answers(
    world: PartitionWorld,
) -> None:
    scene = ShownScene.found(world, roles=(Role.COORDINATOR,), answering=True)
    add_message(world, str(scene.listed_field), "what is it?", 1)

    with pytest.raises(ConversationNotReadable):
        world.service.list_conversation_messages(scene.coordinator, scene.listed_field)
    scene.answer_as_herself(scene.votes.answers.values[0])
    read = world.service.list_conversation_messages(scene.coordinator, scene.listed_field)

    assert [message.text for message in read] == ["what is it?"]
