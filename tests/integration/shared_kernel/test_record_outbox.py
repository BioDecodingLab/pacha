"""Integration tests of the outbox against a real SQLite file and real record files (D-577)."""

import hashlib
import json
import subprocess
import sys
import tempfile
import uuid
from contextlib import closing
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel import own_lock, services
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.own_lock import FileKey, open_file, read_locked, unlocked
from pacha.shared_kernel.record_files import PARTIAL_SUFFIX, Ed25519Signer
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import SentFile
from tests.support.record_check import FileVerdict, check_file
from tests.support.records import records, sample_record, signer_for_test

_SHARED: Final = SharedFolder(folder="shared-folder", shared_by="a coordinator")
_COORDINATORS: Final = SharedFolder(folder="coordinators-folder", shared_by="a coordinator")
_ORGANISATION: Final = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
_WRITER: Final = Path(__file__).with_name("append_until_killed.py")
# Enough acknowledged appends for the kill to land while the writer is busy writing.
_ACKNOWLEDGED: Final = 40


class _ByType:
    """Files each «Restricted» record in the coordinators' folder and the rest in the shared one."""

    def folder_of(self, record: Record) -> SharedFolder:
        return _COORDINATORS if record.type == "Restricted" else _SHARED


def _parts(path: Path) -> list[bytes]:
    return read_locked(path)[:-1].split(b"\n")


def _write_waiting(
    outbox: RecordOutbox, folder: SharedFolder, signer: Ed25519Signer, path: Path
) -> SentFile:
    # Synchronise 5 and 6: list the folder's waiting records, then write exactly those.
    sent = outbox.write_file(folder, outbox.records_for(folder), _ORGANISATION, signer, path)
    assert sent is not None
    return sent


def test_the_outbox_runs_sqlite_in_wal_mode_with_full_flushing(tmp_path: Path) -> None:
    database = tmp_path / OUTBOX_FILE

    with RecordOutbox(database, OneFolder(_SHARED)) as outbox:
        # pylint: disable-next=protected-access  # The setting lives on the open connection only.
        connection = outbox._connection  # noqa: SLF001  # Only the open connection holds the setting.
        modes = connection.execute("PRAGMA synchronous").fetchone()

    with closing(open_file(database)) as reader:
        assert reader.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    assert modes == (2,)  # SQLite numbers FULL as 2.


def test_appended_records_are_on_disk_with_their_lines_and_fingerprints(tmp_path: Path) -> None:
    database = tmp_path / OUTBOX_FILE
    signer = signer_for_test()
    first, second = (sample_record(signer.key, number=number) for number in range(2))

    with RecordOutbox(database, OneFolder(_SHARED)) as outbox:
        outbox.append(first, second)

    with closing(open_file(database)) as reader:
        rows = reader.execute(
            "SELECT identifier, line, fingerprint FROM outbox_records ORDER BY position"
        ).fetchall()
    assert rows == [
        (
            str(record.identifier),
            encode_record(record),
            hashlib.sha256(encode_record(record)).hexdigest(),
        )
        for record in (first, second)
    ]


def test_records_wait_in_order_for_the_folder_that_the_rule_names(tmp_path: Path) -> None:
    signer = signer_for_test()
    drawn = [sample_record(signer.key, number=number) for number in range(3)]
    restricted = drawn[1].model_copy(update={"type": "Restricted"})

    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByType()) as outbox:
        outbox.append(drawn[0])
        outbox.append(restricted, drawn[2])

        assert outbox.records_for(_SHARED) == [drawn[0], drawn[2]]
        assert outbox.records_for(_COORDINATORS) == [restricted]


def test_every_waiting_line_reads_as_stored_in_append_order_whatever_its_folder(
    tmp_path: Path,
) -> None:
    waiting = [
        sample_record(record_type=record_type, number=number)
        for number, record_type in enumerate(["Restricted", "Answer", "Restricted"])
    ]

    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByType()) as outbox:
        for record in waiting:
            outbox.append(record)
        lines = outbox.every_line()

    assert lines == [encode_record(record) for record in waiting]


def test_appending_the_same_record_again_changes_nothing(tmp_path: Path) -> None:
    record = sample_record()

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(record)
        outbox.append(record, record)

        assert outbox.records_for(_SHARED) == [record]


