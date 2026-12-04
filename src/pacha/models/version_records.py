"""The records of dataset versions, and how each becomes rows (UC-08, D-1056).

A version is one record that holds its whole draw: the line it joins, its numbers, its split, its
media and its answers. Its handler writes the version's row and the rows of its parts, so another
computer that receives the record holds the same version (D-265, D-580). A line, a begun version
and each removal are records of their own. A removal never changes the row it names: a reader
filters the rows that a removal names, so a removal that the arrival check refuses removes only its
own row and the version or the begun version stays (D-228, D-370).

Each handler writes the same rows after a second handing (C52 of D-1079): it keeps the record
under its identifier and replaces the rows that follow from it. Version 1 is the only version of
each type so far, so each type has one reader (D-1093).
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from typing import Final

from pydantic import JsonValue

from pacha.models.datasets import (
    BegunVersionId,
    DatasetDraft,
    DatasetSettings,
    LineId,
    manifest_hash,
)
from pacha.models.records import ActTable, read_body
from pacha.shared_kernel.dtos import DatasetRequest, Period
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    EvidenceLevel,
    MediaExclusionReason,
    PeopleMediaChoice,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    DetectorId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    RetrainingRequestId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Fingerprint, Interval


class LineBody(FrozenModel):
    """The body of a LineOfVersions record (Q1 to Q3 of generate_dataset_version).

    Attributes:
        id: The line.
        name: The line's name, which no other line of the organisation has (C75).
        organisation: The organisation that owns it (A190).
        scope: The key of the scope that the line was drawn on, which fixes the random order
            together with the settings and the line's number (D-906).
        number_on_scope: The line's number among the lines drawn on that scope, from 1.
    """

    id: LineId
    name: str
    organisation: OrganisationId
    scope: str
    number_on_scope: int


class PlacementBody(FrozenModel):
    """One station's place in a version's split (A170).

    Attributes:
        station: The station.
        group: Its group of the five; the held-back stations are group 1 (D-658).
        draw_order: Its place in the random order.
        draw: The draw of a station that is new to an extending version (D-630).
        follows: The station that a new station follows to its side of the split, because both
            share near-identical media; None for any other station (UC-08 V4.2, A227).
    """

    station: StationId
    group: int
    draw_order: int
    draw: float | None
    follows: StationId | None


class HeldMediumBody(FrozenModel):
    """One medium as a version holds it (A172).

    Attributes:
        medium: The medium.
        station: The station it stood at when the version was saved.
        survey: The survey of its deployment; None for a deployment with no survey (D-986).
    """

    medium: MediaId
    station: StationId
    survey: SurveyId | None


class ExcludedMediumBody(FrozenModel):
    """One medium that a version leaves out (A246).

    Attributes:
        medium: The medium.
        reason: Why the version leaves it out.
    """

    medium: MediaId
    reason: MediaExclusionReason


class DecisionBody(FrozenModel):
    """What a person decided for one category (A251).

    Attributes:
        category: The category, a value of a target field.
        action: The decision.
    """

    category: FieldValueId
    action: CategoryAction


class CarriedFieldBody(FrozenModel):
    """One field that a version carries (A171).

    Attributes:
        field: The field.
        is_target: Whether the version learns it; a field that rides along is no target (D-640).
    """

    field: ObservationFieldId
    is_target: bool


class DetectorUseBody(FrozenModel):
    """One detector at one threshold, as it drew the boxes of a version (C114, D-965).

    Attributes:
        detector: The detector.
        threshold: The detection threshold.
        sequences_drawn: The sequences it drew.
    """

    detector: DetectorId
    threshold: float
    sequences_drawn: int


class VersionBody(FrozenModel):
    """The body of a DatasetVersion record: the version and every part of it (Q4 to Q31).

    The name and the number are not part of the manifest that the hash covers, so a renumbering on
    arrival leaves the hash as it is (D-629, D-906).

    Attributes:
        id: The version.
        line: The line that holds it.
        line_name: The line's name, so that the version's name follows from its own record.
        number: The version's number in its line, counting from v1 (D-643).
        saved_at: When the version was saved, by the trusted clock (D-371).
        hash: The hash of its manifest, which identifies it.
        seed: The seed of the random order that its stations were drawn in.
        evidence_level: The evidence level of the request.
        frames_per_second: The frames taken from videos, a setting of the organisation (D-554).
        crops_per_track: The most crops taken from a track (D-554).
        test_share: The share of the tracks that the held-back stations hold.
        minimum_held_back_stations: The fewest stations that the split had to hold back.
        people_media_included: Whether the version includes the media that show people.
        scope_period: The period that the person gave as scope, if she gave one.
        training_crop_cap: The cap that she put on the larger categories, if she put one.
        generated_by: The person who generated it (A169).
        parent: The version that it extends; None for a version drawn afresh (A168).
        retraining_request: The retraining request that it follows (A174).
        observations: The answers of people that the scope and the evidence level select (A23).
        stations: The stations of the scope (A170).
        held_back: The deployments at the held-back stations.
        scope_deployments: The deployments of the scope.
        surveys: The surveys of the scope.
        placements: The placement of each station; empty for a version with no fair split.
        carried_fields: Each carried field (A171).
        held_media: Each held medium with its station (A172).
        excluded_media: Each medium that the version leaves out, with the reason (A246).
        decisions: What the person decided for each category (A251).
        detector_uses: Each detector that drew boxes of the version (A240).
    """

    id: DatasetVersionId
    line: LineId
    line_name: str
    number: int
    saved_at: dt.datetime
    hash: Fingerprint
    seed: int
    evidence_level: EvidenceLevel
    frames_per_second: float
    crops_per_track: int
    test_share: float
    minimum_held_back_stations: int
    people_media_included: bool
    scope_period: Period | None
    training_crop_cap: int | None
    generated_by: PersonId
    parent: DatasetVersionId | None
    retraining_request: RetrainingRequestId | None
    observations: frozenset[ObservationId]
    stations: frozenset[StationId]
    held_back: frozenset[DeploymentId]
    scope_deployments: frozenset[DeploymentId]
    surveys: frozenset[SurveyId]
    placements: tuple[PlacementBody, ...]
    carried_fields: tuple[CarriedFieldBody, ...]
    held_media: tuple[HeldMediumBody, ...]
    excluded_media: tuple[ExcludedMediumBody, ...]
    decisions: tuple[DecisionBody, ...]
    detector_uses: tuple[DetectorUseBody, ...]

    def as_json(self) -> dict[str, JsonValue]:
        """Give the body as JSON values, with each set sorted so the record reads the same.

        Returns:
            The body of the record.
        """
        plain = json.loads(self.model_dump_json())
        for name in ("observations", "stations", "held_back", "scope_deployments", "surveys"):
            plain[name] = sorted(plain[name])
        body: dict[str, JsonValue] = plain
        return body


@dataclass(frozen=True, slots=True)
class VersionPlan:
    """What a new version takes besides the request and the draw.

    Attributes:
        id: The new version's identifier.
        line: The line that holds it.
        line_name: The line's name.
        number: The version's number in its line.
        saved_at: When it is saved, by the trusted clock (Q7).
        settings: The settings that it takes: its parent's, or the organisation's (Q11 to Q14).
        generated_by: The person who generates it (Q18).
    """

    id: DatasetVersionId
    line: LineId
    line_name: str
    number: int
    saved_at: dt.datetime
    settings: DatasetSettings
    generated_by: PersonId


def _manifest(request: DatasetRequest, draft: DatasetDraft, plan: VersionPlan) -> dict[str, object]:
    """List what makes a version what it is, without its line's name or its number (D-629).

    Every list is sorted, so the same draw gives the same hash on every computer.
    """
    return {
        "observations": sorted(str(answer) for answer in draft.answers),
        "placements": sorted(
            [
                str(p.station),
                p.group,
                p.draw_order,
                p.draw,
                None if p.follows is None else str(p.follows),
            ]
            for p in draft.placements
        ),
        "media": sorted(
            [str(m.medium), str(m.station), None if m.survey is None else str(m.survey)]
            for m in draft.held_media
        ),
        "excluded": sorted(
            [str(medium), reason.value] for medium, reason in draft.exclusions.items()
        ),
        "targets": sorted(str(field) for field in request.target_fields),
        "carried": sorted(str(field) for field in draft.carried_fields),
        "decisions": sorted(
            [d.category.value, d.action.value, d.training_crop_cap] for d in request.decisions
        ),
        "evidence_level": request.evidence_level.value,
        "people_media": request.people_media.value,
        "seed": draft.seed,
        "frames_per_second": plan.settings.frames_per_second,
        "crops_per_track": plan.settings.crops_per_track,
        "test_share": plan.settings.test_share,
        "minimum_held_back_stations": plan.settings.minimum_held_back_stations,
        "parent": None if request.parent_version is None else str(request.parent_version),
    }


def _cap_of(request: DatasetRequest) -> int | None:
    """Give the cap that a decision puts on the larger categories, if one does (Q17)."""
    caps = [
        decision.training_crop_cap
        for decision in request.decisions
        if decision.action is CategoryAction.CAP_TRAINING_CROPS
    ]
    return next((cap for cap in caps if cap is not None), None)


def new_version_body(
    request: DatasetRequest, draft: DatasetDraft, plan: VersionPlan
) -> VersionBody:
    """Build the body of a new version's record from the request, the draw and the plan (Q4 to Q31).

    Each field enters the version as a target when the request names it and as riding along when
    only the scope carries it (D-640).

    Args:
        request: The request that the person confirmed.
        draft: The draw that the preview showed.
        plan: The version's number, time, line and settings.

    Returns:
        The body, with its hash.
    """
    targets = request.target_fields
    carried = [CarriedFieldBody(field=field, is_target=True) for field in sorted(targets, key=str)]
    carried += [
        CarriedFieldBody(field=field, is_target=False)
        for field in sorted(draft.carried_fields - targets, key=str)
    ]
    return VersionBody(
        id=plan.id,
        line=plan.line,
        line_name=plan.line_name,
        number=plan.number,
        saved_at=plan.saved_at,
        hash=manifest_hash(_manifest(request, draft, plan)),
        seed=draft.seed,
        evidence_level=request.evidence_level,
        frames_per_second=plan.settings.frames_per_second,
        crops_per_track=plan.settings.crops_per_track,
        test_share=plan.settings.test_share,
        minimum_held_back_stations=plan.settings.minimum_held_back_stations,
        people_media_included=request.people_media is PeopleMediaChoice.INCLUDE,
        scope_period=request.scope.period,
        training_crop_cap=_cap_of(request),
        generated_by=plan.generated_by,
        parent=request.parent_version,
        retraining_request=request.retraining_request,
        observations=draft.answers,
        stations=draft.stations,
        held_back=draft.held_back_deployments,
        scope_deployments=draft.deployments,
        surveys=request.scope.surveys,
        placements=tuple(
            PlacementBody(
                station=p.station,
                group=p.group,
                draw_order=p.draw_order,
                draw=p.draw,
                follows=p.follows,
            )
            for p in draft.placements
        ),
        carried_fields=tuple(carried),
        held_media=tuple(
            HeldMediumBody(medium=m.medium, station=m.station, survey=m.survey)
            for m in draft.held_media
        ),
        excluded_media=tuple(
            ExcludedMediumBody(medium=medium, reason=reason)
            for medium, reason in sorted(draft.exclusions.items(), key=lambda item: str(item[0]))
        ),
        decisions=tuple(
            DecisionBody(category=FieldValueId(uuid.UUID(d.category.value)), action=d.action)
            for d in sorted(request.decisions, key=lambda d: d.category.value)
        ),
        detector_uses=tuple(
            DetectorUseBody(
                detector=use.detector, threshold=use.threshold, sequences_drawn=use.sequences_drawn
            )
            for use in draft.detectors
        ),
    )


class BegunBody(FrozenModel):
    """The body of a BegunVersion record: who began a version, when, and which one it extends.

    Attributes:
        id: The record of the begun version, which an abandon names.
        author: The person who began it.
        began_at: When she began it, by the trusted clock (D-371).
        parent_version: The version that it extends.
        retraining_request: The retraining request that it follows, if any.
    """

    id: BegunVersionId
    author: PersonId
    began_at: dt.datetime
    parent_version: DatasetVersionId
    retraining_request: RetrainingRequestId | None


class BegunNamed(FrozenModel):
    """The body of a removal of a begun version.

    Attributes:
        begun: The begun version that the abandon removes.
    """

    begun: BegunVersionId


class VersionNamed(FrozenModel):
    """The body of a removal of a dataset version.

    Attributes:
        version: The version that its author or a coordinator deletes.
    """

    version: DatasetVersionId


class _Handler:
    """What every handler of this module holds: the connection of the subscriber's file."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, whose transaction the subscriber opens around each handing.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection


