"""What an export reads from the other modules' files: one DuckDB session, typed rows out.

The export is a transaction script over DuckDB. DuckDB opens each module's SQLite file read-only
and names it after its module, so one query joins the Field register, Media and Annotation
(D-1050, D-1057, ADR-0014). Each query takes its identifiers as one list parameter, so no text of
a request enters a statement. The rows come out as the frozen classes of ``pacha.publication.rows``,
which a builder of the package reads without touching a file again.

The observations at the level «Final fields» come from what Annotation kept: the values that each
field took when it became Final, and ``final_kind`` and ``final_number`` of the field. Publication
counts no answer, since the consensus rule exists once (D-1046).
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Final, cast

import duckdb

from pacha.publication.observations import observations_of
from pacha.publication.rows import (
    CameraRow,
    DeploymentRow,
    FieldFacts,
    FieldValues,
    MediumRow,
    PackageSources,
    SequenceRow,
    StationRow,
    TrackRow,
    ValueFacts,
)
from pacha.publication.scope import (
    Cut,
    cut_to_period,
    deployments_by_design,
    other_designs,
    period_window,
)
from pacha.shared_kernel.dtos import ExportScope, Period, Position
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    FieldReaders,
    FieldState,
    FileState,
    FinalKind,
    InterfaceLanguage,
    MediaKind,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.files import from_column
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import AnalysisFiles

type _Row = dict[str, object]

_HOLDERS: Final = """
SELECT survey, deployment FROM field_register.survey_deployments
WHERE list_contains(?::VARCHAR[], survey)
"""
# A deployment that a coordinator deleted goes into no package, and its media and observations
# stop counting with it (D-390). The query joins the camera and the station that the deployment
# names, and the make and the model by a left join, since a camera may have none of them.
_DEPLOYMENTS: Final = """
SELECT d.id, d.code, d.period, d.utc_offset, d.camera_delay, d.camera_height, d.camera_tilt,
  d.camera_heading, d.detection_distance, d.timestamp_issues, d.bait_use, d.feature_type,
  c.identifier AS camera, mk.name AS make, md.name AS model,
  s.id AS station, s.code AS station_code, s.location_name, s.position, s.generalised_position,
  s.protected_since, s.random_code
FROM field_register.deployment d
JOIN field_register.camera c ON c.id = d.camera
LEFT JOIN field_register.camera_make mk ON mk.id = c.camera_make
LEFT JOIN field_register.camera_model md ON md.id = c.camera_model
JOIN field_register.station s ON s.id = d.station
WHERE d.deleted_at IS NULL AND list_contains(?::VARCHAR[], d.id)
"""
# A medium in «Papelera» or marked «borrado» goes into no package, as a file or as a row (D-956,
# D-968), so the read leaves it out and no builder has to remember.
_MEDIA: Final = """
SELECT cm.id, cm.deployment, cm.sequence, cm.file_name, cm.capture_method, cm.timestamp,
  m.kind, m.file_state, m.file_public, cm.store_path, cm.time_unrecoverable, cm.carries_gps
FROM media.card_medium cm
JOIN media.media m ON m.id = cm.id
WHERE list_contains(?::VARCHAR[], cm.deployment) AND m.file_state NOT IN (?, ?)
"""
# Annotation keeps the mark, one row for each answer or proposal that set it. A medium is marked
# while one row stays unlifted, and a later answer adds a row (D-966).
_MARKED: Final = """
SELECT DISTINCT medium AS id FROM annotation.not_public_mark
WHERE lifted = 0 AND list_contains(?::VARCHAR[], medium)
"""
_TRACKS: Final = """
SELECT t.id, t.sequence, t."number", t.kind, i.code AS individual
FROM annotation.track t LEFT JOIN annotation.individual i ON i.id = t.individual
WHERE list_contains(?::VARCHAR[], t.sequence)
"""
# A restricted field stays out of every package (D-360, D-955), and only a Final field gives
# values at this level.
_FINAL_FIELDS: Final = """
SELECT f.id, f.sequence, f.track, f.final_kind, f.final_number,
  fld.id AS field, fld.name, fld.camtrap_column AS "column", fld.has_standard_column AS standard
