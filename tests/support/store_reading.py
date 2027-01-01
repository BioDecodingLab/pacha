"""A computer whose store takes, moves and loses record files in the order that a test chooses.

A test that lands files straight in ``ExchangeStore`` plays any order of arrival without the
exchanges that would lead to it. The store judges the acts as an exchange does, and one module
hears them through the bus's subscriber (D-1056).
"""

from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

from pacha.annotation.consensus.calibrated import LAST_RECORD
from pacha.shared_kernel.bus import Subscriber
from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.record_files import FirstLine, LastLine
from pacha.shared_kernel.records import Record, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.shared_kernel.views import ExchangeLog, ExchangeLogView, OwnerFile
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeEntry,
    ExchangeStore,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.annotation import KEY
from tests.support.bus import REBUILT, History, Ledger, Waiting, ledger_tables, stamp_at
from tests.support.exchange_world import ORGANISATION, SHARED, waiting_file


class StoreReading:
    """One computer that admitted the members, with a module that hears some types of record.

    Attributes:
        own: The file of Synchronisation and membership on this computer.
        ledger: What the module heard, one row per record.
        exchanges: The read-only view that tells the exchange of a record.
    """

    def __init__(
        self,
        folder: Path,
        stack: ExitStack,
        people: Sequence[Sequence[Record]],
        *,
        hears: Sequence[str],
    ) -> None:
        """Open the computer's files and accept the files that admit its members.

        Args:
            folder: The computer's own folder, which this call makes.
            stack: The stack that closes both files at the end of the test.
            people: The files that admit the members, which arrive a minute apart from minute 0.
            hears: The types of record that the module handles.
        """
        folder.mkdir()
        self.exchanges = ExchangeLogView(OwnerFile.of(folder, Module.SYNCHRONISATION))
        self.own = stack.enter_context(open_own_file(folder))
        self._store = ExchangeStore(self.own)
        module = stack.enter_context(
            OwnFile.prepare(open_file(folder / "heard"), ledger_tables(Module.ANNOTATION))
        )
        for own in (self.own, module):
            # The test checks the order of the arrivals, not their durability, so no commit waits
            # for the disk, which keeps the many examples fast.
            own.connection.execute("PRAGMA synchronous = OFF")
        self.ledger = Ledger(module.connection)
        self._module = Subscriber(
            Module.ANNOTATION, module, dict.fromkeys(hears, self.ledger), rebuilt=REBUILT
        )
        for minute, records in enumerate(people):
            self.land(f"people-{minute}", minute, records)
        self.hear()

    def land(self, name: str, minute: int, records: Sequence[Record]) -> None:
        """Accept a file of one author's records at a stamp.

        Args:
            name: The file's name in the test.
            minute: The minute of its arrival.
            records: The records that it carries.
        """
        lines = [encode_record(record) for record in records]
        first = FirstLine(
            format=1,
            organisation=ORGANISATION,
            folder=SHARED.folder,
            key=records[0].key,
            number=1,
            previous=None,
        )
        # The store trusts a file that the check accepted, so no key signs this one.
        last = LastLine(
            fingerprints=tuple(fingerprint_of(line) for line in lines),
            signature="0" * 128,
            stamps=(),
        )
        ends = (first.model_dump_json().encode(), last.model_dump_json().encode())
        content = b"\n".join((ends[0], *lines, ends[1])) + b"\n"
        fingerprint = fingerprint_of(content)
        file = replace(
            waiting_file(name, fingerprint),
            key=records[0].key,
            folder=SHARED.folder,
            number=1,
            content=content,
        )
        self._store.held.hold(fingerprint, (first.key, first.folder, first.number), content)
        self._store.settle(file, [ReadRecord.read(line) for line in lines], stamp_at(minute))

    def begin_exchange(self, minute: int) -> ExchangeLog:
        """Log an exchange, which brings every file that lands until the next one begins.

        Args:
            minute: The minute at which it begins.

        Returns:
            The exchange.
        """
        entry = ExchangeEntry.begun(
            KEY,
            stamp_at(minute),
            SynchronisationTrigger.REQUEST,
            SynchronisationScope.RECORDS_ONLY,
        )
        self._store.log(entry)
        return ExchangeLog(identifier=entry.identifier, started_at=entry.started_at)

    def file(self, name: str) -> ReceivedFile:
        """Give the row of a file that landed.

        Args:
            name: The file's name in the test.

        Returns:
            The row.
        """
        row = self._store.file_at(waiting_file(name, "0").path)
        assert row is not None
        return row

    def withdraw(self, name: str) -> None:
        """Reject a file that failed the rule of its series (UC-10 E14.2).

        Args:
            name: The file's name in the test.
        """
        self._store.withdraw(self.file(name), "its predecessor names another file")

    def move(self, name: str, minute: int, records: Sequence[Record]) -> None:
        """Count a file from another arrival, as a witness or a second stamp does (D-908).

        Args:
            name: The file's name in the test.
            minute: The minute of its new arrival.
            records: The records that it carries.
        """
        file = self.file(name)
        read = [ReadRecord.read(encode_record(record)) for record in records]
        self._store.move(file, replace(file, arrived_at=stamp_at(minute)), read)

    def hear(self) -> None:
        """Judge the acts and hand them to the module, as an exchange does."""
        self._store.judge_acts(MembershipCheck(), {})
        history = ArrivalHistory(self.own)
        self._module.catch_up(history, Waiting(History()))

    def verdicts(self) -> list[tuple[object, ...]]:
        """List every record's state with the coordinators' mark, in arrival order.

        Returns:
            The identifier, arrival, verdict, reason and mark of each record; the mark is None for
            a record that the arrival check did not refuse.
        """
        return self.own.connection.execute(
            "SELECT record.id, record.arrived_at, record.verdict, record.reason,"
            " refused_act.coordinator_may_count FROM record"
            " LEFT JOIN refused_act ON refused_act.id = record.id ORDER BY arrived_at, record.id"
        ).fetchall()

    def blank(self, record: Record) -> None:
        """Take the body of a record out of this computer, as its erasure does (D-770).

        Args:
            record: The record.
        """
        # An answer that arrived only inside its copy has no file of its own to blank.
        files = self.own.connection.execute(
            "SELECT file FROM record WHERE id = ?", (str(record.identifier),)
        )
        going = {Fingerprint(str(file)): {record.identifier} for (file,) in files}
        self._store.blank(going, lambda _record, _folder: True)

    def heard(self, record: Record) -> list[ArrivalKey | None]:
        """List where the module heard a record since the last call, in the order of the handings.

        Args:
            record: The record.

        Returns:
            The arrival key of each handing.
        """
        keys = [key for name, key in self.ledger.handings if name == str(record.identifier)]
        self.ledger.handings.clear()
        return keys

    def history(self) -> set[RecordId]:
        """Name the records that the store hands to the modules now.

        Returns:
            Each record of the history that stands in no vacant place.
        """
        arrivals = ArrivalHistory(self.own).after(None)
        return {each.record.identifier for each in arrivals if not each.vacated}

    def places_of(self, record: Record) -> list[tuple[ArrivalKey, bool]]:
        """List where the store hands a record to the modules now.

        Args:
            record: The record.

        Returns:
            Each place where a handler hears the record, and whether the record counts there by a
            coordinator's decision.
        """
        return [
            (each.key, each.record.counted_by_decision)
            for each in ArrivalHistory(self.own).after(None)
            if each.record.identifier == record.identifier
            and not each.vacated
            and each.reused is None
        ]

    def listed(self) -> int:
        """Count the arrivals that the store lists for the modules, the vacant places included.

        Returns:
            The number of arrivals.
        """
        return sum(1 for _ in ArrivalHistory(self.own).after(None))

    def arrivals_through(self, minute: int) -> int:
        """Count the arrivals that a module compares with the count it saved.

        Args:
            minute: The minute after which no arrival counts.

        Returns:
            The count up to the end of that minute.
        """
        return ArrivalHistory(self.own).count_through(ArrivalKey(stamp_at(minute), LAST_RECORD))
