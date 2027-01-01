"""The one path that a card's file has in the local store and in the cloud store (D-227, TC-11).

The import chooses the path once and records it with the medium, such as
``CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG``. The local store and the media folder of the cloud store
both keep the file there, so the upload, the restore and the download of one file all meet at one
place. A card may come again with another file under a recorded name, and that file takes a path
of its own, so no copy replaces another medium's (MR9 in docs/design/media.md; D-1114). A backup
place keeps its own layout, where the medium's identifier names each file.
"""

from collections.abc import Callable, Collection, Iterator, Mapping
from pathlib import PurePath, PurePosixPath
from typing import Final

from pacha.media.card_files import CardFile
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.records import folder_label
from pacha.shared_kernel.values import Fingerprint

type MediumPaths = Callable[[MediaId], PurePosixPath | None]
"""Looks up the path of a medium's file in the cloud store; None for a medium that it lacks.

``recorded_paths`` holds the media of the cards alone, so the cloud store keeps the file of any
other medium under its identifier.
"""

type PathsAmong = Callable[[Collection[MediaId]], Mapping[MediaId, PurePosixPath]]
"""Looks up the paths of some media's files in the local store, and leaves out the others.

The core's thread asks about every photo that a person ever took, after each exchange, and must
answer the window within a second (QA-6). One lookup therefore serves many media at once.
``stored_paths`` gives the path of a card's file and that of a photo that an expert brought.
"""

_MARK_LENGTH: Final = 8
"""How many characters of a fingerprint name a file apart from another of the same name.

Two files of one name agree on eight characters once in four thousand million pairs, and the name
stays short enough for a person to read.
"""


def store_path(
    card_folder: str, file: CardFile, system_path: type[PurePath] = PurePath
) -> PurePosixPath:
    """Gives the first path that an import tries for a file's copy: one folder per card (TC-11).

    ``free_path`` then decides whether the copy may take it. A folder without a name would put its
    card's files beside another card's, so such a folder is refused.

    Args:
        card_folder: The card folder on this computer; its own name names the card.
        file: The file of the card folder.
        system_path: The pure path class of the system that names the card folder, such as
            PureWindowsPath; this computer's by default.

    Returns:
        The path, such as ``CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG``.

    Raises:
        ValueError: When the card folder has no name of its own, such as a drive root.
    """
    return PurePosixPath(folder_label(card_folder, system_path)) / file.file


def free_path(
    first: PurePosixPath, fingerprint: Fingerprint, is_taken: Callable[[PurePosixPath], bool]
) -> PurePosixPath:
    """Gives a new file's copy a path that no other medium holds, in the folder of its first path.

    A card can come again with another file under a recorded name, such as a photo that a faulty
    reader first cut short. A copy at the same path would replace the first medium's, which would
    then give another file's bytes (UC-14 V1.3, D-584). The new file therefore adds a part of its
    fingerprint to its name, and the whole fingerprint when that name is taken too.

    Args:
        first: The path that ``store_path`` gives the file.
        fingerprint: The file's fingerprint, which no recorded medium has.
        is_taken: Tells whether a recorded medium holds a path.

    Returns:
        The first path when it is free, else one such as ``CAM03_R4/DCIM/IMG_0042-9f3a61c0.JPG``.
    """
    return next(path for path in _paths_to_try(first, str(fingerprint)) if not is_taken(path))


def _paths_to_try(first: PurePosixPath, fingerprint: str) -> Iterator[PurePosixPath]:
    """Gives the paths that a new file's copy may take, the preferred one first."""
    yield first
    yield _marked(first, fingerprint[:_MARK_LENGTH])
    path = first
    # A card file could itself be named after this fingerprint, so the name grows until it is free.
    # The loop ends, since the media hold a finite number of paths.
    while True:
        path = _marked(path, fingerprint)
        yield path


def _marked(path: PurePosixPath, mark: str) -> PurePosixPath:
    """Adds a hyphen and a mark to a file's name, before the extension that names its format."""
    return path.with_name(f"{path.stem}-{mark}{path.suffix}")