PART_TABLES: Final = (
    "station_placement",
    "carried_field",
    "held_medium",
    "excluded_medium",
    "category_decision",
    "detector_use",
)
"""The tables of a version's parts, each with the column dataset_version (A170 to A251, A240)."""

_FORGET: Final = (
    "DELETE FROM station_placement WHERE dataset_version = ?",
    "DELETE FROM carried_field WHERE dataset_version = ?",
    "DELETE FROM held_medium WHERE dataset_version = ?",
    "DELETE FROM excluded_medium WHERE dataset_version = ?",
    "DELETE FROM category_decision WHERE dataset_version = ?",
    "DELETE FROM detector_use WHERE dataset_version = ?",
    "DELETE FROM dataset_version WHERE id = ?",
)

_VERSION: Final = (
    "INSERT OR REPLACE INTO dataset_version (id, number, name, saved_at, hash, seed,"
    " evidence_level, frames_per_second, crops_per_track, test_share, minimum_held_back_stations,"
    " people_media_included, scope_period, labels_changed_today, blanked_values, has_test_stations,"
    " no_longer_in_use, training_crop_cap, agreement_rank, observations, held_back, generated_by,"
    " stations, fields, media, surveys, scope_deployments, excluded_media, decided_categories,"
    " line, parent, retraining_request, record)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 0, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?,"
    " ?, ?, ?, ?, ?, ?)"
)


