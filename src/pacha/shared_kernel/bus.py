"""The event bus, which hands each record to the subscribers of its type in arrival order.

A saved record is the event between modules (D-1056). The bus follows the simple events of
Robust Python, Ch. 18 (C16 of D-1066): each module's subscriber names the record types it
handles, and the module that writes a record never learns who listens. The bus hands a record
on twice, as the sequence «One answer reaches every computer» of docs/architecture.md shows:

1. When the record joins the outbox, it is waiting, so it has no arrival position and no
   verdict yet. The author's computer shows the act at once.
2. When its file arrives with its notary stamps, the record has its arrival key and the verdict
   of the arrival check (D-370). The subscriber's checkpoint moves only at this second handing.

Both handings carry the record's fingerprint, the SHA-256 of its line as written (D-1092): the
line that the outbox stored while the record waits, and the line of the file that carried it
once it arrived. The record file carries the outbox's line byte for byte, so the two agree. A
handler that keeps the fingerprint, as the founding record's does for the join code (D-772),
reads it from the bus, because a line written again from the record can differ from the line
that another writer made (D-1093).

Each subscriber keeps its checkpoint, the arrival key of the last record it went past, in its
module's own file (D-1091, D-1057). At every start, and whenever records arrive, it reads from
Synchronisation and membership the records after its checkpoint, in arrival order (C52 of
D-1079). A record can still land before the checkpoint, when its file or its stamp comes late
(D-597), and a late copy with an earlier stamp can take the count from a copy before it
(D-601). A file that counted before its predecessor can also leave the history with its records
(UC-10 E14.2).

The checkpoint therefore also keeps how many records had arrived up to it. When that count
grows, the subscriber clears the rows that its handlers derived from records and replays every
arrived record, so those rows always equal one replay in arrival order (D-694). Rows that no
record gives, such as the exchange log of Synchronisation and membership or a download that the
Desktop shell starts itself, stay, because no replay could rebuild them. A table can hold both
kinds of row, and one row can hold a column that no record gives, such as a person's full name
(D-770), so each module names what its handlers derive in each table as ``DerivedRows``. A row
with such a column outlives the clearing, so the subscriber deletes it once every record was
handed and none of them gave it. For a while, a record can stand neither in the history nor among
the waiting records, and the row then stays (``WaitingRecords.completes_history``).

A record can also arrive not counted after the module applied it while it waited (D-370). The rows
that it gave would then stay on its author's computer alone. For example, a coordinator who lost
her role at 10:00 sets a person inactive at 10:03, and only her computer shows the person
inactive. The module's file therefore keeps the line of each waiting record that a handler
applied, until the record arrives. When such a line arrives not counted, the subscriber hands the
record to its handler, clears the derived rows and replays, so the author's computer shows what
every other computer shows. It does the same for a record that counts when the handler takes less
from the arrival than it took from the wait (``NarrowingHandler``). Any other record that arrives
counted only takes its line out.

An act that needs the cloud store and never reached it leaves the outbox again (UC-01 E6). The
subscriber then drops what the act's records gave in the same way, through ``take_back``. No other
computer holds such a record and no history keeps it, so no handler of refusals hears it (D-370).
A sign-up that a coordinator's computer showed while its file waits for its key goes the same way
once she may no longer confirm it, for example because a coordinator refused the key (UC-44 E2.4).

Beside the checkpoint, the module's file keeps the declaration of the subscriber's reactions:
the handler of each record type and the derived rows of each table. A later version of PACHA
that adds or replaces a handler changes the declaration. At that version's first start, the
subscriber clears the derived rows and replays every record, so the new reaction also covers
the records that arrived before the update (C13 of D-1066).

Every call of the bus runs on the thread that made it. Python's sqlite3 lets a connection serve
only the thread that opened it, so PACHA's start makes the bus on the thread that opened the
module files.
"""
# pylint: disable=too-many-lines  # The subscriber, its declaration and its protocols change together (C16 of D-1066).

import datetime as dt
import itertools
import json
import sqlite3
import threading
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol, Self, runtime_checkable

from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.files import ColumnValue, Module, quoted, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey, Fingerprint

CHECKPOINT_TABLE: Final = "subscriber_checkpoint"
# Every module's file carries this table, which tools/module_tables adds to the tables of each
# module, so a change here changes the version of every file and replays every module (S2 of
# D-1061). The count «arrived» reveals a record that landed before the checkpoint later on.
CHECKPOINT_STATEMENT: Final = (
    'CREATE TABLE "subscriber_checkpoint" (\n'
    '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
    '  "stamp" TEXT NOT NULL, -- DateTime: the later notary stamp of the file\n'
    '  "record" TEXT NOT NULL, -- RecordId\n'
    '  "arrived" INTEGER NOT NULL -- int: the records arrived up to this key\n'
    ") STRICT"
)
REACTIONS_TABLE: Final = "subscriber_reactions"
# The declaration keeps its own table, because the subscriber deletes its checkpoint row before
# each replay and has none before the first arrival, while the declaration must outlive both.
REACTIONS_STATEMENT: Final = (
    'CREATE TABLE "subscriber_reactions" (\n'
    '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
    '  "declaration" TEXT NOT NULL -- JSON: the handler of each type, and REBUILT\n'
    ") STRICT"
)
WAITING_TABLE: Final = "subscriber_waiting"
# The lines live on disk, because PACHA may close between the act and the arrival of its record.
# The fingerprint names the line and not the record, since another copy of the record may reuse
# its identifier with other content (UC-10 E17).
WAITING_STATEMENT: Final = (
    'CREATE TABLE "subscriber_waiting" (\n'
    "  -- Fingerprint: the line of a waiting record that a handler applied\n"
    '  "line" TEXT NOT NULL PRIMARY KEY\n'
    ") STRICT"
)
SUBSCRIBER_STATEMENTS: Final = (CHECKPOINT_STATEMENT, REACTIONS_STATEMENT, WAITING_STATEMENT)
"""The tables of the subscriber, which tools/module_tables writes at the end of every file."""
SUBSCRIBER_TABLES: Final = (CHECKPOINT_TABLE, REACTIONS_TABLE, WAITING_TABLE)
"""The names of those tables, in the same order."""
_TABLES: Final = "SELECT name FROM sqlite_schema WHERE type = 'table'"
_COLUMNS: Final = "SELECT name FROM pragma_table_info(?)"
# A record that never left this computer counts nowhere, so its handler drops its rows as it drops
# those of a refused record. The reason stays inside the handing, since nothing keeps the record.
_TAKEN_BACK: Final = MappingProxyType(
    {"verdict": Verdict.NOT_COUNTED, "reason": "it never reached the cloud store"}
)
_APPLIED_LINES: Final = "SELECT line FROM subscriber_waiting"
_KEEP_LINE: Final = "INSERT OR IGNORE INTO subscriber_waiting (line) VALUES (?)"
_FORGET_LINE: Final = "DELETE FROM subscriber_waiting WHERE line = ?"


