"""The Field register's reactions run through the record bus, on the real SQLite file.

The records of Media and Annotation reach the subscriber as the bus hands them: first waiting on
the author's computer, then arrived, maybe twice, maybe late, and maybe after a restart. The rows
that the reactions derive must end the same in every case (C52 of D-1079, D-1091).
"""

# pylint: disable=duplicate-code  # The test restates the tables of the reactions on purpose.

import contextlib
import tempfile
from collections.abc import Iterator
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.field_register.reactions import REACTION_TABLES
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import SpeciesId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict
from tests.support.bus import History, Waiting, arrival
from tests.support.field_register import RegisterWorld
from tests.support.field_register_reactions import (
    BEFORE_THE_ACTS,
    DEER,
    PACA,
    Placed,
    Scene,
    arrive,
    copy,
    guessed_by,
    hand,
    ident,
    ingested,
    land,
    listed,
    mapped,
    medium,
    place_lost,
    replaced,
    sighting,
)

# Every row of the reactions' tables, and the derived columns of the module's own tables.
_TABLES = (
    "medium_placement",
    "sensitive_sighting",
    "medium_copy",
    "lost_backup_place",
    "card_place",
    "failed_card",
    "known_species",
    "species_naming",
    "rule_version",
    "species_mark",
    "species_version",
    "model_mapping",
    "species_guess",
)
_DERIVED = (
    "SELECT * FROM medium_placement ORDER BY 1",
    "SELECT * FROM sensitive_sighting ORDER BY 1",
    "SELECT * FROM medium_copy ORDER BY 1",
    "SELECT * FROM lost_backup_place ORDER BY 1",
    "SELECT * FROM card_place ORDER BY 1",
    "SELECT * FROM failed_card ORDER BY 1",
    "SELECT * FROM known_species ORDER BY 1",
    "SELECT * FROM species_naming ORDER BY 1, 2",
    "SELECT * FROM rule_version ORDER BY 1",
    "SELECT * FROM species_mark ORDER BY 1, 2",
    "SELECT * FROM species_version ORDER BY 1",
    "SELECT * FROM model_mapping ORDER BY 1, 2, 3",
    "SELECT * FROM species_guess ORDER BY 1, 2, 3",
    "SELECT id, state FROM deployment ORDER BY id",
    "SELECT id, protected_since FROM station ORDER BY id",
)


def _acts(scene: Scene) -> list[Record]:
    """Give the records of a backup, a move, sightings, a guess and a lost place, in order."""
    world, first, second = scene.world, scene.first, scene.second
    return [
        ingested(world, first),
        ingested(world, second),
        medium(world, 1, Placed(first, sequence=40), 1),
        medium(world, 2, Placed(first, sequence=40), 1),
        copy(world, 1, place=7, minute=2),
        copy(world, 2, place=8, minute=2),
        sighting(world, 40, 10, kind="Proposal"),
        medium(world, 2, Placed(second, sequence=41), 20),
        sighting(world, 40, 30),
        guessed_by(world, 40, 31, "Cuniculus"),
        place_lost(world, 7, minute=40),
    ]


def _acts_that_count_from_their_arrival(scene: Scene) -> list[Record]:
    """Give the records whose rows depend on their arrival: a merge, a mapping and a species."""
    return [
        replaced(scene.world, DEER, PACA, minute=50),
        listed(scene.world, SpeciesId(ident(8003)), 52),
        mapped(scene.world, {"Cuniculus": PACA}, 55),
    ]


def _rows(world: RegisterWorld) -> list[list[tuple[object, ...]]]:
    """Read every row that the reactions derive, through Python's sqlite3, read-only."""
    path = own_file_path(world.folder, Module.FIELD_REGISTER)
    # The connection's own with block commits and leaves the connection open until a garbage
    # collection, and Windows then refuses to delete the file, so closing() ends it at once
    # (D-1119).
    with contextlib.closing(open_file(path, read_only=True)) as connection:
        return [connection.execute(query).fetchall() for query in _DERIVED]


def test_the_rows_compared_cover_every_table_of_the_reactions() -> None:
    assert _TABLES == REACTION_TABLES


@contextlib.contextmanager
def _reader(folder: Path, author: Scene) -> Iterator[RegisterWorld]:
    """Open another computer, where the author's species and version of the rule arrived."""
    with RegisterWorld.open(folder) as world:
        arrive(world, *author.marks, minute=BEFORE_THE_ACTS)
        yield world