FROM annotation.field_of_a_sequence f
JOIN annotation.observation_field fld ON fld.id = f.field
WHERE f.state = ? AND fld.readers = ? AND list_contains(?::VARCHAR[], f.sequence)
"""
_FINAL_VALUES: Final = """
SELECT v.field_of_a_sequence AS id, fv.id AS value, fv.name, fv.camtrap_term AS term,
  sp.scientific_name
FROM annotation.field_of_a_sequence_final_values v
JOIN annotation.field_value fv ON fv.id = v.field_value
LEFT JOIN annotation.species sp ON sp.id = fv.id
WHERE list_contains(?::VARCHAR[], v.field_of_a_sequence)
"""


@dataclasses.dataclass(frozen=True, slots=True)
class _Reads:
    """Everything that one session read, which the package of each design picks from.

    Attributes:
        designs_of: The designs of the packages that hold each deployment of the scope.
        deployments: The deployments that the period left, cut to it.
        media: The media of those deployments that a package may name.
        sequences: The sequences of those media.
        tracks: The tracks of those sequences.
        fields: What each Final field of those sequences took.
    """

    designs_of: Mapping[DeploymentId, frozenset[SamplingDesign]]
    deployments: Mapping[DeploymentId, DeploymentRow]
    media: Sequence[MediumRow]
    sequences: Sequence[SequenceRow]
    tracks: Sequence[TrackRow]
    fields: Sequence[FieldValues]


def read_packages(
    files: AnalysisFiles,
    scope: ExportScope,
    designs: Mapping[SamplingDesign, frozenset[SurveyId]],
) -> dict[SamplingDesign, PackageSources]:
    """Read the deployments, media and Final observations of the scope, one package for each design.

    The files must hold the Field register, Media and Annotation. Each deployment goes once into
    the package of each design that reaches it, and its row names the other designs (UC-11
    main.1). A period cuts the deployments' dates and keeps the media taken inside it (D-764).

    Args:
        files: The modules' files, opened read-only.
        scope: The surveys, deployments and period that the coordinator chose.
        designs: The surveys of each design that the scope reaches, as
            ``DeploymentView.sampling_designs_of`` groups them (D-766).

    Returns:
        The sources of the package of each design that the scope reaches. A package that no
        deployment reaches, or that the period cut away, holds no deployment, medium or
        observation.
    """
    with files.reading() as connection:
        reached = [survey for surveys in designs.values() for survey in surveys]
        holders = _holders(connection, reached)
        by_design = deployments_by_design(designs, holders, scope)
        designs_of = other_designs(by_design)
        wanted = {deployment for found in by_design.values() for deployment in found}
        deployments = _deployments(connection, wanted, scope.period)
        media = _media(connection, deployments, scope.period)
        sequences = _sequences(media)
        tracks = _tracks(connection, sequences)
        fields = _final_fields(connection, sequences)
    reads = _Reads(designs_of, deployments, media, sequences, tracks, fields)
    return {
        design: _package(reads, design, designs[design], found)
        for design, found in by_design.items()
    }


def _package(
    reads: _Reads,
    design: SamplingDesign,
    surveys: frozenset[SurveyId],
    found: Iterable[DeploymentId],
) -> PackageSources:
    """Pick from the reads what one design's package holds, and name its other packages."""
    own = [
        dataclasses.replace(
            reads.deployments[deployment], also_in=reads.designs_of[deployment] - {design}
        )
        for deployment in found
        if deployment in reads.deployments
    ]
    own.sort(key=lambda row: (row.code, str(row.id)))
    held = {row.id for row in own}
    own_media = [item for item in reads.media if item.deployment in held]
    own_sequences = [item for item in reads.sequences if item.deployment in held]
    observations = observations_of(own_sequences, reads.tracks, reads.fields)
    return PackageSources(
        design=design,
        surveys=surveys,
        deployments=tuple(own),
        media=tuple(own_media),
        sequences=tuple(own_sequences),
        observations=tuple(observations),
    )


def _named(connection: duckdb.DuckDBPyConnection, query: str, *parameters: object) -> list[_Row]:
    cursor = connection.execute(query, list(parameters))
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _listed(identifiers: Iterable[object]) -> list[str]:
    """Write identifiers as the one list parameter that a query's ``list_contains`` reads."""
    return sorted({str(identifier) for identifier in identifiers})


