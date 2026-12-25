"""The record files that a computer lists for a backup, over Synchronisation's own SQLite files.

``RecordView.held_copies`` lists the files of one folder and ``HeldCopyReader`` gives the bytes of
one. The tests write rows as the exchange writes them, through ``ExchangeStore`` (UC-15 main.4,
D-972). The files that travel between computers are tested in
tests/integration/synchronisation/test_held_copies_exchange.py.
"""

import hashlib
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.media.ports import HeldCopyList
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.held_copies import (
    HeldCopy,
    HeldCopyBytes,
    HeldCopyDamagedError,
    HeldCopyGoneError,
)
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile, RecordView
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER, THIRD_FOLDER
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReceivedFile
from pacha.synchronisation.held_files import HELD_FILE, HeldCopyReader
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START
from tests.support.held_copies import FakeHeldCopies

_KEY: Final = ComputerKeyId("a" * 64)
_NAMES: Final = {
    FolderKind.SHARED_FOLDER: SHARED_FOLDER,
    FolderKind.COORDINATORS_FOLDER: COORDINATORS_FOLDER,
    FolderKind.THIRD_FOLDER: THIRD_FOLDER,
}
_SHARED: Final = FolderKind.SHARED_FOLDER
_WAITING: Final = (
    FileState.WAITING_FOR_STAMPS,
    FileState.WAITING_FOR_KEY,
    FileState.WAITING_FOR_ACT,
)
# No text in UTF-8 holds the byte 0xFF, so each statement changes the last byte of any file.
_DAMAGE_ACCEPTED: Final = (
    "UPDATE held.held_file SET content ="
    " CAST(substr(content, 1, length(content) - 1) || x'FF' AS BLOB)"
    " WHERE fingerprint = (SELECT fingerprint FROM received_file WHERE path = ?)"
)
_DAMAGE_WAITING: Final = (
    "UPDATE received_file SET content ="
    " CAST(substr(CAST(content AS BLOB), 1, length(CAST(content AS BLOB)) - 1) || x'FF' AS TEXT)"
    " WHERE path = ? AND content IS NOT NULL"
)


def _sha256(content: bytes) -> Fingerprint:
    return Fingerprint(hashlib.sha256(content).hexdigest())


def _name(number: int) -> str:
    return f"records/2030-01-07/120000-aaaaaaaaaaaaaaaa-{number:04d}.jsonl"


def _entry(number: int, content: bytes, kind: FolderKind = _SHARED) -> HeldCopy:
    """Give the entry that the list must hold for a file with these bytes."""
    return HeldCopy(folder=kind, name=_name(number), size=len(content), sha256=_sha256(content))


@dataclass(frozen=True)
class _Laptop:
    """A computer whose exchange judged the files that a test gives it.

    Attributes:
        own: The module's own file.
        view: The list of the files that the computer holds.
        reader: The reader of their bytes.
    """

    own: OwnFile
    view: RecordView
    reader: HeldCopyReader

    def take(
        self,
        number: int,
        content: bytes,
        state: FileState = FileState.ACCEPTED,
        kind: FolderKind = _SHARED,
    ) -> ReceivedFile:
        """Keep the file of this number in a state, in place of an earlier version of it."""
        folder = _NAMES[kind]
        # The file's own fingerprint outlives a blanking, so the bytes play no part in it. A file
        # that waits for its key has none, because no check read it yet.
        fingerprint = _sha256(f"{kind} {number}".encode())
        file = ReceivedFile(
            path=f"{folder}/{_name(number)}",
            key=_KEY,
            folder=folder,
            number=number,
            fingerprint=None if state is FileState.WAITING_FOR_KEY else fingerprint,
            state=state,
            reason=None,
            arrived_at=None,
            seen_at=START,
            content=content,
        )
        store = ExchangeStore(self.own)
        if state is FileState.ACCEPTED:
            store.settle(file, [], START)
            return file
        counted = store.accepted_with(fingerprint) is not None
        store.note_file(file)
        if counted:
            # The kept bytes leave once the row holds them, as ``ExchangeStore.move`` ends.
            store.held.forget(fingerprint)
        return file

    def note(self, file: ReceivedFile) -> None:
        """Write the row of a file as the exchange writes the row of one that does not count."""
        ExchangeStore(self.own).note_file(file)

    def damage(self, number: int, kind: FolderKind = _SHARED) -> None:
        """Change the last byte of a file on the disk; its length and its kept hash stay."""
        path = f"{_NAMES[kind]}/{_name(number)}"
        ExchangeStore(self.own).held.connection()
        with self.own.transaction() as connection:
            connection.execute(_DAMAGE_ACCEPTED, (path,))
            connection.execute(_DAMAGE_WAITING, (path,))