@dataclass(frozen=True, slots=True)
class DerivedRows:
    """What a module's handlers derive from records in one table.

    Before a replay, the subscriber clears what each table derives, and the replay of every
    arrived record gives it again. A table takes one of the following three forms:

    - ``EVERY_ROW``, for a table that only the handlers write. The subscriber deletes its rows.
    - ``where``, for a table that also holds rows that no record gives. The subscriber deletes
      the rows that a column marks. For example, the Desktop shell's table of background work can
      list a training run from the run's record, beside a download that the shell starts itself
      (D-1059). ``DerivedRows.where("kind", "Training")`` clears the run and keeps the download.
    - ``resetting``, for a table whose rows also hold columns that no record gives. The subscriber
      keeps each row and sets the named columns to their defaults. For example, a person's row
      holds her full name, which her person file gives, beside the status that records give
      (D-770). Every record that gives a row fills the column ``always_given``. A row that still
      holds the default there once every record was handed is one that no record gives, and the
      subscriber deletes it.

    The replay rebuilds a derived row from the records alone, so it undoes any change that no
    record gives inside that row. The shell's own operations make such changes: ``cancel_task``,
    ``dismiss_task``, ``retry_task`` and ``recover_background_work`` set a listed task's state,
    and ``mark_notices_read`` marks a notice read, each without a record (D-1059). A change of
    that kind must therefore live outside the derived rows.

    Attributes:
        column: The column that marks the derived rows, or None when no column marks them.
        values: The values of ``column`` that mark a derived row; empty without a column.
        reset: The columns to reset, each with its default; empty when the rows are deleted.
        always_given: The column of ``reset`` that every record fills when it gives a row; None
            when the rows are deleted.
    """

    column: str | None = None
    values: frozenset[str] = frozenset()
    reset: tuple[tuple[str, ColumnValue], ...] = ()
    always_given: str | None = None

    def __post_init__(self) -> None:
        """Refuse a form that names only a part of what it needs, and two forms at once.

        Raises:
            ValueError: When only one of ``column`` and ``values`` is given, ``reset`` comes with
                a column that marks rows to delete, or ``always_given`` is no column of ``reset``.
        """
        if (self.column is None) != (not self.values):
            message = "a column marks the derived rows only together with their values"
            raise ValueError(message)
        if self.reset and self.column is not None:
            message = "a table either deletes its derived rows or resets its derived columns"
            raise ValueError(message)
        # Without this column, no replay could tell a row that no record gives from the others.
        columns = {column for column, _ in self.reset}
        named = self.always_given in columns if columns else self.always_given is None
        if not named:
            message = "a table that keeps its rows names the reset column that every record fills"
            raise ValueError(message)

    @classmethod
    def where(cls, column: str, value: str, *values: str) -> Self:
        """Pick the rows whose column holds one of the given values.

        Args:
            column: The column that marks the derived rows.
            value: A value that marks a derived row.
            *values: More values that mark a derived row.

        Returns:
            The derived rows of the table.
        """
        return cls(column, frozenset((value, *values)))

    @classmethod
    def resetting(cls, defaults: Mapping[str, ColumnValue], *, always_given: str) -> Self:
        """Keep each row that a record gives, and reset the columns that records give.

        Args:
            defaults: Each column that records give, with the value that it holds before any
                record gives one, as ``to_column`` writes it.
            always_given: The column of ``defaults`` that every record fills when it gives a row,
                always with another value than the default.

        Returns:
            The derived columns of the table.

        Raises:
            ValueError: When ``defaults`` does not name ``always_given``.
        """
        return cls(reset=tuple(sorted(defaults.items())), always_given=always_given)


EVERY_ROW: Final = DerivedRows()
"""Every row of a table that only the module's handlers write."""


@dataclass(frozen=True, slots=True)
class ReusedCopy:
    """The two record files that carry one identifier with different content (UC-10 E17).

    The copy with the earliest stamp counts, and the other stays in the history, not counted
    (D-583). A file is named by its path in the cloud store, where a coordinator finds it.

    Attributes:
        counted_in: The path of the file whose copy counts.
        kept_in: The path of the file whose copy is kept, not counted.
    """

    counted_in: str
    kept_in: str


@dataclass(frozen=True, slots=True)
class Arrival:
    """A record that arrived, with its arrival key, its verdict and the fingerprint of its line.

    Attributes:
        key: The record's arrival position: the later notary stamp of its file, then its
            identifier (D-1091).
        record: The record, with the verdict of its arrival check (D-370).
        fingerprint: The SHA-256 of the record's line in the file that carried it (D-1092).
        reused: The two files, when this copy reused the identifier of a record that counts
            with other content; None for every other record.
        vacated: True for a place that no handler hears. A copy of the record left it, when an
            earlier copy took the count or the copy moved to an earlier stamp, or the record waits
            there for another one (UC-10 E5). It carries the record as it counts now.
    """

    key: ArrivalKey
    record: Record
    fingerprint: Fingerprint
    reused: ReusedCopy | None = None
    vacated: bool = False

    def __post_init__(self) -> None:
        """Refuse a key of another record, a record without its verdict and a counted reuse.

        Raises:
            ValueError: When the key names another record, the record has no verdict, a copy
                that reused an identifier counts, or a vacated place names a reused copy.
        """
        if self.key.record != self.record.identifier:
            message = f"the arrival key of {self.key.record} cannot place {self.record.identifier}"
            raise ValueError(message)
        if self.record.verdict is None:
            message = f"record {self.record.identifier} arrived, so it carries its verdict"
            raise ValueError(message)
        if self.reused is not None and self.record.verdict is not Verdict.NOT_COUNTED:
            message = f"a copy that reused the identifier {self.record.identifier} never counts"
            raise ValueError(message)
        if self.vacated and self.reused is not None:
            message = f"a vacated place of {self.record.identifier} holds no copy to name"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class WaitingRecord:
    """A record that this computer shows before it arrives, with the fingerprint of its line.

    This computer made the record, or a newcomer signed up with it on a network drive and its file
    waits here for her key (UC-44 E2.4).

    Attributes:
        record: The record, without a verdict.
        fingerprint: The SHA-256 of the line that the record's file carries: for a record of this
            computer, the line that the outbox stored, byte for byte (D-1092).
    """

    record: Record
    fingerprint: Fingerprint

    def __post_init__(self) -> None:
        """Refuse a record with a verdict, which only an arrived record has.

        Raises:
            ValueError: When the record carries a verdict.
        """
        if self.record.verdict is not None:
            message = f"record {self.record.identifier} has a verdict, so it no longer waits"
            raise ValueError(message)

    @classmethod
    def stored(cls, record: Record) -> Self:
        """Pair a record that the outbox has just stored with the fingerprint of its line.

        The outbox stores a new record as ``encode_record(record)`` and refuses another line for
        the same record (``RecordOutbox.append``). These bytes are therefore the outbox's line,
        and no line read from elsewhere is written again (D-1092).

        Args:
            record: A record of this computer, just stored in the outbox.

        Returns:
            The waiting record.

        Raises:
            ValueError: When the record carries a verdict.
        """
        return cls(record, fingerprint_of(encode_record(record)))