def _holders(
    connection: duckdb.DuckDBPyConnection, surveys: Iterable[SurveyId]
) -> list[tuple[SurveyId, DeploymentId]]:
    rows = _named(connection, _HOLDERS, _listed(surveys))
    return [
        (SurveyId(_uuid(row["survey"])), DeploymentId(_uuid(row["deployment"]))) for row in rows
    ]


def _deployments(
    connection: duckdb.DuckDBPyConnection, wanted: Iterable[DeploymentId], days: Period | None
) -> dict[DeploymentId, DeploymentRow]:
    """Read the deployments and cut them to the period; one that lies outside it is left out."""
    rows: dict[DeploymentId, DeploymentRow] = {}
    for row in _named(connection, _DEPLOYMENTS, _listed(wanted)):
        offset = _duration(row["utc_offset"])
        dates = cast(
            "Interval[dt.datetime]", from_column(Interval[dt.datetime], str(row["period"]))
        )
        cut = cut_to_period(dates, offset, days)
        if cut is not None:
            made = _deployment(row, offset, cut)
            rows[made.id] = made
    return rows


def _deployment(row: _Row, offset: dt.timedelta, cut: Cut) -> DeploymentRow:
    return DeploymentRow(
        id=DeploymentId(_uuid(row["id"])),
        code=str(row["code"]),
        period=cut.period,
        partial=cut.partial,
        also_in=frozenset(),
        utc_offset=offset,
        camera=CameraRow(
            identifier=str(row["camera"]),
            make=_maybe(_text, row["make"]),
            model=_maybe(_text, row["model"]),
            delay=_maybe(_duration, row["camera_delay"]),
            height=_maybe(_number, row["camera_height"]),
            tilt=_maybe(_number, row["camera_tilt"]),
            heading=_maybe(_number, row["camera_heading"]),
            detection_distance=_maybe(_number, row["detection_distance"]),
        ),
        station=StationRow(
            id=StationId(_uuid(row["station"])),
            code=str(row["station_code"]),
            location_name=_maybe(_text, row["location_name"]),
            position=_maybe(_position, row["position"]),
            generalised_position=_maybe(_position, row["generalised_position"]),
            protected=row["protected_since"] is not None,
            random_code=_maybe(_text, row["random_code"]),
        ),
        timestamp_issues=bool(row["timestamp_issues"]),
        bait_use=bool(row["bait_use"]),
        feature_type=_maybe(_text, row["feature_type"]),
    )


def _media(
    connection: duckdb.DuckDBPyConnection,
    deployments: Mapping[DeploymentId, DeploymentRow],
    days: Period | None,
) -> list[MediumRow]:
    """Read the media of the deployments that a package may name, in the period when one is set."""
    without_file = [FileState.IN_THE_RECYCLE_BIN.value, FileState.ERASED.value]
    rows = _named(connection, _MEDIA, _listed(deployments), *without_file)
    marked = {_uuid(row["id"]) for row in _named(connection, _MARKED, _listed(_medium_ids(rows)))}
    media = [_medium(row, marked) for row in rows]
    if days is not None:
        media = [item for item in media if _in_period(item, deployments[item.deployment], days)]
    return sorted(media, key=lambda item: (item.timestamp, str(item.id)))


def _medium_ids(rows: Iterable[_Row]) -> list[object]:
    return [row["id"] for row in rows]


def _in_period(medium: MediumRow, deployment: DeploymentRow, days: Period) -> bool:
    """Tell whether the medium was taken in the period, by the clock of its deployment (D-764)."""
    first, last = period_window(days, deployment.utc_offset)
    return first <= medium.timestamp <= last


def _medium(row: _Row, marked: set[uuid.UUID]) -> MediumRow:
    identifier = _uuid(row["id"])
    return MediumRow(
        id=MediaId(identifier),
        deployment=DeploymentId(_uuid(row["deployment"])),
        sequence=SequenceId(_uuid(row["sequence"])),
        file_name=str(row["file_name"]),
        capture_method=CaptureMethod(str(row["capture_method"])),
        timestamp=_instant(row["timestamp"]),
        kind=MediaKind(str(row["kind"])),
        file_state=FileState(str(row["file_state"])),
        file_public=bool(row["file_public"]),
        marked_not_public=identifier in marked,
        store_path=str(row["store_path"]),
        time_unrecoverable=bool(row["time_unrecoverable"]),
        carries_gps=bool(row["carries_gps"]),
    )