def _whole_history(world: RegisterWorld, acts: list[Record]) -> list[Record]:
    """Give every record that a reader receives: the author's own ones, then the acts."""
    own = [r for r in world.outbox.waiting.made if r not in acts]
    return own + acts


def test_waiting_then_arrived_twice_leaves_the_rows_of_a_reader(tmp_path: Path) -> None:
    with Scene.open(tmp_path / "author") as author:
        acts = [*_acts(author), *_acts_that_count_from_their_arrival(author)]
        hand(author.world, *acts)
        records = _whole_history(author.world, acts)
        land(author.world, *records)
        # The history holds one arrival per stamp and record, so the second handing of an arrived
        # record needs a later stamp.
        land(author.world, *records, first_minute=len(records))
        author.world.outbox.bus.hand_on_waiting(acts)

        with _reader(tmp_path / "reader", author) as reader:
            land(reader, *records)

            assert _rows(author.world) == _rows(reader)


def test_late_record_replays_into_the_rows_of_the_arrival_order(tmp_path: Path) -> None:
    with Scene.open(tmp_path / "author") as author:
        acts = _acts(author)
        records = _whole_history(author.world, acts)
        arrivals = [arrival(r, m) for m, r in enumerate(records)]
        late = arrivals[len(records) - len(acts) + 2]
        land(author.world, *records)

        with _reader(tmp_path / "reader", author) as reader:
            reader.outbox.waiting.history.land(*[a for a in arrivals if a is not late])
            reader.outbox.bus.catch_up()
            reader.outbox.waiting.history.land(late)
            reader.outbox.bus.catch_up()

            assert _rows(reader) == _rows(author.world)


def test_replay_drops_the_copy_of_a_waiting_record_that_arrived_refused(tmp_path: Path) -> None:
    with Scene.open(tmp_path / "author") as author:
        world = author.world
        records = _whole_history(world, _acts(author))
        arrivals = [arrival(r, m) for m, r in enumerate(records)]
        world.outbox.waiting.history.land(*arrivals[:-1])
        world.outbox.bus.catch_up()
        refused = copy(world, 2, place=9, minute=50)
        hand(world, refused)
        world.outbox.waiting.history.land(arrival(refused, len(records), Verdict.NOT_COUNTED))
        world.outbox.bus.catch_up()

        world.outbox.waiting.history.land(arrivals[-1])
        world.outbox.bus.catch_up()

        with _reader(tmp_path / "reader", author) as reader:
            land(reader, *records)
            assert _rows(world) == _rows(reader)


def test_subscriber_resumes_from_its_checkpoint_after_a_restart(tmp_path: Path) -> None:
    with Scene.open(tmp_path / "author") as author:
        records = _whole_history(author.world, _acts(author))
        arrivals = [arrival(r, m) for m, r in enumerate(records)]
        land(author.world, *records)
        with _reader(tmp_path / "reader", author) as reader:
            reader.outbox.waiting.history.land(*arrivals[:-3])
            reader.outbox.bus.catch_up()

            history = History()
            history.land(*reader.outbox.waiting.history.after(None))
            history.land(*arrivals[-3:])
            restarted = FieldRegisterSubscriber(reader.own)
            checkpoint = restarted.checkpoint
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(restarted.subscriber)
            bus.catch_up()

            assert checkpoint == arrivals[-4].key
            assert history.reads == 1
            assert _rows(reader) == _rows(author.world)


@settings(max_examples=12)  # Each example opens two module files and makes four commands.
@given(order=st.permutations(range(11)))
def test_any_order_of_the_acts_leaves_the_same_rows(order: list[int]) -> None:
    with _folder() as folder, Scene.open(folder / "author") as author:
        acts = _acts(author)
        records = _whole_history(author.world, acts)
        own = records[: len(records) - len(acts)]
        with _reader(folder / "sorted", author) as sorted_reader:
            land(sorted_reader, *records)
            expected = _rows(sorted_reader)
        with _reader(folder / "shuffled", author) as shuffled:
            land(shuffled, *own, *[acts[i] for i in order])

            assert _rows(shuffled) == expected


@contextlib.contextmanager
def _folder() -> Iterator[Path]:
    """Give a folder of one Hypothesis example's own, removed at the end of the example."""
    with tempfile.TemporaryDirectory() as name:
        yield Path(name)
