"""Records of the heavy runs of Models and datasets and a fake training pack, for the tests.

Models and datasets has no writer of these records yet, so each record here carries the body keys
that ``pacha.desktop_shell.runs`` reads. The invented runs and computers stand for no real ones
(D-1082). The fake pack source plays the protocol that the release milestone serves for real
(C12 of D-1066).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.desktop_shell.errors import TrainingPackUnavailableError
from pacha.desktop_shell.runs import RunParts
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import RecordBus, WaitingRecord
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.work import TaskProgress
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.records import OneKey, sample_record

# The key of the computer under test is the key that sample_record gives every record.
HERE: Final = ComputerKeyId("ab" * 32)
ELSEWHERE: Final = ComputerKeyId("cd" * 32)

PRACTITIONER: Final = PersonId(uuid.UUID("9a9a9a9a-9a9a-49a9-89a9-9a9a9a9a9a9a"))
PRACTITIONER_TWO: Final = PersonId(uuid.UUID("9b9b9b9b-9b9b-49b9-89b9-9b9b9b9b9b9b"))
RUN: Final = uuid.UUID("0d0d0d0d-0d0d-40d0-80d0-0d0d0d0d0d0d")
RUN_TWO: Final = uuid.UUID("0e0e0e0e-0e0e-40e0-80e0-0e0e0e0e0e0e")


def run_record(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per envelope field a test sets.
    record_type: str,
    state: str,
    minute: int,
    *,
    run: uuid.UUID = RUN,
    author: PersonId = PRACTITIONER,
    key: ComputerKeyId = HERE,
    **body: JsonValue,
) -> Record:
    """Make one record of a run, made at a minute after the fake clock's start.

    Args:
        record_type: «TrainingRun», «Evaluation» or «InferenceRun».
        state: The run's state, as the type's enumeration names it.
        minute: When the record was made, after the fake clock's start.
        run: The run.
        author: The person who made the act.
        key: The key of the computer that made the record.
        **body: More body keys, such as ``units_total`` or ``stop_reason``.

    Returns:
        A record with no verdict, as its author's computer made it.
    """
    made = sample_record(key=key, record_type=record_type, number=minute)
    return made.model_copy(
        update={
            "author": author,
            "time": START + dt.timedelta(minutes=minute),
            "body": {"run": str(run), "state": state, **body},
        }
    )


def withdrawal(minute: int, *, run: uuid.UUID = RUN, key: ComputerKeyId = HERE) -> Record:
    """Make the withdrawal of a training run that never started."""
    made = sample_record(key=key, record_type="TrainingRunRemoval", number=minute)
    return made.model_copy(
        update={
            "author": PRACTITIONER,
            "time": START + dt.timedelta(minutes=minute),
            "body": {"run": str(run)},
        }
    )


@dataclass
class FakePack:
    """A training pack source whose answers each test sets.

    Attributes:
        installed: Whether this computer holds the pack.
        units: The units that a download reports before it ends.
        breaks_after: The units a download reports before it fails, 0 when the folder of
            releases never answers, or None when the download runs to its end.
        signed: True when the downloaded pack's signature checks.
        folder: Where the fake writes the downloaded file.
        asked: How many times the shell asked whether the pack is installed.
        fetched: Each file that a download wrote.
    """

    folder: Path
    installed: bool = False
    units: int = 3
    breaks_after: int | None = None
    signed: bool = True
    asked: int = 0
    fetched: list[Path] = field(default_factory=list)

    def is_installed(self) -> bool:
        """Answer as the test set."""
        self.asked += 1
        return self.installed

    def fetch(self, progress: TaskProgress) -> Path | None:
        """Report each unit until the download breaks, and stop once the person cancelled."""
        if self.breaks_after == 0:
            message = "the folder of releases did not answer"
            raise TrainingPackUnavailableError(message)
        for unit in range(1, self.units + 1):
            if not progress.advance(unit):
                return None
            if unit == self.breaks_after:
                message = "the connection to the folder of releases broke"
                raise TrainingPackUnavailableError(message)
        pack = self.folder / "training-pack.bin"
        pack.write_bytes(b"invented pack")
        self.fetched.append(pack)
        return pack

    def signature_holds(self, pack: Path) -> bool:
        """Answer as the test set."""
        return self.signed and pack.exists()

    def install(self, pack: Path) -> None:
        """Mark the pack installed."""
        del pack
        self.installed = True


class RunShell:
    """The shell's file with its subscriber on a bus, fed with the records of runs.

    Attributes:
        shell: The shell's service, its work and its fakes.
        pack: The fake training pack.
        history: The arrived records.
        waiting: The records of this computer that have not arrived.
        bus: The bus that hands each record to the subscriber.
    """

    def __init__(self, shell: ShellSetup, pack: FakePack) -> None:
        """Subscribe the shell's subscriber, which knows this computer's key and the pack."""
        self.shell = shell
        self.pack = pack
        self.history = History()
        self.waiting = Waiting(self.history)
        self.bus = RecordBus(self.history, self.waiting)
        parts = RunParts(this_computer=OneKey(HERE), training_pack=pack)
        self.subscriber = DesktopShellSubscriber(shell.own, runs=parts)
        self.bus.subscribe(self.subscriber.subscriber)

    def make(self, *records: Record) -> None:
        """Hand records that this computer made and that wait for their stamps."""
        self.waiting.made.extend(records)
        self.bus.hand_on_waiting(list(records))

    def land(self, record: Record, minute: int, verdict: Verdict = Verdict.COUNTS) -> None:
        """Land a record whose file a notary stamped at the minute, and catch up."""
        self.history.land(arrival(record, minute, verdict))
        self.bus.catch_up()

    def take_back(self, record: Record) -> None:
        """Take back a waiting record that never reached the cloud store (UC-01 E6)."""
        self.waiting.made.remove(record)
        self.bus.take_back([WaitingRecord.stored(record)])

    def rows(self, table: str) -> list[tuple[object, ...]]:
        """Read every row of a table, in a fixed order."""
        query = f"SELECT * FROM {table} ORDER BY 1"  # noqa: S608  # nosec B608 # The tests name the table.
        return [tuple(row) for row in self.shell.own.connection.execute(query)]


@contextmanager
def run_shell(
    folder: Path, *, installed: bool = False, unreachable: bool = False, signed: bool = True
) -> Iterator[RunShell]:
    """Open the shell's file in the folder, with a fake pack set as the keywords say."""
    folder.mkdir(parents=True, exist_ok=True)
    breaks_after = 0 if unreachable else None
    fake = FakePack(folder, installed=installed, breaks_after=breaks_after, signed=signed)
    with shell_in(folder) as shell:
        yield RunShell(shell, fake)
