"""The records of the settings an expert changes, and what PACHA last showed each expert (UC-26).

set_current_model, set_comparison_model and set_detection_threshold each write one record of a
change, and post_choice_notice writes the notice that the expert is choosing. A handler keeps the
change and derives from the standing changes the rows that the rest of PACHA reads
(``pacha.models.setting_rows``). A handler never stops the records behind a body it cannot read,
since a computer judges a record by its signature and its author's right (D-370).
"""

import contextlib
import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from pydantic import Field

from pacha.models.records import read_body
from pacha.models.setting_rows import refresh_job, refresh_threshold
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import DetectorId, ModelId, ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.setting_chains import SettingKind
from pacha.shared_kernel.values import ArrivalKey


class CurrentModelBody(FrozenModel):
    """The body of a «CurrentModel link of the job» record.

    Attributes:
        job: The job, an observation field.
        current_model: The model that the change makes current.
    """

    job: ObservationFieldId
    current_model: ModelId


class ComparisonModelBody(FrozenModel):
    """The body of a «ComparisonModel link of the species job» record.

    Attributes:
        job: The species job.
        comparison_model: The model beside the current one, or None to set none.
    """

    job: ObservationFieldId
    comparison_model: ModelId | None


class ThresholdBody(FrozenModel):
    """The body of a «Detector threshold» record.

    Attributes:
        detector: The detector.
        detection_threshold: The score above which a box counts as a detection (D-965).
    """

    detector: DetectorId
    detection_threshold: float = Field(ge=0, le=1, allow_inf_nan=False)


class ChoiceNoticeBody(FrozenModel):
    """The body of a ChoiceNotice record.

    Attributes:
        id: The notice.
        expert: The expert who is choosing.
        job: The job whose model is being chosen.
        since: When the choosing started, by the trusted clock (D-371).
    """

    id: uuid.UUID
    expert: PersonId
    job: ObservationFieldId
    since: dt.datetime


type SettingSubject = ObservationFieldId | DetectorId
"""The job or the detector that a setting belongs to."""
type SettingShown = ModelId | float | None
"""The model or the threshold that a setting holds, or None for none."""

_KEEP: Final = """
INSERT INTO setting_record
  (record, setting, subject, model, threshold, superseded, refused, made_at, arrived_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (record) DO UPDATE SET
  refused = excluded.refused, arrived_at = excluded.arrived_at
"""


@dataclass(frozen=True)
class SettingValue:
    """What the row of a change keeps of its body.

    Attributes:
        subject: The job or the detector that the setting belongs to.
        model: The model that the change sets, or None.
        threshold: The threshold that the change sets, or None.
    """

    subject: uuid.UUID
    model: ModelId | None = None
    threshold: float | None = None


@dataclass(frozen=True)
class SettingTable[B: FrozenModel]:
    """How one kind of setting record is read and what it derives (C13 of D-1066).

    Attributes:
        setting: The setting that the record changes.
        body: The class of the record's body.
        value: Gives the columns that the body's row keeps.
        refresh: Derives the rows of the subject from its standing changes.
    """

    setting: SettingKind
    body: type[B]
    value: Callable[[B], SettingValue]
    refresh: Callable[[sqlite3.Connection, uuid.UUID], None]


def _current_value(body: CurrentModelBody) -> SettingValue:
    return SettingValue(body.job, model=body.current_model)


def _comparison_value(body: ComparisonModelBody) -> SettingValue:
    return SettingValue(body.job, model=body.comparison_model)


def _threshold_value(body: ThresholdBody) -> SettingValue:
    return SettingValue(body.detector, threshold=body.detection_threshold)


def _refresh_job(connection: sqlite3.Connection, subject: uuid.UUID) -> None:
    refresh_job(connection, ObservationFieldId(subject))


def _refresh_threshold(connection: sqlite3.Connection, subject: uuid.UUID) -> None:
    refresh_threshold(connection, DetectorId(subject))