def test_new_records_tell_the_listener_once_per_append_after_the_commit(tmp_path: Path) -> None:
    database = tmp_path / OUTBOX_FILE
    signer = signer_for_test()
    first, second, third = (sample_record(signer.key, number=number) for number in range(3))
    seen: list[int] = []

    def count_the_records_on_disk() -> None:
        # Another connection sees only committed rows, so a call before the commit counts none.
        with closing(open_file(database)) as reader:
            seen.append(reader.execute("SELECT COUNT(*) FROM outbox_records").fetchone()[0])

    with RecordOutbox(database, OneFolder(_SHARED), count_the_records_on_disk) as outbox:
        outbox.append(first, second)
        # Nothing new enters here, since the outbox holds both records already.
        outbox.append(first, second)
        outbox.append_to(_COORDINATORS, third)

    assert seen == [2, 3]


def test_a_failed_append_writes_none_of_its_records(tmp_path: Path) -> None:
    kept = sample_record()
    clash = kept.model_copy(update={"version": kept.version + 1})
    other = sample_record(number=1)

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(kept)
        with pytest.raises(ValueError, match="another record"):
            outbox.append(other, clash)

        assert outbox.records_for(_SHARED) == [kept]


def test_removed_records_stop_waiting_and_others_stay(tmp_path: Path) -> None:
    first, second, third = (sample_record(number=number) for number in range(3))

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(first, second, third)
        # Synchronise 10 removes every record of the file sent, so one call takes out two.
        outbox.remove([first, second])
        outbox.remove([first])

        assert outbox.records_for(_SHARED) == [third]


def test_a_written_file_carries_the_waiting_lines_and_a_valid_signature(tmp_path: Path) -> None:
    signer = signer_for_test()
    drawn = [sample_record(signer.key, number=number) for number in range(3)]
    path = tmp_path / "0001.jsonl"

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(*drawn)
        sent = _write_waiting(outbox, _SHARED, signer, path)

    # The Rust check is the one place that verifies a record file (D-1046), so this test calls
    # it and keeps no copy of the signature check.
    checked = check_file(read_locked(path), signer.public_key())
    first_line, *lines, _ = _parts(path)
    assert checked.verdict is FileVerdict.ACCEPTED
    assert all(record.matches for record in checked.records)
    assert lines == [encode_record(record) for record in drawn]
    # D-581 signs the format, the organisation and the folder, and every computer trusts them.
    assert json.loads(first_line) == {
        "format": 1,
        "organisation": str(_ORGANISATION),
        "folder": _SHARED.folder,
        "key": signer.key,
        "number": 1,
        "previous": None,
    }
    assert checked.fingerprint is not None
    assert sent == SentFile(
        key=signer.key,
        folder="shared-folder",
        number=1,
        fingerprint=checked.fingerprint,
    )


def test_each_file_names_the_file_before_it_in_its_key_and_folder(tmp_path: Path) -> None:
    signer = signer_for_test()
    restored = signer_for_test()
    series: list[SentFile] = []

    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByType()) as outbox:
        for number in range(1, 4):
            outbox.append(sample_record(signer.key, number=number))
            series.append(_write_waiting(outbox, _SHARED, signer, tmp_path / f"{number}.jsonl"))
            outbox.remove(outbox.records_for(_SHARED))
        outbox.append(
            sample_record(restored.key, number=4),
            sample_record(signer.key, record_type="Restricted", number=5),
        )
        _write_waiting(outbox, _SHARED, restored, tmp_path / "new-key.jsonl")
        _write_waiting(outbox, _COORDINATORS, signer, tmp_path / "other-folder.jsonl")

    names = ("1.jsonl", "2.jsonl", "3.jsonl", "new-key.jsonl", "other-folder.jsonl")
    headers = [json.loads(_parts(tmp_path / name)[0]) for name in names]
    assert [(header["number"], header["previous"]) for header in headers] == [
        (1, None),
        (2, series[0].fingerprint),
        (3, series[1].fingerprint),
        (1, None),
        (1, None),
    ]


def test_a_record_appended_after_the_listing_waits_for_the_next_file(tmp_path: Path) -> None:
    signer = signer_for_test()
    listed, late = (sample_record(signer.key, number=number) for number in range(2))

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(listed)
        waiting = outbox.records_for(_SHARED)
        outbox.append(late)
        outbox.write_file(_SHARED, waiting, _ORGANISATION, signer, tmp_path / "1.jsonl")
        outbox.remove(waiting)
        still_waiting = outbox.records_for(_SHARED)
        _write_waiting(outbox, _SHARED, signer, tmp_path / "2.jsonl")

    assert _parts(tmp_path / "1.jsonl")[1:-1] == [encode_record(listed)]
    assert still_waiting == [late]
    assert _parts(tmp_path / "2.jsonl")[1:-1] == [encode_record(late)]