class ArrivedRecords(Protocol):
    """The records that arrived on this computer, as Synchronisation and membership keeps them.

    The history holds each record whose file passed the arrival check and carries its stamps,
    with its verdict. A record that fails the check stays, marked not counted (D-370), and a
    file that comes twice adds nothing. A record whose file waits for its stamp joins once the
    stamp arrives (D-1091). The history also holds each copy that reused an identifier, and
    each vacated place: a copy that loses the count to an earlier copy, or moves to an earlier
    stamp, leaves one at its former place (D-601, D-583).

    The history only grows, because a copy that moves or loses the count leaves a vacated place
    behind. The one exception is a file that counted before its predecessor arrived and then
    fails the rule of its series (UC-10 E14.2, D-581). That file's records and reused copies
    leave the history, with every vacated place of their identifiers, and the history becomes
    that of a computer that never accepted the file: each record counts from its earliest copy
    left in a file that counts (D-601).

    ``count_through`` adds two for each arrival that left the history to every count, which
    keeps the promise below. One per arrival would only cancel an arrival that left before the
    checkpoint: when nothing lands there, the count would stay, and the subscriber would keep
    the rows of the withdrawn record. The subscriber's replay rests on this promise:
    ``count_through`` never falls for any checkpoint, and it rises whenever a record, a reused
    copy or a vacated place joins at or before the checkpoint (C52 of D-1079). Beyond what it
    adds for withdrawals, it counts only what ``after`` lists, so a replay saves the count that
    the next catch-up reads.
    """

    def after(self, checkpoint: ArrivalKey | None) -> Iterable[Arrival]:
        """List what arrived after a checkpoint, in arrival order.

        Args:
            checkpoint: The arrival key to start after, or None to start from the first record.

        Returns:
            The arrived records, reused copies and vacated places, each key no smaller than the
            one before. Several can share one key, such as a record and a reused copy that came
            with one stamp, and ``count_through`` counts them all.
        """

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count what arrived up to a checkpoint, the checkpoint's key included.

        Args:
            checkpoint: The arrival key to count up to.

        Returns:
            The number of records, reused copies and vacated places whose key is at most the
            checkpoint, plus two for each of them that a withdrawal took out of the history. A
            cut between two arrivals with one key therefore leaves a count that the checkpoint
            does not hold, and the subscriber replays.
        """


class WaitingRecords(Protocol):
    """The records that this computer shows before they arrive.

    The records made here wait in the outbox, or they went out in a file that still waits for its
    stamp (D-597). On a coordinator's computer in an organisation on a network drive, the Person
    record of each sign-up whose file waits for its key follows them (UC-44 E2.4).
    """

    def waiting(self) -> Iterable[WaitingRecord]:
        """List the waiting records: those of this computer in the order made, then the sign-ups.

        Returns:
            The records, each without a verdict and with the fingerprint of its line.
        """

    def completes_history(self) -> bool:
        """Tell whether this list and ``ArrivedRecords`` together hold every record.

        A record stands in neither list in the following two states:

        - Its file went up, so the outbox let it go, and this computer has not read the file back.
        - Its file arrived, and a power cut came before the arrival check judged the record. The
          history ends before the first such record (D-370).

        A version of a field that waits for the version it replaces stands in the history, although
        no handler hears it (UC-10 E5). No row that outlives a clearing comes from such a version,
        so this method does not ask for it.

        Returns:
            False while such a record may exist, so no reader can tell what no record gives.
        """


class ActListener(Protocol):
    """Hears of the records of each act made on this computer, once the outbox holds them.

    Synchronisation and membership listens, so that an urgent act starts an exchange as soon as
    its records are saved (D-565, D-583). A listener only takes note, since it runs inside the
    bus, which refuses a second call while it hands records on.
    """

    def saved(self, records: Sequence[Record]) -> None:
        """Take note of the records of one act.

        Args:
            records: The records of the act, in the order the act made them.
        """


@dataclass(frozen=True, slots=True)
class NeverReached:
    """Why an act never reached the cloud store, which the local API tells the person.

    Attributes:
        writes: What the store said of this computer's writes, such as Full (UC-10 E3); None when
            the store did not answer (UC-01 E6).
    """

    writes: StoreWrites | None


class SendListener(Protocol):
    """Hears what became of the acts that need the cloud store, while an exchange decides it.

    The local API listens, since it answers such an act only after its send (UC-01 E6). A listener
    only takes note, as an ``ActListener`` does.
    """

    def acts_taken_back(self, records: Mapping[RecordId, NeverReached]) -> None:
        """Take note that acts never reached the cloud store, so PACHA took them back.

        Args:
            records: Each record of those acts, with why it never reached the store.
        """

    def send_ended(self) -> None:
        """Take note that PACHA keeps every act that it has not taken back by now."""


class RecordHandler(Protocol):
    """One reaction of a module to one record type, which writes the module's own file.

    The subscriber calls ``handle`` inside a transaction of the module's file and commits when
    it returns, so a handler never commits. A handler derives its rows from the records that
    count (D-235, D-370) and must leave the same rows after any of the following:

    - The record handed once as waiting and once as arrived, or only as arrived.
    - The same handing twice (C52 of D-1079).

    A record that the module applied while it waited can arrive not counted. The subscriber then
    hands it once while the rows that it gave still stand, clears the derived rows, and hands it
    again in the replay. A handler therefore need not take its derived rows back. No replay clears
    a row outside ``DerivedRows``, so a handler that writes one from a waiting record takes it
    back at the first of those handings, or writes it only once the record arrives. A row that
    only lists work of this computer may stay, such as a sequence that Models and datasets still
    has to classify, because the row says nothing about the organisation's data.

    A handler that may take less from an arrived record than it took while the record waited is a
    ``NarrowingHandler`` too, since only a replay takes the difference back.

    A handler never hands records to the bus.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """React to one record.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """


@runtime_checkable
class LineHandler(Protocol):
    """A reaction that keeps the fingerprint of the record's line, as the founding record's does.

    The join code carries the founding record's fingerprint (D-772), which is the SHA-256 of the
    record's line as written (D-1092). Only the bus holds that line's fingerprint, so the
    subscriber hands it to this kind of handler. Every other reaction derives its rows from the
    record alone and stays a ``RecordHandler``. The rules of ``RecordHandler`` hold here too.
    """

    def handle_line(
        self, record: Record, arrival: ArrivalKey | None, fingerprint: Fingerprint
    ) -> None:
        """React to one record and the fingerprint of its line.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
            fingerprint: The SHA-256 of the record's line as written (D-1092).
        """


@runtime_checkable
class NarrowingHandler(Protocol):
    """A ``RecordHandler`` that may take less from an arrived record than it took from its wait.

    The arrival check counts a whole record or none of it, but a module may let its author change
    only a part of the rows. For example, the Field register takes the design alone from a survey's
    record whose author was no coordinator at its arrival (D-606). Her own computer showed the
    whole record while it waited, so the subscriber replays there, as it does for a record that
    arrives not counted (D-370, D-1091).
    """

    def narrows(self, record: Record, arrival: ArrivalKey) -> bool:
        """Tell whether the wait of a record gave rows that its arrival does not give.

        The subscriber asks before it hands the arrival, and only about a record that this
        computer applied while it waited.

        Args:
            record: The arrived record, with its verdict.
            arrival: The record's arrival key.

        Returns:
            True when the rows from the wait must go. A replay reads every record again, so a
            handler answers False when the two handings give the same rows.
        """


type Handler = RecordHandler | LineHandler
"""One reaction of a module to one record type, with or without the fingerprint of its line."""


class RefusalHandler(Protocol):
    """Hears each arrived record that does not count and that no handler of its type takes.

    The Desktop shell tells the author of every refused record, whatever its type, and a type
    that no version writes has no handler anywhere (D-370, UC-10 E23). A copy that reused the
    identifier of a record that counts reaches only this handler: the handlers of its type would
    take it for the counted record that shares its identifier (D-583, UC-10 E17). The rules of
    ``RecordHandler`` hold here too.
    """

    def refused(self, arrival: Arrival) -> None:
        """React to one refused record.

        Args:
            arrival: The record with its arrival key, its verdict and, for a reused identifier,
                the two files that carry it.
        """


class SubscriberFile(Protocol):
    """A module's own file as its subscriber writes it, one transaction at a time.

    ``OwnFile`` and ``OwnRows`` of files.py both fit, so the five modules on Python's sqlite3
    and the two on Peewee share one subscriber.
    """

    def transaction(self) -> AbstractContextManager[sqlite3.Connection]:
        """Open a transaction that commits at the end of the with block, or rolls back.

        Returns:
            A context that gives the file's connection.
        """


type HandlerFactory[OwnFileT] = Callable[[OwnFileT], RecordHandler]
"""Makes a handler over the module's own file, as each module's map of handlers lists it."""

type AnyHandlerFactory[OwnFileT] = Callable[[OwnFileT], Handler]
"""Makes a handler of either kind, for a map that also lists a ``LineHandler``."""


@runtime_checkable
class NamedHandler(Protocol):
    """A handler that names its reaction itself, as one that composes several handlers does.

    The Desktop shell hands one record type to several reactions in turn. The name of the
    composing class alone would stay the same when a version adds a reaction to that type, so
    the composing handler names each of its parts.
    """

    @property
    def reaction(self) -> str:
        """The name that the declaration of the subscriber's reactions keeps for this handler."""


# The union spells out the two members of Handler, because mypy cannot narrow the alias
# inside a wider union with isinstance and would call the named branch unreachable (C3 of
# D-1063).
def reaction_name(handler: RecordHandler | LineHandler | RefusalHandler) -> str:
    """Name a handler as the declaration of the subscriber's reactions keeps it.

    A handler of its own class takes the qualified name of that class, such as
    ``pacha.annotation.subscriber.RemovalHandler``. A handler that names its reaction itself
    gives that name.

    Args:
        handler: One reaction of a module to one record type, or to the refused records.

    Returns:
        The handler's name.
    """
    if isinstance(handler, NamedHandler):
        return handler.reaction
    kind = type(handler)
    return f"{kind.__module__}.{kind.__qualname__}"