def _part(version: DatasetVersionId, *keys: object) -> str:
    """Name a part's row from its version and its other end, so a second handing finds it."""
    return str(uuid.uuid5(version, "|".join(str(key) for key in keys)))


class LineHandler(_Handler):
    """Keeps a line of versions from its record (C75, D-643)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the line's row, or drop it when the arrival check refused its record.

        Args:
            record: The LineOfVersions record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The line follows from its record alone.
        body = read_body(LineBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM line_of_versions WHERE id = ?", (str(body.id),))
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO line_of_versions (id, name, organisation, scope,"
            " number_on_scope) VALUES (?, ?, ?, ?, ?)",
            (
                str(body.id),
                body.name,
                str(body.organisation),
                body.scope,
                body.number_on_scope,
            ),
        )


class VersionHandler(_Handler):
    """Keeps a dataset version and its parts from its record (UC-08 main.4, D-265)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the version's rows, or remove them when the arrival check refused the record.

        Args:
            record: The DatasetVersion record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The version follows from its record alone.
        body = read_body(VersionBody, record)
        self._forget(body.id)
        if record.verdict is Verdict.NOT_COUNTED:
            return
        held = {held.medium for held in body.held_media}
        excluded = {excluded.medium for excluded in body.excluded_media}
        period = None if body.scope_period is None else Interval(*_days(body.scope_period))
        self._connection.execute(
            _VERSION,
            (
                str(body.id),
                body.number,
                f"{body.line_name}-v{body.number}",
                to_column(body.saved_at),
                body.hash,
                body.seed,
                body.evidence_level.value,
                body.frames_per_second,
                body.crops_per_track,
                body.test_share,
                body.minimum_held_back_stations,
                int(body.people_media_included),
                to_column(period),
                int(any(placement.group == 1 for placement in body.placements)),
                body.training_crop_cap,
                to_column(body.observations),
                to_column(body.held_back),
                str(body.generated_by),
                to_column(body.stations),
                to_column(frozenset(carried.field for carried in body.carried_fields)),
                to_column(frozenset(held)),
                to_column(body.surveys),
                to_column(body.scope_deployments),
                to_column(frozenset(excluded)),
                to_column(frozenset(decision.category for decision in body.decisions)),
                str(body.line),
                None if body.parent is None else str(body.parent),
                None if body.retraining_request is None else str(body.retraining_request),
                str(record.identifier),
            ),
        )
        self._write_parts(body)

    def _forget(self, version: DatasetVersionId) -> None:
        """Remove the version's row and the rows of its parts, before they are written again."""
        for statement in _FORGET:
            self._connection.execute(statement, (str(version),))

    def _write_parts(self, body: VersionBody) -> None:
        """Write one row for each station placement, field, medium, decision and detector."""
        version = body.id
        connection = self._connection
        connection.executemany(
            'INSERT INTO station_placement (id, "group", draw_order, draw, follows,'
            " dataset_version, station) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    _part(version, "station", p.station),
                    p.group,
                    p.draw_order,
                    p.draw,
                    None if p.follows is None else _part(version, "station", p.follows),
                    str(version),
                    str(p.station),
                )
                for p in body.placements
            ],
        )
        connection.executemany(
            "INSERT INTO carried_field (id, is_target, agreement, dataset_version, field)"
            " VALUES (?, ?, NULL, ?, ?)",
            [
                (_part(version, "field", f.field), int(f.is_target), str(version), str(f.field))
                for f in body.carried_fields
            ],
        )
        connection.executemany(
            "INSERT INTO held_medium (id, station_when_saved, survey_when_saved, dataset_version,"
            " medium) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    _part(version, "medium", m.medium),
                    str(m.station),
                    None if m.survey is None else str(m.survey),
                    str(version),
                    str(m.medium),
                )
                for m in body.held_media
            ],
        )
        connection.executemany(
            "INSERT INTO excluded_medium (id, reason, dataset_version, medium) VALUES (?, ?, ?, ?)",
            [
                (_part(version, "left out", m.medium), m.reason.value, str(version), str(m.medium))
                for m in body.excluded_media
            ],
        )
        connection.executemany(
            "INSERT INTO category_decision (id, action, dataset_version, category)"
            " VALUES (?, ?, ?, ?)",
            [
                (
                    _part(version, "category", d.category),
                    d.action.value,
                    str(version),
                    str(d.category),
                )
                for d in body.decisions
            ],
        )
        connection.executemany(
            "INSERT INTO detector_use (id, detection_threshold, sequences_drawn, dataset_version,"
            " detector) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    _part(version, "detector", u.detector),
                    u.threshold,
                    u.sequences_drawn,
                    str(version),
                    str(u.detector),
                )
                for u in body.detector_uses
            ],
        )


