"""Fakes of the bus's two sources, a handler whose rows depend on order, and the replay model.

The bus reads the arrived records and the waiting records through two protocols (C12 of
D-1066), so a test plugs in these fakes in place of the history and the outbox that
Synchronisation and membership will keep. The ledger handler writes one row per record with
its rank among the arrived records, so a record handled out of arrival order leaves a wrong
rank, and ``replay`` gives the rows that one replay in arrival order leaves (D-694). The
unranked ledger stands for a later version of the same reaction, which derives other rows from
the same records, so a row that the earlier version left shows when no replay follows. The
run lister writes into a table that also holds rows that no record gives, as the Desktop
shell's background work does.
"""

import datetime as dt
import sqlite3
from collections.abc import Iterable, Iterator, Mapping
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
from pacha.shared_kernel.files import Module, Tables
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

REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType({"ledger": EVERY_ROW})
"""The rows that the ledger handler writes, which the subscriber clears before a replay."""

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


@dataclass
class History:
    """A fake of the arrived records: a set of arrivals, read in arrival order.

    Attributes:
        arrivals: Each arrival by its key; a second landing of a key adds nothing.
        reads: How many times a subscriber read the records after a checkpoint.
        withdrawn: How many arrivals left the history with a file withdrawn from its series.
    """

    arrivals: dict[ArrivalKey, Arrival] = field(default_factory=dict)
    reads: int = 0
    withdrawn: int = 0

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
        for key in sorted(self.arrivals):
            if checkpoint is None or key > checkpoint:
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
    """

    history: History
    made: list[Record] = field(default_factory=list)

    def waiting(self) -> list[WaitingRecord]:
        """List the records made here that have not arrived, in the order they were made.

        Returns:
            The records, each with the fingerprint of the line that an outbox stores for it.
        """
        return [WaitingRecord.stored(record) for record in self.records()]

    def records(self) -> list[Record]:
        """List the records made here that have not arrived, without their fingerprints.

        Returns:
            The records, in the order they were made.
        """
        arrived = {item.record.identifier for item in self.history.arrivals.values()}
        return [record for record in self.made if record.identifier not in arrived]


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
