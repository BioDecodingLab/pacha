"""The wait of an individual to confirm, over Annotation's real file (D-865).

The scenario of UC-18 V4 ends while the individual waits. These tests carry the field on until it
is Final again, and arrange the animals whose individual nobody has to confirm.
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    RecordId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import give_species
from tests.support.catalogue_scene import answered, final_species
from tests.support.records import sample_record

_AT = ArrivalKey(dt.datetime(2030, 1, 6, tzinfo=dt.UTC), RecordId(uuid.UUID(int=1)))


def _corrected_animal(world: PartitionWorld) -> FieldOfASequenceId:
    """Arrange an individual field whose animal is Final on a species that the individual is not."""
    species = SpeciesId(uuid.uuid4())
    give_species(world.own, species)
    individual, track = IndividualId(uuid.uuid4()), TrackId(uuid.uuid4())
    sequence = SequenceId(uuid.uuid4())
    answered(world, individual, track=track, sequence=sequence)
    final_species(world, track, sequence, str(species))
    with world.own.transaction() as connection:
        connection.execute("UPDATE species SET identified_individually = 1")
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, 'Oso 1', 1, 'Confirmed', 0, ?, 1, ?)",
            (str(individual), str(uuid.uuid4()), str(sample_record().identifier)),
        )
    ((row,),) = world.rows(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE o.kind = 'individual'"
    )
    return FieldOfASequenceId(uuid.UUID(str(row)))


def _kept(world: PartitionWorld, field: FieldOfASequenceId) -> list[tuple[object, ...]]:
    """Keep the waits of the field and read them."""
    with world.own.transaction() as connection:
        CorrectionQueue(connection, None, FieldStates(connection).judged_before).keep([field], _AT)
    return world.rows("SELECT reason, waiting FROM review_queue_entry")


def test_an_individual_to_confirm_waits_while_its_field_is_not_final(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        waits = []

        for state in (FieldState.OPEN, FieldState.FINAL, FieldState.OPEN):
            with world.own.transaction() as connection:
                connection.execute(
                    "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
                    (state.value, str(field)),
                )
            waits.append(_kept(world, field))

    reason = "individual to confirm"
    assert waits == [[(reason, 1)], [(reason, 0)], [(reason, 1)]]


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE species SET identified_individually = 0",
        "UPDATE answer SET counted = 0",
        "UPDATE individual SET species = v.field_value FROM field_of_a_sequence_final_values v",
        "UPDATE field_of_a_sequence SET track = 'another' WHERE state = 'Final'",
    ],
    ids=[
        "PACHA tells no individuals of the species apart",
        "the answer does not count",
        "the individual is of the species",
        "the species is another animal's",
    ],
)
def test_no_individual_waits_to_be_confirmed_unless_its_animal_left_its_species(
    tmp_path: Path, change: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        with world.own.transaction() as connection:
            connection.execute(change)

        assert not _kept(world, field)
