r"""Join a path that PACHA keeps in POSIX form to a folder that this computer's system names.

The local store keeps one folder per card (TC-11), and Media keeps each path inside a card
folder or the store in POSIX form, with «/» between its parts, such as
``CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG``, so every computer reads one path alike. Each computer
joins that path to a folder in its own system's form, such as ``C:\Users\greta\PACHA\store`` on
Windows or ``/Users/greta/Library/PACHA/store`` on macOS. Both functions keep the folder's pure
path class, so a test on Linux passes a PureWindowsPath and checks the join that Windows makes.
"""

from pathlib import PurePath, PurePosixPath


def joined[Folder: PurePath](folder: Folder, path: PurePosixPath | str) -> Folder:
    r"""Give the place of a path in POSIX form inside a folder of this computer.

    Args:
        folder: The folder in its system's form, such as a card folder or the local store.
        path: The path inside the folder, such as ``DCIM/100MEDIA/IMG_0042.JPG``.

    Returns:
        The place, of the folder's class, such as
        ``E:\Survey 2026\CAM03_R4\DCIM\100MEDIA\IMG_0042.JPG`` on Windows.
    """
    return folder.joinpath(*PurePosixPath(path).parts)


def inside[Folder: PurePath](folder: Folder, path: PurePosixPath | str) -> Folder:
    r"""Give the place of a path in POSIX form inside a folder, and refuse one that leaves it.

    A path that arrived in a record may stay inside the folder on one system and leave it on
    another. Windows reads «\» as a separator and «D:» as a drive, so the part
    ``..\..\notes.txt`` climbs out of the folder there and ``D:notes.txt`` names another drive,
    while Linux and macOS read each part as one name. The check therefore reads the place in the
    folder's own form.

    Args:
        folder: The folder in its system's form, such as the local store.
        path: The path inside the folder, such as ``CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG``.

    Returns:
        The place, of the folder's class.

    Raises:
        ValueError: When the path is absolute, or when the folder's system reads the place
            outside the folder or climbing out of it with «..».
    """
    posix = PurePosixPath(path)
    place = joined(folder, posix)
    depth = len(folder.parts)
    # The parts compare at once, while is_relative_to builds every parent of the place, and Media
    # checks each photo of a person's takes after every exchange, on the core's thread (QA-6).
    if posix.is_absolute() or place.parts[:depth] != folder.parts or ".." in place.parts[depth:]:
        message = f"{path} leaves the folder {folder}"
        raise ValueError(message)
    return place
