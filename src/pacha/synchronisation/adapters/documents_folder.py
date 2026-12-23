"""The adapter that puts a new file into the person's Documents folder (D-929).

Each system keeps that folder in another place, and the person may move it: Windows often puts it
inside OneDrive, and Linux names it in the person's language, such as «Documentos». The library
platformdirs reads each system's own setting.
"""

from collections.abc import Callable
from pathlib import Path

import platformdirs

from pacha.shared_kernel.record_files import PARTIAL_SUFFIX, save_whole
from pacha.synchronisation.ports import DocumentsFolder


class OsDocumentsFolder(DocumentsFolder):
    """Writes into the Documents folder that the operating system names."""

    def __init__(self, folder: Callable[[], Path] = platformdirs.user_documents_path) -> None:
        """Keep the reader of the folder's place, which each new file asks again.

        Args:
            folder: Gives the folder; a test passes one of its own.
        """
        self._folder = folder

    def keep_new(self, name: str, content: bytes) -> Path:
        """Put a file into the folder whole, under a name that no file there has.

        Args:
            name: The file's name, with its suffix.
            content: The whole file.

        Returns:
            Where the file is.

        Raises:
            OSError: When the system refuses the folder or the file; no part of the file stays.
        """
        folder = self._folder()
        folder.mkdir(parents=True, exist_ok=True)
        path = _claimed(folder, name)
        try:
            save_whole(path, content)
        except OSError:
            path.with_name(path.name + PARTIAL_SUFFIX).unlink(missing_ok=True)
            path.unlink(missing_ok=True)
            raise
        return path


def _claimed(folder: Path, name: str) -> Path:
    """Take the first free name in the folder by creating an empty file under it.

    The names after the first are «name (2)», «name (3)» and so on, as file managers number
    copies. The system creates the file only when none has the name, so a file that another
    program puts there at the same moment is never replaced.
    """
    path = first = folder / name
    number = 1
    while True:
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            number += 1
            path = first.with_name(f"{first.stem} ({number}){first.suffix}")
        else:
            return path
