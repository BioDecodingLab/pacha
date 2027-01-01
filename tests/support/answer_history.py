"""One computer's history of answers and answer copies, written directly as an exchange writes it.

A test lands each record in a file of its own at the minute that it names, so it can try any
order of files without a cloud store. The rules come from UC-43 V7.4, UC-10 V7 and E17, D-694 and
D-1091. The answers, the field and the people are invented.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.bus import (
    Arrival,
    ReusedCopy,
    Subscriber,
    WaitingRecord,
    WaitingRecords,
)
from pacha.shared_kernel.enumerations import RefusedActReason
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, encode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.act_check import ActRefusal, ArrivedAct
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    FileState,
    ReadRecord,
)
from pacha.synchronisation.restricted_fields import ANSWER
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at
from tests.support.exchange_world import Collector, EveryActCounts, waiting_file
from tests.support.records import sample_record

FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-00000000000f"))
"""The field that every answer of ``answer`` names."""


def identifier(number: int) -> RecordId:
    """Give the record identifier that a number stands for."""
    return RecordId(uuid.UUID(f"0190f2a4-0000-7000-8000-{number:012x}"))


def answer(number: int, value: str = "Bebe") -> Record:
    """Make the record of an answer to ``FIELD``."""
    return sample_record(record_type=ANSWER).model_copy(
        update={"identifier": identifier(number), "body": {"field": str(FIELD), "value": value}}
    )


def copy_body(original: Record, minute: int) -> AnswerCopyBody:
    """Make the body of a copy that says at which minute the answer arrived."""
    line = encode_record(original)
    return AnswerCopyBody(
        answer=original.identifier,
        fingerprint=fingerprint_of(line),
        line=line.decode(),
        arrived_at=stamp_at(minute),
    )


def copy_of(original: Record, minute: int, number: int = 1000) -> Record:
    """Make the record of a copy that says at which minute the answer arrived."""
    return sample_record(record_type=ANSWER_COPY).model_copy(
        update={
            "identifier": identifier(number),
            "body": copy_body(original, minute).model_dump(mode="json"),
        }
    )


class _Refuses(EveryActCounts):
    """The arrival check of acts, which refuses the records that the test names."""

    def __init__(self, refused: Iterable[Record]) -> None:
        super().__init__()
        self._refused = {record.identifier for record in refused}

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Refuse the named records, and count every other one."""
        del earlier, holders  # The test names the refused records, so no membership decides.
        refusal = ActRefusal(RefusedActReason.UNREADABLE, "refused by the test")
        for act in arriving:
            yield act, refusal if act.arrival.record.identifier in self._refused else None


class _NothingWaits(WaitingRecords):
    """No record of this computer waits."""

    def waiting(self) -> Sequence[WaitingRecord]:
        """List nothing."""
        return ()

    def completes_history(self) -> bool:
        """Tell that no record is missing, since this computer made none."""
        return True


@dataclasses.dataclass
class OneComputer:
    """One computer's history, with a module that hears the answers.

    Attributes:
        own: The Synchronisation file.
        store: The exchange's rows in that file.
        history: The arrived records, as the bus reads them.
        module: The subscriber of the module that hears the answers.
        collector: What the module heard.
    """

    own: OwnFile
    store: ExchangeStore
    history: ArrivalHistory
    module: Subscriber
    collector: Collector

    def rows(self, query: str) -> list[tuple[object, ...]]:
        """Read rows of the module's own file."""
        return self.own.connection.execute(query).fetchall()

    def land(
        self, record: Record, minute: int, folder: str = "shared", beside: Sequence[Record] = ()
    ) -> Fingerprint:
        """Accept a file with one record, stamped at a minute; nothing judges the record yet.

        Args:
            record: The record.
            minute: The minute of the file's stamp, which also tells two files of one record apart.
            folder: The folder that the file's first line names.
            beside: Other records that the same file holds after the first one.

        Returns:
            The file's fingerprint.
        """
        lines = [encode_record(each) for each in (record, *beside)]
        named = fingerprint_of(f"{folder} {minute} ".encode() + b"\n".join(lines))
        file = dataclasses.replace(
            waiting_file(str(named), str(named)),
            key=record.key,
            folder=folder,
            number=len(self.rows("SELECT path FROM received_file")) + 1,
            # Only the records' lines are read again, so the first and the last stay stand-ins.
            content=b"\n".join((b"first line", *lines, b"last line", b"")),
        )
        self.store.settle(file, [ReadRecord.read(line) for line in lines], stamp_at(minute))
        return named

    def repeat(self, file: Fingerprint, path: str) -> None:
        """Note a byte-for-byte copy of an accepted file at another path of the store (D-601)."""
        accepted = self.store.accepted_with(file)
        assert accepted is not None
        self.store.note_file(dataclasses.replace(accepted, path=path, state=FileState.REPEATED))

    def withdraw(self, file: Fingerprint) -> None:
        """Take back a file that counted, as when its predecessor lands late (UC-10 E14.2)."""
        accepted = self.store.accepted_with(file)
        assert accepted is not None
        self.store.withdraw(accepted, "a test withdrew it")

    def judge(self, *refused: Record) -> None:
        """Judge the records that landed, and refuse the named ones."""
        self.store.judge_acts(_Refuses(refused), {})

    def counted(self) -> list[tuple[dt.datetime, RecordId, Fingerprint]]:
        """List the answers that count, each with its arrival and its line, in arrival order."""
        return [
            (item.key.stamp, item.record.identifier, item.fingerprint)
            for item in self._answers()
            if item.reused is None
        ]

    def reused(self) -> list[Fingerprint]:
        """List the lines of the records that the history marks as a reused identifier."""
        return [item.fingerprint for item in self._answers() if item.reused is not None]

    def reused_files(self) -> list[ReusedCopy | None]:
        """List the two files that the coordinators' notice of each reused identifier names."""
        return [item.reused for item in self._answers() if item.reused is not None]

    def heard(self) -> list[tuple[dt.datetime, RecordId]]:
        """Bring the module up to date, and list the answers that it holds, in arrival order."""
        self.module.catch_up(self.history, _NothingWaits())
        held = {record.identifier: arrival for record, arrival in self.collector.handled}
        return sorted((key.stamp, record) for record, key in held.items() if key is not None)

    def _answers(self) -> list[Arrival]:
        arrivals = self.history.after(None)
        return [item for item in arrivals if not item.vacated and item.record.type == ANSWER]


@contextmanager
def one_computer(folder: Path) -> Iterator[OneComputer]:
    """Open a computer's file in a folder, and close it at the end."""
    with open_own_file(folder) as own:
        collector = Collector()
        module = Subscriber(Module.SYNCHRONISATION, own, {ANSWER: collector}, rebuilt={})
        yield OneComputer(own, ExchangeStore(own), ArrivalHistory(own), module, collector)
