"""The catalogue's records against the real SQLite file, the bus and the record files (UC-49).

Two worlds stand for two computers. Each lands the other's records as the exchange does, so
the tests check what arrival decides: the change that arrived first counts (UC-49 E3.1), a code
goes to the creation that arrived first, in any species (UC-49 E1.1, I-16), and a sighting that
arrived first keeps an individual from its deletion (UC-49 E2.1). The tests then check that a
record handed twice, or a replay, leaves the same rows (C52 of D-1079), that an act's records
give the same photos in any order (D-1091), that a record that does not count leaves no row, and
that an act leaves in a signed file the Rust check accepts.
"""

import itertools
import uuid
from pathlib import Path

import pytest

from pacha.annotation.catalogue import IndividualHandler
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import Flank
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import OrganisationId, RecordId, SpeciesId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, Verdict, decode_record
from tests.support.annotation import SHARED_FOLDER, PartitionWorld
from tests.support.bus import History, Waiting
from tests.support.catalogue import (
    EXPERT,
    RIVAL_EXPERT,
    Catalogue,
    both_flanks,
    give_species,
)
from tests.support.record_check import FileVerdict, check_file
from tests.support.records import signer_for_test

_SPECIES = SpeciesId(uuid.UUID(int=77))
_OTHER_SPECIES = SpeciesId(uuid.UUID(int=78))


def _acts(world: PartitionWorld, start: int = 0) -> list[Record]:
    return [record for act in world.outbox.appended[start:] for record in act]


def _description(world: PartitionWorld) -> list[tuple[object, ...]]:
    return world.rows("SELECT code, description, version FROM individual")


def _hand_again(world: PartitionWorld, record: RecordId) -> None:
    # The bus hands an arrival once; a restart that resumes before its checkpoint hands it
    # again, as this call does (C52 of D-1079).
    (arrived,) = [a for a in world.history.arrivals.values() if a.record.identifier == record]
    with world.own.transaction():
        IndividualHandler(world.own).handle(arrived.record, arrived.key)


