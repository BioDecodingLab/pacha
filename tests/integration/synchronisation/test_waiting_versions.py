"""A version of a field that arrives before the version it replaces waits for it (UC-10 E5, E11).

While no notary answers, an expert's file goes up without its stamps. Her next file may get its
stamps first, since an exchange sends a new file before it asks for the stamps of an earlier one.
The first tests play that outage with whole exchanges. The last one lands and moves files in any
order, straight in ``ExchangeStore``. Olga is the coordinator, Iker is an expert, and Rita reads
(the people are invented).
"""

import sqlite3
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.desktop_shell.tables import open_own_file as open_shell_file
from pacha.shared_kernel.bus import Subscriber
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    NoticeKind,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.views import OwnerFile, RefusedActView
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import REBUILT, History, Ledger, Waiting, ledger_tables, stamp_at
from tests.support.exchange_world import SHARED, Computer, World, waiting_file, world_in
from tests.support.membership import found, grant, person_of, sign_up
from tests.support.notice_audience import FakeAudience

if TYPE_CHECKING:
    from pydantic import JsonValue

_EVERYONE: Final = FieldReaders.EVERY_MEMBER
_RESTRICTED: Final = FieldReaders.COORDINATORS_ONLY
_COUNTS: Final = (Verdict.COUNTS, None)
_WAITS: Final = (Verdict.NOT_COUNTED, "it waits for the version of the field that it replaces")
_REFUSED: Final = (
    Verdict.NOT_COUNTED,
    "its author held no role that allows it when it arrived",
)


@dataclass(frozen=True)
class _Team:
    world: World
    olga: Computer
    iker: Computer
    rita: Computer

    def exchange(self, *computers: Computer) -> None:
        """Let each computer exchange in turn, five minutes apart."""
        for computer in computers:
            self.world.advance()
            # Each computer exchanges as its own person, who signs the stamps that it carries.
            computer.service.synchronise(
                computer.author, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )


@contextmanager
def _team(folder: Path) -> Iterator[_Team]:
    """Open the three computers, whose people hold their roles once the first files arrive."""
    with world_in(folder) as world:
        world.acts = MembershipCheck()
        olga, iker, rita = (
            world.computer(name, author=person_of(name)) for name in ("olga", "iker", "rita")
        )
        found(olga)
        sign_up(iker)
        for person, role in ((olga, Role.COORDINATOR), (olga, Role.EXPERT), (iker, Role.EXPERT)):
            grant(olga, person.author, role, world.clock.now())
        yield _Team(world, olga, iker, rita)


def _version(author: Computer, readers: FieldReaders | None, replaces: RecordId | None) -> Record:
    """Make a version of the one field of these tests; a deletion names no readers."""
    body: dict[str, JsonValue] = {"field": "coat"}
    if readers is not None:
        body["readers"] = readers.value
    made = author.record(OBSERVATION_FIELD)
    return made.model_copy(update={"body": body, "superseded_record": replaces})


def _saved(author: Computer, readers: FieldReaders, replaces: RecordId | None) -> Record:
    """Save a version on its author's computer, whose next exchange sends it."""
    version = _version(author, readers, replaces)
    author.outbox.append(version)
    return version


def _verdict_on(computer: Computer, version: Record) -> tuple[Verdict | None, str | None]:
    """Read the state of a record on a computer, whose history lists a waiting one as unheard."""
    record = next(
        arrival.record
        for arrival in computer.history.after(None)
        if arrival.record.identifier == version.identifier
    )
    return record.verdict, record.reason


def _told_not_counted(world: World, computer: Computer) -> OwnFile:
    """Open the notices of a computer, which its bus writes from now on."""
    folder = computer.folder / "shell"
    folder.mkdir()
    own = world.stack.enter_context(open_shell_file(folder))
    kept = RefusedActView(OwnerFile.of(computer.folder, Module.SYNCHRONISATION))
    computer.bus.subscribe(DesktopShellSubscriber(own, FakeAudience(), kept=kept).subscriber)
    return own


def _notices(own: OwnFile) -> list[str]:
    rows = own.connection.execute(
        "SELECT record FROM notice WHERE kind = ?", (NoticeKind.RECORD_NOT_COUNTED.value,)
    )
    return [str(record) for (record,) in rows]