@contextmanager
def _laptop(folder: Path) -> Iterator[_Laptop]:
    own_file = OwnerFile.of(folder, Module.SYNCHRONISATION)
    held_file = OwnerFile(folder / HELD_FILE)
    with open_own_file(folder) as own:
        yield _Laptop(own, RecordView(own_file, held_file), HeldCopyReader(own_file, held_file))


def test_each_folder_lists_its_own_file_by_its_name_there(tmp_path: Path) -> None:
    contents = {kind: f"the file of the {kind}".encode() for kind in FolderKind}
    with _laptop(tmp_path) as laptop:
        for number, (kind, content) in enumerate(contents.items(), start=1):
            laptop.take(number, content, kind=kind)

        listed = {kind: laptop.view.held_copies(kind) for kind in FolderKind}

    assert listed == {
        kind: [_entry(number, content, kind)]
        for number, (kind, content) in enumerate(contents.items(), start=1)
    }


def test_a_new_computer_lists_no_file(tmp_path: Path) -> None:
    with _laptop(tmp_path) as laptop:
        listed = _listed(laptop.view)

    # The first exchange makes the file of kept bytes, so the list must not need it before.
    assert not (tmp_path / HELD_FILE).exists()
    assert listed == []


@pytest.mark.parametrize("state", _WAITING)
def test_a_file_that_waits_is_listed_and_read_like_an_accepted_one(
    tmp_path: Path, state: FileState
) -> None:
    # A backup may hold the last copy of such a file, because a repair uploads accepted files
    # alone (UC-15 main.2, D-972). The letter «ñ» takes two bytes, which the size must count.
    content = "Peña's answer, whose file still waits".encode()
    with _laptop(tmp_path) as laptop:
        laptop.take(1, content, state)

        listed = _listed(laptop.view)
        read = [laptop.reader.bytes_of(entry) for entry in listed]

    assert listed == [_entry(1, content)]
    assert read == [content]


def test_copies_that_wait_are_listed_once_for_each_version_of_their_bytes(tmp_path: Path) -> None:
    with _laptop(tmp_path) as laptop:
        # The later path comes first, since SQLite gives the rows in the order of their writing
        # when no statement orders them.
        for number, content in ((2, b"a file"), (1, b"a file"), (3, b"another version")):
            laptop.take(number, content, FileState.WAITING_FOR_KEY)

        listed = laptop.view.held_copies(_SHARED)

    assert listed == [_entry(1, b"a file"), _entry(3, b"another version")]


@pytest.mark.parametrize(
    ("state", "content"),
    [
        (FileState.WAITING_FOR_STAMPS, b"the file without its stamps"),
        (FileState.WAITING_FOR_KEY, b"the file that counts"),
        (FileState.WAITING_FOR_ACT, b"the file without a text"),
        (FileState.REJECTED, None),
        (FileState.REPEATED, None),
        (FileState.LEFT_UNREAD, None),
    ],
)
def test_a_copy_of_an_accepted_file_changes_no_entry(
    tmp_path: Path, state: FileState, content: bytes | None
) -> None:
    with _laptop(tmp_path) as laptop:
        file = laptop.take(2, b"the file that counts")
        # The copy's path comes first in the order of the paths. Only its bytes tell that a copy
        # whose key is unknown is the accepted file, because its row has no fingerprint.
        unnamed = state in {FileState.WAITING_FOR_KEY, FileState.LEFT_UNREAD}
        laptop.note(
            replace(
                file,
                path=f"{SHARED_FOLDER}/{_name(1)}",
                fingerprint=None if unnamed else file.fingerprint,
                state=state,
                content=content,
            )
        )

        listed = laptop.view.held_copies(_SHARED)

    assert listed == [_entry(2, b"the file that counts")]


@pytest.mark.parametrize(
    ("state", "content"),
    [
        # The row of a file whose act never came keeps its bytes (UC-10 V7.5, D-987).
        (FileState.REJECTED, b"a file edited by hand"),
        (FileState.WAITING_FOR_ACT, None),
    ],
)
def test_a_file_that_was_rejected_or_kept_no_bytes_has_no_entry(
    tmp_path: Path, state: FileState, content: bytes | None
) -> None:
    with _laptop(tmp_path) as laptop:
        file = laptop.take(1, b"a file", FileState.WAITING_FOR_ACT)
        laptop.note(replace(file, state=state, content=content))

        listed = laptop.view.held_copies(_SHARED)

    assert listed == []


def test_a_file_that_counts_from_two_paths_is_listed_once_by_the_first(tmp_path: Path) -> None:
    with _laptop(tmp_path) as laptop:
        file = laptop.take(2, b"a file whose copy a repair uploaded")
        # A repair accepts a whole copy before the altered one stops counting (UC-10 E13.1).
        copy = replace(file, path=f"{SHARED_FOLDER}/{_name(1)}", state=FileState.ACCEPTED)
        laptop.note(replace(copy, content=None))

        listed = laptop.view.held_copies(_SHARED)

    assert [entry.name for entry in listed] == [_name(1)]


