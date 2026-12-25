"""What the contract bindings of the repair acts share: the card's photos and how they break.

The card's first sequence holds IMG_0001 and IMG_0002, and its second holds IMG_0003 alone
(tests/support/restores.py). A photo fails to open when its copy in the fake store does not
decode and the cloud store holds none (UC-02 E1.1).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from pacha.media import records
from pacha.media.wait_rows import decodes
from pacha.shared_kernel.enumerations import FileState, MediaKind
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.restores import RestoreScene, restore_scene_in

FIRST = "IMG_0001.JPG"
"""A photo of the first sequence, which keeps opening."""

SECOND = "IMG_0002.JPG"
"""The other photo of the first sequence, which fails."""


def spoil(scene: RestoreScene, file_name: str) -> None:
    """Make a photo's copy on this computer fail to decode."""
    with scene.world.own.bound():
        found = records.media_named([scene.medium(file_name)])[0]
    scene.world.store.copies[PurePosixPath(found.store_path)] = b"not a photo"


def sequence_of(scene: RestoreScene, file_name: str) -> SequenceId:
    """Give the sequence that holds a photo."""
    with scene.world.own.bound():
        return SequenceId(uuid.UUID(scene.sequence_of(file_name).id))


def fails(scene: RestoreScene, file_name: str) -> bool:
    """Tell whether a photo is available and its copy on this computer does not decode."""
    with scene.world.own.bound():
        found = records.media_named([scene.medium(file_name)])[0]
    content = scene.world.store.copies.get(PurePosixPath(found.store_path), b"")
    return found.file_state is FileState.AVAILABLE and not decodes(content, MediaKind.STILL)


def is_gone(scene: RestoreScene, file_name: str) -> bool:
    """Tell whether a photo sits in the recycle bin or is erased."""
    return scene.row(file_name).file_state in {
        FileState.IN_THE_RECYCLE_BIN.value,
        FileState.ERASED.value,
    }


@contextmanager
def open_scene(folder: Path) -> Iterator[RestoreScene]:
    """Open the scene with its card imported, in a folder of its own."""
    with restore_scene_in(folder) as scene:
        yield scene


def names_gone_medium(scene: RestoreScene, file_name: str, act: str) -> bool:
    """Tell whether the last record names a gone photo under the keys of an act (Q3 of both acts).

    The other modules set the sequence aside and tell the coordinators from these keys alone
    (RP12 and RP14 in docs/design/media.md).

    Args:
        scene: The scene of the repair.
        file_name: The photo's name in the card.
        act: The command that must have written the record.

    Returns:
        True when the record keeps the photo's state and dates the act.
    """
    world = scene.world
    body = world.outbox.appended[-1].body
    return (body["id"], body["act"], body["media"], body["file_state"], body["since"]) == (
        str(scene.medium(file_name)),
        act,
        str(scene.medium(file_name)),
        scene.row(file_name).file_state,
        to_column(world.shell.clock.now()),
    )
