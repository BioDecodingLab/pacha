"""The speeds that this computer measured and the timings it started, in Models' own file.

No replay clears these rows, as none clears ``run_task``: no record tells what this computer
measured, and a retry in the list of background work needs the person and the models of a timing
(UC-50 V2, D-1114 reopenable).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ModelId, PersonId, TaskId


@dataclass(frozen=True, slots=True)
class ListedTiming:
    """A timing that this computer started, as its retry needs it.

    Attributes:
        person: Who asked for the timing.
        models: Every model of the timing.
        timed: The models that the worker measured in this task.
        writes_record: Whether an expert asked, so each measure writes a ModelTiming record.
    """

    person: PersonId
    models: tuple[ModelId, ...]
    timed: frozenset[ModelId]
    writes_record: bool


class TimingStore:
    """Reads and writes the speeds and the timings of Models' own file."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def speed_of(self, model: ModelId) -> float | None:
        """Give the minutes that 1,000 media take with a model on this computer.

        Args:
            model: The model.

        Returns:
            The minutes, or None for a model that this computer never timed (D-836).
        """
        row = self._own.connection.execute(
            "SELECT minutes_per_1000_media FROM model_speed WHERE model = ?", (str(model),)
        ).fetchone()
        return None if row is None else float(str(row[0]))

    def begin(
        self,
        task: TaskId,
        person: PersonId,
        models: Sequence[ModelId],
        *,
        writes_record: bool,
    ) -> None:
        """Keep a new timing, so a retry can start its work again.

        Args:
            task: The timing's task in the list of background work.
            person: Who asked.
            models: The models to time, each one time.
            writes_record: Whether an expert asked.
        """
        with self._own.transaction() as connection:
            connection.executemany(
                "INSERT INTO model_timing (task, model, person, writes_record, timed)"
                " VALUES (?, ?, ?, ?, 0)",
                [(str(task), str(model), str(person), int(writes_record)) for model in models],
            )

    def keep(self, task: TaskId, model: ModelId, minutes_per_1000_media: float) -> None:
        """Keep the measured speed of a model, and that the task timed it.

        Args:
            task: The timing's task.
            model: The model.
            minutes_per_1000_media: The minutes that 1,000 media take here.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT INTO model_speed (model, minutes_per_1000_media) VALUES (?, ?)"
                " ON CONFLICT (model) DO UPDATE SET minutes_per_1000_media ="
                " excluded.minutes_per_1000_media",
                (str(model), minutes_per_1000_media),
            )
            connection.execute(
                "UPDATE model_timing SET timed = 1 WHERE task = ? AND model = ?",
                (str(task), str(model)),
            )

    def timing_of(self, task: TaskId) -> ListedTiming | None:
        """Give the timing that a task of the list runs.

        Args:
            task: The task.

        Returns:
            The timing, or None for a task that is no timing.
        """
        rows = self._own.connection.execute(
            "SELECT model, person, writes_record, timed FROM model_timing WHERE task = ?"
            " ORDER BY model",
            (str(task),),
        ).fetchall()
        if not rows:
            return None
        return ListedTiming(
            person=PersonId(uuid.UUID(str(rows[0][1]))),
            models=tuple(ModelId(uuid.UUID(str(row[0]))) for row in rows),
            timed=frozenset(ModelId(uuid.UUID(str(row[0]))) for row in rows if row[3]),
            writes_record=bool(rows[0][2]),
        )

    def tasks_that_lack(self, model: ModelId) -> list[TaskId]:
        """List the timings that have not measured a model yet, whatever their state.

        Args:
            model: The model.

        Returns:
            Their tasks.
        """
        rows = self._own.connection.execute(
            "SELECT task FROM model_timing WHERE model = ? AND timed = 0", (str(model),)
        )
        return [TaskId(uuid.UUID(str(task))) for (task,) in rows]
