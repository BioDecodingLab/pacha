"""A record counts as sent once a record file carries it, over a real SQLite outbox (UC-14 V15).

``write_file`` marks each record whose line it reads, in the same transaction. From then on a
cancel reports the record as sent, and the record waits until ``remove`` takes it out after the
upload (synchronise Q3). A cancel between the file and its upload therefore names every record
that another computer may still receive (UC-14 V15.2, E16.1).
"""

import shutil
import tempfile
import uuid
from contextlib import closing
from pathlib import Path
from typing import Final
from unittest import mock

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from pacha.shared_kernel import own_lock
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import OrganisationId, RecordId
from pacha.shared_kernel.own_lock import open_file, read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox, Withdrawal
from pacha.synchronisation.file_parts import record_lines_of
from tests.support.records import sample_record, signer_for_test

_FOLDER: Final = SharedFolder(folder="invented-shared-folder", shared_by="a coordinator")
_ORGANISATION: Final = OrganisationId(uuid.UUID("7d2e9c41-5a3b-4f6e-9b8a-1c0d2e3f4a5b"))
_SIGNER: Final = signer_for_test()


def _carried(path: Path) -> list[Record]:
    """Read the records that a written record file carries, in file order."""
    return [decode_record(line) for line in record_lines_of(read_locked(path))]


def _marks(database: Path) -> dict[str, tuple[str, str, int]]:
    """Read the key, folder and number of the file that carries each marked record."""
    with closing(open_file(database)) as reader:
        rows = reader.execute("SELECT identifier, key, folder, number FROM outbox_carried")
        return {str(row[0]): (str(row[1]), str(row[2]), int(row[3])) for row in rows}


def _orphan_marks(database: Path) -> int:
    """Count the marks of carried records whose waiting row is gone, which must never happen."""
    with closing(open_file(database)) as reader:
        row = reader.execute(
            "SELECT COUNT(*) FROM outbox_carried"
            " WHERE identifier NOT IN (SELECT identifier FROM outbox_records)"
        ).fetchone()
    return int(row[0])


def test_a_cancel_after_the_file_and_before_its_upload_reports_the_carried_records_as_sent(
    tmp_path: Path,
) -> None:
    # Arrange: an import made four records; a file carries the first three, and the fourth came
    # after the listing, so it waits for the next file.
    made = [sample_record(_SIGNER.key, number=number) for number in range(4)]
    path = tmp_path / "1.jsonl"
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        outbox.append(*made[:3])
        sent = outbox.write_file(_FOLDER, outbox.records_for(_FOLDER), _ORGANISATION, _SIGNER, path)
        outbox.append(made[3])
        marks = _marks(tmp_path / OUTBOX_FILE)
        # Act: the coordinator cancels before the upload.
        withdrawal = outbox.withdraw(made)
        waiting_after_cancel = outbox.records_for(_FOLDER)
        # The upload ends and takes out the records that the file carried.
        outbox.remove(_carried(path))
        waiting_after_upload = outbox.records_for(_FOLDER)
    # Assert: the file marked its three records, the cancel names them, and only the fourth
    # never leaves.
    assert sent is not None
    assert marks == {
        str(record.identifier): (sent.key, sent.folder, sent.number) for record in made[:3]
    }
    assert withdrawal == Withdrawal(taken_back=(made[3],), sent=tuple(made[:3]))
    assert _carried(path) == made[:3]
    assert waiting_after_cancel == made[:3]
    assert waiting_after_upload == []
    assert _orphan_marks(tmp_path / OUTBOX_FILE) == 0


def test_a_record_that_two_files_carry_counts_as_sent_before_and_after_its_upload(
    tmp_path: Path,
) -> None:
    # Arrange: two exchanges of one key and folder wrote the same waiting record, as the clock's
    # and an urgent act's may (UC-10).
    record = sample_record(_SIGNER.key)
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        outbox.append(record)
        for name in ("clock", "urgent"):
            outbox.write_file(_FOLDER, [record], _ORGANISATION, _SIGNER, tmp_path / f"{name}.jsonl")
        marks = _marks(tmp_path / OUTBOX_FILE)
        # Act
        first = outbox.withdraw([record])
        outbox.remove([record])
        second = outbox.withdraw([record])
        # Assert: one mark names the later file, both cancels find the record sent, and the
        # upload leaves nothing waiting and no mark.
        assert marks == {str(record.identifier): (_SIGNER.key, _FOLDER.folder, 2)}
        assert first == second == Withdrawal(taken_back=(), sent=(record,))
        assert outbox.records_for(_FOLDER) == []
    assert _marks(tmp_path / OUTBOX_FILE) == {}


