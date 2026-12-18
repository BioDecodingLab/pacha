"""The rules of the acts that set damaged media aside or let a transfer start again.

Nobody answers from damaged media (D-301). A member who cannot open a medium sends its sequence
or its animal to repair, and the coordinator restores the file or decides what happens to it
(UC-02 E1, UC-16 E1, UC-48 E7). A medium in «Papelera» or erased is gone for good, so no repair
brings it back, and a sequence whose every medium is gone leaves the batch (UC-02 E14, D-302,
D-956). The rules here are pure: the service reads the files and the rows and asks them.
"""

from collections.abc import Callable
from typing import Final

from pacha.shared_kernel.enumerations import FileState, TaskKind, TaskState

GONE: Final = frozenset({FileState.IN_THE_RECYCLE_BIN, FileState.ERASED})
"""The states of a medium whose file no restore from a backup brings back (D-956, D-968)."""

PHOTO_TRANSFERS: Final = frozenset({TaskKind.UPLOAD, TaskKind.DOWNLOAD})
"""The kinds of task that move photos, and that a person may start again once cancelled (UC-50)."""


def fails_to_open(state: FileState, opens: Callable[[], bool]) -> bool:
    """Tell whether a medium still fails to open after PACHA fetched its file again.

    Only an available medium can fail: an unverified or unreadable one waits for a restore, and
    one in «Papelera» or erased shows a mark in place of its file, which PACHA neither reads nor
    fetches again (UC-02 E1.1, E14.1; UC-16 E10.1; D-301, D-956). The rule therefore calls
    ``opens`` for an available medium only, since a call reads the file or fetches it.

    Args:
        state: The state of the medium's file.
        opens: Tells whether a reader decodes the file that PACHA reads or fetches again.

    Returns:
        True when the medium is available and its file does not open.
    """
    return state is FileState.AVAILABLE and not opens()


def is_gone(state: FileState) -> bool:
    """Tell whether a medium sits in «Papelera» or is erased (UC-02 E14, UC-16 E10).

    Args:
        state: The state of the medium's file.

    Returns:
        True when no restore brings the file back.
    """
    return state in GONE


def is_cancelled_photo_transfer(kind: TaskKind, state: TaskState) -> bool:
    """Tell whether a task of the list is a photo transfer that a person cancelled (UC-50 V5.1).

    A failed or interrupted transfer starts again through a retry, which has its own use case
    (UC-50 V2), so only a cancelled one is restarted here.

    Args:
        kind: What the task does.
        state: Where the task stands.

    Returns:
        True when the task moves photos and stands cancelled.
    """
    return kind in PHOTO_TRANSFERS and state is TaskState.CANCELLED
