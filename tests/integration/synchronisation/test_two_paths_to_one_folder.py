"""Computers that reach one shared folder at two paths exchange its files under one name.

Olga's computer mounts the office's drive at «Z:/» and Lena's at «Y:/», as two computers of one
network drive may (D-812). A record file's signed first line names its folder, so a name that held
one computer's path would make the other computer refuse the file (UC-10 E22, D-581). Each
exchange runs over real record files, SQLite and the Rust check, through the class that joins a
computer's own path to a folder's name. The people and the organisations are invented.
"""

import io
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import FolderKind, Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import decode_record
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import OTHER_FOLDER, FileState
from pacha.synchronisation.file_parts import first_line_of, record_lines_of
from pacha.synchronisation.records import (
    MISPLACED_COPY_REMOVAL,
    MisplacedCopyRemovalBody,
    read_body,
)
from tests.support.bundles import ReadingStore, coordinator, send_days
from tests.support.exchange_world import PERSON, Computer, World, world_in
from tests.support.misplaced_copy import COORDINATORS, copy_into_shared, lenas_computer
from tests.support.mounted_store import at_path
from tests.support.store_room import grant_role

REQUEST: Final = SynchronisationTrigger.REQUEST
OLGAS_PATH: Final = "Z:/PACHA · Ridge Trust"
LENAS_PATH: Final = "Y:/Proyectos/PACHA · Ridge Trust"


@contextmanager
def _two_paths(folder: Path) -> Iterator[tuple[World, ReadingStore]]:
    """Open a world whose computers reach one store at two paths.

    Greta's computer mounts the drive where Olga's does, and a stranger's where Lena's does.
    """
    store = ReadingStore()
    with world_in(folder, store) as world:
        for name, path in (
            ("olga", OLGAS_PATH),
            ("greta", OLGAS_PATH),
            ("lena", LENAS_PATH),
            ("stranger", LENAS_PATH),
        ):
            world.reached[name] = at_path(store, path)
        yield world, store


def _exchange(world: World, *computers: Computer) -> None:
    """Run one exchange on each computer in turn, five minutes apart."""
    for computer in computers:
        world.advance()
        computer.synchronise(REQUEST)


def _arrived(computer: Computer) -> set[uuid.UUID]:
    """Give the identifier of each record that counts on a computer."""
    return {arrival.record.identifier for arrival in computer.arrived()}


def _paths_told(store: ReadingStore) -> list[str]:
    """Name each file of the store whose name or text, or a packed text, holds a computer's path."""
    texts = {path: path.encode() + content for path, content in store.files.items()}
    for path in (path for path in store.files if path.endswith(".zip")):
        with zipfile.ZipFile(io.BytesIO(store.files[path])) as packed:
            for name in packed.namelist():
                texts[f"{path}: {name}"] = name.encode() + packed.read(name)
    return [path for path, text in texts.items() if b"Z:/" in text or b"Y:/" in text]


def test_a_file_that_one_computer_sends_counts_on_the_other(tmp_path: Path) -> None:
    with _two_paths(tmp_path) as (world, store):
        olga, lena = world.computer("olga"), world.computer("lena")
        (olgas,) = olga.append()
        (lenas,) = lena.append()

        _exchange(world, olga, lena, olga)

        assert _arrived(olga) == _arrived(lena) == {olgas.identifier, lenas.identifier}
        named = {first_line_of(content).folder for content in store.files.values()}
        assert named == {"shared"}


def test_a_coordinators_file_copied_into_shared_is_refused_removed_and_reported(
    tmp_path: Path,
) -> None:
    with _two_paths(tmp_path) as (world, store):
        copy, path = copy_into_shared(world)
        greta, lena = world.computer("greta"), lenas_computer(world)
        # A copy stays until the computer that finds it knows that its person coordinates (D-190).
        _exchange(world, greta, lena)
        found = [computer.store.file_at(path) for computer in (greta, lena)]
        left = path in store.files
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        _exchange(world, lena, greta)

        # Both computers kept the copy under one path, so the removal ends it on both (E22.1).
        assert [(file.state, file.reason) for file in found if file is not None] == [
            (FileState.REJECTED, OTHER_FOLDER)
        ] * 2
        assert left
        assert path not in store.files
        assert greta.store.file_at(path) is None
        sent = [
            decode_record(line)
            for content in store.files.values()
            for line in record_lines_of(content)
        ]
        (removal,) = [record for record in sent if record.type == MISPLACED_COPY_REMOVAL]
        assert read_body(MisplacedCopyRemovalBody, removal) == MisplacedCopyRemovalBody(
            computer_key=copy.computer_key,
            folder="coordinators",
            number=copy.number,
            found_in=FolderKind.SHARED_FOLDER,
        )
        assert _paths_told(store) == []


def test_a_file_of_another_organisation_is_refused_and_stays_in_place(tmp_path: Path) -> None:
    with _two_paths(tmp_path) as (world, store):
        other = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071aa"))
        plan = FolderList((COORDINATORS,))
        stranger = world.computer("stranger", organisation=other, plan=plan)
        stranger.append()
        _exchange(world, stranger)
        (written,) = store.files
        path = written.replace("coordinators/", "shared/", 1)
        content = store.files[path] = store.files.pop(written)
        lena = lenas_computer(world)
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        _exchange(world, lena)

        # Every organisation names its folders alike, so this file looks like a misplaced copy of
        # Lena's own coordinators' file, which her computer would remove. The organisation's
        # reason keeps the file where it lies (E22.1).
        file = lena.store.file_at(path)
        assert file is not None
        assert (file.state, file.reason) == (
            FileState.REJECTED,
            "the file's first line names another organisation",
        )
        # The store gained no file, so no record of a removal left Lena's computer.
        assert store.files == {path: content}
        assert lena.outbox.every_line() == []
        assert lena.arrived() == []


def test_a_bundle_that_one_computer_packs_opens_on_the_other(tmp_path: Path) -> None:
    with _two_paths(tmp_path) as (world, store):
        olga = coordinator(world, "olga")
        # Olga's exchange of the second Monday packs the first week, and that of the third Monday
        # packs the second week, which holds the record of the first bundle.
        weeks = send_days(world, olga, 14)
        _exchange(world, olga, olga)
        bundles = {path for path in store.files if "/bundles/" in path}
        store.reads.clear()
        lena = world.computer("lena", bundles=True)

        lena.synchronise(REQUEST)

        assert len(bundles) == 2
        assert bundles <= set(store.reads)
        assert not set(weeks) & set(store.reads)
        assert _arrived(lena) == _arrived(olga)
        assert _paths_told(store) == []


def test_a_file_that_one_computer_repairs_has_one_name_on_every_computer(tmp_path: Path) -> None:
    with _two_paths(tmp_path) as (world, store):
        olga, lena = world.computer("olga"), world.computer("lena")
        (record,) = olga.append()
        _exchange(world, olga, lena)
        (lost,) = store.files
        original = store.files.pop(lost)

        # Lena's computer holds the original, so it uploads the file again (UC-10 E14.2).
        greta = world.computer("greta")
        _exchange(world, lena, olga, greta, lena)

        (repaired,) = store.files
        assert repaired != lost
        assert store.files[repaired] == original
        states = {
            computer.name: file.state
            for computer in (olga, lena, greta)
            if (file := computer.store.file_at(repaired)) is not None
        }
        # Olga's and Lena's computers hold the file already, and Greta's receives it here.
        assert states == {
            "olga": FileState.REPEATED,
            "lena": FileState.REPEATED,
            "greta": FileState.ACCEPTED,
        }
        assert _arrived(greta) == {record.identifier}
