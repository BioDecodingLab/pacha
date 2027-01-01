"""«Papelera»: which changes of a file's state a coordinator may sign, and how the bin empties.

A coordinator takes a file out of use and may bring it back while it waits in «Papelera», for the
organisation's setting of days, 30 at the start (UC-10 V7; D-956, D-968). Once those days have
passed, PACHA erases the file. The erasure is a signed act, since every computer deletes its copy
because of it, so the first coordinator's computer that synchronises after that day signs it.
"""

import datetime as dt
from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType
from typing import Final

from pacha.media import file_changes
from pacha.media.ports import MediaPorts
from pacha.media.store_check import coordinator_here
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState, TaskKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import PersonId

_FROM_USE: Final = frozenset({FileState.IN_THE_RECYCLE_BIN, FileState.ERASED, FileState.RETAINED})

CHANGES: Final[Mapping[FileState, frozenset[FileState]]] = MappingProxyType(
    {
        FileState.AVAILABLE: _FROM_USE,
        FileState.UNVERIFIED: _FROM_USE,
        FileState.UNREADABLE: _FROM_USE,
        FileState.IN_THE_RECYCLE_BIN: frozenset({FileState.AVAILABLE, FileState.ERASED}),
    }
)
"""The states that a coordinator may give a file, by its present state (P3 of change_file_state).

A state without a row changes no more: a lost file has no copy left, an erased one is gone for
good, and nothing undoes the mark «retener» (GF2 in docs/design/media.md; D-1114). ``RetainedFiles``
moves a file that takes that mark into the coordinators' folder (D-956).
"""

type FileStateAct = Callable[[PersonId, MediaSelection, FileState, str | None], None]
"""The operation change_file_state, which signs the act."""


def reason_to_keep(
    present: Collection[FileState], target: FileState, reason: str | None
) -> str | None:
    """Refuse a change that the present states do not allow, or give the reason that it records.

    A reason tells an erasure with «Borrar el archivo» from the emptying of the bin, which has
    none, so the files that leave use need one and a restore takes none (P4 of change_file_state;
    GF4 in docs/design/media.md).

    Args:
        present: The present state of each file of the act.
        target: The state that the act gives them.
        reason: The reason given, if any; a blank text is no reason.

    Returns:
        The reason, or None when the act records none.

    Raises:
        ValueError: When a file's state does not allow the change, or when a reason is missing or
            not wanted.
    """
    refused = sorted({state.value for state in present if target not in CHANGES.get(state, ())})
    if refused:
        message = f"no file goes from {', '.join(refused)} to {target.value}"
        raise ValueError(message)
    given = None if reason is None or not reason.strip() else reason
    leaves_use = any(state is not FileState.IN_THE_RECYCLE_BIN for state in present)
    if leaves_use and given is None:
        message = f"a file that leaves use for {target.value} needs a reason"
        raise ValueError(message)
    if target is FileState.AVAILABLE and given is not None:
        message = "a restore from «Papelera» takes no reason"
        raise ValueError(message)
    return given


def has_waited(entered: dt.datetime, now: dt.datetime, days: int) -> bool:
    """Tell whether a file's days in «Papelera» have passed in full.

    The days count as periods of 24 hours, so a change to summer time moves no erasure. A file
    that entered on 4 November at 10:00 UTC stays restorable until 10:00 on 4 December.

    Args:
        entered: When the file entered the bin.
        now: The trusted time (D-371).
        days: How many days the bin holds a file, the organisation's setting (D-968).

    Returns:
        True from the end of the last day.
    """
    return now >= entered + dt.timedelta(days=days)


class RecycleBin:
    """Erases the files whose days in «Papelera» have passed, as a coordinator's signed act.

    The core runs it after each exchange that completed. Such an exchange brought the erasures
    that other coordinators' computers signed, so one computer erases each file (UC-10 V7.1).
    """

    def __init__(self, own: OwnRows, ports: MediaPorts, change: FileStateAct) -> None:
        """Keep Media's file, its ports and the operation that signs the erasure.

        Args:
            own: The module's own file.
            ports: Media's ports: the clock, the people, the setting and the list of work.
            change: The operation change_file_state.
        """
        self._own = own
        self._ports = ports
        self._change = change

    def erase_due(self) -> int:
        """Sign the erasure of each file whose days have passed, on a coordinator's computer.

        The act gives no reason, which tells a file that left with the emptied bin from one that
        a person erased (GF4). The files leave the store once the act arrived, and
        ``ErasedFiles`` lists that long part as the task of the emptying (UC-50 V1.1). An
        emptying that fails before then shows here as a failed task, so that none fails in
        silence (QA-9).

        Returns:
            How many files the act erased.
        """
        person = coordinator_here(self._ports)
        if person is None:
            return 0
        with self._own.bound():
            waiting = file_changes.in_the_bin()
        if not waiting:
            return 0
        now = self._ports.clock.now()
        days = self._ports.organisations.recycle_bin_days()
        due = frozenset(
            medium for medium, entered in waiting.items() if has_waited(entered, now, days)
        )
        if not due:
            return 0
        selection = MediaSelection(media=due, card=None, deployment=None)
        try:
            self._change(person, selection, FileState.ERASED, None)
        except Exception as failure:
            work = self._ports.work.start(TaskKind.RECYCLE_BIN_EMPTYING, person, len(due))
            work.fail(str(failure))
            raise
        return len(due)