class Reactions(FrozenModel):
    """The declaration of a subscriber's reactions, which the module's file keeps.

    A version of PACHA that changes what a handler derives adds a new handler class and changes
    its line in the module's ``HANDLERS`` (C13 of D-1066). The declaration names the handler of
    each record type by its class, so the declaration changes with that line, and nobody raises
    a number by hand.

    Attributes:
        handlers: The name of the handler of each record type that the module reacts to.
        rebuilt: The rows or the columns that those handlers derive, by table.
        refusals: The name of the handler of the refused records that no handler of their type
            takes, or None for a module without one.
    """

    handlers: Mapping[str, str]
    rebuilt: Mapping[str, DerivedRows]
    refusals: str | None = None

    @classmethod
    def of(
        cls,
        handlers: Mapping[str, Handler],
        rebuilt: Mapping[str, DerivedRows],
        refusals: RefusalHandler | None = None,
    ) -> Self:
        """Declare the reactions of a map of handlers and what they derive.

        Args:
            handlers: The handler of each record type that the module reacts to.
            rebuilt: The rows or the columns that those handlers derive, by table.
            refusals: The handler of the refused records that no handler of their type takes.

        Returns:
            The declaration.
        """
        named = {kind: reaction_name(handler) for kind, handler in handlers.items()}
        refused = None if refusals is None else reaction_name(refusals)
        return cls(handlers=named, rebuilt=dict(rebuilt), refusals=refused)

    @classmethod
    def from_json(cls, text: str) -> Self:
        """Read a declaration from the text that the module's file keeps.

        Args:
            text: The text that ``to_json`` wrote.

        Returns:
            The declaration.

        Raises:
            pydantic.ValidationError: When the text holds no declaration.
        """
        return cls.model_validate_json(text)

    def to_json(self) -> str:
        """Write the declaration as the module's file keeps it.

        Returns:
            The JSON text, the same for the same declaration in every run.
        """
        # A frozenset iterates in an order that changes with each run's hash seed, so the values
        # are sorted; the same file rebuilt in another run then keeps the same text and digest,
        # which the comparison of a rebuilt file with the live one needs (QA-4).
        rebuilt = {
            table: {
                "column": rows.column,
                "values": sorted(rows.values),
                "reset": rows.reset,
                "always_given": rows.always_given,
            }
            for table, rows in self.rebuilt.items()
        }
        declared: dict[str, object] = {"handlers": dict(self.handlers), "rebuilt": rebuilt}
        # A module without a handler of refusals keeps the text of the versions before it, so
        # its file sees no new declaration and replays nothing (C13 of D-1066).
        if self.refusals is not None:
            declared["refusals"] = self.refusals
        return json.dumps(declared, sort_keys=True)


type _Delivery = Callable[[Record, ArrivalKey | None, Fingerprint], None]
"""Hands one record, its arrival key or None, and its line's fingerprint to one handler."""


@dataclass(frozen=True, slots=True)
class _Reaction:
    """What the subscriber calls for one record type.

    Attributes:
        deliver: Hands a record to the handler.
        narrows: Asks the handler whether an arrival gives less than the wait gave, or None for a
            handler that never takes less (``NarrowingHandler``).
    """

    deliver: _Delivery
    narrows: Callable[[Record, ArrivalKey], bool] | None

    @classmethod
    def of(cls, handler: Handler) -> Self:
        """Pick the calls of a handler."""
        return cls(
            deliver=_delivery(handler),
            narrows=handler.narrows if isinstance(handler, NarrowingHandler) else None,
        )


def _delivery(handler: Handler) -> _Delivery:
    # The subscriber picks each handler's call once, at its start, so a replay of many records
    # asks no protocol per record. A RecordHandler derives its rows from the record alone, so
    # the fingerprint stops here (D-1092).
    if isinstance(handler, LineHandler):
        return handler.handle_line
    plain: RecordHandler = handler
    return lambda record, arrival, _fingerprint: plain.handle(record, arrival)


@dataclass(frozen=True, slots=True)
class _Saved:
    """The checkpoint as the module's file keeps it."""

    key: ArrivalKey
    arrived: int


