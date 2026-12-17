"""Copies of a record file that someone put into a folder with wider readers (UC-10 E22).

Olga's computer writes a file of the coordinators' folder or of the third folder, and someone
copies it into the shared folder or the third folder. Lena's computer, which reads every folder of
the organisation, then receives each copy and rejects it. The people are invented.
"""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.dtos import RecordFileRef, SharedFolder
from pacha.shared_kernel.enumerations import FolderKind, SynchronisationTrigger
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.room_ports import StoreNotices
from tests.support.exchange_world import SHARED, Computer, RoomWatchParts, World, world_in

COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="the founder")
THIRD: Final = SharedFolder(folder="third", shared_by="the founder")
KINDS: Final[Mapping[str, FolderKind]] = MappingProxyType(
    {
        "shared": FolderKind.SHARED_FOLDER,
        "third": FolderKind.THIRD_FOLDER,
        "coordinators": FolderKind.COORDINATORS_FOLDER,
    }
)
"""The kind of each folder of the test's organisation, by its text."""


@dataclass(frozen=True)
class MisplacedScene:
    """The cloud store with the copy, and the computer of the coordinator who finds it.

    Attributes:
        world: The cloud store and the computers.
        lena: The computer that reads every folder of the organisation.
        copy: The file that the copy's first line names.
        path: Where the copy lies in the shared folder.
    """

    world: World
    lena: Computer
    copy: RecordFileRef
    path: str


def copy_into_shared(world: World) -> tuple[RecordFileRef, str]:
    """Let Olga's computer write a file of the coordinators' folder, then copy it into the shared.

    Args:
        world: The cloud store and the computers.

    Returns:
        The file that the copy's first line names, and the copy's path.
    """
    copy, (path,) = copies_of(world, ("shared",))
    return copy, path


def copies_of(
    world: World,
    folders: Sequence[str],
    *,
    named: SharedFolder = COORDINATORS,
    number: int = 1,
) -> tuple[RecordFileRef, list[str]]:
    """Let Olga's computer write files of one folder, then copy the last of them into folders.

    A folder named twice holds two copies, the second under a subfolder of its own.

    Args:
        world: The cloud store, which may be rclone's, and the computers.
        folders: The folder of each copy, by its text.
        named: The folder of Olga's files, which each copy's first line names.
        number: How many files Olga's computer sends there; each copy is of the last one.

    Returns:
        The file that each copy's first line names, and each copy's path, in the order given.
    """
    olga = world.computer("olga", plan=FolderList((named,)))
    for sent in range(number):
        if sent:
            # A request sends again only a minute after the last send (D-583, D-589).
            world.advance()
        olga.append(1)
        olga.synchronise(SynchronisationTrigger.REQUEST)
    # The name of a file ends with its number in four digits (D-582).
    (original,) = [
        stored.path
        for stored in world.cloud.list_files(named.folder)
        if olga.key[:16] in stored.path and stored.path.endswith(f"-{number:04d}.jsonl")
    ]
    content = world.cloud.read_file(original)
    paths: list[str] = []
    for folder in folders:
        path = original.replace(f"{named.folder}/", f"{folder}/", 1)
        if path in paths:
            path = path.replace("/records/", f"/records/{len(paths)}-", 1)
        world.cloud.write_file(path, content)
        paths.append(path)
    world.advance()
    return RecordFileRef(computer_key=olga.key, folder=named.folder, number=number), paths


def lenas_computer(
    world: World,
    *,
    notices: StoreNotices | None = None,
    room: RoomWatchParts | None = None,
    reacts: bool = False,
) -> Computer:
    """Add the computer that reads every folder of the organisation and removes copies.

    Args:
        world: The cloud store and the computers.
        notices: Where her exchange tells her of the files that fail the arrival check.
        room: The room reading that her exchange watches; None sends every record.
        reacts: True to apply the membership records that arrive, such as a founding that makes
            her a coordinator; False leaves the roles to the test.

    Returns:
        The computer.
    """
    return world.computer(
        "lena",
        plan=FolderList((SHARED, THIRD, COORDINATORS)),
        kinds=KINDS,
        notices=notices,
        room=room,
        reacts=reacts,
    )


@contextmanager
def copy_found(folder: Path) -> Iterator[MisplacedScene]:
    """Open the store with the copy, which Lena's computer received before her role arrived.

    Without the coordinator role, her exchange rejects the copy and leaves it in place, so the
    caller decides when the removal runs.

    Args:
        folder: The folder of the test's own.

    Yields:
        The scene.
    """
    with world_in(folder) as world:
        copy, path = copy_into_shared(world)
        lena = lenas_computer(world)
        lena.synchronise(SynchronisationTrigger.REQUEST)
        yield MisplacedScene(world=world, lena=lena, copy=copy, path=path)