def test_an_experts_rename_that_overtakes_her_field_after_an_outage_counts_on_every_computer(
    tmp_path: Path,
) -> None:
    with _team(tmp_path) as team:
        team.exchange(team.olga, team.iker)
        team.world.silence_notaries()
        field = _saved(team.iker, _EVERYONE, None)
        team.exchange(team.iker)
        team.world.silence_notaries(silent=False)
        rename = _saved(team.iker, _EVERYONE, field.identifier)

        # The exchange that carries the rename then asks for the stamps of the field's file.
        team.exchange(team.iker, team.rita)
        first = _verdict_on(team.rita, rename)
        waiting = team.rita.own.connection.execute("SELECT COUNT(*) FROM refused_act").fetchone()
        team.exchange(*(team.iker, team.rita, team.olga) * 2)

        assert (first, waiting) == (_WAITS, (0,))
        for computer in (team.iker, team.rita, team.olga):
            assert [_verdict_on(computer, each) for each in (rename, field)] == [_COUNTS, _COUNTS]
            arrived = [
                each.record.identifier
                for each in computer.arrived()
                if each.record.type == OBSERVATION_FIELD
            ]
            assert arrived == [rename.identifier, field.identifier]


def test_an_experts_open_version_that_overtakes_a_restriction_is_refused_once_it_arrives(
    tmp_path: Path,
) -> None:
    with _team(tmp_path) as team:
        team.exchange(team.olga, team.iker)
        field = _saved(team.olga, _EVERYONE, None)
        team.exchange(team.olga, team.iker)
        notices = _told_not_counted(team.world, team.iker)
        team.world.silence_notaries()
        restriction = _saved(team.olga, _RESTRICTED, field.identifier)
        team.exchange(team.olga)
        team.world.silence_notaries(silent=False)
        opened = _saved(team.iker, _EVERYONE, restriction.identifier)

        team.exchange(team.iker, team.iker)
        first, told_first = _verdict_on(team.iker, opened), _notices(notices)
        team.exchange(*(team.olga, team.iker, team.rita) * 2)

        # Only the restriction shows that the version changes who may read the field, so nobody
        # hears of a refusal before it arrives (UC-10 E5.1, E23.1; UC-43 V5).
        assert (first, told_first) == (_WAITS, [])
        assert _notices(notices) == [str(opened.identifier)]
        for computer in (team.iker, team.rita, team.olga):
            assert [_verdict_on(computer, each) for each in (opened, restriction)] == [
                _REFUSED,
                _COUNTS,
            ]
        marks = team.rita.own.connection.execute(
            "SELECT id, coordinator_may_count FROM refused_act"
        )
        assert marks.fetchall() == [(str(opened.identifier), 0)]


class _Reading:
    """One computer that admitted the members, with a module that hears the field's versions."""

    def __init__(self, folder: Path, stack: ExitStack, people: Sequence[Sequence[Record]]) -> None:
        folder.mkdir()
        self._own = stack.enter_context(open_own_file(folder))
        self._store = ExchangeStore(self._own)
        module = stack.enter_context(
            OwnFile.prepare(sqlite3.connect(folder / "heard"), ledger_tables(Module.ANNOTATION))
        )
        for own in (self._own, module):
            # The test checks the order of the arrivals, not their durability, so no commit waits
            # for the disk, which keeps the many examples fast.
            own.connection.execute("PRAGMA synchronous = OFF")
        self.ledger = Ledger(module.connection)
        self._module = Subscriber(
            Module.ANNOTATION, module, {OBSERVATION_FIELD: self.ledger}, rebuilt=REBUILT
        )
        for minute, records in enumerate(people):
            self.land(f"people-{minute}", minute, records)
        self.hear()

    def land(self, name: str, minute: int, records: Sequence[Record]) -> None:
        """Accept a file of one author's records at a stamp."""
        lines = [encode_record(record) for record in records]
        content = b"\n".join((b"{}", *lines, b"{}")) + b"\n"
        file = replace(
            waiting_file(name, fingerprint_of(content)),
            key=records[0].key,
            folder=SHARED.folder,
            number=1,
            content=content,
        )
        self._store.settle(file, [ReadRecord.read(line) for line in lines], stamp_at(minute))

    def file(self, name: str) -> ReceivedFile:
        """Give the row of a file that landed."""
        row = self._store.file_at(waiting_file(name, "0").path)
        assert row is not None
        return row

    def withdraw(self, name: str) -> None:
        """Reject a file that failed the rule of its series (UC-10 E14.2)."""
        self._store.withdraw(self.file(name), "its predecessor names another file")

    def move(self, name: str, minute: int, records: Sequence[Record]) -> None:
        """Count a file from another arrival, as a witness or a second stamp does (D-908)."""
        file = self.file(name)
        read = [ReadRecord.read(encode_record(record)) for record in records]
        self._store.move(file, replace(file, arrived_at=stamp_at(minute)), read)

    def hear(self) -> None:
        """Judge the acts and hand them to the module, as an exchange does."""
        self._store.judge_acts(MembershipCheck(), {})
        history = ArrivalHistory(self._own)
        self._module.catch_up(history, Waiting(History()))

    def verdicts(self) -> list[tuple[object, ...]]:
        """List every record's state with the coordinators' mark, in arrival order."""
        return self._own.connection.execute(
            "SELECT record.id, record.arrived_at, record.verdict, record.reason,"
            " refused_act.coordinator_may_count FROM record"
            " LEFT JOIN refused_act ON refused_act.id = record.id ORDER BY arrived_at, record.id"
        ).fetchall()