class Subscriber:
    """Hands records to one module's handlers and keeps the module's checkpoint.

    Each ``<Module>Subscriber`` of the class diagrams composes one, with its map from record
    type to handler and the rows or the columns that those handlers derive, by table (C11 and C13
    of D-1066).
    The checkpoint moves over every arrived record, including those of types that the module
    does not handle, so a restart reads none of them again.

    The module's file also keeps the line of each waiting record that a handler applied. The line
    leaves when its record arrives, or with the next replay. ``take_back`` replays at once for an
    act that never reached the cloud store (UC-01 E6). The line of a cancelled import never arrives
    either, but Media deletes that import's rows itself, so the line stays until the next replay
    and changes nothing (UC-14 V15).

    The module's file also keeps the declaration of the subscriber's reactions. When a start
    finds another declaration kept, the subscriber clears the derived rows and the checkpoint,
    so its next ``catch_up`` replays every record under the current handlers.

    A module may also name a handler of refusals. It hears each arrived record that does not
    count and that no handler of its type takes, and each copy that reused an identifier. A
    module without one never hears a reused copy, which only moves its checkpoint. No handler
    hears a vacated place either.
    """

    def __init__(
        self,
        module: Module,
        file: SubscriberFile,
        handlers: Mapping[str, Handler],
        *,
        rebuilt: Mapping[str, DerivedRows],
        refusals: RefusalHandler | None = None,
    ) -> None:
        """Read the checkpoint from the module's own file, and compare the declarations.

        A first start keeps the declaration of ``handlers`` and ``rebuilt``. When a later
        start finds another declaration kept, the subscriber clears the checkpoint and the rows
        that either declaration names as derived, then keeps the current declaration, all in
        one transaction.

        Args:
            module: The module whose file keeps the checkpoint.
            file: The module's own file, open for writing.
            handlers: The handler of each record type that the module reacts to.
            rebuilt: The rows or the columns that the handlers derive, by table. The subscriber
                deletes these rows and resets these columns before a replay, and every other
                value of the file stays.
            refusals: The handler of the refused records that no handler of their type takes,
                or None when the module reacts to none of them.

        Raises:
            ValueError: When the file lacks a table or a column of ``rebuilt``, ``rebuilt`` names
                a table that the subscriber keeps itself, or the kept declaration does not read.
        """
        self.module: Final = module
        self._file = file
        self._handlers = MappingProxyType(
            {kind: _Reaction.of(handler) for kind, handler in handlers.items()}
        )
        self._rebuilt = MappingProxyType(dict(rebuilt))
        self._refusals = refusals
        self._reactions = Reactions.of(handlers, self._rebuilt, refusals)
        self._saved: _Saved | None = None
        with file.transaction() as connection:
            _refuse_unknown(module, connection, self._rebuilt)
            kept = _kept_reactions(module, connection)
            if kept != self._reactions:
                # A version that adds or replaces a handler would otherwise hand it only the
                # records after the checkpoint. The rows that the kept declaration names are
                # cleared too, since a table dropped from REBUILT still holds the rows of the
                # former handlers. A first start keeps none, so it clears nothing (C13 of
                # D-1066, D-694).
                if kept is not None:
                    self._clear(connection, kept.rebuilt)
                connection.execute(
                    "INSERT OR REPLACE INTO subscriber_reactions (subscriber, declaration)"
                    " VALUES (?, ?)",
                    (module.value, self._reactions.to_json()),
                )
            row = connection.execute(
                "SELECT stamp, record, arrived FROM subscriber_checkpoint WHERE subscriber = ?",
                (module.value,),
            ).fetchone()
        if row is not None:
            stamp = dt.datetime.fromisoformat(str(row[0]))
            key = ArrivalKey(stamp, RecordId(uuid.UUID(str(row[1]))))
            self._saved = _Saved(key, int(row[2]))

    @classmethod
    def over[F: SubscriberFile](
        cls,
        module: Module,
        file: F,
        factories: Mapping[str, AnyHandlerFactory[F]],
        rebuilt: Mapping[str, DerivedRows],
    ) -> Self:
        """Make the subscriber of a module from its map of handlers.

        Args:
            module: The module.
            file: The module's own file, open for writing.
            factories: The module's map from record type to the maker of its handler.
            rebuilt: The rows or the columns that those handlers derive, by table.

        Returns:
            The subscriber, with one handler per record type.
        """
        handlers = {kind: make(file) for kind, make in factories.items()}
        return cls(module, file, handlers, rebuilt=rebuilt)

    @property
    def types(self) -> frozenset[str]:
        """The record types that the module reacts to."""
        return frozenset(self._handlers)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return None if self._saved is None else self._saved.key

    @property
    def reactions(self) -> Reactions:
        """The declaration of the current handlers and of what they derive."""
        return self._reactions

    def take_waiting(self, records: Iterable[Record]) -> None:
        """Hand records that the outbox has just stored to the handlers of the module's types.

        The checkpoint stays where it is, because a waiting record has no arrival key yet.

        Args:
            records: Records made on this computer, each just stored in the outbox.

        Raises:
            ValueError: When a record carries a verdict, which only an arrived record has.
        """
        self._take(WaitingRecord.stored(record) for record in records)

    def catch_up(self, arrived: ArrivedRecords, waiting: WaitingRecords) -> None:
        """Handle every record that arrived after the checkpoint, then the waiting records.

        The subscriber clears the rows that its handlers derived and replays every arrived
        record in either of the following cases:

        - A record landed before the checkpoint, or left the history, since the subscriber saved
          the checkpoint (C52 of D-1079).
        - A record that a handler applied while it waited has arrived not counted, or the handler
          takes less from its arrival (D-370, ``NarrowingHandler``).

        A start that found another declaration kept has cleared them already, so the first
        catch-up after it replays every arrived record too. The waiting records follow, since
        the clearing lost their rows, and handing them again changes nothing.

        The subscriber ends by deleting each row that ``DerivedRows.resetting`` kept and that no
        record gives. While a record can stand in neither list, it deletes none and leaves them to
        a later catch-up, since the missing record may give one (D-577).

        Args:
            arrived: The records that arrived on this computer.
            waiting: The records of this computer that have not arrived yet.
        """
        saved = self._saved
        late = saved is not None and arrived.count_through(saved.key) != saved.arrived
        arrivals = list(arrived.after(None if late else self.checkpoint))
        in_vain = self._applied_in_vain(arrivals)
        if late or in_vain:
            self._start_over(in_vain)
        if in_vain and not late:
            arrivals = list(arrived.after(None))
        count = None if self._saved is None else self._saved.arrived
        unsaved: _Saved | None = None
        for key, sharing in itertools.groupby(arrivals, key=lambda arrival: arrival.key):
            shared = list(sharing)
            if count is None:
                # The history adds two for each arrival that left it to every count, since one
                # would only cancel an arrival that left before the checkpoint, and no replay
                # would follow. A replay therefore takes its first count from the history. That
                # count includes every arrival that shares the first key, so the replay starts
                # below it by their number, and each arrival adds one, as the next catch-up
                # counts it. A start at the full count would save a count too high, which a
                # later vacated place could reach with no replay (UC-10 E14.2, C52 of D-1079).
                count = arrived.count_through(key) - len(shared)
            for arrival in shared:
                count += 1
                unsaved = _Saved(arrival.key, count)
                if self._takes(arrival):
                    self._handle(arrival, unsaved)
                    unsaved = None
        # The records that no handler took move the checkpoint in one write, not one each.
        if unsaved is not None:
            with self._file.transaction() as connection:
                self._save(connection, unsaved)
            self._saved = unsaved
        self._take(waiting.waiting())
        self._drop_rows_no_record_gives(waiting)

    def take_back(
        self, records: Sequence[WaitingRecord], arrived: ArrivedRecords, waiting: WaitingRecords
    ) -> None:
        """Drop the rows of records that left the waiting list, then handle every other one again.

        The outbox took the records back, or they are sign-ups that no coordinator may confirm any
        more, so no history here holds them. Their handlers hear a record that does not count and
        that has no arrival key, which no notice names (D-370). A subscriber that applied none of
        them does nothing, so a second call changes nothing.

        Args:
            records: The records taken back, each with the fingerprint of its line.
            arrived: The records that arrived on this computer.
            waiting: The records that still wait on this computer.
        """
        with self._file.transaction() as connection:
            applied = {str(line) for (line,) in connection.execute(_APPLIED_LINES)}
            gone = [item for item in records if item.fingerprint in applied]
            if not gone:
                return
            for item in gone:
                # The handler hears it before the clearing, for the reason that _start_over gives.
                # Only the handler of the record's type notes a line, so the type has one here.
                uncounted = item.record.model_copy(update=_TAKEN_BACK)
                self._handlers[item.record.type].deliver(uncounted, None, item.fingerprint)
            self._clear(connection, {})
        self.catch_up(arrived, waiting)

    def _start_over(self, in_vain: Iterable[Arrival]) -> None:
        # The clearing leaves the rows that no record gives. A handler may have written one from
        # a record that waited, such as the progress of a run that the Desktop shell lists, and it
        # finds that row through its derived rows. It therefore hears the arrival while those rows
        # still stand, and hears it again in the replay.
        with self._file.transaction() as connection:
            for arrival in in_vain:
                self._hand(arrival)
            self._clear(connection, {})

    def _applied_in_vain(self, arrivals: Iterable[Arrival]) -> list[Arrival]:
        # An exchange that brings no refused record, and none of a type that a handler may narrow,
        # reads no line, so it takes no longer than before. A copy that reused a counted record's
        # identifier never counts either, so the line that waited here goes even when the other
        # copy counts (UC-10 E17). A vacated place carries the refused record too, and no handler
        # hears it: the record's own place stands in the same list, since a place before the
        # checkpoint makes the catch-up late.
        # A version of a field that waits for the version it replaces is an unheard place as well.
        # Nobody refused it, so what it gave here stays until the check judges it. That judgement
        # vacates a place before the checkpoint, so the catch-up is late (UC-10 E5).
        suspects = [
            arrival
            for arrival in arrivals
            if not arrival.vacated
            and (
                arrival.record.verdict is Verdict.NOT_COUNTED
                or self._narrowing_of(arrival) is not None
            )
        ]
        if not suspects:
            return []
        with self._file.transaction() as connection:
            applied = {str(line) for (line,) in connection.execute(_APPLIED_LINES)}
            return [
                arrival
                for arrival in suspects
                if arrival.fingerprint in applied
                and (arrival.record.verdict is Verdict.NOT_COUNTED or self._gives_less(arrival))
            ]

    def _narrowing_of(self, arrival: Arrival) -> Callable[[Record, ArrivalKey], bool] | None:
        reaction = self._handlers.get(arrival.record.type)
        return None if reaction is None else reaction.narrows

    def _gives_less(self, arrival: Arrival) -> bool:
        narrows = self._narrowing_of(arrival)
        return narrows is not None and narrows(arrival.record, arrival.key)

    def _take(self, waiting: Iterable[WaitingRecord]) -> None:
        for item in waiting:
            reaction = self._handlers.get(item.record.type)
            if reaction is not None:
                # One transaction holds the handler's rows and the line, so no cut leaves rows
                # whose record could arrive not counted without a replay.
                with self._file.transaction() as connection:
                    reaction.deliver(item.record, None, item.fingerprint)
                    connection.execute(_KEEP_LINE, (item.fingerprint,))

    def _drop_rows_no_record_gives(self, waiting: WaitingRecords) -> None:
        # The row waits for the last record, because the record that gives it can come after one
        # that does not count. For example, a person signs up under the identifier that a refused
        # creation gave her, and her full name must outlast the replay (D-770). Every catch-up
        # ends here, so a cut in the middle of a replay leaves the row to the next one, and so does
        # a record that this catch-up could not hand.
        deletions = [
            (_dropping(table, rows.always_given), (dict(rows.reset)[rows.always_given],))
            for table, rows in self._rebuilt.items()
            if rows.always_given is not None
        ]
        if deletions and waiting.completes_history():
            with self._file.transaction() as connection:
                for statement, default in deletions:
                    connection.execute(statement, default)

    def _takes(self, arrival: Arrival) -> bool:
        # A vacated place only moves the checkpoint and the count, which the replay compares.
        if arrival.vacated:
            return False
        if arrival.reused is None and arrival.record.type in self._handlers:
            return True
        return self._refusals is not None and arrival.record.verdict is Verdict.NOT_COUNTED

    def _handle(self, arrival: Arrival, saved: _Saved) -> None:
        # One transaction holds the handler's rows and the checkpoint, so a cut leaves both
        # before the record or both after it.
        with self._file.transaction() as connection:
            self._hand(arrival)
            connection.execute(_FORGET_LINE, (arrival.fingerprint,))
            self._save(connection, saved)
        self._saved = saved

    def _hand(self, arrival: Arrival) -> None:
        # A reused copy shares its identifier with the counted record, so only the handler of
        # refusals hears it (D-583).
        reaction = None if arrival.reused is not None else self._handlers.get(arrival.record.type)
        if reaction is not None:
            reaction.deliver(arrival.record, arrival.key, arrival.fingerprint)
        elif self._refusals is not None:
            self._refusals.refused(arrival)

    def _save(self, connection: sqlite3.Connection, saved: _Saved) -> None:
        connection.execute(
            "INSERT OR REPLACE INTO subscriber_checkpoint (subscriber, stamp, record, arrived)"
            " VALUES (?, ?, ?, ?)",
            (
                self.module.value,
                to_column(saved.key.stamp),
                str(saved.key.record),
                saved.arrived,
            ),
        )

    def _clear(self, connection: sqlite3.Connection, kept: Mapping[str, DerivedRows]) -> None:
        # A late record changes the arrival order, so the rows that the handlers derived from
        # the records may be wrong; clearing them and the checkpoint lets one replay rebuild
        # them (D-694). Rows that no record gives, such as a download that the Desktop shell
        # starts itself, may share a table with derived rows, so each deletion picks only the
        # derived rows. A table that both declarations name alike is cleared once, which saves
        # a second scan of its rows. The lines go too: the clearing undid what they gave, and
        # the replay ends by handing the records that still wait, which keeps their lines again.
        for table, rows in dict.fromkeys([*kept.items(), *self._rebuilt.items()]):
            connection.execute(*_clearing(table, rows))
        connection.execute("DELETE FROM subscriber_waiting")
        connection.execute(
            "DELETE FROM subscriber_checkpoint WHERE subscriber = ?", (self.module.value,)
        )
        self._saved = None


