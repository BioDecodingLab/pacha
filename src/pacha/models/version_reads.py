"""The reads of the dataset versions that the screens list, over the module's own file.

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
These reads give the rows that ``get_last_dataset_version``, ``get_dataset_version_listing`` and
``list_dataset_versions_no_longer_in_use`` build their answers from. A version counts as removed
once its removal's record arrived and counts, so every read leaves it out (D-228, D-370). Whatever
lies outside the file, such as a person's name or a medium's place today, comes through
``VersionViews`` and never through these reads (D-1038).
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.models.datasets import LineId
from pacha.shared_kernel.dtos import AttendedRequest, Period, RunOfVersion
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    MediaExclusionReason,
    ModelState,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    EvaluationId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RetrainingRequestId,
    StationId,
    SurveyId,
    TrainingRunId,
)

if TYPE_CHECKING:
    import sqlite3

# A version keeps the identifiers of its answers and no value, so the values that a blanking took
# out of it are the answers that it holds and that a blanking counts. The read counts them here,
# and no order of arrival changes the count (D-1007, D-1091).
_SELECT_VERSION: Final = (
    "SELECT id, number, name, saved_at, hash, evidence_level, frames_per_second, crops_per_track,"
    " test_share, people_media_included, scope_period, labels_changed_today,"
    " (SELECT COUNT(DISTINCT blanked.answer)"
    " FROM json_each(dataset_version.observations) AS held"
    " JOIN blanked_answer AS blanked ON blanked.answer = held.value"
    " WHERE blanked.counts) AS blanked_values,"
    " has_test_stations, observations, generated_by, stations, fields, surveys,"
    " scope_deployments, excluded_media, line, parent, retraining_request"
    " FROM dataset_version WHERE "
)
# The names of the selected columns, in the order of the select. A read names each column, so a
# column added to the table never shifts the ones that follow it.
_COLUMNS: Final = tuple(
    name.strip().rsplit(" AS ", 1)[-1]
    for name in _SELECT_VERSION[len("SELECT ") : _SELECT_VERSION.rindex(" FROM ")].split(",")
)
# The three clauses that pick versions. Each leaves out a version that a counted removal names.
_NEWEST_FIRST: Final = (
    "id NOT IN (SELECT version FROM version_removal WHERE counted) ORDER BY saved_at DESC, id DESC"
)
_ONE_OF_THEM: Final = "id = ? AND id NOT IN (SELECT version FROM version_removal WHERE counted)"
_OF_LINE: Final = (
    "line IN (SELECT id FROM line_of_versions WHERE name = ?)"
    " AND id NOT IN (SELECT version FROM version_removal WHERE counted)"
    " ORDER BY number DESC LIMIT 1"
)
# A version is no longer in use when no current or accepted model trained on it, no evaluation of
# such a model rests on it, and a newer version of its line exists (UC-08 rules, D-561). A model
# that declares the version as its training counts as trained on it.
_NO_LONGER_IN_USE: Final = """
SELECT NOT EXISTS (SELECT 1 FROM training_run JOIN model ON model.id = training_run.model
   WHERE training_run.dataset_version = :v AND model.state IN ('Current', 'Accepted')
   AND model.id NOT IN (SELECT model FROM model_removal WHERE counted))
 AND NOT EXISTS (SELECT 1 FROM evaluation JOIN model ON model.id = evaluation.model
   WHERE evaluation.dataset_version = :v AND model.state IN ('Current', 'Accepted')
   AND model.id NOT IN (SELECT model FROM model_removal WHERE counted))
 AND NOT EXISTS (SELECT 1 FROM model WHERE model.declared_version = :v
   AND model.state IN ('Current', 'Accepted')
   AND model.id NOT IN (SELECT model FROM model_removal WHERE counted))
 AND EXISTS (SELECT 1 FROM dataset_version AS newer WHERE newer.line = :line
   AND newer.number > :number
   AND newer.id NOT IN (SELECT version FROM version_removal WHERE counted))