def test_the_change_that_arrived_first_counts_on_both_computers(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine, theirs = Catalogue(first, _SPECIES), Catalogue(second, _SPECIES)
        bear = mine.individual(mine.draft("Bear 1", photos=both_flanks()))
        created = _acts(first)
        first.arrive(*created)
        second.arrive(*created)
        second.service.update_individual(
            RIVAL_EXPERT, theirs.change(bear, description="a scar on its snout")
        )
        first.service.update_individual(
            EXPERT, mine.change(bear, photos=both_flanks()[:1], description="a pale band")
        )
        rival, overtaken = _acts(second), _acts(first, 1)

        for world in (first, second):
            world.arrive(*rival, *overtaken)

        assert _description(first) == _description(second) == [("Bear 1", "a scar on its snout", 2)]
        assert len(mine.photos_of(bear)) == len(both_flanks())
        assert database_digest(first.own.connection) == database_digest(second.own.connection)


def test_a_code_goes_to_the_creation_that_arrived_first(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine, theirs = Catalogue(first, _SPECIES), Catalogue(second, _SPECIES)
        waiting = mine.individual(mine.draft("Bear 2", description="mine"))
        winner = theirs.individual(theirs.draft("Bear 2", description="theirs"))

        first.arrive(*_acts(second))
        shown_while_waiting = first.rows("SELECT id FROM individual")
        first.arrive(*_acts(first))

        assert shown_while_waiting == [(str(winner),)]
        assert first.rows("SELECT id, description FROM individual") == [(str(winner), "theirs")]
        assert first.rows(
            "SELECT counts FROM catalogue_version WHERE entity = ?", str(waiting)
        ) == [(0,)]


def test_a_code_goes_to_the_creation_that_arrived_first_in_any_species(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine, theirs = Catalogue(first, _SPECIES), Catalogue(second, _OTHER_SPECIES)
        give_species(first.own, _OTHER_SPECIES)
        give_species(second.own, _SPECIES)
        mine.individual(mine.draft("Spot 1", description="a bear"))
        winner = theirs.individual(theirs.draft("Spot 1", description="a tapir"))
        records = [*_acts(second), *_acts(first)]

        for world in (first, second):
            world.arrive(*records)

        shown = [(str(winner), str(_OTHER_SPECIES), "a tapir")]
        assert first.rows("SELECT id, species, description FROM individual") == shown
        assert second.rows("SELECT id, species, description FROM individual") == shown
        assert database_digest(first.own.connection) == database_digest(second.own.connection)


def test_a_sighting_that_arrived_first_keeps_the_individual(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world, _SPECIES)
        bear = catalogue.individual(catalogue.draft("Bear 3"))
        world.arrive(*_acts(world))
        world.service.delete_individual(EXPERT, bear)
        shown_while_waiting = world.rows("SELECT state FROM individual")
        catalogue.sighting(bear)

        world.arrive(*_acts(world, 1))

        assert shown_while_waiting == [("Deleted",)]
        assert world.rows("SELECT state, deleted_at FROM individual") == [("Confirmed", None)]


def test_an_answer_that_arrived_but_no_longer_counts_does_not_keep_the_individual(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world, _SPECIES)
        bear = catalogue.individual(catalogue.draft("Bear 6"))
        world.arrive(*_acts(world))
        world.service.delete_individual(EXPERT, bear)
        catalogue.answer(bear, counted=False, arrived_at="2030-01-01T00:02:00.000000+00:00")

        world.arrive(*_acts(world, 1))

        assert world.rows("SELECT state FROM individual") == [("Deleted",)]


def test_an_answer_still_waiting_on_one_computer_keeps_the_individual_on_neither(
    tmp_path: Path,
) -> None:
    answer = uuid.UUID(int=93)
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine, theirs = Catalogue(first, _SPECIES), Catalogue(second, _SPECIES)
        bear = mine.individual(mine.draft("Bear 7"))
        created = _acts(first)
        first.arrive(*created)
        second.arrive(*created)
        first.service.delete_individual(EXPERT, bear)
        # The rival expert's answer names the bear but still waits in her computer's outbox.
        theirs.answer(bear, counted=True, arrived_at=None, answer=answer)
        deletion = _acts(first, 1)
        for world in (first, second):
            world.arrive(*deletion)
        # Her answer arrives after the deletion, so both computers now hold the same rows.
        mine.answer(
            bear, counted=True, arrived_at="2030-01-01T01:00:00.000000+00:00", answer=answer
        )
        with second.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = '2030-01-01T01:00:00.000000+00:00'"
                " WHERE id = ?",
                (str(answer),),
            )

        assert first.rows("SELECT state FROM individual") == [("Deleted",)]
        assert second.rows("SELECT state FROM individual") == [("Deleted",)]
        assert database_digest(first.own.connection) == database_digest(second.own.connection)


def test_a_deletion_handed_again_after_a_later_sighting_still_counts(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world, _SPECIES)
        bear = catalogue.individual(catalogue.draft("Bear 8"))
        world.arrive(*_acts(world))
        world.service.delete_individual(EXPERT, bear)
        (deletion,) = _acts(world, 1)
        world.arrive(deletion)
        catalogue.sighting(bear)

        _hand_again(world, deletion.identifier)

        assert world.rows("SELECT state FROM individual") == [("Deleted",)]


def test_a_creation_that_lost_its_code_and_is_handed_again_stays_hidden(tmp_path: Path) -> None:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine, theirs = Catalogue(first, _SPECIES), Catalogue(second, _SPECIES)
        loser = mine.individual(mine.draft("Bear 9", description="mine"))
        winner = theirs.individual(theirs.draft("Bear 9", description="theirs"))
        first.arrive(*_acts(second))
        first.arrive(*_acts(first))
        before = database_digest(first.own.connection)

        _hand_again(first, RecordId(loser))

        assert first.rows("SELECT id FROM individual") == [(str(winner),)]
        assert database_digest(first.own.connection) == before


@pytest.mark.parametrize(
    ("refused", "count", "rows"),
    [
        ("Individual", "SELECT COUNT(*) FROM individual", 0),
        ("ReferencePhoto", "SELECT COUNT(*) FROM reference_photo", 0),
        # The refused removal leaves the left photo beside the two right ones.
        ("RemovalRecord", "SELECT COUNT(*) FROM reference_photo", 3),
        ("Characteristic", "SELECT COUNT(*) FROM characteristic", 0),
        ("no record", "SELECT COUNT(*) FROM reference_photo", 2),
    ],
)
def test_a_record_that_arrives_not_counted_leaves_no_row(
    tmp_path: Path, refused: str, count: str, rows: int
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        catalogue = Catalogue(world, _SPECIES)
        marks = catalogue.characteristic("spectacle marks")
        bear = catalogue.individual(
            catalogue.draft("Bear 10", characteristics=frozenset({marks}), photos=both_flanks())
        )
        world.service.update_individual(
            EXPERT,
            catalogue.change(
                bear,
                photos=both_flanks()[1:],
                replaced=frozenset({catalogue.medium_of(bear, Flank.LEFT)}),
            ),
        )

        for record in _acts(world):
            verdict = Verdict.NOT_COUNTED if record.type == refused else Verdict.COUNTS
            world.arrive(record, verdict=verdict)

        assert world.rows(count) == [(rows,)]


# The records of one act share one stamp, so D-1091 orders them by their identifiers, whose
# last bits are random: another computer may land the act's version before its removal.
@pytest.mark.parametrize(
    "order", list(itertools.permutations(("ReferencePhoto", "RemovalRecord", "Individual")))
)
def test_an_act_gives_the_same_photos_on_another_computer_in_any_order(
    tmp_path: Path, order: tuple[str, ...]
) -> None:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine = Catalogue(first, _SPECIES)
        give_species(second.own, _SPECIES)
        bear = mine.individual(mine.draft("Bear 10", photos=both_flanks()))
        second.arrive(*_acts(first))
        left = mine.medium_of(bear, Flank.LEFT)
        first.service.update_individual(
            EXPERT, mine.change(bear, photos=both_flanks()[1:], replaced=frozenset({left}))
        )
        by_type = {record.type: record for record in first.outbox.appended[-1]}

        second.arrive(*(by_type[kind] for kind in order))

        kept = sorted(photo[3] for photo in mine.photos_of(bear))
        shown = sorted(str(row[0]) for row in second.rows("SELECT medium FROM reference_photo"))
        assert shown == kept
        assert str(left) not in kept


def test_a_replay_of_the_arrived_records_rebuilds_the_live_catalogue(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        catalogue = Catalogue(world, _SPECIES)
        marks = catalogue.characteristic("spectacle marks")
        bear = catalogue.individual(
            catalogue.draft("Bear 4", characteristics=frozenset({marks}), photos=both_flanks())
        )
        world.service.update_characteristic(EXPERT, marks, "pale spectacle marks")
        world.service.update_individual(
            EXPERT,
            catalogue.change(
                bear,
                photos=both_flanks()[1:],
                replaced=frozenset({catalogue.medium_of(bear, Flank.LEFT)}),
                best=catalogue.medium_of(bear, Flank.RIGHT),
            ),
        )
        records = _acts(world)
        world.arrive(*reversed(records))
        live = database_digest(world.own.connection)

        history = History()
        (tmp_path / "replayed").mkdir()
        with open_own_file(tmp_path / "replayed") as rebuilt:
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(AnnotationSubscriber(rebuilt).subscriber)
            # No record gives the species row, which the species list of UC-37 writes.
            give_species(rebuilt, _SPECIES)
            history.land(*world.history.arrivals.values())
            bus.catch_up()
            replayed = database_digest(rebuilt.connection)

    assert replayed == live


def test_an_individual_leaves_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        catalogue = Catalogue(world, _SPECIES)
        catalogue.individual(catalogue.draft("Bear 5", photos=both_flanks()))
        made = world.outbox.real.records_for(SHARED_FOLDER)
        written = tmp_path / "catalogue.jsonl"
        world.outbox.real.write_file(
            SHARED_FOLDER, made, OrganisationId(uuid.UUID(int=3)), signer, written
        )

    content = read_locked(written)
    verdict = check_file(content, signer.public_key()).verdict
    decoded = [decode_record(line) for line in content.split(b"\n")[1:-2]]
    assert verdict is FileVerdict.ACCEPTED
    assert decoded == made
    assert sorted(record.type for record in made) == [
        "Individual",
        "ReferencePhoto",
        "ReferencePhoto",
    ]
