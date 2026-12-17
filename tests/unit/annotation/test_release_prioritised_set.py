"""The rules of the set that an expert releases, and of the handler that keeps it (UC-20 main.3).

The class and the service are checked with example and property tests, and the handler against
the module's real file, with one folder per test (D-868).
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import PrioritisedSet
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import ModelId, PersonId, RecordId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.clock import FakeClock

_SEQUENCES = st.lists(st.uuids().map(SequenceId), min_size=1, max_size=40, unique=True)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PartitionWorld]:
    """Open a world and close its files after the test."""
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _release(
    world: PartitionWorld, sequences: list[SequenceId], *, land: bool = True
) -> tuple[Record, PersonId, ModelId]:
    expert, model = PersonId(uuid.uuid4()), ModelId(uuid.uuid4())
    world.service.release_prioritised_set(expert, sequences, model)
    (record,) = world.outbox.appended[-1]
    if land:
        world.arrive(record)
    return record, expert, model


@given(sequences=_SEQUENCES)
def test_the_set_keeps_every_sequence_once_in_the_order_released(
    sequences: list[SequenceId],
) -> None:
    """The order of the list is the rank, and the size follows from it (Q2, C57.size)."""
    made = PrioritisedSet.create(
        sequences, ModelId(uuid.uuid4()), PersonId(uuid.uuid4()), FakeClock().now()
    )

    assert made.sequences == tuple(sequences)
    assert made.body()["sequences"] == [str(each) for each in sequences]
    assert made.size == len(sequences)


@given(sequences=_SEQUENCES)
def test_a_sequence_named_twice_is_refused_wherever_it_stands(sequences: list[SequenceId]) -> None:
    """A sequence has one rank, so a repeat breaks the class's rule (C9 of D-1066)."""
    twice = [*sequences, sequences[0]]

    with pytest.raises(InvalidInputError, match="twice"):
        PrioritisedSet.create(
            twice, ModelId(uuid.uuid4()), PersonId(uuid.uuid4()), FakeClock().now()
        )


def test_a_set_of_no_sequence_is_refused() -> None:
    """P2 of the contract and UC-20 E8: a set needs at least one sequence."""
    with pytest.raises(InvalidInputError, match="at least one"):
        PrioritisedSet.create([], ModelId(uuid.uuid4()), PersonId(uuid.uuid4()), FakeClock().now())


def test_the_record_names_the_model_the_expert_and_the_moment(world: PartitionWorld) -> None:
    """Q3 to Q5: the set keeps the model that ranked it, who released it and when."""
    sequences = [SequenceId(uuid.uuid4()) for _ in range(3)]

    record, expert, model = _release(world, sequences, land=False)

    assert record.type == "PrioritisedSet"
    assert record.author == expert
    assert record.body["ranked_by"] == str(model)
    assert record.body["released_by"] == str(expert)
    assert record.time == world.clock.now()
    assert record.body["sequences"] == [str(each) for each in sequences]


def test_a_refused_release_writes_nothing(world: PartitionWorld) -> None:
    """An empty list breaks P2, and nothing reaches the outbox."""
    with pytest.raises(InvalidInputError, match="at least one"):
        world.service.release_prioritised_set(PersonId(uuid.uuid4()), [], ModelId(uuid.uuid4()))

    assert not world.outbox.appended


def test_the_row_keeps_the_sequences_in_rank_order_with_the_model(world: PartitionWorld) -> None:
    """The handler writes the order of the record, which no sorting changes (D-868)."""
    sequences = [SequenceId(uuid.UUID(int=n)) for n in (9, 3, 7, 1)]

    record, expert, model = _release(world, sequences)

    ((identifier, released_at, size, kept, ranked_by, released_by),) = world.rows(
        "SELECT id, released_at, size, sequences, ranked_by, released_by FROM prioritised_set"
    )
    assert identifier == str(record.identifier)
    assert json.loads(str(kept)) == [str(each) for each in sequences]
    assert (size, ranked_by, released_by) == (4, str(model), str(expert))
    assert released_at == record.body["released_at"]


def test_the_set_shows_at_once_since_its_release_waits_for_no_arrival(
    world: PartitionWorld,
) -> None:
    """The contract gives the release no arrival rule, so the waiting record is already read."""
    _release(world, [SequenceId(uuid.uuid4())], land=False)

    assert len(world.rows("SELECT id FROM prioritised_set")) == 1


def test_a_record_that_the_arrival_check_refused_takes_the_set_back(world: PartitionWorld) -> None:
    """A set of an author who could not write it leaves no row (D-370)."""
    record, _, _ = _release(world, [SequenceId(uuid.uuid4())], land=False)
    assert world.rows("SELECT id FROM prioritised_set")

    world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert not world.rows("SELECT id FROM prioritised_set")


def test_a_second_handing_leaves_one_row(world: PartitionWorld) -> None:
    """The row's identifier is the record's, so a second handing finds it (C52 of D-1079)."""
    record, _, _ = _release(world, [SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())])
    before = world.rows("SELECT * FROM prioritised_set")

    world.arrive(record)

    assert world.rows("SELECT * FROM prioritised_set") == before


@pytest.mark.parametrize("repeated", [False, True])
def test_a_body_of_no_sequence_or_of_a_repeat_changes_no_row(
    world: PartitionWorld, *, repeated: bool
) -> None:
    """The handler repeats the class's rule, since a record may come from another computer."""
    record, _, _ = _release(world, [SequenceId(uuid.uuid4())], land=False)
    same = str(uuid.uuid4())
    bad = record.model_copy(
        update={
            "identifier": RecordId(uuid.uuid4()),
            "body": {**record.body, "sequences": [same, same] if repeated else []},
        }
    )

    world.arrive(bad)

    assert world.rows("SELECT id FROM prioritised_set") == [(str(record.identifier),)]
