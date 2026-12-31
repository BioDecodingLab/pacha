"""Fakes of the bus's two sources, a handler whose rows depend on order, and the replay model.

The bus reads the arrived records and the waiting records through two protocols (C12 of
D-1066), so a test plugs in these fakes in place of the history and the outbox that
Synchronisation and membership will keep. The ledger handler writes one row per record with
its rank among the arrived records, so a record handled out of arrival order leaves a wrong
rank, and ``replay`` gives the rows that one replay in arrival order leaves (D-694). The
unranked ledger stands for a later version of the same reaction, which derives other rows from
the same records, so a row that the earlier version left shows when no replay follows. The
run lister writes into a table that also holds rows that no record gives, as the Desktop
shell's background work does. The status keeper writes the status and the note of a member, whose
name no record gives, as a person's status stands beside her full name. It leaves what a waiting
record gave when the record arrives not counted, so only a replay takes it back.
"""

import datetime as dt
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import (
    EVERY_ROW,
    SUBSCRIBER_STATEMENTS,
    Arrival,
    DerivedRows,
    WaitingRecord,
)
from pacha.shared_kernel.files import Module, OwnFile, Tables, TablesOutcome
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from tests.support.clock import START

# The rank is the number of arrived rows before the record, so it depends on the order.
LEDGER_STATEMENT: Final = (
    'CREATE TABLE "ledger" (\n'
    '  "record" TEXT NOT NULL PRIMARY KEY,\n'
    '  "verdict" TEXT,\n'
    '  "rank" INTEGER\n'
    ") STRICT"
)

# No handler writes this table, as none writes the exchange log of Synchronisation and
# membership, so a replay must keep its rows.
KEPT_STATEMENT: Final = 'CREATE TABLE "kept" (\n  "note" TEXT NOT NULL PRIMARY KEY\n) STRICT'

# A table of listed work holds both kinds of row, as the Desktop shell's background work does:
# runs that a handler lists from their records, and a download that the shell starts itself.
WORK_STATEMENT: Final = (
    'CREATE TABLE "work" ("id" TEXT NOT NULL PRIMARY KEY, "kind" TEXT NOT NULL) STRICT'
)

# A row of this table holds a name that no record gives beside the columns that records give, as
# the rows of people in Synchronisation and membership do (D-770). Every record of a member gives
# her status, and only some give a note.
MEMBER_STATEMENT: Final = (
    'CREATE TABLE "member" (\n'
    '  "id" TEXT NOT NULL PRIMARY KEY,\n'
    '  "name" TEXT,\n'
    '  "status" TEXT NOT NULL,\n'
    '  "note" TEXT\n'
    ") STRICT"
)

MEMBER: Final = "lena"
"""The member whom a record gives when its body names none."""

MEMBER_NAME: Final = "Lena Arce"
"""Her name, which ``add_member`` types and no record carries."""

NO_STATUS: Final = "none yet"
"""The status before any record gives one, which a replay sets again."""

REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType({"ledger": EVERY_ROW})
"""The rows that the ledger handler writes, which the subscriber clears before a replay."""

MEMBER_REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {"member": DerivedRows.resetting({"status": NO_STATUS, "note": None}, always_given="status")}
)
"""The columns that the status keeper writes, which the subscriber resets before a replay."""

type MemberRow = tuple[str, str | None, str, str | None]
"""A row of the members' table: the member, her name, her status and her note."""

type LedgerRow = tuple[str, str | None, int | None]
"""A row of the ledger: the record's identifier, its verdict and its rank among arrivals."""


def ledger_tables(module: Module) -> Tables:
    """Give a module's file the ledger, a kept table and the subscriber's tables.

    Args:
        module: The module whose file the test arranges.

    Returns:
        The tables, whose version follows their statements.
    """
    statements = (LEDGER_STATEMENT, KEPT_STATEMENT, *SUBSCRIBER_STATEMENTS)
    return Tables(module=module, statements=statements)


def keep(connection: sqlite3.Connection, note: str) -> None:
    """Write a row that no record gives into the kept table, and commit it.

    Args:
        connection: The module file's connection, outside any transaction.
        note: The row's text.
    """
    with connection:
        connection.execute("INSERT INTO kept (note) VALUES (?)", (note,))


def kept(connection: sqlite3.Connection) -> set[str]:
    """Read the rows of the kept table.

    Args:
        connection: The module file's connection.

    Returns:
        The texts of the rows.
    """
    return {str(row[0]) for row in connection.execute("SELECT note FROM kept")}


