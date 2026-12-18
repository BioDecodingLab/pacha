"""Of two equal display names, the one whose record comes first in the record series counts.

Each test hands Person records to the module's subscriber over a real SQLite file, as the bus
does on a computer, and reads which holder of a name counts (D-933, UC-44 E13.1). The series
orders records by the later notary stamp of their files, then by the record's identifier
(D-694, D-1091). Every person and name is invented (D-1082).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation import records
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import FakeClock

if TYPE_CHECKING:
    from pacha.shared_kernel.values import ArrivalKey

_ORGANISATION: Final = OrganisationId(uuid.UUID("01900000-0000-7000-8000-00000000000a"))
_KEY: Final = ComputerKeyId("4f" * 32)
_NAME: Final = "Laia"
_OTHER_NAME: Final = "Lia"


def _person_at(millisecond: int) -> PersonId:
    """Make a person's identifier whose time part orders it, as a UUID version 7 does."""
    return PersonId(uuid.UUID(f"{millisecond:08x}-0000-7000-8000-000000000000"))


@dataclass
class _Computer:
    """One computer's module file and bus, and the records that it made itself.

    Attributes:
        own: The module's own file.
        history: The records that arrived, as the bus reads them.
        waiting: The records that this computer made and that have not arrived.
        bus: The bus, with the module's subscriber on it.
    """

    own: OwnFile
    history: History
    waiting: Waiting
    bus: RecordBus

    def land(self, *arrivals: tuple[Record, int]) -> None:
        """Land records in one exchange, each at the minute of its file's later stamp."""
        self.history.land(*(arrival(record, minute) for record, minute in arrivals))
        self.bus.catch_up()

    def land_refused(self, record: Record, minute: int) -> None:
        """Land a record that the arrival check refused (D-370)."""
        self.history.land(arrival(record, minute, Verdict.NOT_COUNTED))
        self.bus.catch_up()

    def make_here(self, record: Record) -> None:
        """Save a record that this computer made, which waits until its file's stamp arrives."""
        self.waiting.made.append(record)
        self.bus.hand_on_waiting([record])

    def counted(self, display_name: str = _NAME) -> PersonId | None:
        """Give the holder of a display name whose record counts, as the store reads her."""
        with self.own.transaction() as connection:
            found = MembershipRows(connection).person_with_display_name(display_name)
        return None if found is None else found.id


@dataclass
class _Records:
    """Makes the records of the test's organisation, each later than the one before.

    Attributes:
        clock: The trusted clock, whose instant gives each identifier its time part.
    """

    clock: FakeClock = field(default_factory=FakeClock)

    def organisation(self) -> Record:
        """Make the Organisation record, which every computer holds before any person."""
        body = records.OrganisationBody(organisation=_ORGANISATION, name="Red de prueba")
        return self._make(records.ORGANISATION, body, _person_at(1))

    def recorded(self, person: PersonId) -> Record:
        """Make a coordinator's record of a person, which carries no display name (D-810)."""
        body = records.PersonBody(person=person, organisation=_ORGANISATION)
        return self._make(records.PERSON, body, person)

    def named(self, person: PersonId, display_name: str = _NAME) -> Record:
        """Make the record in which a person writes her display name."""
        body = records.PersonBody(
            person=person, organisation=_ORGANISATION, display_name=display_name
        )
        return self._make(records.PERSON, body, person)

    def _make(self, record_type: str, body: FrozenModel, author: PersonId) -> Record:
        self.clock.advance(dt.timedelta(milliseconds=1))
        return RecordMaker(self.clock, _KEY).make(record_type, body, author=author)


@contextmanager
def _computer(folder: Path, made: _Records) -> Iterator[_Computer]:
    """Open a computer that holds the organisation, which arrived at minute 0."""
    folder.mkdir(parents=True, exist_ok=True)
    with open_own_file(folder) as own:
        history = History()
        waiting = Waiting(history)
        bus = RecordBus(history, waiting)
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        computer = _Computer(own, history, waiting, bus)
        computer.land((made.organisation(), 0))
        yield computer


def test_a_person_recorded_before_she_wrote_her_name_counts_by_her_name_record(
    tmp_path: Path,
) -> None:
    made = _Records()
    recorded_early, signed_up = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.recorded(recorded_early), 1))

        computer.land((made.named(signed_up), 5), (made.named(recorded_early), 7))

        assert recorded_early < signed_up
        assert computer.counted() == signed_up


def test_two_name_records_of_one_file_count_in_the_order_of_their_identifiers(
    tmp_path: Path,
) -> None:
    made = _Records()
    # The person with the later identifier writes the earlier record.
    first, second = made.named(_person_at(9)), made.named(_person_at(8))
    with _computer(tmp_path, made) as computer:
        computer.land((second, 5), (first, 5))

        assert computer.counted() == _person_at(9)


def test_a_name_record_that_waits_comes_after_every_record_that_arrived(tmp_path: Path) -> None:
    made = _Records()
    mine, theirs = _person_at(2), _person_at(3)
    my_record = made.named(mine)
    with _computer(tmp_path, made) as computer:
        computer.make_here(my_record)

        computer.land((made.named(theirs), 9))

        assert computer.counted() == theirs


def test_a_late_record_with_an_earlier_stamp_moves_the_count_to_its_author(
    tmp_path: Path,
) -> None:
    made = _Records()
    earlier, later = _person_at(2), _person_at(3)
    early_record, late_record = made.named(earlier), made.named(later)
    with _computer(tmp_path, made) as computer:
        computer.land((late_record, 9))
        counted_before = computer.counted()

        computer.land((early_record, 6))

        assert counted_before == later
        assert computer.counted() == earlier