def test_an_upload_keeps_the_mark_of_a_record_that_a_later_file_still_carries(
    tmp_path: Path,
) -> None:
    # Arrange: two files are in flight. The older file carries record A, and the later file
    # carries A and record B, which a second act made after the older file.
    record_a, record_b = (sample_record(_SIGNER.key, number=number) for number in range(2))
    older_file, later_file = tmp_path / "1.jsonl", tmp_path / "2.jsonl"
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        outbox.append(record_a)
        outbox.write_file(_FOLDER, outbox.records_for(_FOLDER), _ORGANISATION, _SIGNER, older_file)
        outbox.append(record_b)
        sent = outbox.write_file(
            _FOLDER, outbox.records_for(_FOLDER), _ORGANISATION, _SIGNER, later_file
        )
        # Act: the older file uploads, then the coordinator cancels the second act.
        outbox.remove(_carried(older_file))
        marks = _marks(tmp_path / OUTBOX_FILE)
        withdrawal = outbox.withdraw([record_b])
        waiting = outbox.records_for(_FOLDER)
    # Assert: the upload took out only the mark of the record it was given, so B's mark still
    # names the later file and the cancel reports B as sent; B waits for that file's upload.
    assert sent is not None
    assert _carried(later_file) == [record_a, record_b]
    assert marks == {str(record_b.identifier): (sent.key, sent.folder, sent.number)}
    assert withdrawal == Withdrawal(taken_back=(), sent=(record_b,))
    assert waiting == [record_b]


def test_a_cancel_after_a_cut_while_saving_reports_the_records_that_the_next_file_carries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: the power goes off while the file is saved, after its lines were read.
    made = [sample_record(_SIGNER.key, number=number) for number in range(2)]
    path = tmp_path / "1.jsonl"

    def cut(target: Path, content: bytes) -> None:
        del target, content  # The cut comes before a byte of the file reaches the disk.
        message = "the power went off"
        raise OSError(message)

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        outbox.append(*made)
        with monkeypatch.context() as cutting:
            cutting.setattr(own_lock, "save_whole", cut)
            with pytest.raises(OSError, match="power"):
                outbox.write_file(_FOLDER, made, _ORGANISATION, _SIGNER, path)
        # Act: the coordinator cancels, then the next exchange writes the file again.
        withdrawal = outbox.withdraw(made)
        sent = outbox.write_file(_FOLDER, outbox.records_for(_FOLDER), _ORGANISATION, _SIGNER, path)
    # Assert: the cancel named both records, and the file written again carries both, so every
    # computer that receives them also receives the cancel's discarded card (D-577).
    assert withdrawal == Withdrawal(taken_back=(), sent=tuple(made))
    assert sent is not None
    assert sent.number == 1
    assert _carried(path) == made


def test_a_file_that_failed_to_write_marks_none_of_its_records(tmp_path: Path) -> None:
    # Arrange: the second record was taken back, so the listing is stale.
    first, second = (sample_record(_SIGNER.key, number=number) for number in range(2))
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        outbox.append(first, second)
        listed = outbox.records_for(_FOLDER)
        outbox.withdraw([second])
        # Act: the write refuses the record that no longer waits, before any file exists.
        with pytest.raises(ValueError, match="no longer waits"):
            outbox.write_file(_FOLDER, listed, _ORGANISATION, _SIGNER, tmp_path / "1.jsonl")
        withdrawal = outbox.withdraw([first])
    # Assert: the refused write left the first record unmarked, so the cancel takes it back.
    assert withdrawal == Withdrawal(taken_back=(first,), sent=())
    assert not (tmp_path / "1.jsonl").exists()


