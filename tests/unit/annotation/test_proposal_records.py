"""The rows that Annotation keeps of an animal that the models found (D-1056, D-1091).

Each test lands the records of Models and datasets in a fresh module and reads the module's rows.
"""

import itertools
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, write_value_list
from tests.support.proposals import FoundAnimal

_TYPE: Final = ObservationFieldId(uuid.UUID(int=41))
_SPECIES: Final = ObservationFieldId(uuid.UUID(int=42))
_ANIMAL: Final = FieldValueId(uuid.UUID(int=51))
_TAPIR: Final = FieldValueId(uuid.UUID(int=52))
_SPECIES_MODEL: Final = ModelId(uuid.UUID(int=61))
_TABLES: Final = (
    "track",
    "field_of_a_sequence",
    "observation",
    "observation_values",
    "proposal",
    "bounding_box",
)


@pytest.fixture(name="found")
def _found() -> FoundAnimal:
    return FoundAnimal(
        SequenceId(uuid.uuid4()),
        (MediaId(uuid.uuid4()), MediaId(uuid.uuid4())),
        ModelId(uuid.uuid4()),
    )


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as world:
        yield world


def _rows(world: PartitionWorld) -> dict[str, list[tuple[object, ...]]]:
    return {
        table: sorted(world.rows(f"SELECT * FROM {table}"), key=str)  # noqa: S608 - _TABLES holds fixed names.
        for table in _TABLES
    }


def _of_both_models(world: PartitionWorld, found: FoundAnimal) -> list[Record]:
    """Write what the detector and the species model say, and the detector's answer of a rerun."""
    return [
        found.proposal(world, _TYPE, _ANIMAL),
        found.proposal(world, _SPECIES, _TAPIR, model=_SPECIES_MODEL),
        found.proposal(world, _TYPE, _ANIMAL, number=2),
    ]


def test_the_proposals_of_an_animal_give_its_track_its_boxes_and_both_values(
    world: PartitionWorld, found: FoundAnimal
) -> None:
    world.arrive(*_of_both_models(world, found)[:2])

    assert world.rows("SELECT id, number, kind, origin, sequence FROM track") == [
        (str(found.track), 1, "animal", "detected", str(found.sequence))
    ]
    # The species proposal repeats the boxes for its own readers, and no box shows twice.
    assert world.rows("SELECT medium, score, kind FROM bounding_box ORDER BY score DESC") == [
        (str(found.media[0]), 0.9, "detected"),
        (str(found.media[1]), 0.8, "detected"),
    ]
    proposed = world.rows(
        "SELECT f.field, v.field_value, p.proposed_by, o.classification_method FROM proposal p"
        " JOIN observation o ON o.id = p.id JOIN observation_values v ON v.observation = o.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
        " WHERE f.track = ? AND f.sequence = ? ORDER BY f.field",
        str(found.track),
        str(found.sequence),
    )
    assert proposed == [
        (str(_TYPE), str(_ANIMAL), str(found.detector), "machine"),
        (str(_SPECIES), str(_TAPIR), str(_SPECIES_MODEL), "machine"),
    ]


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_every_order_of_landing_gives_the_rows_of_the_order_of_arrival(
    tmp_path: Path, found: FoundAnimal, order: tuple[int, ...]
) -> None:
    with (
        PartitionWorld.open(tmp_path / "in order") as first,
        PartitionWorld.open(tmp_path / "another order") as second,
    ):
        records = _of_both_models(first, found)

        first.receive(records, range(3))
        second.receive(records, order)

        assert _rows(second) == _rows(first)
        # The rerun numbered the animal anew, and the first proposal to arrive keeps its number.
        assert second.rows("SELECT number FROM track") == [(1,)]


def test_a_proposal_handled_while_it_waits_and_again_on_arrival_gives_one_of_each_row(
    tmp_path: Path, found: FoundAnimal
) -> None:
    with (
        PartitionWorld.open(tmp_path / "arrived") as arrived,
        PartitionWorld.open(tmp_path / "waited") as waited,
    ):
        records = _of_both_models(arrived, found)
        arrived.arrive(*records)

        waited.outbox.append(*records)
        waited.bus.catch_up()
        assert waited.rows("SELECT arrived_at FROM track") == [(None,)]
        waited.arrive(*records)

        assert _rows(waited) == _rows(arrived)


def test_a_category_that_no_value_stands_for_still_shows_the_animal(
    world: PartitionWorld, found: FoundAnimal
) -> None:
    world.arrive(found.proposal(world, _TYPE, None))

    assert world.rows("SELECT COUNT(*) FROM track") == [(1,)]
    assert not world.rows("SELECT 1 FROM observation_values")


def test_a_refused_proposal_shows_no_animal(world: PartitionWorld, found: FoundAnimal) -> None:
    world.arrive(found.proposal(world, _TYPE, _ANIMAL), verdict=Verdict.NOT_COUNTED)

    assert not any(_rows(world).values())


def test_a_proposal_without_its_track_leaves_no_row_and_stops_no_later_record(
    world: PartitionWorld, found: FoundAnimal
) -> None:
    broken, whole = (found.proposal(world, _TYPE, _ANIMAL) for _ in range(2))
    del broken.body["track"]

    world.arrive(broken, whole)

    assert world.rows("SELECT id FROM proposal") == [(str(whole.identifier),)]


def test_two_animals_of_one_sequence_keep_a_field_each(
    world: PartitionWorld, found: FoundAnimal
) -> None:
    other = replace(found, track=TrackId(uuid.uuid4()))
    world.arrive(found.proposal(world, _TYPE, _ANIMAL), other.proposal(world, _TYPE, _ANIMAL))

    assert world.rows("SELECT COUNT(DISTINCT track) FROM field_of_a_sequence") == [(2,)]


def test_the_screen_shows_a_found_animal_whole_and_one_acceptance_records_both_values(
    world: PartitionWorld,
) -> None:
    scene = AnswerScene.take(world)
    species = scene.number
    with world.by_hand() as rows:
        rows.execute("UPDATE observation_field SET kind = 'species' WHERE id = ?", (str(species),))
        write_value_list(rows, species, (_TAPIR, _ANIMAL), FieldValueId(uuid.uuid4()))
    found = FoundAnimal(scene.sequence, scene.media, ModelId(uuid.uuid4()))
    values = {scene.listed: scene.values[0], species: _TAPIR}
    world.arrive(
        found.proposal(world, scene.listed, scene.values[0]),
        found.proposal(world, species, _TAPIR, model=_SPECIES_MODEL),
    )

    shown = world.service.get_next_sequence(scene.holder, scene.assignment)
    agreed = ProposalAcceptance(
        scope=AcceptanceScope.ANIMAL_VALUES, track=found.track, field=None, value=None, model=None
    )
    world.service.accept_proposals(scene.holder, scene.sequence, agreed)

    assert shown is not None
    (animal,) = [track for track in shown.tracks if track.track == found.track]
    assert [box.medium for box in animal.boxes] == list(scene.media)
    assert {each.field: each.value for each in shown.proposals} == {
        field: str(value) for field, value in values.items()
    }
    accepted = {
        ObservationFieldId(uuid.UUID(str(record.body["field"]))): record.body["values"]
        for record in world.outbox.appended[-1]
        if record.type == "Answer"
    }
    assert accepted == {field: [str(value)] for field, value in values.items()}
