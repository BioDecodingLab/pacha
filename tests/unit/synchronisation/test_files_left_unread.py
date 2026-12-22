"""A record file of a newer format stays unread until the update, then counts as any other file.

Iker's laptop runs version 1.0, and Olga's computer runs version 1.1, which writes format 2 of the
record file (UC-10 E6, D-592). Each test runs real exchanges over a fake cloud store and checks one
rule of a file left unread. Where Olga's computer runs version 1.0 too, the test raises the format
number of a file of format 1, as someone who can edit the shared folder may do (UC-10 E13). The
people are invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FolderKind,
    NoticeKind,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_findings import findings_in
from pacha.synchronisation.restricted_fields import ANSWER, OBSERVATION_FIELD
from tests.support.bundles import ReadingStore
from tests.support.exchange_world import (
    SHARED,
    Computer,
    HalfWritingStore,
    World,
    back_up,
    world_in,
)
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows, KindPlan
from tests.support.newer_format import (
    FORMAT_2,
    READERS_OF_1_1,
    after_the_update,
    first_lines_as_version_1_0_reads_them,
    writing_format_2,
)
from tests.support.store_changes import NetworkListing

REQUEST: Final = SynchronisationTrigger.REQUEST

_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-00000000000f"))
_FOLDER_KINDS: Final = (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER)

# A number that no version in these tests reads. Its two digits more change the file's size, which
# the repair compares (UC-10 E13).
_FAR_FORMAT: Final = 200

type Cut = Callable[[bytes], bytes]


class _EditedAtOnceStore(HalfWritingStore):
    """A fake store where someone edits a file between its upload and the author's next look.

    Attributes:
        number_next_write: The format number that the next file gets as soon as it is up; None
            for no edit.
    """

    def __init__(self) -> None:
        """Start with no edit."""
        super().__init__()
        self.number_next_write: int | None = None

    def write_file(self, path: str, content: bytes) -> None:
        """Write a file, and edit it at once when a test asked for that.

        Args:
            path: The file's path.
            content: The file's bytes.
        """
        super().write_file(path, content)
        if self.number_next_write is not None:
            self.files[path] = _with_a_newer_number(content, self.number_next_write)
            self.number_next_write = None


def _with_a_newer_number(content: bytes, number: int = _FAR_FORMAT) -> bytes:
    """Raise the format number that a file of format 1 names, as someone editing it would."""
    return content.replace(b'"format":1,', b'"format":%d,' % number, 1)


def _olga_sends_format_2(world: World, count: int = 2) -> str:
    """Let Olga's computer, which runs version 1.1, send one file; return the file's path."""
    olga = world.computers.get("olga") or world.computer("olga", readers=READERS_OF_1_1)
    before = set(world.store.files)
    olga.append(count)
    with writing_format_2():
        olga.synchronise(REQUEST)
    world.advance()
    (path,) = set(world.store.files) - before
    return path


def _restored_before_newer_files(world: World, count: int = 1) -> tuple[Computer, list[str]]:
    """Restore Iker's laptop to version 1.0, from a backup made before it sent files of format 2.

    Returns:
        The restored laptop, and the paths of the files that it does not remember, in the order of
        their series.
    """
    iker = world.computer("iker")
    iker.append(1)
    _exchange(world, iker)
    backup = back_up(iker, world.root / "iker-backup")
    updated = after_the_update(world, iker)
    before = set(world.store.files)
    for _ in range(count):
        updated.append(1)
        with writing_format_2():
            _exchange(world, updated)
    forgotten = sorted(set(world.store.files) - before)
    return world.computer("restored", signer=iker.signer, backup=backup), forgotten


def _exchange(world: World, computer: Computer) -> None:
    computer.synchronise(REQUEST)
    world.advance()


def _coordinator(world: World, name: str, fields: FieldRows) -> Computer:
    """Add a coordinator's computer, which files and copies answers by their field's readers."""
    return world.computer(
        name,
        reacts=True,
        plan=KindPlan(_FOLDER_KINDS),
        kinds={FOLDERS[kind].folder: kind for kind in _FOLDER_KINDS},
        moves=FieldMoves(fields),
    )


def _save(computer: Computer, record_type: str, **body: str | int) -> None:
    record = computer.record(record_type, field=str(_FIELD), **body)
    computer.outbox.append(record)
    computer.bus.hand_on_waiting([record])


def _change_readers(
    computer: Computer, fields: FieldRows, version: int, readers: FieldReaders
) -> None:
    fields.readers[_FIELD] = readers
    _save(computer, OBSERVATION_FIELD, version=version, readers=readers.value)


def _places(computer: Computer) -> list[ArrivalKey]:
    return [arrival.key for arrival in computer.arrived()]


def _received_files(computer: Computer) -> list[int]:
    rows = computer.own.connection.execute(
        "SELECT received_files FROM exchange_log ORDER BY started_at"
    ).fetchall()
    return [int(count) for (count,) in rows]


def test_a_newer_file_keeps_no_line_gets_no_verdict_and_is_read_once(tmp_path: Path) -> None:
    store = ReadingStore()
    with world_in(tmp_path, store) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        store.reads.clear()

        for _ in range(3):
            _exchange(world, iker)

        (left,) = iker.store.files_in(FileState.LEFT_UNREAD)
        # Version 1.0 cannot tell the folder that the file names, so its computer keeps none of
        # the file's lines (D-354), and the exchange's report counts no received file.
        assert (left.path, left.content, left.fingerprint) == (path, None, None)
        assert left.reason == (
            "a newer version of PACHA wrote the file in a format that this one cannot read"
        )
        assert _received_files(iker) == [0, 0, 0]
        assert store.reads.count(path) == 1
        assert not iker.arrived()
        assert not findings_in(iker.own, world.clock.now())


@pytest.mark.parametrize(
    "first_line",
    [
        pytest.param(b'{"format":0,', id="zero"),
        pytest.param(b'{"format":"2",', id="a number as text"),
        pytest.param(b"{", id="no format"),
    ],
)
def test_a_file_whose_format_does_not_read_is_rejected_and_named_to_the_coordinators(
    tmp_path: Path, first_line: bytes
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        world.store.files[path] = world.store.files[path].replace(b'{"format":2,', first_line, 1)

        _exchange(world, iker)

        (rejected,) = iker.store.files_in(FileState.REJECTED)
        (finding,) = findings_in(iker.own, world.clock.now())
        assert rejected.path == path
        assert finding.kind is NoticeKind.RECORD_FILE_REJECTED
        assert not iker.store.files_in(FileState.LEFT_UNREAD)


@pytest.mark.parametrize(
    "cut",
    [
        pytest.param(lambda whole: whole[: len(whole) // 2], id="inside a record"),
        pytest.param(lambda whole: whole[: whole.index(b"\n") + 1], id="after the first line"),
    ],
)
def test_a_newer_file_seen_half_sent_is_read_whole_after_the_update(
    tmp_path: Path, cut: Cut
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        whole = world.store.files[path]
        world.store.files[path] = cut(whole)
        _exchange(world, iker)
        world.store.files[path] = whole

        updated = after_the_update(world, iker)
        _exchange(world, updated)

        assert len(updated.arrived()) == 2
        assert not updated.store.files_in(FileState.LEFT_UNREAD)


def test_the_updated_version_reads_the_file_once_and_keeps_its_verdict(tmp_path: Path) -> None:
    store = ReadingStore()
    with world_in(tmp_path, store) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        _exchange(world, iker)
        updated = after_the_update(world, iker)
        store.reads.clear()

        for _ in range(3):
            _exchange(world, updated)

        assert store.reads.count(path) == 1
        assert [file.path for file in updated.store.files_in(FileState.ACCEPTED)] == [path]


def test_the_first_sight_of_a_file_left_unread_is_the_reading_after_the_update(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        _exchange(world, iker)
        updated = after_the_update(world, iker)
        read_at = world.advance(minutes=3 * 24 * 60)

        _exchange(world, updated)

        judged = updated.store.file_at(path)
        assert judged is not None
        # A coordinator's witness gives this date as the time at which her computer held the
        # file, and version 1.0 had read no more than its format number (D-908).
        assert judged.seen_at == read_at


def test_a_newer_file_sent_without_stamps_counts_once_the_next_file_carries_them(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        updated = after_the_update(world, world.computer("iker"))
        world.silence_notaries()
        first = _olga_sends_format_2(world, count=1)
        _exchange(world, updated)
        waiting = [file.path for file in updated.store.files_in(FileState.WAITING_FOR_STAMPS)]
        world.silence_notaries(silent=False)
        olga = world.computers["olga"]
        _exchange(world, olga)  # Obtains the stamps and queues them for her next file (D-597).
        _olga_sends_format_2(world, count=1)

        _exchange(world, updated)

        assert waiting == [first]
        assert not updated.store.files_in(FileState.WAITING_FOR_STAMPS)
        assert not updated.store.files_in(FileState.REJECTED)
        # Her two answers and the record that carries the stamps, in the order she holds.
        assert len(_places(updated)) == 3
        assert _places(updated) == _places(olga)


def test_a_newer_file_stays_accepted_when_the_file_before_it_arrives_late(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        updated = after_the_update(world, world.computer("iker"))
        first = _olga_sends_format_2(world, count=1)
        second = _olga_sends_format_2(world, count=1)
        late = world.store.files.pop(first)
        _exchange(world, updated)
        world.store.files[first] = late

        _exchange(world, updated)

        accepted = [file.path for file in updated.store.files_in(FileState.ACCEPTED)]
        assert accepted == [first, second]


def test_a_file_left_unread_is_read_again_once_its_original_comes_back(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker", changes=NetworkListing(world.store))
        olga = world.computer("olga")
        olga.append(2)
        _exchange(world, olga)
        ((path, original),) = world.store.files.items()
        world.store.files[path] = _with_a_newer_number(original)
        _exchange(world, iker)
        left = [file.path for file in iker.store.files_in(FileState.LEFT_UNREAD)]
        world.store.files[path] = original

        _exchange(world, iker)

        assert left == [path]
        assert _places(iker) == _places(olga)


def test_the_original_counts_when_it_comes_back_after_its_edited_copy_left_the_store(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker", changes=NetworkListing(world.store))
        olga = world.computer("olga")
        olga.append(2)
        _exchange(world, olga)
        ((path, original),) = world.store.files.items()
        world.store.files[path] = _with_a_newer_number(original)
        _exchange(world, iker)
        del world.store.files[path]
        _exchange(world, iker)
        world.store.files[path] = original

        _exchange(world, iker)

        # The listing names the path as added, not as changed, so the row must not outlive the copy.
        assert _places(iker) == _places(olga)


def test_a_copy_given_a_newer_number_shows_the_coordinators_a_gap_in_its_series(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        olga = world.computer("olga")
        for _ in range(3):
            olga.append(1)
            _exchange(world, olga)
        _, second, _ = sorted(world.store.files)
        world.store.files[second] = _with_a_newer_number(world.store.files[second])
        iker = world.computer("iker")

        _exchange(world, iker)

        (finding,) = findings_in(iker.own, world.clock.now())
        assert finding.kind is NoticeKind.RECORD_FILE_MISSING
        assert json.loads(finding.details)["number"] == 2


def test_an_author_goes_on_sending_after_a_new_file_of_hers_is_given_a_newer_number(
    tmp_path: Path,
) -> None:
    store = _EditedAtOnceStore()
    with world_in(tmp_path, store) as world:
        olga = world.computer("olga")
        olga.append(2)
        store.number_next_write = _FAR_FORMAT
        _exchange(world, olga)
        left = [file.path for file in olga.store.files_in(FileState.LEFT_UNREAD)]
        olga.append(1)

        _exchange(world, olga)

        # Her computer never sent the file as it lies, so it asks for no new key (UC-10 E12).
        assert left == [min(store.files)]
        assert olga.outbox.records_for(SHARED) == []
        assert len(store.files) == 2


def test_an_author_goes_on_sending_once_her_version_reads_the_number_given_to_her_file(
    tmp_path: Path,
) -> None:
    store = _EditedAtOnceStore()
    with world_in(tmp_path, store) as world:
        olga = world.computer("olga")
        olga.append(2)
        store.number_next_write = FORMAT_2
        _exchange(world, olga)
        updated = after_the_update(world, olga)
        updated.append(1)

        _exchange(world, updated)

        # Version 1.1 reads format 2 and finds the signature broken, so the file is an edited copy
        # and none that she forgot (UC-10 E12, E13).
        assert updated.outbox.records_for(SHARED) == []


def test_a_newer_file_renamed_to_carry_an_authors_key_never_stops_her(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        olgas = str(world.computers["olga"].key)[:16]
        renamed = path.replace(olgas, str(iker.key)[:16])
        world.store.files[renamed] = world.store.files.pop(path)
        iker.append(1)

        _exchange(world, iker)

        # A file's key comes from its first line and never from its name (UC-10 E21).
        assert iker.outbox.records_for(SHARED) == []


def test_a_restored_computer_asks_for_a_new_key_at_its_first_exchange_after_the_update(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        restored, forgotten = _restored_before_newer_files(world)
        with first_lines_as_version_1_0_reads_them():
            _exchange(world, restored)
        left = [file.path for file in restored.store.files_in(FileState.LEFT_UNREAD)]
        updated = after_the_update(world, restored)
        updated.append(1)
        sent = dict(world.store.files)

        with pytest.raises(KeyFilesNotRemembered):
            updated.synchronise(REQUEST)

        # A second file under the forgotten number would cost every other computer the genuine
        # files that follow the first one in the series (UC-10 E12.1, D-581).
        assert left == forgotten
        assert world.store.files == sent


def test_a_restored_computer_finds_a_forgotten_file_after_it_sent_one_in_place_of_another(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        restored, (deleted, _) = _restored_before_newer_files(world, count=2)
        # Someone deletes file 0002, and the restored laptop sends a file 0002 of its own.
        del world.store.files[deleted]
        restored.append(1)
        with first_lines_as_version_1_0_reads_them():
            _exchange(world, restored)
        updated = after_the_update(world, restored)
        updated.append(1)

        # The forgotten file 0003 names the deleted one as the file before it. The signature alone
        # tells that this computer's key signed it (UC-10 E12).
        with pytest.raises(KeyFilesNotRemembered):
            updated.synchronise(REQUEST)


def test_a_computer_reads_its_own_file_left_unread_no_more_until_the_update(
    tmp_path: Path,
) -> None:
    store = ReadingStore()
    with world_in(tmp_path, store) as world:
        restored, (forgotten,) = _restored_before_newer_files(world)
        with first_lines_as_version_1_0_reads_them():
            _exchange(world, restored)
            store.reads.clear()

            _exchange(world, restored)

        assert forgotten not in store.reads


def test_a_restored_computer_asks_for_a_new_key_when_it_reads_whose_newer_file_it_finds(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        restored, _ = _restored_before_newer_files(world)

        # Version 1.0 cannot check the signature, and the first line names the computer's key.
        with pytest.raises(KeyFilesNotRemembered):
            restored.synchronise(REQUEST)


def test_a_held_file_given_a_newer_format_number_is_rejected_and_its_author_goes_on(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        _exchange(world, iker)
        ((path, original),) = world.store.files.items()
        world.store.files[path] = _with_a_newer_number(original)
        _exchange(world, iker)
        iker.append(1)

        _exchange(world, iker)

        altered = iker.store.file_at(path)
        assert altered is not None
        assert altered.state is FileState.REJECTED
        # PACHA never rewrites a file for a new format, so the edit is no newer version's file
        # (D-592). The original goes up again, and Iker's computer asks for no new key (E12).
        assert [finding.kind for finding in findings_in(iker.own, world.clock.now())] == [
            NoticeKind.RECORD_FILE_REJECTED
        ]
        assert list(world.store.files.values()).count(original) == 1
        assert iker.outbox.records_for(SHARED) == []
        assert len(iker.arrived()) == 3


def test_a_restriction_left_unread_lets_no_lift_copy_an_answer_to_every_member(
    tmp_path: Path,
) -> None:
    fields = FieldRows()
    with world_in(tmp_path) as world:
        greta = _coordinator(world, "greta", fields)
        nadia = _coordinator(world, "nadia", fields)
        _change_readers(greta, fields, 2, FieldReaders.COORDINATORS_ONLY)
        _save(greta, ANSWER, value="Bebe")
        for computer in (greta, greta, nadia):
            _exchange(world, computer)
        _change_readers(nadia, fields, 3, FieldReaders.COORDINATORS_ONLY)
        with writing_format_2():
            _exchange(world, nadia)
        _change_readers(greta, fields, 3, FieldReaders.EVERY_MEMBER)

        for _ in range(3):
            _exchange(world, greta)

        # Nadia keeps the field restricted, in a file that Greta's version cannot read (QA-0).
        shared = FOLDERS[FolderKind.SHARED_FOLDER].folder
        copies = [
            path
            for path, content in world.store.files.items()
            if path.startswith(shared) and f'"type":"{ANSWER_COPY}"'.encode() in content
        ]
        assert len(greta.store.files_in(FileState.LEFT_UNREAD)) == 1
        assert copies == []


def test_a_newer_file_that_fails_its_check_is_rejected_after_the_update(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        path = _olga_sends_format_2(world)
        _exchange(world, iker)
        world.store.files[path] = world.store.files[path].replace(b'"n":0', b'"n":7', 1)

        updated = after_the_update(world, iker)
        _exchange(world, updated)

        (rejected,) = updated.store.files_in(FileState.REJECTED)
        assert rejected.path == path
        assert not updated.arrived()
