"""The core's own program, whose clock starts no exchange and whose upload a test can break.

``python -m tests.support.core_without_ticks`` runs PACHA's core as the window starts it, except
that its clock ticks once a day. The core's own clock ticks once a minute, and a tick exchanges
when five minutes have passed (D-583). On a busy machine, such an exchange could fall between two
steps of a test that takes the drive away, and it would meet the silence before the test's own act
does (UC-01 E6). After ``break_next_upload``, the next file goes up through rclone as half a file
and the connection is gone, so PACHA cannot tell whether the act counted (UC-01 E9).
"""

import datetime as dt
import os
import sys
from pathlib import Path
from typing import Final
from unittest.mock import patch

from pacha.local_api import __main__ as start
from pacha.synchronisation.adapters.rclone import RcloneStore
from pacha.synchronisation.ports import CloudStoreUnreachableError

_BREAK_MARK: Final = "break-next-upload"
"""The empty file in a core's data folder that tells the core to break its next upload."""

_write_file: Final = RcloneStore.write_file
"""The store's own write, which the replacement below still makes."""


def break_next_upload(data: Path) -> None:
    """Make the next upload of a running core stop halfway, as a connection that drops does.

    Args:
        data: The data folder of a core that runs this program.
    """
    (data / _BREAK_MARK).touch()


def _write_or_break(store: RcloneStore, path: str, content: bytes) -> None:
    mark = Path(os.environ[start.DATA_FOLDER_VARIABLE]) / _BREAK_MARK
    if not mark.exists():
        _write_file(store, path, content)
        return
    mark.unlink()
    _write_file(store, path, content[: len(content) // 2])
    message = "the connection stopped halfway through the file"
    raise CloudStoreUnreachableError(message)


def main() -> int:
    """Run the core until its standard input ends.

    Returns:
        The program's exit status, as the core's own entry gives it.
    """
    with (
        patch.object(start, "EXCHANGE_TICK", dt.timedelta(days=1)),
        patch.object(RcloneStore, "write_file", _write_or_break),
    ):
        return start.main()


if __name__ == "__main__":
    sys.exit(main())
