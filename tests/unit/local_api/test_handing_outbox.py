"""Unit tests of the outbox that the start gives four services (D-577, D-1056).

``HandingOutbox`` writes an act's records to the outbox, then hands them to the bus, and takes
back the records of a cancelled import for Media. A record
reaches a subscriber only after the outbox holds it, so no module's row outlives a record that
was never kept. Each test owns its outbox file under ``tmp_path`` and its module file in memory.
"""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.no_record_file_read import NoRecordFileRead, OrganisationFolderUnknownError
from pacha.shared_kernel.bus import RecordBus, Subscriber
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import Module, OwnFile, TablesOutcome
from pacha.shared_kernel.services import OUTBOX_FILE, FolderRule, OneFolder, RecordOutbox
from tests.support.bus import REBUILT, History, Ledger, Waiting, ledger_tables
from tests.support.records import sample_record

FOLDER: Final = SharedFolder(folder="invented-shared-folder", shared_by="a coordinator")


@dataclass(frozen=True)
class Listening:
    """A bus with one subscriber of answers, whose ledger keeps each record handed to it."""

    bus: RecordBus
    ledger: Ledger


@pytest.fixture
def listening() -> Iterator[Listening]:
    connection = sqlite3.connect(":memory:")
    for statement in ledger_tables(Module.ANNOTATION).statements:
        connection.execute(statement)
    with OwnFile(connection, TablesOutcome.CREATED) as own:
        ledger = Ledger(own.connection)
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(Subscriber(Module.ANNOTATION, own, {"Answer": ledger}, rebuilt=REBUILT))
        yield Listening(bus, ledger)


def _outbox(tmp_path: Path, folders: FolderRule) -> RecordOutbox:
    return RecordOutbox(tmp_path / OUTBOX_FILE, folders)


def test_a_record_that_the_outbox_refuses_reaches_no_subscriber(
    tmp_path: Path, listening: Listening
) -> None:
    # The folder rule of a computer without an organisation refuses every record.
    with _outbox(tmp_path, NoRecordFileRead()) as outbox:
        handing = HandingOutbox(outbox, listening.bus)

        with pytest.raises(OrganisationFolderUnknownError):
            handing.append(sample_record())

    assert listening.ledger.handings == []


def test_the_records_of_one_act_reach_the_subscriber_in_their_order(
    tmp_path: Path, listening: Listening
) -> None:
    first, second = sample_record(number=1), sample_record(number=2)

    with _outbox(tmp_path, OneFolder(FOLDER)) as outbox:
        HandingOutbox(outbox, listening.bus).append(first, second)
        kept = [record.identifier for record in outbox.records_for(FOLDER)]

    assert kept == [first.identifier, second.identifier]
    handed = [(str(first.identifier), None), (str(second.identifier), None)]
    assert listening.ledger.handings == handed


def test_a_retraction_takes_back_what_waits_and_reports_the_rest_as_sent(
    tmp_path: Path, listening: Listening
) -> None:
    waiting, never_held = sample_record(number=1), sample_record(number=2)

    with _outbox(tmp_path, OneFolder(FOLDER)) as outbox:
        handing = HandingOutbox(outbox, listening.bus)
        handing.append(waiting)

        # The kernel's outbox counts a record that it never held as sent (UC-14 V15).
        withdrawal = handing.retract([waiting, never_held])
        left = list(outbox.records_for(FOLDER))

    assert (withdrawal.taken_back, withdrawal.sent) == ((waiting,), (never_held,))
    assert not left