def _sequences(media: Iterable[MediumRow]) -> list[SequenceRow]:
    """Group the media by sequence: its moments are those of its first and last medium."""
    grouped: dict[SequenceId, list[MediumRow]] = defaultdict(list)
    for item in media:
        grouped[item.sequence].append(item)
    sequences = [
        SequenceRow(
            id=sequence,
            deployment=found[0].deployment,
            start=found[0].timestamp,
            end=found[-1].timestamp,
            media=tuple(item.id for item in found),
        )
        for sequence, found in grouped.items()
    ]
    return sorted(sequences, key=lambda item: (item.start, str(item.id)))


def _tracks(
    connection: duckdb.DuckDBPyConnection, sequences: Iterable[SequenceRow]
) -> list[TrackRow]:
    rows = _named(connection, _TRACKS, _listed(item.id for item in sequences))
    return [
        TrackRow(
            id=TrackId(_uuid(row["id"])),
            sequence=SequenceId(_uuid(row["sequence"])),
            number=int(str(row["number"])),
            kind=TrackKind(str(row["kind"])),
            individual=_maybe(_text, row["individual"]),
        )
        for row in rows
    ]


def _final_fields(
    connection: duckdb.DuckDBPyConnection, sequences: Iterable[SequenceRow]
) -> list[FieldValues]:
    """Read what each Final field of the sequences took, from the rows that Annotation keeps."""
    rows = _named(
        connection,
        _FINAL_FIELDS,
        FieldState.FINAL.value,
        FieldReaders.EVERY_MEMBER.value,
        _listed(item.id for item in sequences),
    )
    values = _final_values(connection, (_uuid(row["id"]) for row in rows))
    return [
        FieldValues(
            sequence=SequenceId(_uuid(row["sequence"])),
            track=_maybe(lambda text: TrackId(_uuid(text)), row["track"]),
            field=FieldFacts(
                id=ObservationFieldId(_uuid(row["field"])),
                name=_english(row["name"]),
                column=_maybe(_text, row["column"]),
                standard=bool(row["standard"]),
            ),
            kind=FinalKind(str(row["final_kind"])),
            number=_maybe(_number, row["final_number"]),
            values=tuple(values.get(FieldOfASequenceId(_uuid(row["id"])), [])),
        )
        for row in rows
    ]


def _final_values(
    connection: duckdb.DuckDBPyConnection, fields: Iterable[uuid.UUID]
) -> dict[FieldOfASequenceId, list[ValueFacts]]:
    found: dict[FieldOfASequenceId, list[ValueFacts]] = defaultdict(list)
    for row in _named(connection, _FINAL_VALUES, _listed(fields)):
        found[FieldOfASequenceId(_uuid(row["id"]))].append(
            ValueFacts(
                id=FieldValueId(_uuid(row["value"])),
                name=_english(row["name"]),
                term=_maybe(_text, row["term"]),
                scientific_name=_maybe(_text, row["scientific_name"]),
            )
        )
    return found


def _english(text: object) -> str:
    """Read a multilingual text in English, or in its original language without a translation."""
    name = json.loads(str(text))
    translated = name["translations"].get(InterfaceLanguage.ENGLISH.value)
    return str(translated or name["original"])


def _uuid(value: object) -> uuid.UUID:
    return uuid.UUID(str(value))


def _instant(value: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(value))


def _number(value: object) -> float:
    return float(str(value))


def _text(value: object) -> str:
    return str(value)


def _duration(value: object) -> dt.timedelta:
    return dt.timedelta(microseconds=int(str(value)))


def _position(value: object) -> Position:
    return Position.model_validate_json(str(value))


def _maybe[T](read: Callable[[object], T], value: object) -> T | None:
    """Read a column that may be empty: None stays None, anything else goes through ``read``."""
    return None if value is None else read(value)
