"""How the records of a medium decide the state of its file, by one rule for every module.

A file changes state by a coordinator's act, by a member's repair or by an import, and each one
writes a ``CardMedium`` record. Many such records only copy the state that their writer last saw,
since a move or a clock correction writes the whole medium again. The records reach the computers
in any order, so a module that let the last one win would bring an erased file back.

Media reads the rule for the rows that it shows, and Annotation for the sequences that it sets
aside. Neither imports the other (C14 of D-1066), so the rule stands here: ``change_in`` reads one
record, and ``FileStanding`` walks the changes. The rule is pure: each module keeps the changes in
its own file and walks them in time order (D-1057, D-371).
"""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.records import Record, places_medium

GONE: Final = frozenset({FileState.IN_THE_RECYCLE_BIN, FileState.ERASED})
"""The states of a file that a coordinator took out of use (D-956, D-968)."""


class NamedAct(Enum):
    """The acts that name themselves in the record of a medium, under the key «act».

    The two repairs come from any member, and the other two from a coordinator: her decision on
    the sequence of a file that is gone, and her restore of a file from «Papelera». Only the
    restore brings such a file back, so its record must not look like any other. The same command
    names no act when it sends a file to «Papelera» or erases it, because Synchronisation knows an
    erasure by the missing name (D-891). A record that names none of these acts only gives the
    file its state.
    """

    SEQUENCE_TO_REPAIR = "send_sequence_to_repair"
    ANIMAL_TO_REPAIR = "send_track_to_repair"
    DECIDED_AS_LOST = "mark_medium_lost"
    RESTORED_FROM_BIN = "change_file_state"


REPAIRS: Final = frozenset({NamedAct.SEQUENCE_TO_REPAIR, NamedAct.ANIMAL_TO_REPAIR})
"""The acts that set a sequence or an animal aside until the coordinator acts on the file."""


@dataclass(frozen=True, slots=True)
class FileChange:
    """What one record says about the state of a medium's file.

    Attributes:
        state: The state that the record gives.
        reason: The reason that the record gives, or None.
        since: When the file took that state. The record of an import gives None, unless the card
            gave the file damaged, and every copy of the record repeats what it gives.
        at: The time that places the change among the others: that of the named act, or else
            ``since``, or else that of the record (D-371).
        act: The act that names itself in the record, or None.
        is_import: Whether the record is the recording of a file that an import brought.
    """

    state: FileState
    reason: str | None
    since: dt.datetime | None
    at: dt.datetime
    act: NamedAct | None = None
    is_import: bool = False


def change_in(record: Record) -> FileChange | None:
    """Read what a medium's record changes of its file, or None when it only repeats a state.

    A move or a clock correction writes the medium again with the state that its writer last saw.
    When that state carries no time, it is the state of an import, and the record tells nothing
    new of the file. The writer may have missed a repair or a second import that another computer
    signed, and dating the copy by its own record would undo that act. The recording of an import
    may carry no time either, yet it brings a file, so the record's time dates it (UC-14 V1).

    Args:
        record: A CardMedium record, whose body the caller has checked.

    Returns:
        The change with the time that places it, or None.

    Raises:
        ValueError: When a time of the body is no ISO text or its act is unknown.
    """
    body = record.body
    state, since = FileState(str(body["file_state"])), _instant(body, "file_state_since")
    act = None if body.get("act") is None else NamedAct(body["act"])
    # An act on the first photo of a sequence names no other record and keeps the sequence that the
    # photo opened, as a recording does. The time tells the two apart: an import gives none, or its
    # own for a damaged photo.
    damaged_since = _instant(body, "imported_at") if state is FileState.UNREADABLE else None
    is_import = act is None and since in {None, damaged_since} and not places_medium(record)
    if since is None and act is None and not is_import:
        return None
    # A repair dates itself, while the state that it copies keeps its own time (RP14).
    at = _instant(body, "since") if act is not None else since
    reason = body.get("file_state_reason")
    return FileChange(
        state=state,
        reason=None if reason is None else str(reason),
        since=since,
        at=at or record.time,
        act=act,
        is_import=is_import,
    )


def _instant(body: Mapping[str, JsonValue], key: str) -> dt.datetime | None:
    text = body.get(key)
    return None if text is None else dt.datetime.fromisoformat(str(text))


@dataclass(frozen=True, slots=True)
class FileStanding:
    """The state of a medium's file after a walk over its changes in time order.

    The walk starts from an available file and calls ``after`` once for each change.

    Attributes:
        state: The file's state now.
        reason: The reason of the change that gave the state.
        since: When the file took the state.
        changed_at: The time of the change that gave the state, or None before the first one.
        before_bin: The state that a restore gives back while the file is in «Papelera».
        left_out: Whether a coordinator had the sequence answered without the file while it was in
            «Papelera» or erased (UC-16 E10.2, UC-48 E8.3; D-302).
    """

    state: FileState = FileState.AVAILABLE
    reason: str | None = None
    since: dt.datetime | None = None
    changed_at: dt.datetime | None = None
    before_bin: FileState = FileState.AVAILABLE
    left_out: bool = False

    @property
    def is_gone(self) -> bool:
        """Whether the file is in «Papelera» or erased, so nobody answers from it."""
        return self.state in GONE

    def after(self, change: FileChange) -> "FileStanding":
        """Give the standing that follows one more change.

        The following rules hold, so every computer ends with the same standing:

        - An erasure is final, whatever another computer signed before it learned of it (D-956).
        - A change that is older than the one that gave the state changes nothing, so a copy of an
          earlier state never undoes a later act.
        - Only a coordinator's restore, which names itself, takes a file out of «Papelera» (D-968).
          An import, a restore from the backup or a move may come from a computer that had not
          received her act, so the state that it gives leaves the file there.
        - A lost mark on a file that is gone leaves the file's state too, and only its decision
          applies: the sequence is answered without the file (D-302).
        - A repair or a decision on a sequence never sends the file to «Papelera», erases it or
          brings it back, since any member may sign a repair (D-190).

        Args:
            change: The next change.

        Returns:
            The new standing, equal to this one when the change does nothing.
        """
        restores = change.act is NamedAct.RESTORED_FROM_BIN
        if change.act is not None and not restores:
            return self._after_named_act(change, change.act)
        if change.state is not FileState.ERASED and self._outlasts(change):
            return self
        if self.is_gone and change.state not in GONE and not restores:
            return replace(self, left_out=self.left_out or change.state is FileState.LOST)
        if self.state is FileState.ERASED:
            return self
        return self._taking(change)

    def _outlasts(self, change: FileChange) -> bool:
        return self.changed_at is not None and change.at < self.changed_at

    def _taking(self, change: FileChange) -> "FileStanding":
        # A file that goes from «Papelera» to erased was out of use all along, so the decision on
        # its sequence stands.
        stays_gone = self.is_gone and change.state in GONE
        return FileStanding(
            state=change.state,
            reason=change.reason,
            since=change.since,
            changed_at=change.at,
            before_bin=self.before_bin if stays_gone else self.state,
            left_out=self.left_out and stays_gone,
        )

    def _after_named_act(self, change: FileChange, act: NamedAct) -> "FileStanding":
        if self.is_gone:
            return replace(self, left_out=self.left_out or act is NamedAct.DECIDED_AS_LOST)
        # The writer of such a record still saw the file in «Papelera», and it is back by now.
        if change.state in GONE or self._outlasts(change):
            return self
        return self._taking(change)
