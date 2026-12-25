"""Unit tests of the view that tells the Desktop shell how many records wait to be sent.

Each test arranges a real outbox file in its own folder and reads it through the kernel's
read-only view (D-1038, D-1057). The restart warning of a new version names the count (UC-10
V5.2).
"""

from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.views import OutboxView, OwnerFile
from tests.support.exchange_world import SHARED
from tests.support.records import sample_record


def _view(folder: Path) -> OutboxView:
    return OutboxView(OwnerFile(folder / OUTBOX_FILE))


def test_an_outbox_with_no_waiting_record_counts_none(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)):
        assert _view(tmp_path).size() == 0


def test_each_appended_record_counts_once(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
        outbox.append(*(sample_record(number=n) for n in range(3)))

        assert _view(tmp_path).size() == 3


def test_a_record_appended_twice_counts_once(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
        record = sample_record()
        outbox.append(record)
        outbox.append(record)

        assert _view(tmp_path).size() == 1


def test_a_record_that_the_store_holds_leaves_the_count(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
        records = [sample_record(number=n) for n in range(4)]
        outbox.append(*records)

        outbox.remove(records[:3])

        assert _view(tmp_path).size() == 1


def test_the_view_sees_a_record_that_the_owner_appends_after_the_view_was_made(
    tmp_path: Path,
) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
        view = _view(tmp_path)
        assert view.size() == 0

        outbox.append(sample_record())

        assert view.size() == 1


def test_the_view_cannot_write_the_outbox(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)):
        owner = OwnerFile(tmp_path / OUTBOX_FILE)

        with (
            owner.reading() as connection,
            pytest.raises(sqlcipher.OperationalError, match="readonly"),
        ):
            connection.execute('DELETE FROM "outbox_records"')
