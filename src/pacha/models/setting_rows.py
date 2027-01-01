"""The rows that the changes of model settings give, kept in the module's own file (D-1057).

The handlers of ``pacha.models.job_settings`` keep each change in the table ``setting_record``,
and the functions here derive from the standing changes the rows that the rest of PACHA reads:
each job's row in ``job_setting``, each detector's threshold, and the state of each model, which
no record stores (D-235). Deriving again from the same records leaves the same rows (C52 of
D-1079), so the order in which records arrive changes nothing.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable
from typing import Final

from pacha.models.runs import JobChoice
from pacha.models.setting_rules import comparison_in_force, was_current
from pacha.shared_kernel.enumerations import EvaluationState, ModelState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    DetectorId,
    ModelId,
    ObservationFieldId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.setting_chains import Change, SettingKind, standing_changes
from pacha.shared_kernel.values import ArrivalKey

_CHANGES: Final = (
    "SELECT record, superseded, made_at, arrived_at, refused, model, threshold"
    " FROM setting_record WHERE setting = ? AND subject = ?"
)

# The base state of a model that no job holds or held: an acceptance or a rejection gives it,
# and otherwise the model is only registered (UC-25, D-235).
_DECIDED: Final = (
    "SELECT EXISTS (SELECT 1 FROM model_decision JOIN acceptance USING (id) WHERE model = :m),"
    " EXISTS (SELECT 1 FROM model_decision JOIN rejection USING (id) WHERE model = :m)"
)

_DERIVED_STATES: Final = (ModelState.CURRENT, ModelState.SUPERSEDED)


def _moment(column: object) -> dt.datetime:
    """Read an instant that ``to_column`` wrote."""
    return dt.datetime.fromisoformat(str(column))


def _model_or_none(column: object) -> ModelId | None:
    """Read a model's identifier, or None."""
    return None if column is None else ModelId(uuid.UUID(str(column)))


def _record_or_none(column: object) -> RecordId | None:
    """Read a record's identifier, or None."""
    return None if column is None else RecordId(uuid.UUID(str(column)))


def _changes[V](
    connection: sqlite3.Connection,
    setting: SettingKind,
    subject: uuid.UUID,
    value_of: Callable[[object, object], V],
) -> list[Change[V]]:
    """Read the changes of one setting.

    ``value_of`` receives the model and the threshold columns of a change, and gives its value.
    """
    changes = []
    for row in connection.execute(_CHANGES, (setting.value, str(subject))).fetchall():
        record = RecordId(uuid.UUID(str(row[0])))
        arrived = None if row[3] is None else ArrivalKey(_moment(row[3]), record)
        change = Change(
            record,
            _record_or_none(row[1]),
            _moment(row[2]),
            arrived,
            bool(row[4]),
            value_of(row[5], row[6]),
        )
        changes.append(change)
    return changes


def _current_model(model: object, _threshold: object) -> ModelId:
    """Give the model that a change of the current model sets."""
    return ModelId(uuid.UUID(str(model)))


def _comparison_model(model: object, _threshold: object) -> ModelId | None:
    """Give the model that a change of the comparison model sets, or None for none."""
    return _model_or_none(model)


def _detection_threshold(_model: object, threshold: object) -> float:
    """Give the threshold that a change of a detector's threshold sets."""
    return float(str(threshold))


def standing_current(
    connection: sqlite3.Connection, job: ObservationFieldId
) -> tuple[Change[ModelId], ...]:
    """Give the standing changes of a job's current model, in their order.

    Args:
        connection: The module's own file.
        job: The job.

    Returns:
        The changes, empty when no record made a model current for the job.
    """
    return standing_changes(_changes(connection, SettingKind.CURRENT_MODEL, job, _current_model))


def standing_comparison(
    connection: sqlite3.Connection, job: ObservationFieldId
) -> tuple[Change[ModelId | None], ...]:
    """Give the standing changes of a job's comparison model, in their order.

    Args:
        connection: The module's own file.
        job: The job.

    Returns:
        The changes, empty when no record set a comparison model for the job.
    """
    return standing_changes(
        _changes(connection, SettingKind.COMPARISON_MODEL, job, _comparison_model)
    )


