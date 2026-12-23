"""Three computers that hold the same records derive the same state for every field (QA-4).

The first computer is the one where the answers were made; the second rebuilds its file from
the records in arrival order; the third receives the record files in another order, so late
records make it replay (D-694, C52 of D-1079). The batch asks two fields that the founding gives,
one value per answer and several values per answer (D-688), so the replay rebuilds every row
that the rule reads. A doubt flags one answer, so a computer that lands the answer before its doubt
must judge the field again when the doubt lands (D-246). The digests of the three files must match,
since the consensus rule runs on every computer and stores no state of its own (D-235, D-1044).
The digests cover the rows of the values that each Final field took and of each rank at which a
species field is Final (D-293), so all three computers keep the same values and ranks too.
"""

import uuid
from pathlib import Path

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import check_every_landing, replayed_digest
from tests.support.answers import given_value
from tests.support.consensus import (
    FoundedBatch,
    land_waiting,
    open_track,
    record_track,
    take_batch,
)
from tests.support.fields import EXPERT
from tests.support.take import Scene
from tests.support.value_tables import species_row, species_table

_CATS = species_table(
    species_row("Tigrillo", "Leopardus tigrinus", order="Carnivora", family="Felidae"),
    species_row("Margay", "Leopardus wiedii", order="Carnivora", family="Felidae"),
    species_row("Gato manchado", "Leopardus", order="Carnivora", family="Felidae"),
)


def _vote(batch: FoundedBatch) -> list[Record]:
    """Let four annotators answer, one of them twice, and a fifth flag the observation type.

    Returns:
        Every arrived record, in arrival order.
    """
    voters = [batch.take() for _ in range(5)]
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina", "Olfatea")
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina")
    for voter, behaviours in zip(
        voters[1:4], (("Camina",), ("Camina",), ("Camina", "Olfatea")), strict=True
    ):
        batch.answer(voter, "Animal", *behaviours)
    batch.flag(voters[4], "Camina")
    batch.arrive_waiting()
    return _arrived(batch.world)


def _arrived(world: PartitionWorld) -> list[Record]:
    # The world's history holds the founding and the partition's records too, in arrival order.
    history = world.history.arrivals
    return [history[key].record for key in sorted(history)]


def _name_cats(world: PartitionWorld) -> list[Record]:
    """Let an expert fill the species list and four annotators name the cat of one track.

    Two answer Leopardus tigrinus, one Leopardus wiedii and one the genus Leopardus.

    Returns:
        Every arrived record, in arrival order.
    """
    founding = founding_record(world.clock)
    world.arrive(founding)
    species = ObservationFieldId(
        uuid.uuid5(founding.identifier, f"annotation: observation field: {FieldRole.SPECIES.value}")
    )
    world.people.give(EXPERT, Role.EXPERT)
    world.service.add_field_values(EXPERT, species, _CATS)
    land_waiting(world)
    values = {
        str(name): str(value)
        for name, value in world.rows("SELECT scientific_name, id FROM species")
    }
    offer = Scene(world).annotation_batch(sequences=1, founded=(species,))
    world.media.sizes[offer.batch] = 1_000
    track = open_track(world, offer.sequences[0], (species,))
    voters = [take_batch(world, offer) for _ in range(4)]
    land_waiting(world)
    names = ("Leopardus tigrinus", "Leopardus tigrinus", "Leopardus wiedii", "Leopardus")
    for voter, name in zip(voters, names, strict=True):
        record_track(world, voter, offer.sequences[0], track, given_value(species, values[name]))
    land_waiting(world)
    return _arrived(world)


def test_three_computers_with_the_same_records_derive_the_same_states(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        records = _vote(batch)
        states = batch.states()
        final_values = world.rows(
            "SELECT f.field, v.field_value FROM field_of_a_sequence_final_values v"
            " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence"
        )
        first = database_digest(world.own.connection)

        second = replayed_digest(tmp_path / "second", records, live=world)
        late_first = list(reversed(range(len(records))))
        third = replayed_digest(tmp_path / "third", records, live=world, landing=late_first)

    # The flag holds the observation type Open while no expert answered. Nobody flagged the
    # behaviour, which becomes Final with «Olfatea» absent by four answers to one.
    assert states == [("Open", 5.545176), ("Final", 4.158882)]
    assert final_values == [(str(batch.behaviours[0]), str(batch.behaviours[1]["Camina"]))]
    assert first == second == third


def test_any_order_of_receiving_the_records_gives_the_same_file(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        records = _vote(FoundedBatch.found(world))

        check_every_landing(tmp_path, records, world)


def test_three_computers_with_the_same_records_derive_the_same_ranks(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        records = _name_cats(world)
        ranks = world.rows(
            "SELECT r.rank, r.taxon, s.scientific_name FROM field_of_a_sequence_final_ranks r"
            " LEFT JOIN species s ON s.id = r.field_value"
        )
        states = world.rows("SELECT state FROM field_of_a_sequence")
        first = database_digest(world.own.connection)

        second = replayed_digest(tmp_path / "second", records, live=world)
        late_first = list(reversed(range(len(records))))
        third = replayed_digest(tmp_path / "third", records, live=world, landing=late_first)
        check_every_landing(tmp_path, records, world)

    # Four agree on the genus, and the species that leads is 1.39 points ahead. No version accepts
    # the genus, so the field stays Open while its genus, family and order are Final.
    assert states == [("Open",)]
    assert sorted(ranks) == [
        ("family", "family felidae", None),
        ("genus", "genus leopardus", "Leopardus"),
        ("order", "order carnivora", None),
    ]
    assert first == second == third
