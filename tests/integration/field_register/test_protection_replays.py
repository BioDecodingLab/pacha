"""The protection of stations, over any history of answers, guesses, versions, settings and merges.

Two rules must hold whatever the acts are. Computers that hold the same counted records hold the
same rows, even where a record was handed first while it waited (C52 of D-1079, D-1091). A station
that counts as protected stays protected, and never from a later moment, because its position may
have been hidden from members since then (D-949).
"""

import contextlib
import dataclasses
import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.field_register.tables import StationRow
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import RecordId, SpeciesId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record
from tests.support.field_register import RegisterWorld
from tests.support.field_register_reactions import (
    BEFORE_THE_ACTS,
    DEER,
    PACA,
    Placed,
    Scene,
    answer,
    arrive,
    arrive_waiting,
    guess,
    hand,
    listed,
    medium,
    replaced,
    rule_version,
    setting,
)

COATI: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008003"))
_NEVER_NAMED: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008009"))
_SPECIES: Final = (PACA, DEER, COATI)
_GAP: Final = 10
"""The minutes between two arrivals."""
_QUERIES: Final = (
    "SELECT * FROM species_naming ORDER BY 1, 2",
    "SELECT * FROM rule_version ORDER BY 1",
    "SELECT * FROM species_mark ORDER BY 1, 2",
    "SELECT * FROM species_version ORDER BY 1",
    "SELECT id, protected_since FROM station ORDER BY id",
)

_species = st.sampled_from(_SPECIES)
_sequences = st.sampled_from([40, 41])


@dataclasses.dataclass(frozen=True)
class _Naming:
    """An answer, or a guess, that names a species in a sequence."""

    sequence: int
    species: SpeciesId
    guessed: bool


@dataclasses.dataclass(frozen=True)
class _Version:
    """A version of the rule that marks some species, over the version in force or an older one."""

    marked: frozenset[SpeciesId]
    behind: int


@dataclasses.dataclass(frozen=True)
class _Setting:
    """The mark of a new species under the latest version, or under the one before it."""

    species: SpeciesId
    behind: int


@dataclasses.dataclass(frozen=True)
class _Replacement:
    """A merge or a split of a species, over its latest version or over its first one."""

    species: SpeciesId
    by: frozenset[SpeciesId]
    over_first: bool


type _Act = _Naming | _Version | _Setting | _Replacement


@dataclasses.dataclass(frozen=True)
class _Arriving:
    """An act, how long before its arrival it was signed, and whether it first waited here."""

    act: _Act
    late_by: int
    waited: bool


_acts = st.one_of(
    st.builds(_Naming, _sequences, _species, st.booleans()),
    st.builds(_Version, st.frozensets(_species), st.integers(0, 1)),
    st.builds(_Setting, _species, st.integers(0, 1)),
    st.builds(_Replacement, _species, st.frozensets(_species, max_size=2), st.booleans()),
)
_histories = st.lists(
    st.builds(_Arriving, _acts, st.integers(0, 45), st.booleans()), min_size=1, max_size=9
)
"""The acts in the order of their arrival."""


class _History:
    """Makes the record of each act, over the versions that the acts before it made."""

    def __init__(self, world: RegisterWorld, version_2: RecordId) -> None:
        self._world = world
        self._rules = [version_2]
        self._latest: dict[SpeciesId, RecordId] = {}

    def record(self, act: _Act, minute: int) -> Record:
        """Make the record of an act that is signed at a minute of the test's acts."""
        world = self._world
        match act:
            case _Naming(sequence, species, guessed):
                make = guess if guessed else answer
                return make(world, sequence, minute, species)
            case _Version(marked, behind):
                replaces = len(self._rules) + 1 - behind
                made = rule_version(world, replaces, *sorted(marked), minute=minute)
                if not behind:
                    self._rules.append(made.identifier)
                return made
            case _Setting(species, behind):
                rule = self._rules[max(0, len(self._rules) - 1 - behind)]
                return setting(world, rule, species, minute)
            case _Replacement():
                return self._replacement(act, minute)

    def _replacement(self, act: _Replacement, minute: int) -> Record:
        over = None if act.over_first else self._latest.get(act.species)
        made = replaced(self._world, act.species, *sorted(act.by), minute=minute, supersedes=over)
        self._latest[act.species] = made.identifier
        return made


def _rows(world: RegisterWorld) -> list[list[tuple[object, ...]]]:
    path = own_file_path(world.folder, Module.FIELD_REGISTER)
    with contextlib.closing(open_file(path, read_only=True)) as connection:
        return [connection.execute(query).fetchall() for query in _QUERIES]


def _protection(world: RegisterWorld) -> dict[str, dt.datetime]:
    moments = {row.id: row.protected_since for row in world.rows(StationRow)}
    return {
        station: dt.datetime.fromisoformat(since)
        for station, since in moments.items()
        if since is not None
    }


@contextlib.contextmanager
def _scene() -> Iterator[Scene]:
    """Open two stations with one photo each, in a folder that ends with the example."""
    with tempfile.TemporaryDirectory() as name, Scene.open(Path(name)) as scene:
        world = scene.world
        hand(
            world,
            medium(world, 1, Placed(scene.first, sequence=40), 0),
            medium(world, 2, Placed(scene.second, sequence=41), 0),
        )
        arrive(world, listed(world, COATI), minute=BEFORE_THE_ACTS + 1)
        arrive_waiting(world, minute=1)
        yield scene


def _records(scene: Scene, arriving: Sequence[_Arriving]) -> list[tuple[int, Record]]:
    """Make the record of each act, with the minute at which it arrives."""
    history = _History(scene.world, scene.marks[-1].identifier)
    minutes = range(_GAP, _GAP * (len(arriving) + 1), _GAP)
    return [
        (minute, history.record(each.act, minute - each.late_by))
        for minute, each in zip(minutes, arriving, strict=True)
    ]


@settings(max_examples=15)  # Each example replays its history over a real file.
@given(history=_histories)
def test_a_replay_of_the_same_records_ends_in_the_same_rows(history: list[_Arriving]) -> None:
    with _scene() as scene:
        world = scene.world
        records = _records(scene, history)
        waiting = [made for (_, made), each in zip(records, history, strict=True) if each.waited]
        hand(world, *waiting)
        for minute, made in records:
            arrive(world, made, minute=minute)
        lived = _rows(world)

        # A file that comes late, stamped before every other, makes the subscriber replay them all.
        arrive(world, listed(world, _NEVER_NAMED), minute=BEFORE_THE_ACTS - 1)

        assert _rows(world) == lived


@settings(max_examples=15)  # Each example lands its history one arrival at a time.
@given(history=_histories)
def test_no_later_act_takes_a_protection_away(history: list[_Arriving]) -> None:
    with _scene() as scene:
        for minute, made in _records(scene, history):
            before = _protection(scene.world)

            arrive(scene.world, made, minute=minute)

            after = _protection(scene.world)
            assert all(after[station] <= since for station, since in before.items())