def standing_threshold(
    connection: sqlite3.Connection, detector: DetectorId
) -> tuple[Change[float], ...]:
    """Give the standing changes of a detector's threshold, in their order.

    Args:
        connection: The module's own file.
        detector: The detector.

    Returns:
        The changes, empty when no expert set a threshold.
    """
    return standing_changes(
        _changes(connection, SettingKind.DETECTION_THRESHOLD, detector, _detection_threshold)
    )


class SettingReads:
    """Reads the settings of models and the facts that a new choice of one rests on."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def current_changes(self, job: ObservationFieldId) -> tuple[Change[ModelId], ...]:
        """Give the standing changes of a job's current model (D-832, D-841).

        Args:
            job: The job.

        Returns:
            The changes in their order, the last one setting the model in use.
        """
        return standing_current(self._connection, job)

    def comparison_changes(self, job: ObservationFieldId) -> tuple[Change[ModelId | None], ...]:
        """Give the standing changes of a job's comparison model.

        Args:
            job: The job.

        Returns:
            The changes in their order, empty when no expert set or removed one.
        """
        return standing_comparison(self._connection, job)

    def threshold_changes(self, detector: DetectorId) -> tuple[Change[float], ...]:
        """Give the standing changes of a detector's threshold.

        Args:
            detector: The detector.

        Returns:
            The changes in their order, empty when no expert set a threshold.
        """
        return standing_threshold(self._connection, detector)

    def author_of(self, record: RecordId) -> PersonId:
        """Give the person who made one change of a setting.

        Args:
            record: The change's record, one of the changes that this class lists.

        Returns:
            The record's author.
        """
        row = self._connection.execute(
            "SELECT author FROM setting_record WHERE record = ?", (str(record),)
        ).fetchone()
        return PersonId(uuid.UUID(str(row[0])))

    def choice_of(self, job: ObservationFieldId) -> JobChoice:
        """Read what the experts chose for one job: its current and its comparison model.

        Args:
            job: The job's observation field.

        Returns:
            Its choice; both models are None when no expert chose one.
        """
        row = self._connection.execute(
            "SELECT current_model, comparison_model FROM job_setting WHERE job = ?", (str(job),)
        ).fetchone()
        current, comparison = (None, None) if row is None else row
        return JobChoice(
            job,
            None if current is None else ModelId(uuid.UUID(current)),
            None if comparison is None else ModelId(uuid.UUID(comparison)),
        )

    def detector_thresholds(self) -> dict[DetectorId, float | None]:
        """Give the detection threshold of every detector (D-965).

        Returns:
            One entry per detector; None for a detector whose threshold no record set.
        """
        rows = self._connection.execute("SELECT id, detection_threshold FROM detector").fetchall()
        return {
            DetectorId(uuid.UUID(model)): None if value is None else float(value)
            for model, value in rows
        }

    def evaluated_on(self, model: ModelId, detector: ModelId) -> bool:
        """Tell whether a model has a finished evaluation on the boxes of a detector (D-920).

        Args:
            model: A species model.
            detector: The detector whose boxes the evaluation read.

        Returns:
            True when at least one evaluation of the model on the detector's boxes finished.
        """
        row = self._connection.execute(
            "SELECT 1 FROM evaluation WHERE model = ? AND detector_in_use = ? AND state = ?",
            (str(model), str(detector), EvaluationState.FINISHED.value),
        ).fetchone()
        return row is not None

    def current_head(self, job: ObservationFieldId) -> RecordId | None:
        """Give the change that set the job's current model, which the next change supersedes.

        Args:
            job: The job.

        Returns:
            Its record, or None when no record made a model current for the job.
        """
        return _head(standing_current(self._connection, job))

    def comparison_head(self, job: ObservationFieldId) -> RecordId | None:
        """Give the change that set the job's comparison model, which the next change supersedes.

        Args:
            job: The job.

        Returns:
            Its record, or None when no record set a comparison model for the job.
        """
        return _head(standing_comparison(self._connection, job))

    def threshold_head(self, detector: DetectorId) -> RecordId | None:
        """Give the change that set the detector's threshold, which the next change supersedes.

        Args:
            detector: The detector.

        Returns:
            Its record, or None when no expert set a threshold.
        """
        return _head(standing_threshold(self._connection, detector))


def _head[V](path: tuple[Change[V], ...]) -> RecordId | None:
    """Give the last record of the standing changes, or None when there is none."""
    return path[-1].record if path else None


def refresh_job(connection: sqlite3.Connection, job: ObservationFieldId) -> None:
    """Derive the job's row and the states of the models that its changes name.

    Args:
        connection: The module's file, inside the subscriber's transaction.
        job: The job.
    """
    current = standing_current(connection, job)
    comparison = comparison_in_force(current, standing_comparison(connection, job))
    connection.execute("DELETE FROM job_setting WHERE job = ?", (str(job),))
    if current or comparison is not None:
        head = current[-1] if current else None
        connection.execute(
            "INSERT INTO job_setting (id, job, current_model, comparison_model, current_since)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(job),
                str(job),
                None if head is None else str(head.value),
                None if comparison is None else str(comparison),
                None if head is None else to_column(head.made_at),
            ),
        )
    # Every change keeps its row, refused ones too, so these are all the models that the job ever
    # held as current.
    named = connection.execute(
        "SELECT DISTINCT model FROM setting_record WHERE setting = ? AND subject = ?",
        (SettingKind.CURRENT_MODEL.value, str(job)),
    ).fetchall()
    for (column,) in named:
        refresh_state(connection, ModelId(uuid.UUID(str(column))))


def refresh_threshold(connection: sqlite3.Connection, detector: DetectorId) -> None:
    """Derive a detector's threshold from its standing changes; none leaves it without one.

    Args:
        connection: The module's file, inside the subscriber's transaction.
        detector: The detector.
    """
    path = standing_threshold(connection, detector)
    connection.execute(
        "UPDATE detector SET detection_threshold = ? WHERE id = ?",
        (path[-1].value if path else None, str(detector)),
    )


def refresh_state(connection: sqlite3.Connection, model: ModelId) -> None:
    """Derive a model's state: Current or Superseded from the jobs, else what was decided.

    A state that no job gives, such as Accepted, stays as it is.

    Args:
        connection: The module's file, inside the subscriber's transaction.
        model: The model.
    """
    found = connection.execute("SELECT state FROM model WHERE id = ?", (str(model),)).fetchone()
    if found is None:
        return
    held = ModelState(found[0])
    state = _state_of(connection, model, held)
    if state is not held:
        connection.execute("UPDATE model SET state = ? WHERE id = ?", (state.value, str(model)))


def _state_of(connection: sqlite3.Connection, model: ModelId, held: ModelState) -> ModelState:
    """Give the state that the jobs and the decisions leave a model in."""
    text = str(model)
    if connection.execute("SELECT 1 FROM job_setting WHERE current_model = ?", (text,)).fetchone():
        return ModelState.CURRENT
    jobs = connection.execute(
        "SELECT DISTINCT subject FROM setting_record WHERE setting = ? AND model = ?",
        (SettingKind.CURRENT_MODEL.value, text),
    ).fetchall()
    if any(
        was_current(standing_current(connection, ObservationFieldId(uuid.UUID(job))), model)
        for (job,) in jobs
    ):
        return ModelState.SUPERSEDED
    if held not in _DERIVED_STATES:
        return held
    accepted, rejected = connection.execute(_DECIDED, {"m": text}).fetchone()
    if accepted:
        return ModelState.ACCEPTED
    return ModelState.REJECTED if rejected else ModelState.REGISTERED


def refresh_settings_of(connection: sqlite3.Connection, model: ModelId) -> None:
    """Derive a model's threshold and state again, once its own record gives its row.

    A change of a setting may arrive before the record that registers its model.

    Args:
        connection: The module's file, inside the subscriber's transaction.
        model: The model.
    """
    thresholds = connection.execute(
        "SELECT 1 FROM setting_record WHERE setting = ? AND subject = ?",
        (SettingKind.DETECTION_THRESHOLD.value, str(model)),
    ).fetchone()
    if thresholds is not None:
        refresh_threshold(connection, DetectorId(model))
    # A state is derived only for a model that a change of a current model names. Every other
    # model keeps the state that its own records give it.
    named = connection.execute(
        "SELECT 1 FROM setting_record WHERE setting = ? AND model = ?",
        (SettingKind.CURRENT_MODEL.value, str(model)),
    ).fetchone()
    if named is not None:
        refresh_state(connection, model)