@pytest.mark.parametrize("state", [FileState.ACCEPTED, FileState.WAITING_FOR_STAMPS])
def test_damaged_bytes_are_refused_apart_from_those_of_a_rewritten_file(
    tmp_path: Path, state: FileState
) -> None:
    with _laptop(tmp_path) as laptop:
        laptop.take(1, b"the bytes that every computer counts", state)
        (entry,) = laptop.view.held_copies(_SHARED)
        laptop.damage(1)

        with pytest.raises(HeldCopyDamagedError, match=entry.name):
            laptop.reader.bytes_of(entry)
        # A new list gives the same entry, so a caller that listed again would never end.
        listed_again = laptop.view.held_copies(_SHARED)
        laptop.take(1, b"the bytes after an act took a text", state)

        # The entry of a rewritten file is gone, and there a new list helps (UC-15 V7.1).
        with pytest.raises(HeldCopyGoneError, match=entry.name):
            laptop.reader.bytes_of(entry)

    assert listed_again == [entry]


def test_a_file_that_left_before_any_was_accepted_is_gone(tmp_path: Path) -> None:
    with _laptop(tmp_path) as laptop:
        file = laptop.take(1, b"a file of an unknown key", FileState.WAITING_FOR_KEY)
        (entry,) = laptop.view.held_copies(_SHARED)
        laptop.note(replace(file, state=FileState.REJECTED, content=None))

        with pytest.raises(HeldCopyGoneError, match=entry.name):
            laptop.reader.bytes_of(entry)


@pytest.mark.parametrize(
    "wrong", [{"name": ""}, {"size": -1}, {"sha256": Fingerprint("no hash at all")}]
)
def test_an_entry_refuses_a_part_that_no_file_has(wrong: dict[str, object]) -> None:
    parts = _entry(1, b"a file").model_dump()

    with pytest.raises(ValidationError, match=next(iter(wrong))):
        HeldCopy.model_validate(parts | wrong)


type _Version = tuple[int, bytes, FileState, FolderKind]
_VERSIONS: Final = st.lists(
    st.integers(min_value=1, max_value=12).flatmap(
        lambda number: st.tuples(
            st.just(number),
            # Two files never hold the same bytes, since the first line gives a file's number.
            st.text().map(lambda text: f"{number} {text}".encode()),
            st.sampled_from([FileState.ACCEPTED, *_WAITING]),
            st.sampled_from(FolderKind),
        )
    )
)
"""Files that the exchange judges in turn; a repeated number brings a new version of its file."""


@given(versions=_VERSIONS)
def test_each_entry_gives_the_hash_and_the_size_of_the_bytes_that_the_reader_returns(
    versions: list[_Version],
) -> None:
    last: dict[tuple[FolderKind, str], bytes] = {}
    with tempfile.TemporaryDirectory() as folder, _laptop(Path(folder)) as laptop:
        for number, content, state, kind in versions:
            laptop.take(number, content, state, kind)
            last[kind, _name(number)] = content

        listed = _listed(laptop.view)
        read = {(entry.folder, entry.name): laptop.reader.bytes_of(entry) for entry in listed}

    assert read == last
    assert [(entry.sha256, entry.size) for entry in listed] == [
        (_sha256(content), len(content)) for content in read.values()
    ]
    assert [entry.name for entry in listed] == [
        name for kind in FolderKind for name in sorted(name for held, name in last if held is kind)
    ]


@given(rounds=st.lists(_VERSIONS, max_size=3), data=st.data())
def test_the_fake_of_the_two_ports_answers_as_the_computers_own_files_do(
    rounds: list[list[_Version]], data: st.DataObject
) -> None:
    fake = FakeHeldCopies()
    with tempfile.TemporaryDirectory() as folder, _laptop(Path(folder)) as laptop:
        entries: list[HeldCopy] = []
        files: set[tuple[int, FolderKind]] = set()
        for versions in rounds:
            # A new version takes the place of an earlier one, whether the disk damaged it or not.
            for number, content, state, kind in versions:
                laptop.take(number, content, state, kind)
                fake.put(kind, _name(number), content)
                files.add((number, kind))
            entries += _listed(laptop.view)
            for number, kind in sorted(files):
                if data.draw(st.booleans()):
                    laptop.damage(number, kind)
                    fake.damage(kind, _name(number))

            assert _listed(fake) == _listed(laptop.view)
            assert [_answer(fake, entry) for entry in entries] == [
                _answer(laptop.reader, entry) for entry in entries
            ]


def _listed(files: HeldCopyList) -> list[HeldCopy]:
    return [entry for kind in FolderKind for entry in files.held_copies(kind)]


def _answer(files: HeldCopyBytes, entry: HeldCopy) -> bytes | type[Exception]:
    """Give the bytes of an entry, or the kind of error that the port raises for it."""
    try:
        return files.bytes_of(entry)
    except (HeldCopyGoneError, HeldCopyDamagedError) as error:
        return type(error)