def stamp_at(minute: int) -> dt.datetime:
    """Give an invented notary stamp, a whole number of minutes after the fake clock's start.

    Args:
        minute: The minutes after the start.

    Returns:
        The stamp, in UTC.
    """
    return START + dt.timedelta(minutes=minute)


def arrival(record: Record, minute: int, verdict: Verdict = Verdict.COUNTS) -> Arrival:
    """Make the arrival of a record, with its stamp, its verdict and its line's fingerprint.

    The record's file carries the line that its author's outbox wrote, ``encode_record(record)``,
    so the fingerprint is that line's (D-1092).

    Args:
        record: The record as its author made it, without a verdict.
        minute: The minute of its file's later stamp, after the fake clock's start.
        verdict: The verdict of the arrival check; a record not counted gets a reason.

    Returns:
        The arrival.
    """
    reason = "the author's key was revoked" if verdict is Verdict.NOT_COUNTED else None
    judged = record.model_copy(update={"verdict": verdict, "reason": reason})
    key = ArrivalKey(stamp_at(minute), record.identifier)
    return Arrival(key, judged, fingerprint_of(encode_record(record)))


def by_decision(record: Record) -> Record:
    """Mark a record as the history hands it once a coordinator's decision counts it (CE-7).

    Args:
        record: The record as its author made it.

    Returns:
        The record, counted and with the mark.
    """
    return record.model_copy(
        update={"verdict": Verdict.COUNTS, "reason": None, "counted_by_decision": True}
    )


@dataclass
class History:
    """A fake of the arrived records: a set of arrivals, read in arrival order.

    Attributes:
        arrivals: Each arrival by its key; a second landing of a key adds nothing.
        reads: How many times a subscriber read the records after a checkpoint.
        withdrawn: How many arrivals left the history with a file withdrawn from its series.
        at_replay: Writes the rows that a scene wrote by hand, when a subscriber that already
            read an arrival starts over; None for a test that writes none.
    """

    arrivals: dict[ArrivalKey, Arrival] = field(default_factory=dict)
    reads: int = 0
    withdrawn: int = 0
    at_replay: Callable[[], None] | None = None
    _gave_arrivals: bool = False

    @contextmanager
    def of_one_world(self) -> Iterator[None]:
        """Drop ``at_replay`` when a world closes its files.

        A test may give the history to a core that opens files of its own. No replay of that core
        then writes into the closed file of the world.

        Yields:
            None, while the world's files are open.
        """
        try:
            yield
        finally:
            self.at_replay = None

    def land(self, *arrivals: Arrival) -> None:
        """Add arrivals, as the exchange does once their files pass the check.

        Args:
            *arrivals: The arrivals; a key that the history holds already adds nothing.
        """
        for item in arrivals:
            self.arrivals.setdefault(item.key, item)

    def withdraw(self, *keys: ArrivalKey) -> None:
        """Take arrivals back, as the exchange does with a file that fails its series (UC-10 E14.2).

        Args:
            *keys: The keys of the arrivals that leave the history.
        """
        for key in keys:
            del self.arrivals[key]
        self.withdrawn += len(keys)

    def after(self, checkpoint: ArrivalKey | None) -> Iterator[Arrival]:
        """List the arrivals after a checkpoint, in arrival order.

        Args:
            checkpoint: The key to start after, or None for the first.

        Yields:
            Each arrival whose key is greater.
        """
        self.reads += 1
        if checkpoint is None and self._gave_arrivals and self.at_replay is not None:
            self.at_replay()
        for key in sorted(self.arrivals):
            if checkpoint is None or key > checkpoint:
                self._gave_arrivals = True
                yield self.arrivals[key]

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count the arrivals up to a checkpoint, the checkpoint included.

        Args:
            checkpoint: The key to count up to.

        Returns:
            The count, plus two for each arrival withdrawn, as the protocol counts them.
        """
        return sum(1 for key in self.arrivals if key <= checkpoint) + 2 * self.withdrawn

    def last(self) -> ArrivalKey | None:
        """Give the greatest key, or None while nothing arrived.

        Returns:
            The key.
        """
        return max(self.arrivals, default=None)


@dataclass
class Waiting:
    """A fake of the waiting records: the records of this computer until they arrive.

    Attributes:
        made: Every record that this computer made, in order.
        history: The arrived records, which no longer wait.
        some_missing: True while a record stands neither here nor in the history, as one does whose
            file went up and has not been read back.
        kept: Gives the records that the outbox still holds, for a test in which PACHA takes an
            act back; None keeps every record in the list until it arrives.
    """

    history: History
    made: list[Record] = field(default_factory=list)
    some_missing: bool = False
    kept: Callable[[], list[Record]] | None = None

    def waiting(self) -> list[WaitingRecord]:
        """List the records made here that have not arrived, in the order they were made.

        Returns:
            The records, each with the fingerprint of the line that an outbox stores for it.
        """
        return [WaitingRecord.stored(record) for record in self.records()]

    def completes_history(self) -> bool:
        """Tell whether the two lists hold every record, as the test set it."""
        return not self.some_missing

    def records(self) -> list[Record]:
        """List the records made here that have not arrived, without their fingerprints.

        Returns:
            The records, in the order they were made.
        """
        arrived = {item.record.identifier for item in self.history.arrivals.values()}
        waiting = [record for record in self.made if record.identifier not in arrived]
        if self.kept is None:
            return waiting
        kept = {record.identifier for record in self.kept()}
        return [record for record in waiting if record.identifier in kept]


class PowerCutError(RuntimeError):
    """The power cut that a test makes inside a handler."""


@dataclass
class CutSwitch:
    """Makes the handlers fail at a chosen handing, as a power cut in the middle would.

    Attributes:
        countdown: The handings left before the cut; None leaves the power on.
    """

    countdown: int | None = None

    def tick(self) -> None:
        """Count one handing, and cut when the countdown reaches zero.

        Raises:
            PowerCutError: At the chosen handing.
        """
        if self.countdown is None:
            return
        self.countdown -= 1
        if self.countdown <= 0:
            self.countdown = None
            raise PowerCutError


@dataclass
class Ledger:
    """A handler that keeps one ledger row per record of its types.

    A waiting record gets a row without a verdict or a rank. An arrived record gets its verdict
    and its rank, the number of arrived rows before it, unless it arrived already, so a second
    handing changes nothing.

    Attributes:
        connection: The module file's connection, inside the subscriber's transaction.
        switch: The switch of the test's power cuts.
        handings: Each handing, as the record's identifier and its key or None.
    """

    connection: sqlite3.Connection
    switch: CutSwitch = field(default_factory=CutSwitch)
    handings: list[tuple[str, ArrivalKey | None]] = field(default_factory=list)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the record's row.

        Args:
            record: The record.
            arrival: Its arrival key, or None while it waits.
        """
        identifier = str(record.identifier)
        self.handings.append((identifier, arrival))
        if arrival is None:
            self.connection.execute(
                "INSERT OR IGNORE INTO ledger (record) VALUES (?)", (identifier,)
            )
        else:
            known = self.connection.execute(
                "SELECT 1 FROM ledger WHERE record = ? AND verdict IS NOT NULL", (identifier,)
            ).fetchone()
            if known is None:
                self.connection.execute(
                    "INSERT OR REPLACE INTO ledger (record, verdict, rank)"
                    " SELECT ?, ?, count(*) FROM ledger WHERE verdict IS NOT NULL",
                    (identifier, record.verdict),
                )
        self.switch.tick()

    def rows(self) -> set[LedgerRow]:
        """Read every row of the ledger.

        Returns:
            The rows.
        """
        return {
            (str(row[0]), row[1], row[2])
            for row in self.connection.execute("SELECT record, verdict, rank FROM ledger")
        }