CURRENT_MODELS: Final = SettingTable(
    SettingKind.CURRENT_MODEL, CurrentModelBody, _current_value, _refresh_job
)
"""The changes of the current model of a job (UC-26 main.5)."""

COMPARISON_MODELS: Final = SettingTable(
    SettingKind.COMPARISON_MODEL, ComparisonModelBody, _comparison_value, _refresh_job
)
"""The changes of the comparison model of the species job (UC-26 V2.3)."""

THRESHOLDS: Final = SettingTable(
    SettingKind.DETECTION_THRESHOLD, ThresholdBody, _threshold_value, _refresh_threshold
)
"""The changes of a detector's threshold (UC-26 V3.3)."""


class SettingRecorded[B: FrozenModel]:
    """Keeps a change of a setting and derives the rows it gives (D-832, D-841)."""

    def __init__(self, own: OwnFile, table: SettingTable[B]) -> None:
        """Keep the module's file and how this kind of record reads.

        Args:
            own: The module's own file.
            table: How this kind of setting record reads and derives.
        """
        self._connection = own.connection
        self._table = table

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the change, marked refused when the arrival check refused it, then derive again.

        A refused change stays in the history but never sets the value (D-370).

        Args:
            record: The record of the change; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = None
        with contextlib.suppress(ValueError):
            body = read_body(self._table.body, record)
        if body is None:
            return
        value = self._table.value(body)
        self._connection.execute(
            _KEEP,
            (
                str(record.identifier),
                self._table.setting.value,
                str(value.subject),
                None if value.model is None else str(value.model),
                value.threshold,
                None if record.superseded_record is None else str(record.superseded_record),
                int(record.verdict is Verdict.NOT_COUNTED),
                to_column(record.time),
                None if arrival is None else to_column(arrival.stamp),
            ),
        )
        self._table.refresh(self._connection, value.subject)


class ChoiceNoticeRecorded:
    """Keeps the notice that an expert is choosing a model, which blocks nothing (D-488)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the notice, or drop it when the arrival check refused it.

        Args:
            record: A ChoiceNotice record.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The notice shows from the first handing, wherever it arrives.
        body = None
        with contextlib.suppress(ValueError):
            body = read_body(ChoiceNoticeBody, record)
        if body is None:
            return
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM choice_notice WHERE id = ?", (str(body.id),))
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO choice_notice (id, expert, job, since) VALUES (?, ?, ?, ?)",
            (str(body.id), str(body.expert), str(body.job), to_column(body.since)),
        )


class ShownSettings:
    """What PACHA last showed each expert, on this computer, of the settings an expert changes.

    Experts decide from what their screen shows. When someone else changes a setting meanwhile,
    PACHA refuses the act (UC-26 E2, E6) and shows the setting as it is now, so the next act counts
    from there (CE-5). The memory lasts while the core runs, and the choice notice of step 1 fills
    it. An expert who was never shown a setting meets no refusal for it.
    """

    def __init__(self) -> None:
        """Start with nothing shown."""
        self._seen: dict[tuple[PersonId, SettingKind, SettingSubject], SettingShown] = {}

    def show(
        self,
        expert: PersonId,
        setting: SettingKind,
        subject: SettingSubject,
        value: SettingShown,
    ) -> None:
        """Keep the value of a setting that the expert is shown.

        Args:
            expert: The expert.
            setting: The kind of setting.
            subject: The job or the detector.
            value: The model or the threshold shown, or None for none.
        """
        self._seen[(expert, setting, subject)] = value

    def moved(
        self,
        expert: PersonId,
        setting: SettingKind,
        subject: SettingSubject,
        value: SettingShown,
    ) -> bool:
        """Tell whether a setting differs from what the expert was last shown.

        Args:
            expert: The expert.
            setting: The kind of setting.
            subject: The job or the detector.
            value: The setting as it stands now.

        Returns:
            True when the expert was shown another value.
        """
        key = (expert, setting, subject)
        return key in self._seen and self._seen[key] != value
