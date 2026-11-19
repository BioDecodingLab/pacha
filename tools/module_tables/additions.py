"""The columns and tables that a module's code keeps beyond its class diagrams.

The class diagrams give an entity its attributes, and rules.py turns them into columns. A
module's code sometimes needs a column that no diagram names, such as the time that orders a
change against a record (D-371), and the design leaves its form to the code (D-1114). Each
addition below names its table, its columns with a note each, and the decision or the planner's
ruling behind it, so that a reader of the file's schema learns why the column exists. A new
addition is one entry in ``ADDITIONS`` (C13 of D-1066), and the next run of the command raises
the module's version, which replaces its file at the update (S2 of D-1061).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.files import Module
from tools.module_tables.columns import Column


@dataclass(frozen=True)
class Addition:
    """Columns added to one table, which a class diagram gives or which is new.

    Attributes:
        table: The table's name. A table that the diagrams give keeps its columns and gains
            these after them; a new table holds only these.
        source: The decision or ruling behind the addition, which names a new table's rows.
        columns: The added columns, in order.
        key: The primary key of a new table; a table that the diagrams give keeps its ``id``.
    """

    table: str
    source: str
    columns: tuple[Column, ...]
    key: tuple[str, ...] = ("id",)


def _required(name: str, sql_type: str, note: str) -> Column:
    return Column(name, sql_type, nullable=False, note=note)


def _optional(name: str, sql_type: str, note: str) -> Column:
    return Column(name, sql_type, nullable=True, note=note)


_SHELL_TASK_CHANGES: Final = (
    "the planner's ruling of 18 November 2026 under D-1114: the shell's own operations keep "
    "their changes where no replay clears them"
)

ADDITIONS: Final[Mapping[Module, tuple[Addition, ...]]] = MappingProxyType(
    {
        Module.SYNCHRONISATION: (
            Addition(
                "founding_record",
                "D-772 and D-1092: the join code carries the fingerprint of the founding record",
                (
                    _optional(
                        "fingerprint",
                        "TEXT",
                        "Optional[Fingerprint]: the SHA-256 of the record's line",
                    ),
                ),
            ),
        ),
        Module.MEDIA: (
            Addition(
                "card_medium",
                "D-584 and TC-11: the store finds a medium's copy again by its path in the card's "
                "folder, which the file name alone cannot give, since two folders of a card may "
                "hold the same name",
                (
                    _required(
                        "store_path",
                        "TEXT",
                        "PurePosixPath: the path of the copy in the local store",
                    ),
                ),
            ),
        ),
        Module.DESKTOP_SHELL: (
            Addition(
                "background_task",
                "D-1059, S7 of D-1061 and QA-9",
                (
                    _required("hardware", "TEXT", "HardwareUse: its hold on the hardware"),
                    _required("listed_by", "TEXT", "TaskSource: a record or a start"),
                    _required("started_at", "TEXT", "DateTime (D-371): its start"),
                    _required("changed_at", "TEXT", "DateTime (D-371): its last state"),
                    _optional("result", "TEXT", "Optional[str]: what it produced"),
                    _optional("failure", "TEXT", "Optional[str]: why it failed"),
                ),
            ),
            Addition(
                "progress_record",
                "QA-9: the progress and the time left of each task",
                (
                    _required("units_done", "INTEGER", "int: whole units finished"),
                    _optional("units_total", "INTEGER", "Optional[int]: units to do"),
                    _required("elapsed", "INTEGER", "Duration: the time it worked"),
                    _required("reported_at", "TEXT", "DateTime (D-371): its last report"),
                ),
            ),
            Addition(
                "task_change",
                _SHELL_TASK_CHANGES,
                (
                    _required("task", "TEXT", "TaskId"),
                    _required("state", "TEXT", "TaskState"),
                    _optional("kept", "TEXT", "Optional[KeptUnits]"),
                    _optional("restart_reason", "TEXT", "Optional[RestartReason]"),
                    _required("changed_at", "TEXT", "DateTime (D-371): the change"),
                ),
                key=("task",),
            ),
            Addition(
                "notice",
                "D-1059: the notice as list_notices shows it",
                (
                    _required("kind", "TEXT", "NoticeKind"),
                    _optional("text", "TEXT", "Optional[str]: what the notice names"),
                    _required("raised_at", "TEXT", "DateTime (D-371)"),
                    _optional("record", "TEXT", "Optional[RecordId]: its record"),
                    _optional("field", "TEXT", "Optional[FieldOfASequenceId]: the field it names"),
                    _optional(
                        "assignment", "TEXT", "Optional[AssignmentId]: the assignment it names"
                    ),
                ),
            ),
            Addition(
                "notice_read",
                _SHELL_TASK_CHANGES,
                (
                    _required("notice", "TEXT", "NoticeId"),
                    _required("person", "TEXT", "PersonId"),
                ),
                key=("notice",),
            ),
        ),
    }
)
