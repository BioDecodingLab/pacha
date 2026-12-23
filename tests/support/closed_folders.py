"""Folders that the system does not let a test's own account list, on each system.

A reader of folders must say that it could not list one, because its silence would read as an empty
folder. The tests of two readers use such a folder: a card's import (UC-14 E18) and the scan for
exact positions (QA-0, threat RF-4).
"""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

_EVERYONE: Final = "*S-1-1-0"
"""Windows' security identifier of every account, which icacls takes after a star."""


@contextmanager
def refusing_to_list(folder: Path) -> Iterator[None]:
    """Refuse to list a folder for the length of a with block, and then allow it again.

    Windows keeps no mode bits for a folder, so its case denies the right to list to everyone
    (D-1119).

    Args:
        folder: The folder, whose own path stays visible.
    """
    if sys.platform == "win32":
        _icacls(str(folder), "/deny", f"{_EVERYONE}:(RD)")
    else:
        folder.chmod(0)
    try:
        yield
    finally:
        if sys.platform == "win32":
            _icacls(str(folder), "/remove:d", _EVERYONE)
        else:
            folder.chmod(0o755)


def _icacls(*arguments: str) -> None:
    subprocess.run(  # noqa: S603  # Windows' own tool, with fixed arguments.
        ["icacls", *arguments],  # noqa: S607  # The tool sits in Windows' own folder.
        check=True,
        capture_output=True,
    )