@dataclass
class UnrankedLedger:
    """A later version of the ledger's reaction, which keeps each arrived row without its rank.

    Its class differs from the ledger's, as a version that changes what a handler derives
    writes a new class (C13 of D-1066), so the subscriber's declaration changes with it.

    Attributes:
        ledger: The ledger that writes each row first and counts the handings.
    """

    ledger: Ledger

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the record's row, then drop its rank.

        Args:
            record: The record.
            arrival: Its arrival key, or None while it waits.
        """
        self.ledger.handle(record, arrival)
        self.ledger.connection.execute(
            "UPDATE ledger SET rank = NULL WHERE record = ?", (str(record.identifier),)
        )


@dataclass
class ListRun:
    """A handler that lists each run as work of the kind Training in the table ``work``.

    Attributes:
        connection: The module file's connection, inside the subscriber's transaction.
    """

    connection: sqlite3.Connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the run once, whether it waits or arrived.

        Args:
            record: The run's record.
            arrival: Its arrival key, or None while it waits.
        """
        del arrival  # The row is the same whether the run waits or arrived.
        self.connection.execute(
            "INSERT OR IGNORE INTO work (id, kind) VALUES (?, 'Training')",
            (str(record.identifier),),
        )


@dataclass
class StatusKeeper:
    """A handler that gives a member the number of each record that waits or counts.

    The record's body may name the member and may carry a note. A record without a note leaves
    the member's note as it is, as a Person record leaves what it does not name. A record that
    arrived not counted gives nothing, as the handlers of Synchronisation and membership do
    (D-370). What it gave while it waited therefore stays until the subscriber replays.

    Attributes:
        connection: The module file's connection, inside the subscriber's transaction.
        switch: The switch of the test's power cuts.
        handings: The number of each record handed, in order.
    """

    connection: sqlite3.Connection
    switch: CutSwitch = field(default_factory=CutSwitch)
    handings: list[str] = field(default_factory=list)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Set the member's status to the record's number and take its note, if the record counts.

        Args:
            record: The record.
            arrival: Its arrival key, or None while it waits.
        """
        del arrival  # The status follows the verdict alone.
        number = str(record.body["number"])
        self.handings.append(number)
        if record.verdict is not Verdict.NOT_COUNTED:
            self.connection.execute(
                "INSERT INTO member (id, status, note) VALUES (?, ?, ?) ON CONFLICT (id)"
                " DO UPDATE SET status = excluded.status, note = COALESCE(excluded.note, note)",
                (record.body.get("member", MEMBER), number, record.body.get("note")),
            )
        self.switch.tick()


def add_member(connection: sqlite3.Connection) -> None:
    """Write the row of ``MEMBER`` with her name, as an act that types a name does, and commit it.

    Args:
        connection: The module file's connection, outside any transaction.
    """
    with connection:
        connection.execute(
            "INSERT INTO member VALUES (?, ?, ?, NULL)", (MEMBER, MEMBER_NAME, NO_STATUS)
        )


@contextmanager
def member_file() -> Iterator[OwnFile]:
    """Open a module file in memory that holds the members' table and the row of ``MEMBER``.

    Yields:
        The file, which closes at the end of the ``with`` block.
    """
    connection = sqlite3.connect(":memory:")
    for statement in (*ledger_tables(Module.SYNCHRONISATION).statements, MEMBER_STATEMENT):
        connection.execute(statement)
    add_member(connection)
    with OwnFile(connection, TablesOutcome.CREATED) as file:
        yield file


def member_rows(connection: sqlite3.Connection) -> list[MemberRow]:
    """Read every row of the members' table.

    Args:
        connection: The module file's connection.

    Returns:
        The rows, in the order of the members' identifiers.
    """
    rows = connection.execute("SELECT id, name, status, note FROM member ORDER BY id")
    return [(str(member), name, str(status), note) for member, name, status, note in rows]


def replayed_members(
    arrivals: Iterable[Arrival], waiting: Iterable[WaitingRecord], types: frozenset[str]
) -> list[MemberRow]:
    """Give the members' rows after one replay in arrival order, then the waiting records.

    ``MEMBER`` keeps the name that ``add_member`` typed, so her row must have a record that
    counts from the start. No act types the name of another member.

    Args:
        arrivals: Every arrived record, in any order.
        waiting: The records of this computer that have not arrived, in the order it made them.
        types: The record types that the status keeper handles.

    Returns:
        One row for each member whom a record that counts or waits gives, with the number of the
        last such record and the last note.
    """
    counted = [
        item.record
        for item in sorted(arrivals, key=lambda each: each.key)
        if item.record.verdict is Verdict.COUNTS
    ]
    rows: dict[str, MemberRow] = {}
    for record in [*counted, *(item.record for item in waiting)]:
        if record.type in types:
            member = str(record.body.get("member", MEMBER))
            given = record.body.get("note")
            earlier = rows[member][-1] if member in rows else None
            note = earlier if given is None else str(given)
            name = MEMBER_NAME if member == MEMBER else None
            rows[member] = (member, name, str(record.body["number"]), note)
    return [rows[member] for member in sorted(rows)]


def replay(
    arrivals: Iterable[Arrival],
    waiting: Iterable[WaitingRecord],
    types: frozenset[str],
    *,
    ranked: bool = True,
) -> set[LedgerRow]:
    """Give the ledger rows that one replay in arrival order leaves, then the waiting records.

    Args:
        arrivals: Every arrived record, in any order.
        waiting: The records of this computer that have not arrived.
        types: The record types that the ledger handles.
        ranked: Whether the ledger keeps each rank; the unranked ledger keeps none.

    Returns:
        The rows.
    """
    rows: dict[str, tuple[str | None, int | None]] = {}
    for item in sorted(arrivals, key=lambda each: each.key):
        identifier = str(item.record.identifier)
        if item.record.type in types and identifier not in rows:
            rows[identifier] = (item.record.verdict, len(rows) if ranked else None)
    for record in (item.record for item in waiting):
        if record.type in types:
            rows.setdefault(str(record.identifier), (None, None))
    return {(identifier, verdict, rank) for identifier, (verdict, rank) in rows.items()}