def _kept_reactions(module: Module, connection: sqlite3.Connection) -> Reactions | None:
    row = connection.execute(
        "SELECT declaration FROM subscriber_reactions WHERE subscriber = ?", (module.value,)
    ).fetchone()
    return None if row is None else Reactions.from_json(str(row[0]))


def _refuse_unknown(
    module: Module, connection: sqlite3.Connection, rebuilt: Mapping[str, DerivedRows]
) -> None:
    # A misspelt table or column would leave stale rows after a replay, so the check comes when
    # the subscriber starts, not at the first late record. The kept declaration needs no check:
    # it passed this one against the same tables, since a change of tables replaces the file
    # (S2 of D-1061).
    tables = {str(name) for (name,) in connection.execute(_TABLES)}
    missing = sorted(set(rebuilt) - tables)
    if missing:
        message = f"the file of {module} has no table {', '.join(missing)} to rebuild"
        raise ValueError(message)
    for own in SUBSCRIBER_TABLES:
        if own in rebuilt:
            message = f"{own} is the subscriber's own table, not a rebuilt one"
            raise ValueError(message)
    for table, rows in rebuilt.items():
        columns = {str(name) for (name,) in connection.execute(_COLUMNS, (table,))}
        marks = () if rows.column is None else (rows.column,)
        unknown = sorted({*marks, *dict(rows.reset)} - columns)
        if unknown:
            message = f"the table {table} of {module} has no column {', '.join(unknown)}"
            raise ValueError(message)