@pytest.mark.parametrize(
    ("listed", "message"),
    [
        (["removed"], "no longer waits"),
        (["restricted"], "no longer waits"),
        (["waiting", "waiting"], "once"),
    ],
)
def test_a_file_carries_only_records_that_wait_once_for_its_folder(
    tmp_path: Path, listed: list[str], message: str
) -> None:
    signer = signer_for_test()
    named = {
        "removed": sample_record(signer.key),
        "restricted": sample_record(signer.key, record_type="Restricted", number=1),
        "waiting": sample_record(signer.key, number=2),
    }
    path = tmp_path / "1.jsonl"

    with RecordOutbox(tmp_path / OUTBOX_FILE, _ByType()) as outbox:
        outbox.append(*named.values())
        outbox.remove([named["removed"]])
        with pytest.raises(ValueError, match=message):
            outbox.write_file(
                _SHARED, [named[name] for name in listed], _ORGANISATION, signer, path
            )

    assert not path.exists()


def test_no_file_is_written_for_a_folder_with_nothing_waiting(tmp_path: Path) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        waiting = outbox.records_for(_SHARED)
        sent = outbox.write_file(
            _SHARED, waiting, _ORGANISATION, signer_for_test(), tmp_path / "1.jsonl"
        )

    assert sent is None
    assert not (tmp_path / "1.jsonl").exists()


def test_the_outbox_remembers_the_files_it_wrote_and_no_other(tmp_path: Path) -> None:
    signer = signer_for_test()

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(sample_record(signer.key))
        sent = _write_waiting(outbox, _SHARED, signer, tmp_path / "1.jsonl")
        later = sent.model_copy(update={"number": 2})
        forged = sent.model_copy(update={"fingerprint": "00" * 32})
        other_key = sent.model_copy(update={"key": signer_for_test().key})
        other_folder = sent.model_copy(update={"folder": _COORDINATORS.folder})

        assert outbox.remembers_sending([])
        assert outbox.remembers_sending([sent])
        assert not outbox.remembers_sending([sent, later])
        assert not outbox.remembers_sending([forged])
        assert not outbox.remembers_sending([other_key])
        assert not outbox.remembers_sending([other_folder])


def test_the_outbox_remembers_a_key_after_its_records_left_and_pacha_started_again(
    tmp_path: Path,
) -> None:
    record = sample_record()

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(record)
        outbox.remove([record])
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as reopened:
        # No waiting record and no file names the key any more, so only the kept key can tell.
        assert reopened.remembers_key(record.key)
        assert not reopened.remembers_key(signer_for_test().key)


@pytest.mark.parametrize("state", ["sent in a file", "waiting"])
def test_an_outbox_of_an_earlier_version_remembers_the_keys_that_it_signed_with(
    tmp_path: Path, state: str
) -> None:
    signer = signer_for_test()
    record = sample_record(signer.key)
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(record)
        if state == "sent in a file":
            _write_waiting(outbox, _SHARED, signer, tmp_path / "1.jsonl")
            outbox.remove([record])
    with closing(open_file(tmp_path / OUTBOX_FILE)) as earlier:
        # An earlier version of PACHA kept no table of keys.
        earlier.execute("DROP TABLE outbox_keys")

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as updated:
        assert updated.remembers_key(signer.key)