def _days(period: Period) -> tuple[dt.date, dt.date]:
    """Give the first and the last day of a period."""
    return period.start, period.end


class BegunHandler(_Handler):
    """Keeps the record of a begun version, which another computer reads to warn (UC-08 V4.1)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the begun version's row, or drop it when the arrival check refused its record.

        Args:
            record: The BegunVersion record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The begun version follows from its record alone.
        body = read_body(BegunBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM begun_version WHERE id = ?", (str(body.id),))
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO begun_version (id, author, began_at, parent_version,"
            " retraining_request, version_name, record) VALUES (?, ?, ?, ?, ?, NULL, ?)",
            (
                str(body.id),
                str(body.author),
                to_column(body.began_at),
                str(body.parent_version),
                None if body.retraining_request is None else str(body.retraining_request),
                str(record.identifier),
            ),
        )


class BegunRemovalHandler(_Handler):
    """Keeps the removal of a begun version, which an abandon writes (UC-08 V3.1, D-228).

    The begun version's row stays, and a reader leaves out every row that a removal names, so a
    removal that the arrival check refuses brings the begun version back.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the removal's row, or drop it when the arrival check refused its record.

        Args:
            record: The BegunVersionRemoval record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The abandon shows at once, whatever the arrival.
        body = read_body(BegunNamed, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM begun_removal WHERE record = ?", (str(record.identifier),)
            )
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO begun_removal (record, begun) VALUES (?, ?)",
            (str(record.identifier), str(body.begun)),
        )


VERSION_REMOVALS: Final = ActTable(
    keep="INSERT INTO version_removal (record, version, removed_by, removed_at, counted)"
    " VALUES (?, ?, ?, ?, ?) ON CONFLICT (record) DO UPDATE SET counted = excluded.counted",
    drop="DELETE FROM version_removal WHERE record = ?",
)
"""The removals of dataset versions, which remove a version once they count (UC-08 V1, D-228)."""


class VersionRemovalHandler(_Handler):
    """Keeps the removal of a dataset version, which counts once its record arrives and passes.

    A waiting removal is kept at once, so its author sees the version go only once it counts: the
    cloud store may refuse the removal when another computer used the version meanwhile (D-370,
    UC-08 V1.1).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep, mark counted or drop the removal's row.

        Args:
            record: The DatasetVersionRemoval record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        version = read_body(VersionNamed, record).version
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(VERSION_REMOVALS.drop, (str(record.identifier),))
            return
        act = (str(record.identifier), str(version), str(record.author), to_column(record.time))
        self._connection.execute(VERSION_REMOVALS.keep, (*act, int(arrival is not None)))
