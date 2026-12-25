"""The record files that wait on disk are written again without an act that PACHA took back.

The outbox forgets the act's file and every later file of its series, and the sending half then
writes those local copies again over real files and a real SQLite file. Their numbers and their
links to the file before must hold, or other computers would refuse the series (UC-01 E6, E9,
D-581).
"""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE, FolderRule, RecordOutbox
from pacha.shared_kernel.values import SentFile
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_parts import ThisComputer
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.file_parts import first_line_of
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import FakeClock
from tests.support.exchange_world import ORGANISATION, SHARED, HalfWritingStore, Signers
from tests.support.records import sample_record, signer_for_test
from tests.support.synchronisation import FakeStopwatch

_THIRD = SharedFolder(folder="restricted", shared_by="a coordinator")
_SIGNER = signer_for_test()


class _ByNumber(FolderRule):
    """Sends the records numbered from 100 to the third folder and the others to the shared one."""

    def folder_of(self, record: Record) -> SharedFolder:
        return _THIRD if int(str(record.body["number"])) >= 100 else SHARED


class _Waiting:
    """A computer's outbox and the folder on its disk where packed files wait for the send."""

    def __init__(self, folder: Path, outbox: RecordOutbox, store: ExchangeStore) -> None:
        self.outbox = outbox
        self._store = store
        self._folder = folder / "outgoing"
        self._folder.mkdir()

    def sending(self, *folders: SharedFolder) -> Outgoing:
        """Give the sending half of a computer that writes these folders."""
        return Outgoing(
            computer=ThisComputer(organisation=ORGANISATION, key=_SIGNER.key),
            outbox=self.outbox,
            store=self._store,
            folders=FolderList(folders),
            signers=Signers(_SIGNER),
            cloud=HalfWritingStore(),
            notary=NotaryList((), FakeStopwatch()),
            clock=FakeClock(),
            outgoing=self._folder,
        )

    def pack(self, name: str, folder: SharedFolder, *records: Record) -> SentFile:
        """Write one waiting file under a name of the test's choice."""
        path = self._folder / f"20300107T093000-{name}.jsonl"
        written = self.outbox.write_file(folder, list(records), ORGANISATION, _SIGNER, path)
        assert written is not None
        return written


@pytest.fixture
def waiting(tmp_path: Path) -> Iterator[_Waiting]:
    with (
        open_own_file(tmp_path) as own,
        RecordOutbox(tmp_path / OUTBOX_FILE, _ByNumber()) as outbox,
    ):
        yield _Waiting(tmp_path, outbox, ExchangeStore(own))


def _identifiers(records: Sequence[Record]) -> list[RecordId]:
    return [record.identifier for record in records]


def test_a_series_is_written_again_in_its_order_whatever_the_names_of_its_files(
    waiting: _Waiting,
) -> None:
    first, second, elsewhere = (sample_record(number=number) for number in (1, 2, 100))
    waiting.outbox.append(first)
    with waiting.outbox.act_needing_store():
        waiting.outbox.append(sample_record(number=3))
    (act,) = waiting.outbox.undecided_acts()
    # Two files packed within one second sort by the random end of their names.
    waiting.pack("later-name", SHARED, first, *act.records)
    waiting.outbox.append(second, elsewhere)
    waiting.pack("earlier-name", SHARED, second)
    of_the_third_folder = waiting.pack("other-folder", _THIRD, elsewhere)
    sending = waiting.sending(SHARED, _THIRD)

    sending.write_again(waiting.outbox.take_back([act]).files)

    local = {file: path for path, file in sending.local_files()}
    before, after = sorted(
        (file for file in local if file != of_the_third_folder), key=lambda file: file.number
    )
    assert (before.number, after.number) == (1, 2)
    assert _identifiers(sending.records_in(local[before])) == [first.identifier]
    assert _identifiers(sending.records_in(local[after])) == [second.identifier]
    assert first_line_of(read_locked(local[after])).previous == before.fingerprint
    # The place of a file in the store takes its time from this name, so the file goes up under
    # the minute in which her answers were packed (D-581).
    assert local[before].name == "20300107T093000-later-name.jsonl"
    assert local[after].name == "20300107T093000-earlier-name.jsonl"
    assert of_the_third_folder in local


def test_answers_to_a_folder_that_the_computer_writes_no_more_wait_in_the_outbox(
    waiting: _Waiting,
) -> None:
    answer = sample_record(number=100)
    waiting.outbox.append(answer)
    with waiting.outbox.act_needing_store():
        waiting.outbox.append(sample_record(number=101))
    (act,) = waiting.outbox.undecided_acts()
    waiting.pack("restricted", _THIRD, answer, *act.records)
    sending = waiting.sending(SHARED)

    sending.write_again(waiting.outbox.take_back([act]).files)

    assert sending.waiting_files() == []
    assert _identifiers(waiting.outbox.records_for(_THIRD)) == [answer.identifier]