"""


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a read takes.
class VersionRow:
    """One dataset version as its row keeps it, without the rows of its parts.

    Attributes:
        id: The identifier of the version.
        number: Its number in its line, from 1.
        name: Its name, the line's name and the number, such as «andes-2026-v2».
        saved_at: When it was saved.
        hash: The hash of its manifest.
        evidence_level: The evidence level of its request.
        test_share: The share of the tracks that the held-back stations hold.
        frames_per_second: The frames taken from videos.
        crops_per_track: The most crops taken from a track.
        scope_period: The period that the person gave as scope, if she gave one.
        people_media_included: Whether it includes the media that show people.
        labels_changed_today: How many labels changed since it was saved.
        blanked_values: How many values a blanking took out of it.
        has_test_stations: Whether it holds back a station.
        observations: Its answers.
        generated_by: The person who generated it.
        stations: Its stations.
        fields: Its fields, the targets and the carried.
        surveys: Its surveys.
        scope_deployments: The deployments of its scope.
        excluded_media: The media that it leaves out.
        line: The line that holds it.
        parent: The version that it extends, or None for a version drawn afresh.
        retraining_request: The request that it follows, if any.
    """

    id: DatasetVersionId
    number: int
    name: str
    saved_at: dt.datetime
    hash: str
    evidence_level: EvidenceLevel
    test_share: float
    frames_per_second: float
    crops_per_track: int
    scope_period: Period | None
    people_media_included: bool
    labels_changed_today: int
    blanked_values: int
    has_test_stations: bool
    observations: frozenset[ObservationId]
    generated_by: PersonId
    stations: frozenset[StationId]
    fields: frozenset[ObservationFieldId]
    surveys: frozenset[SurveyId]
    scope_deployments: frozenset[DeploymentId]
    excluded_media: frozenset[MediaId]
    line: LineId
    parent: DatasetVersionId | None
    retraining_request: RetrainingRequestId | None


@dataclass(frozen=True, slots=True)
class CarriedRow:
    """A field that a version carries.

    Attributes:
        field: The observation field, a target of the version or a field that rides along.
        is_target: Whether the version learns it.
        agreement: The agreement measured on it, or None when none was measured.
    """

    field: ObservationFieldId
    is_target: bool
    agreement: float | None


@dataclass(frozen=True, slots=True)
class DetectorRow:
    """A detector that drew boxes of a version, at one threshold.

    Attributes:
        detector: The model that drew the boxes, which the module's file may no longer hold.
        name: Its name, or an empty text when its row left the file.
        threshold: The detection threshold it drew at.
        sequences_drawn: The sequences it drew boxes in.
    """

    detector: ModelId
    name: str
    threshold: float
    sequences_drawn: int


def _uuids(column: object) -> list[uuid.UUID]:
    """Read a column that keeps a set of identifiers as a JSON list of texts."""
    return [uuid.UUID(text) for text in json.loads(str(column))]


def _period(column: object) -> Period | None:
    """Read the scope's period, kept as the JSON of an interval of days."""
    if column is None:
        return None
    plain = json.loads(str(column))
    return Period(
        start=dt.date.fromisoformat(plain["start"]), end=dt.date.fromisoformat(plain["end"])
    )


def _version_row(row: tuple[object, ...]) -> VersionRow:
    """Build a version from the columns that ``_COLUMNS`` names, in that order."""
    found = dict(zip(_COLUMNS, row, strict=True))
    parent, request = found["parent"], found["retraining_request"]
    return VersionRow(
        id=DatasetVersionId(uuid.UUID(str(found["id"]))),
        number=int(str(found["number"])),
        name=str(found["name"]),
        saved_at=dt.datetime.fromisoformat(str(found["saved_at"])),
        hash=str(found["hash"]),
        evidence_level=EvidenceLevel(str(found["evidence_level"])),
        frames_per_second=float(str(found["frames_per_second"])),
        crops_per_track=int(str(found["crops_per_track"])),
        test_share=float(str(found["test_share"])),
        people_media_included=bool(found["people_media_included"]),
        scope_period=_period(found["scope_period"]),
        labels_changed_today=int(str(found["labels_changed_today"])),
        blanked_values=int(str(found["blanked_values"])),
        has_test_stations=bool(found["has_test_stations"]),
        observations=frozenset(ObservationId(each) for each in _uuids(found["observations"])),
        generated_by=PersonId(uuid.UUID(str(found["generated_by"]))),
        stations=frozenset(StationId(each) for each in _uuids(found["stations"])),
        fields=frozenset(ObservationFieldId(each) for each in _uuids(found["fields"])),
        surveys=frozenset(SurveyId(each) for each in _uuids(found["surveys"])),
        scope_deployments=frozenset(
            DeploymentId(each) for each in _uuids(found["scope_deployments"])
        ),
        excluded_media=frozenset(MediaId(each) for each in _uuids(found["excluded_media"])),
        line=LineId(uuid.UUID(str(found["line"]))),
        parent=None if parent is None else DatasetVersionId(uuid.UUID(str(parent))),
        retraining_request=None
        if request is None
        else RetrainingRequestId(uuid.UUID(str(request))),
    )