@dataclass(frozen=True)
class _Drawn:
    """A version as Hypothesis draws it.

    Attributes:
        author: The name of the computer that makes it.
        readers: The readers that it names, or None for a deletion.
        minute: The minute at which its file arrives, or None when no file comes.
        is_rival: Whether it replaces the same version as the one drawn before it (UC-43 E10), in
            place of replacing that one.
    """

    author: str
    readers: FieldReaders | None
    minute: int | None
    is_rival: bool = False


@dataclass(frozen=True)
class _Members:
    """The computers of Olga and Iker, which only make records, and the files that admit both."""

    computers: Mapping[str, Computer]
    files: Sequence[Sequence[Record]]


_MINUTES: Final = st.integers(min_value=2, max_value=6)
_VERSIONS: Final = st.lists(
    st.builds(
        _Drawn,
        author=st.sampled_from(["iker", "olga"]),
        readers=st.sampled_from([_EVERYONE, _RESTRICTED, None]),
        minute=st.none() | _MINUTES,
        is_rival=st.booleans(),
    ),
    min_size=2,
    max_size=4,
)


@pytest.fixture(scope="module")
def members(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_Members]:
    with _team(tmp_path_factory.mktemp("members")) as team:
        people = [tuple(each.outbox.records_for(SHARED)) for each in (team.olga, team.iker)]
        yield _Members(team.world.computers, people)


# Each version comes in a file of its own.
@example(
    # Both renames wait for the field, whose file arrives behind them and decides them both.
    versions=[
        _Drawn("iker", _EVERYONE, 4),
        _Drawn("iker", _EVERYONE, 2),
        _Drawn("iker", _EVERYONE, 3, is_rival=True),
    ],
    order=[1, 2, 0],
    later=None,
)
@example(
    # The deletion links the open version to the restriction that decides it.
    versions=[
        _Drawn("olga", _RESTRICTED, 5),
        _Drawn("iker", None, 4),
        _Drawn("iker", _EVERYONE, 3),
    ],
    order=[2, 1, 0],
    later=None,
)
@example(
    # The field leaves with its file, so both renames wait again.
    versions=[
        _Drawn("iker", _EVERYONE, 4),
        _Drawn("iker", _EVERYONE, 2),
        _Drawn("iker", _EVERYONE, 3, is_rival=True),
    ],
    order=[0, 1, 2],
    later=(0, None),
)
@example(
    # The check refused the first version, so the second one, which builds on it, does not wait.
    versions=[_Drawn("iker", _RESTRICTED, 3), _Drawn("iker", _RESTRICTED, 4)],
    order=[0, 1],
    later=None,
)
@example(
    # The field never comes, so the second rename waits for the first, which waits for the field.
    versions=[
        _Drawn("iker", _EVERYONE, None),
        _Drawn("iker", _EVERYONE, 3),
        _Drawn("iker", _EVERYONE, 4),
    ],
    order=[1, 2],
    later=None,
)
@given(
    versions=_VERSIONS,
    order=st.permutations(range(4)),
    later=st.none() | st.tuples(st.integers(0, 3), st.none() | _MINUTES),
)
def test_files_that_land_move_and_leave_in_any_order_end_as_one_reading_of_what_stayed(
    members: _Members,
    versions: list[_Drawn],
    order: list[int],
    later: tuple[int, int | None] | None,
) -> None:
    made: list[Record] = []
    for drawn in versions:
        replaces = None
        if made:
            replaces = made[-1].superseded_record if drawn.is_rival else made[-1].identifier
        made.append(_version(members.computers[drawn.author], drawn.readers, replaces))
    minutes = {n: each.minute for n, each in enumerate(versions) if each.minute is not None}
    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        any_order, at_once = (
            _Reading(Path(folder) / name, stack, members.files) for name in ("any", "once")
        )

        for n in order:
            if n in minutes:
                any_order.land(f"version-{n}", minutes[n], [made[n]])
                any_order.hear()
        if later is not None and later[0] in minutes:
            n, minute = later
            if minute is None:
                del minutes[n]
                any_order.withdraw(f"version-{n}")
            else:
                minutes[n] = minute
                any_order.move(f"version-{n}", minute, [made[n]])
            any_order.hear()
        for n, minute in minutes.items():
            at_once.land(f"version-{n}", minute, [made[n]])
        at_once.hear()

        assert any_order.verdicts() == at_once.verdicts()
        assert any_order.ledger.rows() == at_once.ledger.rows()