def _clearing(table: str, rows: DerivedRows) -> tuple[str, tuple[ColumnValue, ...]]:
    # The subscriber's constructor found the table and the columns in the file's own schema, and
    # all are quoted, so no outside text reaches the statement; the values go as parameters.
    if rows.reset:
        resets = ", ".join(f"{quoted(column)} = ?" for column, _ in rows.reset)
        statement = f"UPDATE {quoted(table)} SET {resets}"  # noqa: S608  # nosec B608 # Schema names only.
        return statement, tuple(default for _, default in rows.reset)
    statement = f"DELETE FROM {quoted(table)}"  # noqa: S608  # nosec B608 # Schema names only.
    if rows.column is None:
        return statement, ()
    marks = ", ".join("?" for _ in rows.values)
    return f"{statement} WHERE {quoted(rows.column)} IN ({marks})", tuple(sorted(rows.values))


def _dropping(table: str, column: str) -> str:
    # The names come from the file's own schema, as in _clearing. «IS» also finds a NULL default.
    statement = f"DELETE FROM {quoted(table)}"  # noqa: S608  # nosec B608 # Schema names only.
    return f"{statement} WHERE {quoted(column)} IS ?"


class RecordBus:
    """Hands each record to the subscribers of its type (simple events, C16 of D-1066).

    Synchronisation and membership, which owns the outbox, calls ``hand_on_waiting`` once the
    outbox stores the records of an act, and ``catch_up`` once it stores the records of
    arriving files; PACHA's start calls ``catch_up`` once before any other call. Every call
    runs on the thread that made the bus, which opened the module files, because Python's
    sqlite3 lets a connection serve only the thread that opened it. A failure of one subscriber
    leaves the others to finish, and the call then raises every failure together; the next
    ``catch_up`` resumes from each checkpoint.
    """

    def __init__(self, arrived: ArrivedRecords, waiting: WaitingRecords) -> None:
        """Make a bus with no subscriber, bound to the calling thread.

        Args:
            arrived: The records that arrived on this computer.
            waiting: The records of this computer that have not arrived yet.
        """
        self._arrived = arrived
        self._waiting = waiting
        self._subscribers: list[Subscriber] = []
        self._listeners: list[ActListener] = []
        self._send_listeners: list[SendListener] = []
        self._thread = threading.get_ident()
        self._busy = False

    def subscribe(self, subscriber: Subscriber) -> None:
        """Hand the subscriber every record of the types it reacts to, from now on.

        Args:
            subscriber: One module's subscriber.

        Raises:
            ValueError: When the subscriber's module already has one.
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            if any(known.module is subscriber.module for known in self._subscribers):
                message = f"{subscriber.module} already has a subscriber on this bus"
                raise ValueError(message)
            self._subscribers.append(subscriber)

    def listen(self, listener: ActListener) -> None:
        """Tell the listener of every act that joins the outbox from now on.

        Args:
            listener: What takes note of each act's records.

        Raises:
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            self._listeners.append(listener)

    def listen_to_sends(self, listener: SendListener) -> None:
        """Tell the listener whenever an exchange decided what became of the acts it had to send.

        Args:
            listener: What takes note of each decision.

        Raises:
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            self._send_listeners.append(listener)

    def hand_on_waiting(self, records: Iterable[Record]) -> None:
        """Hand records that just joined the outbox to the subscribers of their types.

        Every listener then hears of the records, even when a subscriber failed, because the
        outbox already holds them and the next exchange sends them.

        Args:
            records: The records of one act, in the order they were made.

        Raises:
            ExceptionGroup: When a subscriber failed; the others have their records.
            RuntimeError: When a thread other than the bus's own calls.
        """
        records = list(records)
        kinds = {record.type for record in records}
        with self._handing():
            try:
                self._each(
                    lambda subscriber: subscriber.take_waiting(records),
                    [subscriber for subscriber in self._subscribers if subscriber.types & kinds],
                )
            finally:
                for listener in self._listeners:
                    listener.saved(records)

    def catch_up(self) -> None:
        """Bring every subscriber up to the last arrived record, then hand the waiting records.

        Raises:
            ExceptionGroup: When a subscriber failed; the others caught up.
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            self._each(
                lambda subscriber: subscriber.catch_up(self._arrived, self._waiting),
                list(self._subscribers),
            )

    def take_back(self, records: Sequence[WaitingRecord]) -> None:
        """Let every subscriber drop the rows of records that left the waiting list.

        Args:
            records: The records that the outbox took back, in the order they were made, or the
                sign-ups that no coordinator may confirm any more (UC-44 E2.4).

        Raises:
            ExceptionGroup: When a subscriber failed; the others dropped their rows, and a second
                call finishes the rest.
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            self._each(
                lambda subscriber: subscriber.take_back(records, self._arrived, self._waiting),
                list(self._subscribers),
            )

    def tell_taken_back(self, records: Mapping[RecordId, NeverReached]) -> None:
        """Tell every listener of sends that acts never reached the cloud store.

        Args:
            records: The records of those acts, each with why.

        Raises:
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            for listener in self._send_listeners:
                listener.acts_taken_back(records)

    def end_send(self) -> None:
        """Tell every listener of sends that the exchange keeps the acts not taken back by now.

        Raises:
            RuntimeError: When a thread other than the bus's own calls.
        """
        with self._handing():
            for listener in self._send_listeners:
                listener.send_ended()

    @contextmanager
    def _handing(self) -> Iterator[None]:
        # The files on Python's sqlite3 refuse any other thread, and those on Peewee would open
        # a second connection there, so the bus refuses the call before any subscriber writes.
        if threading.get_ident() != self._thread:
            message = "the bus runs only on the thread that made it and opened the module files"
            raise RuntimeError(message)
        # A handler that called the bus would open a second transaction on a file whose first
        # one is still open, so the bus refuses the call instead.
        if self._busy:
            message = "a record handler may not hand records to the bus"
            raise RuntimeError(message)
        self._busy = True
        try:
            yield
        finally:
            self._busy = False

    def _each(self, act: Callable[[Subscriber], None], subscribers: list[Subscriber]) -> None:
        failures: list[Exception] = []
        for subscriber in subscribers:
            try:
                act(subscriber)
            # One module's failure must not stop the others; the group below raises it (C15 of
            # D-1066 keeps the retry with the caller).
            # pylint: disable-next=broad-exception-caught  # Every failure is raised again below.
            except Exception as failure:  # noqa: BLE001  # Every failure is raised again below.
                failures.append(failure)
        if failures:
            message = "subscribers failed to handle their records"
            raise ExceptionGroup(message, failures)
