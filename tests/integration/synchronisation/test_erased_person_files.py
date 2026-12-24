"""Integration tests for the removal of a person's files once the notes of their erasure arrived.

Greta coordinates, and Nadia annotates (the people are invented). The person files lie in a fake
store beside the record files (UC-36 E7, D-884, D-770).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FolderKind, Role, SynchronisationScope
from pacha.shared_kernel.enumerations import SynchronisationTrigger as Trigger
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    StoredFile,
)
from pacha.synchronisation.records import PERSON_FILE_ERASURE
from tests.support.exchange_world import SHARED, Computer, HalfWritingStore, World, world_in
from tests.support.membership import found, grant, person_of, put, sign_up

_COORDINATORS: Final = "coordinators"
_KINDS: Final = {
    SHARED.folder: FolderKind.SHARED_FOLDER,
    _COORDINATORS: FolderKind.COORDINATORS_FOLDER,
}
_NADIA: Final = person_of("nadia")


@dataclass(frozen=True)
class _People:
    """The two computers, their world and the store that holds the person files."""

    world: World
    store: HalfWritingStore
    greta: Computer
    nadia: Computer

    def files(self) -> set[str]:
        """Give the paths of the person files that the store holds."""
        return {path for path in self.store.files if "/people/" in path}


def _path(folder: str, person: PersonId) -> str:
    return f"{folder}/people/{person}.json"


def _run(computer: Computer) -> None:
    computer.service.synchronise(
        computer.author, Trigger.REQUEST, SynchronisationScope.RECORDS_ONLY
    )


def _erase(world: World, writer: Computer, folder: FolderKind, person: PersonId = _NADIA) -> None:
    # The first exchange sends the note, and the second finds that it arrived and counts.
    put(writer, PERSON_FILE_ERASURE, {"person": str(person), "folder": folder.value})
    _run(writer)
    world.advance()
    _run(writer)


@pytest.fixture
def people(tmp_path: Path) -> Iterator[_People]:
    store = HalfWritingStore()
    with world_in(tmp_path / "world", store) as world:
        world.acts = MembershipCheck()
        greta = world.computer("greta", author=person_of("greta"), reacts=True, kinds=_KINDS)
        nadia = world.computer("nadia", author=_NADIA, reacts=True, kinds=_KINDS)
        found(greta)
        grant(greta, greta.author, Role.COORDINATOR, world.clock.now())
        sign_up(nadia)
        grant(greta, _NADIA, Role.ANNOTATOR, world.clock.now())
        for computer in (greta, nadia, greta):
            _run(computer)
        for folder in _KINDS:
            for person in (greta.author, _NADIA):
                store.files[_path(folder, person)] = b"{}"
        yield _People(world, store, greta, nadia)


def test_each_note_takes_her_file_of_its_folder_and_nothing_else(people: _People) -> None:
    everything = people.files()

    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
    after_the_first = people.files()
    _erase(people.world, people.greta, FolderKind.COORDINATORS_FOLDER)

    assert after_the_first == everything - {_path(SHARED.folder, _NADIA)}
    assert people.files() == {_path(folder, people.greta.author) for folder in _KINDS}


def test_a_note_that_does_not_count_takes_no_file(people: _People) -> None:
    everything = people.files()

    # Nadia is no coordinator, so every computer refuses her note at its arrival (D-370).
    _erase(people.world, people.nadia, FolderKind.SHARED_FOLDER)
    _run(people.greta)

    assert people.files() == everything


def _refuse(_path: str) -> None:
    message = "the store did not answer"
    raise CloudStoreError(message)


def test_a_store_that_refuses_the_removal_keeps_the_note_for_the_next_exchange(
    people: _People, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _path(SHARED.folder, _NADIA)
    with monkeypatch.context() as refusing:
        refusing.setattr(people.store, "remove_file", _refuse)
        _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
        kept = path in people.files()
    # Nadia is no coordinator, so her computer never removes the file (D-770).
    _run(people.nadia)
    after_nadias_exchange = path in people.files()

    _run(people.greta)

    assert kept
    assert after_nadias_exchange
    assert path not in people.files()


def test_a_file_that_another_computer_removed_first_asks_for_no_removal(
    people: _People, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    del people.store.files[_path(SHARED.folder, _NADIA)]
    monkeypatch.setattr(people.store, "remove_file", asked.append)

    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)

    assert not asked


def test_a_file_that_the_store_refuses_to_delete_holds_no_other_file_back(
    people: _People, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The store lists the files by path, so the refused file comes before the one that leaves.
    first, last = sorted((_NADIA, person_of("hugo")), key=str)
    refused, removed = _path(SHARED.folder, first), _path(SHARED.folder, last)
    for path in (refused, removed):
        people.store.files[path] = b"{}"
    remove = people.store.remove_file

    def remove_unless_refused(path: str) -> None:
        if path == refused:
            _refuse(path)
        remove(path)

    monkeypatch.setattr(people.store, "remove_file", remove_unless_refused)

    for person in (first, last):
        _erase(people.world, people.greta, FolderKind.SHARED_FOLDER, person)
    _erase(people.world, people.greta, FolderKind.COORDINATORS_FOLDER)

    assert refused in people.files()
    assert removed not in people.files()
    assert _path(_COORDINATORS, _NADIA) not in people.files()


def test_a_folder_that_the_store_does_not_list_holds_no_other_folder_back(
    people: _People, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = people.store.list_files

    def list_unless_silent(folder: str) -> list[StoredFile]:
        if folder == f"{SHARED.folder}/people":
            _refuse(folder)
        return listed(folder)

    monkeypatch.setattr(people.store, "list_files", list_unless_silent)

    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
    _erase(people.world, people.greta, FolderKind.COORDINATORS_FOLDER)

    assert _path(SHARED.folder, _NADIA) in people.files()
    assert _path(_COORDINATORS, _NADIA) not in people.files()


def test_an_erased_file_that_someone_puts_back_leaves_again(people: _People) -> None:
    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
    path = _path(SHARED.folder, _NADIA)
    erased = path not in people.files()
    people.store.files[path] = b"{}"

    _run(people.greta)

    assert erased
    assert path not in people.files()


@pytest.mark.parametrize(
    "failure", [CloudStoreRefusedError, CloudStoreError], ids=["refused", "stopped"]
)
def test_an_erased_file_leaves_although_no_write_reaches_the_store(
    people: _People, failure: type[CloudStoreError]
) -> None:
    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
    path = _path(SHARED.folder, _NADIA)
    people.store.files[path] = b"{}"
    [answer] = people.greta.append(1)
    people.world.advance()
    people.store.refuse = lambda: failure("the store takes no write")

    # The answer's file fails first, so the exchange ended early when the removal starts.
    _run(people.greta)

    assert answer in people.greta.waiting()
    assert path not in people.files()


def test_an_exchange_that_cannot_reach_the_store_asks_for_no_folder_of_people(
    people: _People, monkeypatch: pytest.MonkeyPatch
) -> None:
    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)
    asked: list[str] = []

    def lose_the_connection(folder: str) -> list[StoredFile]:
        asked.append(folder)
        message = "the computer has no connection"
        raise CloudStoreUnreachableError(message)

    monkeypatch.setattr(people.store, "list_files", lose_the_connection)

    _run(people.greta)

    # rclone may try each listing for minutes, and the window waits meanwhile (D-379).
    assert asked
    assert not [folder for folder in asked if folder.endswith("/people")]


def test_a_note_that_does_not_read_stops_no_other_erasure_and_is_named_in_the_log(
    people: _People, caplog: pytest.LogCaptureFixture
) -> None:
    unread = put(people.greta, PERSON_FILE_ERASURE, {"person": "nobody"})

    _erase(people.world, people.greta, FolderKind.SHARED_FOLDER)

    assert _path(SHARED.folder, _NADIA) not in people.files()
    assert f"the note {unread.identifier} of an erasure does not read" in caplog.text