def test_a_record_made_here_takes_its_file_stamp_when_it_arrives(tmp_path: Path) -> None:
    made = _Records()
    mine, theirs = _person_at(2), _person_at(3)
    my_record = made.named(mine)
    with _computer(tmp_path, made) as computer:
        computer.make_here(my_record)

        computer.land((my_record, 5), (made.named(theirs), 7))

        assert computer.counted() == mine


def test_a_record_handed_as_waiting_after_its_arrival_keeps_its_place(tmp_path: Path) -> None:
    made = _Records()
    mine, theirs = _person_at(2), _person_at(3)
    my_record = made.named(mine)
    with _computer(tmp_path, made) as computer:
        computer.land((my_record, 5), (made.named(theirs), 7))

        computer.bus.hand_on_waiting([my_record])

        assert computer.counted() == mine


def test_a_refused_name_record_gives_its_author_no_place(tmp_path: Path) -> None:
    made = _Records()
    mine, theirs = _person_at(2), _person_at(3)
    my_record = made.named(mine)
    with _computer(tmp_path, made) as computer:
        computer.make_here(my_record)

        computer.land_refused(my_record, 5)
        computer.land((made.named(theirs), 7))

        assert computer.counted() == theirs


def test_a_later_refused_name_record_leaves_her_earlier_place(tmp_path: Path) -> None:
    made = _Records()
    first, other = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.named(first), 2), (made.named(other), 4))

        computer.land_refused(made.named(first, _OTHER_NAME), 6)

        assert computer.counted() == first


def test_her_latest_name_record_gives_her_place(tmp_path: Path) -> None:
    made = _Records()
    renamed, other = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.named(renamed, _OTHER_NAME), 2), (made.named(other), 4))

        computer.land((made.named(renamed), 6))

        assert computer.counted() == other


def test_a_holder_left_out_leaves_the_next_holder_in_the_series(tmp_path: Path) -> None:
    made = _Records()
    first, second = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.named(first), 2), (made.named(second), 4))

        with computer.own.transaction() as connection:
            rows = MembershipRows(connection)
            without_first = rows.person_with_display_name(_NAME, other_than=first)
            without_second = rows.person_with_display_name(_NAME, other_than=second)

    assert without_first is not None
    assert without_first.id == second
    assert without_second is not None
    assert without_second.id == first


def test_a_later_record_without_a_display_name_leaves_her_place(tmp_path: Path) -> None:
    made = _Records()
    first, other = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.named(first), 2), (made.named(other), 4))

        computer.land((made.recorded(first), 6))

        assert computer.counted() == first


def test_a_name_she_wrote_after_her_last_arrival_waits_for_a_place_of_its_own(
    tmp_path: Path,
) -> None:
    made = _Records()
    renamed, other = _person_at(2), _person_at(3)
    with _computer(tmp_path, made) as computer:
        computer.land((made.named(renamed, _OTHER_NAME), 2), (made.named(other), 4))

        computer.make_here(made.named(renamed))

        assert computer.counted() == other


# -- Every computer counts the same holder of a name --------------------------------------------

_PEOPLE: Final = tuple(_person_at(millisecond) for millisecond in (2, 3, 4))


@dataclass(frozen=True, slots=True)
class _File:
    """A record file that reached the cloud store: its later stamp's minute and its records."""

    minute: int
    written: tuple[tuple[PersonId, str], ...]


@st.composite
def _files(draw: st.DrawFn) -> list[_File]:
    """Draw up to five files of name records, whose stamps may tie, as two notaries allow."""
    written = st.tuples(st.sampled_from(_PEOPLE), st.sampled_from((_NAME, _OTHER_NAME)))
    file = st.builds(
        _File,
        minute=st.integers(min_value=1, max_value=8),
        written=st.lists(written, min_size=1, max_size=3).map(tuple),
    )
    return draw(st.lists(file, min_size=1, max_size=5))


def _expected_holders(made: list[tuple[Record, int]]) -> dict[str, PersonId]:
    """Give the holder of each name that the record series counts, from the records alone.

    Each person holds the name of her latest record in the series, at that record's place, and
    of two holders of one name the one at the earlier place counts (D-933, D-1091).
    """
    latest: dict[PersonId, tuple[ArrivalKey, str]] = {}
    for record, minute in made:
        body = records.read_body(records.PersonBody, record)
        assert body.display_name is not None
        key = arrival(record, minute).key
        if body.person not in latest or latest[body.person][0] < key:
            latest[body.person] = (key, body.display_name)
    holders: dict[str, tuple[ArrivalKey, PersonId]] = {}
    for person, (key, name) in latest.items():
        if name not in holders or key < holders[name][0]:
            holders[name] = (key, person)
    return {name: person for name, (_key, person) in holders.items()}


@given(files=_files(), data=st.data())
def test_every_computer_counts_the_same_holder_whatever_the_order_the_files_arrive_in(
    tmp_path_factory: pytest.TempPathFactory, files: list[_File], data: st.DataObject
) -> None:
    made_by = _Records()
    made = [
        [(made_by.named(person, name), file.minute) for person, name in file.written]
        for file in files
    ]
    orders = [data.draw(st.permutations(range(len(files)))) for _ in range(2)]
    folder = tmp_path_factory.mktemp("order")
    counted: list[dict[str, PersonId | None]] = []
    for number, order in enumerate(orders):
        with _computer(folder / str(number), made_by) as computer:
            for index in order:
                computer.land(*made[index])
            counted.append({name: computer.counted(name) for name in (_NAME, _OTHER_NAME)})

    expected = _expected_holders([pair for file in made for pair in file])
    assert counted[0] == counted[1]
    assert {name: person for name, person in counted[0].items() if person is not None} == expected