# pylint: disable-next=too-many-instance-attributes  # A history keeps each fact that its checks read.
class OutboxHistories(RuleBasedStateMachine):
    """Any order of appends, writes, cuts, cancels and uploads, over one real outbox file.

    A record that a cancel takes back must never sit in a record file, written before the cancel
    or after it. A record that a cancel reports as sent must sit in a written file or still wait,
    so that it leaves with a later file, and every computer then receives the cancel's card too.
    The acts and the files in flight sit in lists, and a rule draws any one of them by its index.
    A wrong ``remove`` shows when an older file uploads while a later file carries the same
    record, and a Hypothesis bundle seldom hands out the older of two items.
    """

    def __init__(self) -> None:
        """Open a fresh outbox in a folder of this history's own."""
        super().__init__()
        self.folder = Path(tempfile.mkdtemp(prefix="pacha-outbox-"))
        self.outbox = RecordOutbox(self.folder / OUTBOX_FILE, OneFolder(_FOLDER))
        self.made = 0
        self.acts: list[tuple[Record, ...]] = []
        self.in_flight: list[tuple[Record, ...]] = []
        self.written: set[RecordId] = set()
        self.taken_back: set[RecordId] = set()
        self.reported_sent: set[RecordId] = set()
        self.removed: set[RecordId] = set()

    @rule(count=st.integers(min_value=1, max_value=3))
    def append(self, count: int) -> None:
        """An act appends its records."""
        made = tuple(sample_record(_SIGNER.key, number=self.made + index) for index in range(count))
        self.made += count
        self.outbox.append(*made)
        self.acts.append(made)

    @rule(share=st.integers(min_value=1, max_value=4))
    def write_file(self, share: int) -> None:
        """An exchange lists some of the waiting records and writes them into a file."""
        listed = self.outbox.records_for(_FOLDER)[:share]
        path = self.folder / f"{uuid.uuid4().hex}.jsonl"
        if self.outbox.write_file(_FOLDER, listed, _ORGANISATION, _SIGNER, path) is None:
            return
        carried = _carried(path)
        assert carried == listed
        self.written.update(record.identifier for record in carried)
        self.in_flight.append(tuple(carried))

    @rule(share=st.integers(min_value=1, max_value=4))
    def cut_while_saving(self, share: int) -> None:
        """The power goes off while an exchange saves its file, after the lines were read."""
        listed = self.outbox.records_for(_FOLDER)[:share]
        if not listed:
            return
        with (
            mock.patch.object(own_lock, "save_whole", side_effect=OSError("the power went off")),
            pytest.raises(OSError, match="power"),
        ):
            self.outbox.write_file(_FOLDER, listed, _ORGANISATION, _SIGNER, self.folder / "cut")

    @precondition(lambda self: self.acts)
    @rule(data=st.data())
    def cancel(self, data: st.DataObject) -> None:
        """A coordinator cancels an act, which withdraws every record it made."""
        act = self.acts.pop(data.draw(st.integers(0, len(self.acts) - 1), label="act"))
        withdrawal = self.outbox.withdraw(list(act))
        taken = {record.identifier for record in withdrawal.taken_back}
        sent = {record.identifier for record in withdrawal.sent}
        assert taken | sent == {record.identifier for record in act}
        assert not taken & sent
        self.taken_back |= taken
        self.reported_sent |= sent

    @precondition(lambda self: self.in_flight)
    @rule(data=st.data())
    def upload(self, data: st.DataObject) -> None:
        """A file reaches the cloud store, and its records leave the outbox."""
        carried = self.in_flight.pop(
            data.draw(st.integers(0, len(self.in_flight) - 1), label="file")
        )
        self.outbox.remove(list(carried))
        self.removed.update(record.identifier for record in carried)

    @invariant()
    def a_record_is_taken_back_or_carried_never_both(self) -> None:
        """No file carries a record that a cancel took back, and a sent record leaves at last."""
        waiting = {record.identifier for record in self.outbox.records_for(_FOLDER)}
        assert not self.taken_back & self.written
        assert not self.taken_back & waiting
        assert self.reported_sent <= self.written | waiting
        assert not self.removed & waiting
        assert _orphan_marks(self.folder / OUTBOX_FILE) == 0

    @invariant()
    def a_waiting_record_in_a_file_in_flight_keeps_its_mark(self) -> None:
        """A waiting record that a file in flight carries keeps its mark, so it counts as sent."""
        waiting = {record.identifier for record in self.outbox.records_for(_FOLDER)}
        in_flight = {record.identifier for carried in self.in_flight for record in carried}
        marked = {
            RecordId(uuid.UUID(identifier)) for identifier in _marks(self.folder / OUTBOX_FILE)
        }
        assert waiting & in_flight <= marked

    def teardown(self) -> None:
        """Close the outbox and remove the folder."""
        self.outbox.close()
        shutil.rmtree(self.folder, ignore_errors=True)


OutboxHistories.TestCase.settings = settings(max_examples=60, stateful_step_count=25)
TestAnyHistoryLeavesEachRecordTakenBackOrCarried = OutboxHistories.TestCase
