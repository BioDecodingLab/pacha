"""The list of species identified individually against the SQLite file, the bus and the records.

A species joins and leaves the list by a version of its own record, and the individual field
comes with the first listed species (D-284, D-801). The tests check that a rebuild from the
records gives the same marks, that leaving the list changes the mark alone, that two computers
which each list a first species hold one individual field after the exchange (I-50, D-370), and
that a mark which still waits moves no individual to confirm (D-1091).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.catalogue_scene import answered, final_species
from tests.support.clock import FakeClock
from tests.support.field_update_contract import hold_one_file, two_computers
from tests.support.fields import EXPERT, FieldScene
from tests.support.species_list import BEAR, CAT, SpeciesList, listing

_FOUNDING = founding_record(FakeClock())
_KEPT = ("individual", "field_of_a_sequence", "field_of_a_sequence_final_values")
_ALL_ROWS = "SELECT * FROM {} ORDER BY 1"


def test_a_rebuild_from_the_records_gives_the_marks_of_the_live_file(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        species = SpeciesList.seeded(scene)
        seeded = scene.acts_from(0)
        records = [
            *species.move(joining=(species.bear, species.cat)),
            *species.move(leaving=(species.bear,)),
        ]
        scene.world.arrive(*seeded, *records)

        replayed = replayed_digest(
            tmp_path / "replay", [_FOUNDING, *seeded, *records], live=scene.world
        )

        assert species.listed() == {CAT}
        assert replayed == database_digest(scene.world.own.connection)


def _named_bear(species: SpeciesList) -> None:
    # An individual and the Final species field of its sequence, as the catalogue and the
    # consensus rule would leave them; no record of this act carries either.
    with species.scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, 'Oso 1', 1, 'Confirmed', 1, ?, 1, ?)",
            (str(uuid.uuid4()), str(species.bear), str(uuid.uuid4())),
        )
        row = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
            " refused, sequence, shown_by, field) VALUES (?, 'Final', 0.0, 0, 0, 0, 0, 0, 0,"
            " ?, '[]', ?)",
            (row, str(uuid.uuid4()), str(species.species_field)),
        )
        connection.execute(
            "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            (row, str(species.bear)),
        )


def _kept_rows(species: SpeciesList) -> list[list[tuple[object, ...]]]:
    rows = species.scene.world.rows
    return [rows(_ALL_ROWS.format(table)) for table in _KEPT]  # nosec B608 # The test names them.


def test_leaving_the_list_keeps_individuals_and_final_fields(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        species = SpeciesList.seeded(scene)
        species.move(joining=(species.bear,))
        _named_bear(species)
        before = _kept_rows(species)

        species.move(leaving=(species.bear,))

        assert _kept_rows(species) == before
        assert all(before)
        assert species.listed() == set()


def test_two_first_species_listed_apart_leave_one_individual_field(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        species = SpeciesList.seeded(first)
        seeded = first.acts_from(0)
        for scene in (first, second):
            scene.world.arrive(*seeded)
        other = SpeciesList(second, species.species_field, species.bear, species.cat)
        bear = species.move(joining=(species.bear,))
        cat_before = len(second.world.outbox.appended)
        second.world.service.update_observation_field(
            EXPERT, species.species_field, listing(joining=(species.cat,))
        )
        cat = second.acts_from(cat_before)
        created = [each for each in bear if each.type == "ObservationField"]

        for scene in (first, second):
            scene.world.arrive(*bear, *cat)

        for each in (species, other):
            assert each.individual_fields() == [str(created[0].identifier)]
            assert each.listed() == {BEAR, CAT}
        assert hold_one_file(first, second)


def _corrected_to_the_cat(species: SpeciesList) -> FieldOfASequenceId:
    # An animal that experts corrected to the cat, while an answer on its individual still names
    # a bear, as the consensus rule would leave them.
    world = species.scene.world
    individual, track = IndividualId(uuid.uuid4()), TrackId(uuid.uuid4())
    sequence = SequenceId(uuid.uuid4())
    answered(world, individual, track=track, sequence=sequence)
    final_species(world, track, sequence, str(species.cat))
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, 'Oso 1', 1, 'Confirmed', 0, ?, 1, ?)",
            (str(individual), str(species.bear), str(uuid.uuid4())),
        )
    ((row,),) = world.rows(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE o.kind = 'individual'"
    )
    return FieldOfASequenceId(uuid.UUID(str(row)))


@pytest.mark.parametrize(
    ("cat_was_listed", "entries"),
    [(True, [("individual to confirm", 1)]), (False, [])],
    ids=["the cat leaves the list", "the cat joins the list"],
)
def test_a_mark_that_waits_moves_no_individual_to_confirm(
    tmp_path: Path, *, cat_was_listed: bool, entries: list[tuple[object, ...]]
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        species = SpeciesList.seeded(scene)
        listed = (species.bear, species.cat) if cat_was_listed else (species.bear,)
        species.move(joining=listed)
        scene.world.arrive(*scene.acts_from(0))
        field = _corrected_to_the_cat(species)
        arrival = ArrivalKey(dt.datetime(2030, 1, 6, tzinfo=dt.UTC), RecordId(uuid.UUID(int=1)))

        # Her own computer holds the change of the mark, which no other computer has yet.
        if cat_was_listed:
            species.move(leaving=(species.cat,))
        else:
            species.move(joining=(species.cat,))
        with scene.world.own.transaction() as connection:
            CorrectionQueue(connection, None, FieldStates(connection).judged_before).keep(
                [field], arrival
            )

        assert scene.world.rows("SELECT reason, waiting FROM review_queue_entry") == entries
