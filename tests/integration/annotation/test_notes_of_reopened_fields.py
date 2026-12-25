"""Annotation notes the fields that a record took out of Final, and the view reads the note (D-943).

The answers of a founded batch go through the service, the outbox and the bus into Annotation's
real file, and ``FieldView`` reads the note from it, as the Desktop shell does. The shell asks
after Annotation handled every later record too, so each test reads the note at the end (D-1091).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ReopenedField
from pacha.shared_kernel.views import FieldView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.bus import arrival
from tests.support.consensus import FakeExperts, FoundedBatch, Voter
from tests.support.discards import discard_record

_ANIMAL, _PERSON, _WALKS = "Animal", "Persona", "Camina"


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path, experts=FakeExperts()) as world:
        yield world


def _agreed(
    world: PartitionWorld, *, later: int = 0
) -> tuple[FoundedBatch, tuple[Voter, ...], tuple[Voter, ...]]:
    # Three annotators agree on the animal, so the field is Final. The others took the batch
    # before that and have not answered yet, since a batch with nothing open takes nobody.
    batch = FoundedBatch.found(world)
    first = tuple(batch.take() for _ in range(3))
    others = tuple(batch.take() for _ in range(later))
    for voter in first:
        batch.answer(voter, _ANIMAL, _WALKS)
    batch.arrive_waiting()
    return batch, first, others


def _state(batch: FoundedBatch) -> object:
    return batch.states()[0][0]


def _answer(batch: FoundedBatch, voter: Voter, kind: str) -> list[Record]:
    # The records of her answers, which wait.
    batch.answer(voter, kind, _WALKS)
    return list(batch.world.outbox.appended[-1])


def _noted(world: PartitionWorld, records: list[Record]) -> tuple[ReopenedField, ...]:
    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    return tuple(found for record in records for found in view.reopened_by(record.identifier))


def test_a_late_answer_names_each_author_whose_answer_arrived(world: PartitionWorld) -> None:
    batch, voters, (dissenter, still_waiting) = _agreed(world, later=2)
    before = _state(batch)

    late = _answer(batch, dissenter, _PERSON)
    # This answer lies on its author's computer alone, so no computer names her for the record.
    world.bus.hand_on_waiting(_answer(batch, still_waiting, _PERSON))
    world.bus.hand_on_waiting(late)
    waiting = _noted(world, late)
    world.arrive(*late)

    authors = frozenset(voter.person for voter in (*voters, dissenter))
    assert before == FieldState.FINAL.value
    assert not waiting
    assert _state(batch) != FieldState.FINAL.value
    assert _noted(world, late) == (ReopenedField(batch.kind_row, authors),)


def test_later_answers_and_a_replay_leave_the_note_of_an_earlier_record(
    world: PartitionWorld,
) -> None:
    batch, _, (dissenter, *agreeing) = _agreed(world, later=6)
    late = _answer(batch, dissenter, _PERSON)
    batch.arrive_waiting()
    noted = _noted(world, late)
    *before_the_replay, first, second = agreeing
    for voter in before_the_replay:
        _answer(batch, voter, _ANIMAL)
        batch.arrive_waiting()
    final_again = _state(batch)

    # Records that land in the other order of their stamps make the subscriber replay all.
    waiting = [*_answer(batch, first, _ANIMAL), *_answer(batch, second, _ANIMAL)]
    world.receive(waiting, range(len(waiting) - 1, -1, -1))

    assert final_again == FieldState.FINAL.value
    assert len(noted) == 1
    assert _noted(world, late) == noted


def test_an_answer_stamped_before_the_dissent_takes_the_note_of_the_dissent_back(
    world: PartitionWorld,
) -> None:
    batch, _, (dissenter, agreeing) = _agreed(world, later=2)
    earlier = _answer(batch, agreeing, _ANIMAL)
    late = _answer(batch, dissenter, _PERSON)
    # The agreeing answer takes the earlier stamps, and its file reaches this computer last.
    stamps = range(world.minutes + 1, world.minutes + 1 + len(earlier))
    world.minutes += len(earlier)
    world.arrive(*late)
    noted = _noted(world, late)

    world.history.land(
        *(arrival(record, minute) for record, minute in zip(earlier, stamps, strict=True))
    )
    world.bus.catch_up()

    # Four agreeing answers outweigh the dissent, so the field never left Final in stamp order.
    assert len(noted) == 1
    assert _state(batch) == FieldState.FINAL.value
    assert not _noted(world, late)


def test_a_discard_that_reopens_a_field_leaves_out_the_author_it_discards(
    world: PartitionWorld,
) -> None:
    batch, voters, _ = _agreed(world)
    ((answer,),) = world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
        str(voters[0].person),
        str(batch.kind_row),
    )
    coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    discard = discard_record(world, coordinator, answer)

    world.arrive(discard)

    kept = frozenset(voter.person for voter in voters[1:])
    assert _noted(world, [discard]) == (ReopenedField(batch.kind_row, kept),)


def test_an_answer_that_leaves_the_field_final_notes_nothing(world: PartitionWorld) -> None:
    batch, _, (agreeing,) = _agreed(world, later=1)

    late = _answer(batch, agreeing, _ANIMAL)
    batch.arrive_waiting()

    assert _state(batch) == FieldState.FINAL.value
    assert not _noted(world, late)


def test_an_answer_to_a_field_that_was_open_notes_nothing(world: PartitionWorld) -> None:
    batch = FoundedBatch.found(world)
    voter = batch.take()
    batch.arrive_waiting()

    first = _answer(batch, voter, _ANIMAL)
    batch.arrive_waiting()

    assert _state(batch) == FieldState.OPEN.value
    assert not _noted(world, first)
