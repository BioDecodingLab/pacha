"""The one path that a card's file has in the local store and in the cloud store (D-227, TC-11).

The import records the path with the medium, such as ``CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG``. The
local store and the media folder of the cloud store both keep the file there, so the upload, the
restore and the download of one file all meet at one place. A backup place keeps its own layout,
where the medium's identifier names each file.
"""

from collections.abc import Callable, Collection, Mapping
from pathlib import PurePath, PurePosixPath

from pacha.media.card_files import CardFile
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.records import folder_label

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


def store_path(
    card_folder: str, file: CardFile, system_path: type[PurePath] = PurePath
) -> PurePosixPath:
    """Gives the path of a card file's copy inside the two stores: one folder per card (TC-11).

    The import records this path with the medium, so each store finds the medium's file again.
    A folder without a name would put its card's files beside another card's, where a second
    IMG_0001.JPG would replace the first, so such a folder is refused.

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