class VersionReads:
    """Reads the rows of the dataset versions that the lists and the summary show."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which these reads only read.

        Args:
            own: The module's own file.
        """
        self._connection: sqlite3.Connection = own.connection

    def _rows(self, where: str, parameters: tuple[str, ...] = ()) -> list[VersionRow]:
        """Read the versions that a clause of this file picks.

        Args:
            where: A clause written in this file, with a ``?`` for each parameter and an order.
            parameters: The values of the clause's ``?``.

        Returns:
            The versions, in the clause's order.
        """
        query = _SELECT_VERSION + where
        return [_version_row(row) for row in self._connection.execute(query, parameters)]

    def all(self) -> list[VersionRow]:
        """List every version that no counted removal names, the newest first.

        Returns:
            The versions, by the time they were saved and then by identifier, so two versions
            saved at one instant keep one order.
        """
        return self._rows(_NEWEST_FIRST)

    def version(self, version: DatasetVersionId) -> VersionRow:
        """Read one version that no counted removal names.

        Args:
            version: A version that exists (P2).

        Returns:
            Its row.

        Raises:
            UnknownIdentifierError: When no such version exists, so the local API answers 404.
        """
        found = self._rows(_ONE_OF_THEM, (str(version),))
        if not found:
            message = f"no dataset version {version}"
            raise UnknownIdentifierError(message)
        return found[0]

    def last_of(self, line_name: str) -> VersionRow:
        """Read the newest version of a line.

        Args:
            line_name: The name of a line that exists (P2).

        Returns:
            The version with the highest number that no counted removal names.

        Raises:
            UnknownIdentifierError: When no line has the name or the line holds no version, so
                the local API answers 404.
        """
        found = self._rows(_OF_LINE, (line_name,))
        if not found:
            message = f"no line named {line_name} holds a version"
            raise UnknownIdentifierError(message)
        return found[0]

    def line_name(self, line: LineId) -> str:
        """Read a line's name.

        Args:
            line: A line that holds at least one version.

        Returns:
            Its name.
        """
        row = self._connection.execute(
            "SELECT name FROM line_of_versions WHERE id = ?", (str(line),)
        ).fetchone()
        return str(row[0])

    def replaced_line(self, line: LineId) -> str | None:
        """Name the earlier line that a line replaces, when a fresh draw on a scope started it.

        A fresh draw on a scope that an earlier line already used starts a new line, and its
        scores do not compare with the earlier line's (D-631, D-643).

        Args:
            line: A line of the module's file.

        Returns:
            The name of the line drawn on the same scope just before it, or None for the first.
        """
        row = self._connection.execute(
            "SELECT earlier.name FROM line_of_versions AS line"
            " JOIN line_of_versions AS earlier ON earlier.scope = line.scope"
            " AND earlier.number_on_scope < line.number_on_scope WHERE line.id = ?"
            " ORDER BY earlier.number_on_scope DESC",
            (str(line),),
        ).fetchone()
        return None if row is None else str(row[0])

    def name_of(self, version: DatasetVersionId) -> str | None:
        """Read a version's name, a removed version's included.

        Args:
            version: The version, such as a parent.

        Returns:
            Its name, or None when no row of the file holds it.
        """
        row = self._connection.execute(
            "SELECT name FROM dataset_version WHERE id = ?", (str(version),)
        ).fetchone()
        return None if row is None else str(row[0])

    def parent_of(self, version: DatasetVersionId) -> VersionRow | None:
        """Read the version that a version extends, a removed one's included.

        Args:
            version: The parent's identifier.

        Returns:
            The parent, or None when no row of the file holds it.
        """
        found = self._rows("id = ?", (str(version),))
        return found[0] if found else None

    def carried(self, version: DatasetVersionId) -> list[CarriedRow]:
        """List the fields of a version, the targets and the carried.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            Each field with whether it is a target and the agreement measured on it, by field.
        """
        rows = self._connection.execute(
            "SELECT field, is_target, agreement FROM carried_field WHERE dataset_version = ?"
            " ORDER BY field",
            (str(version),),
        ).fetchall()
        return [
            CarriedRow(
                ObservationFieldId(uuid.UUID(row[0])),
                bool(row[1]),
                None if row[2] is None else float(row[2]),
            )
            for row in rows
        ]

    def excluded(self, version: DatasetVersionId) -> list[tuple[MediaId, MediaExclusionReason]]:
        """List the media that a version leaves out, with the reason of each.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            Each medium and its reason, by medium.
        """
        rows = self._connection.execute(
            "SELECT medium, reason FROM excluded_medium WHERE dataset_version = ? ORDER BY medium",
            (str(version),),
        ).fetchall()
        return [(MediaId(uuid.UUID(row[0])), MediaExclusionReason(row[1])) for row in rows]

    def held(self, version: DatasetVersionId) -> dict[MediaId, StationId]:
        """Give each medium that a version holds with the station it stood at when saved.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            Each held medium with the station it stood at when the version was saved.
        """
        rows = self._connection.execute(
            "SELECT medium, station_when_saved FROM held_medium WHERE dataset_version = ?",
            (str(version),),
        ).fetchall()
        return {MediaId(uuid.UUID(row[0])): StationId(uuid.UUID(row[1])) for row in rows}

    def detectors(self, version: DatasetVersionId) -> list[DetectorRow]:
        """List the detectors that drew the boxes of a version, the busiest first.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            Each detector with its name and threshold.
        """
        rows = self._connection.execute(
            "SELECT use.detector, model.name, use.detection_threshold, use.sequences_drawn"
            " FROM detector_use AS use LEFT JOIN model ON model.id = use.detector"
            " WHERE use.dataset_version = ? ORDER BY use.sequences_drawn DESC, use.detector",
            (str(version),),
        ).fetchall()
        return [
            DetectorRow(
                ModelId(uuid.UUID(row[0])), "" if row[1] is None else str(row[1]), row[2], row[3]
            )
            for row in rows
        ]

    def runs(self, version: DatasetVersionId) -> tuple[RunOfVersion, ...]:
        """List the training runs that name a version, with the model each one made.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            The runs in the order they were configured.
        """
        rows = self._connection.execute(
            "SELECT run.id, model.name, model.state FROM training_run AS run"
            " LEFT JOIN model ON model.id = run.model WHERE run.dataset_version = ?"
            " ORDER BY run.configured_at, run.id",
            (str(version),),
        ).fetchall()
        return tuple(
            RunOfVersion(
                run=TrainingRunId(uuid.UUID(row[0])),
                model=None if row[1] is None else str(row[1]),
                model_state=None if row[2] is None else ModelState(row[2]),
            )
            for row in rows
        )

    def evaluations(self, version: DatasetVersionId) -> list[tuple[EvaluationId, str]]:
        """List the evaluations that rest on a version, with the model each one judged.

        Args:
            version: A version that exists, which the caller read from the file.

        Returns:
            Each evaluation and its model's name, in the order they ran.
        """
        rows = self._connection.execute(
            "SELECT evaluation.id, model.name FROM evaluation JOIN model"
            " ON model.id = evaluation.model WHERE evaluation.dataset_version = ?"
            " ORDER BY evaluation.ran_at, evaluation.id",
            (str(version),),
        ).fetchall()
        return [(EvaluationId(uuid.UUID(row[0])), str(row[1])) for row in rows]

    def request(self, request: RetrainingRequestId) -> AttendedRequest:
        """Read a retraining request with the reasons that the practitioner gave.

        The reason is the reasons of the request's first scope, which the practitioner gave when
        she triggered it. A request with no scope row gives its summary.

        Args:
            request: A retraining request that a version follows, which Models and datasets holds.

        Returns:
            The request and its reason.
        """
        row = self._connection.execute(
            "SELECT COALESCE((SELECT reasons FROM retraining_scope WHERE request = ?"
            " ORDER BY added_at, id LIMIT 1), (SELECT summary FROM retraining_request"
            " WHERE id = ?), '')",
            (str(request), str(request)),
        ).fetchone()
        return AttendedRequest(request=request, reason=str(row[0]))

    def no_longer_in_use(self, version: VersionRow) -> bool:
        """Tell whether a version is no longer in use (D-561).

        Args:
            version: A version of the file, with its number and its line.

        Returns:
            True when no current or accepted model trained on it, no evaluation of such a model
            rests on it, and a newer version of its line exists.
        """
        row = self._connection.execute(
            _NO_LONGER_IN_USE,
            {"v": str(version.id), "line": str(version.line), "number": version.number},
        ).fetchone()
        return bool(row[0])
