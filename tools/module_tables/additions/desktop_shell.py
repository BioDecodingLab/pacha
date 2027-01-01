"""The columns and tables that the Desktop shell's code keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import Addition, optional, required

_SHELL_TASK_CHANGES: Final = (
    "the planner's ruling of 18 November 2026 under D-1114: the shell's own operations keep "
    "their changes where no replay clears them"
)

ADDITIONS: Final[tuple[Addition, ...]] = (
    Addition(
        "background_task",
        "D-1059, S7 of D-1061 and QA-9",
        (
            required("hardware", "TEXT", "HardwareUse: its hold on the hardware"),
            required("listed_by", "TEXT", "TaskSource: a record or a start"),
            required("started_at", "TEXT", "DateTime (D-371): its start"),
            required("changed_at", "TEXT", "DateTime (D-371): its last state"),
            optional("result", "TEXT", "Optional[str]: what it produced"),
            optional("failure", "TEXT", "Optional[str]: why it failed"),
        ),
    ),
    Addition(
        "measurement_event",
        "D-1059 and IFR-10: the timing of a model, read by MeasurementLogView",
        (
            required("kind", "TEXT", "the record type that the event comes from"),
            required("record", "TEXT", "RecordId"),
            optional("model", "TEXT", "Optional[ModelId]: the model timed"),
            optional("per_1000_media", "INTEGER", "Optional[Duration]: per 1,000 media"),
            optional("computer", "TEXT", "Optional[ComputerKeyId]: the computer that timed"),
            required("measured_at", "TEXT", "DateTime (D-371): the record's time"),
        ),
    ),
    Addition(
        "notice",
        "D-1059: the notice as list_notices shows it",
        (
            required("kind", "TEXT", "NoticeKind"),
            optional("text", "TEXT", "Optional[str]: what the notice names"),
            required("raised_at", "TEXT", "DateTime (D-371)"),
            optional("record", "TEXT", "Optional[RecordId]: its record"),
            optional("field", "TEXT", "Optional[FieldOfASequenceId]: the field it names"),
            optional("assignment", "TEXT", "Optional[AssignmentId]: the assignment it names"),
        ),
    ),
    Addition(
        "notice_read",
        _SHELL_TASK_CHANGES,
        (
            required("notice", "TEXT", "NoticeId"),
            required("person", "TEXT", "PersonId"),
        ),
        key=("notice",),
    ),
    Addition(
        "progress_record",
        "QA-9: the progress and the time left of each task",
        (
            required("units_done", "INTEGER", "int: whole units finished"),
            optional("units_total", "INTEGER", "Optional[int]: units to do"),
            required("elapsed", "INTEGER", "Duration: the time it worked"),
            required("reported_at", "TEXT", "DateTime (D-371): its last report"),
        ),
    ),
    Addition(
        "role_start",
        "UC-16 E7.1: a grant that starts as a removal happens replaces the removed grant",
        (
            required("id", "TEXT", "RecordId: the grant's record"),
            required("person", "TEXT", "PersonId"),
            required("role", "TEXT", "Role"),
            required("started_at", "TEXT", "DateTime (D-371): the grant's first instant"),
        ),
    ),
    Addition(
        "run_record",
        "D-1059 and D-370: each record of a heavy run, from which its listed task follows",
        (
            required("record", "TEXT", "RecordId"),
            required("run", "TEXT", "the run's identifier in Models and datasets"),
            required("task", "TEXT", "TaskId: the task that lists the run"),
            required("kind", "TEXT", "TaskKind"),
            required("author", "TEXT", "PersonId"),
            required("made_at", "TEXT", "DateTime (D-371): the record's time"),
            optional("state", "TEXT", "Optional[TaskState]: none for a withdrawal"),
            required("hardware", "TEXT", "HardwareUse"),
            optional("units_total", "INTEGER", "Optional[int]: units to do"),
            optional("failure", "TEXT", "Optional[str]: the run's stop reason"),
            required("here", "INTEGER", "bool: made on this computer"),
        ),
        key=("record",),
    ),
    Addition(
        "task_change",
        _SHELL_TASK_CHANGES,
        (
            required("task", "TEXT", "TaskId"),
            required("state", "TEXT", "TaskState"),
            optional("kept", "TEXT", "Optional[KeptUnits]"),
            optional("restart_reason", "TEXT", "Optional[RestartReason]"),
            required("changed_at", "TEXT", "DateTime (D-371): the change"),
        ),
        key=("task",),
        # Models and datasets asks for the runs that a person retried in the list after every
        # call of the window, so the state has an index (D-1114).
        indexes=(("state",),),
    ),
    # The import's result names the task of the card's import, and an archive's import
    # copies each of its cards under one task, so the list keeps what each task works
    # on, one row per card (UC-14 main.4, V9.4). No record gives these rows, so no replay
    # clears them.
    Addition(
        "task_works_on",
        "what a task works on, such as each card that an import copies (UC-14 V9.4)",
        (
            required("task", "TEXT", "TaskId: the task"),
            required("works_on", "TEXT", "UUID: what it works on, such as a card"),
        ),
        key=("task", "works_on"),
        indexes=(("works_on",),),
    ),
)