def test_a_file_cut_while_saved_is_forgotten_and_written_again_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    signer = signer_for_test()
    drawn = [sample_record(signer.key, number=number) for number in range(2)]
    path = tmp_path / "1.jsonl"

    def cut(target: Path, content: bytes) -> None:
        # The power goes off halfway through the partial copy, before the rename.
        target.with_name(target.name + PARTIAL_SUFFIX).write_bytes(content[: len(content) // 2])
        message = "the power went off"
        raise OSError(message)

    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(*drawn)
        with monkeypatch.context() as cutting:
            cutting.setattr(own_lock, "save_whole", cut)
            with pytest.raises(OSError, match="power"):
                _write_waiting(outbox, _SHARED, signer, path)
        sent = _write_waiting(outbox, _SHARED, signer, path)

    first_line, *lines, _ = _parts(path)
    assert (sent.number, json.loads(first_line)["previous"]) == (1, None)
    assert lines == [encode_record(record) for record in drawn]
    assert sorted(item.name for item in tmp_path.iterdir() if "jsonl" in item.name) == ["1.jsonl"]


def test_records_survive_closing_and_opening_the_outbox_again(tmp_path: Path) -> None:
    database = tmp_path / OUTBOX_FILE
    record = sample_record()

    with RecordOutbox(database, OneFolder(_SHARED)) as outbox:
        outbox.append(record)
    with RecordOutbox(database, OneFolder(_SHARED)) as reopened:
        assert reopened.records_for(_SHARED) == [record]


@given(st.lists(records(), min_size=1, max_size=6, unique_by=lambda record: record.identifier))
def test_every_record_in_a_written_file_equals_its_append_and_its_fingerprint(
    drawn: list[Record],
) -> None:
    signer = signer_for_test()
    keyed = [record.model_copy(update={"key": signer.key}) for record in drawn]
    with tempfile.TemporaryDirectory() as folder:
        place = Path(folder)
        with RecordOutbox(place / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
            outbox.append(*keyed)
            waiting = outbox.records_for(_SHARED)
            outbox.write_file(_SHARED, waiting, _ORGANISATION, signer, place / "1.jsonl")
        _, *lines, last_line = _parts(place / "1.jsonl")

    assert waiting == keyed
    assert json.loads(last_line)["fingerprints"] == [
        hashlib.sha256(line).hexdigest() for line in lines
    ]
    assert lines == [encode_record(record) for record in keyed]


def test_every_acknowledged_append_survives_a_killed_writer(tmp_path: Path) -> None:
    database = tmp_path / OUTBOX_FILE
    key = FileKey.random()
    with subprocess.Popen(  # noqa: S603  # The arguments are this test's own paths.
        [sys.executable, str(_WRITER), str(database), _SHARED.folder],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as writer:
        assert writer.stdin is not None
        assert writer.stdout is not None
        writer.stdin.write(f"{key.secret.hex()}\n")
        writer.stdin.flush()
        acknowledged = [writer.stdout.readline().strip() for _ in range(_ACKNOWLEDGED)]
        writer.kill()

    with unlocked(tmp_path, key), RecordOutbox(database, OneFolder(_SHARED)) as outbox:
        kept = [str(record.identifier) for record in outbox.records_for(_SHARED)]
        with closing(open_file(database)) as reader:
            integrity = reader.execute("PRAGMA integrity_check").fetchone()

    assert "" not in acknowledged
    assert kept[: len(acknowledged)] == acknowledged
    assert integrity == ("ok",)


def test_a_withdrawal_takes_back_the_waiting_records_and_reports_the_sent_ones(
    tmp_path: Path,
) -> None:
    # Arrange: a synchronise sent the first two records of an act, and two still wait.
    made = [sample_record(number=number) for number in range(4)]
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(*made)
        outbox.remove(made[:2])
        # Act
        withdrawal = outbox.withdraw(made)
        # Assert: the sent ones are reported, and nothing of the act waits any more.
        assert withdrawal == services.Withdrawal(taken_back=tuple(made[2:]), sent=tuple(made[:2]))
        assert outbox.records_for(_SHARED) == []


@pytest.mark.parametrize("sent_count", [0, 3], ids=["none sent", "all sent"])
def test_a_withdrawal_at_either_end_reports_every_record_on_one_side(
    tmp_path: Path, sent_count: int
) -> None:
    made = [sample_record(number=number) for number in range(3)]
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(*made)
        outbox.remove(made[:sent_count])

        withdrawal = outbox.withdraw(made)

        assert withdrawal.sent == tuple(made[:sent_count])
        assert withdrawal.taken_back == tuple(made[sent_count:])


def test_a_withdrawal_leaves_the_records_of_other_acts_waiting(tmp_path: Path) -> None:
    mine, other = sample_record(number=1), sample_record(number=2)
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
        outbox.append(mine, other)

        withdrawal = outbox.withdraw([mine])
        again = outbox.withdraw([mine])

        assert withdrawal.taken_back == (mine,)
        # A second call finds the record gone, as a sent one would be, and takes back nothing.
        assert again == services.Withdrawal(taken_back=(), sent=(mine,))
        assert outbox.records_for(_SHARED) == [other]


@given(sent=st.lists(st.booleans(), min_size=1, max_size=8))
def test_a_withdrawal_splits_any_act_into_what_waited_and_what_left(sent: list[bool]) -> None:
    made = [sample_record(number=number) for number in range(len(sent))]
    with (
        tempfile.TemporaryDirectory() as folder,
        RecordOutbox(Path(folder) / OUTBOX_FILE, OneFolder(_SHARED)) as outbox,
    ):
        outbox.append(*made)
        outbox.remove([record for record, left in zip(made, sent, strict=True) if left])

        withdrawal = outbox.withdraw(made)
        # A record file written after the withdrawal carries none of the act's records.
        signer = signer_for_test()
        written = outbox.write_file(
            _SHARED, outbox.records_for(_SHARED), _ORGANISATION, signer, Path(folder) / "f"
        )

        assert list(withdrawal.sent) == [r for r, left in zip(made, sent, strict=True) if left]
        assert list(withdrawal.taken_back) == [
            r for r, left in zip(made, sent, strict=True) if not left
        ]
        assert written is None
