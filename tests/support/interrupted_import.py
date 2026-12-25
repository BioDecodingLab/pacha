"""Leave a card import under way in a journey's core, as a power cut leaves it (UC-50 V3.1).

No journey can cut a core at a chosen photo, so the journey lists the task itself while the core
is stopped. The next core then finds work of an earlier launch, which it recovers (D-577).

The journey runs ``python -m tests.support.interrupted_import <data folder> <person>``.
"""

import datetime as dt
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pacha.desktop_shell.tables import open_own_file
from pacha.desktop_shell.work import ShellWork
from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.identifiers import PersonId
from tests.support.clock import FakeClock
from tests.support.core_lock import core_files_unlocked

_PHOTOS: Final = 400
_COPIED: Final = 211
_USAGE_ERROR: Final = 2
_ARGUMENTS: Final = 3


def leave_an_import_under_way(data_folder: Path, person: PersonId) -> None:
    """List a card import of a person as running, with part of its photos copied.

    Args:
        data_folder: The data folder of the stopped core.
        person: The person whose import it is.
    """
    with open_own_file(data_folder) as own:
        work = ShellWork(own, FakeClock(dt.datetime.now(dt.UTC)))
        work.start(TaskKind.IMPORT, person, _PHOTOS).advance(_COPIED)


def main(arguments: Sequence[str]) -> int:
    """List the import that the arguments describe.

    Args:
        arguments: The program's name, the core's data folder and the person's identifier.

    Returns:
        0, or 2 when the call does not give both.
    """
    if len(arguments) != _ARGUMENTS:
        sys.stderr.write("usage: python -m tests.support.interrupted_import <folder> <person>\n")
        return _USAGE_ERROR
    data_folder = Path(arguments[1])
    with core_files_unlocked(data_folder):
        leave_an_import_under_way(data_folder, PersonId(uuid.UUID(arguments[2])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
