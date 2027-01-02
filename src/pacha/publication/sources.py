"""What an export reads from the other modules' files: one DuckDB session, typed rows out.

The export is a transaction script over DuckDB. The session copies the rows that a query needs
from each module's locked file into DuckDB's memory, under the module's name, so one query joins
the Field register, Media and Annotation and writes to no file (D-880, D-1050, D-1057, ADR-0014).
Each query takes its identifiers as one list parameter, so no text of a request enters a
statement. The same list picks the rows that the session copies of each large table (QA-6). The
rows come out as the frozen classes of ``pacha.publication.rows``, which a builder of the package
reads without touching a file again.

The observations come from what Annotation kept, at the level that the export asks for. At the
level «Final fields», they come from the values that each field took when it became Final, and
``final_kind`` and ``final_number`` of the field. The levels that count people's answers add the
values that the vote puts ahead on a field that is not Final, which Annotation also keeps. The
level «models only» reads the proposals of the finished runs that used the organisation's usual
settings, with their probability, and gives a label only at or above its category's threshold
(D-316). Publication counts no answer, since the consensus rule exists once (D-1046, D-530);
``pacha.publication.levels`` picks among the kept values. The behaviour spans that Annotation
keeps in force become observations of their own, and ``pacha.publication.box_rows`` reads the
boxes apart.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Final, cast

from pacha.publication.levels import (
    FieldReading,
    Outcome,
    ProposedLabel,
    model_labels,
    people_fields,
)
from pacha.publication.observations import AnimalBehaviour, observations_of
from pacha.publication.rows import (
    CameraRow,
    DeploymentRow,
    FieldFacts,
    FieldValues,
    LeftOutFacts,
    MediumRow,
    PackageSources,
    SequenceRow,
    SpanRow,
    StationRow,
    TrackRow,
    ValueFacts,
)
from pacha.publication.scope import (
    Cut,
    cut_to_period,
    deployments_by_design,
    other_designs,
)
from pacha.shared_kernel.copied_tables import CopiedTables, ScopedQuery, ScopedTable
from pacha.shared_kernel.dtos import ExportScope, Period, Position
from pacha.shared_kernel.enumerations import (
    AnswerState,
    CaptureMethod,
    EvidenceLevel,
    FieldReaders,
    FieldState,
    FileState,
    FinalKind,
    InferenceRunState,
    InterfaceLanguage,
    MediaKind,
    Role,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.files import Module, from_column
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.model_results import AutomatedCategories
from pacha.shared_kernel.periods import period_window
from pacha.shared_kernel.values import Interval

type _Row = dict[str, object]

# These tables grow with every season, so each query below names those that it reads, and the
# session copies only the rows of the query's list (QA-6). A medium's deployment stands in its row
# of card_medium, and the sequence of an answer or a proposal in its row of observation. One
# deployment reaches thousands of files, so the media of ten deployments go at once.
_CARD_MEDIA: Final = ScopedTable(Module.MEDIA, "card_medium", "deployment", at_once=10)
_MEDIA_FILES: Final = dataclasses.replace(_CARD_MEDIA, name="media", column_of="card_medium")
_OBSERVATIONS: Final = ScopedTable(Module.ANNOTATION, "observation", "sequence")
_ANSWERS: Final = ScopedTable(Module.ANNOTATION, "answer", "sequence", column_of="observation")
_MADE_PROPOSALS: Final = ScopedTable(
    Module.ANNOTATION, "proposal", "sequence", column_of="observation"
)
_SEQUENCE_FIELDS: Final = ScopedTable(Module.ANNOTATION, "field_of_a_sequence", "sequence")

_HOLDERS: Final = ScopedQuery(
    """
SELECT survey, deployment FROM field_register.survey_deployments
WHERE list_contains($listed::VARCHAR[], survey)
""",
    (),
)
# A deployment that a coordinator deleted goes into no package, and its media and observations
# stop counting with it (D-390). The query joins the camera and the station that the deployment
# names, and the make and the model by a left join, since a camera may have none of them.
_DEPLOYMENTS: Final = ScopedQuery(
    """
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
WHERE d.deleted_at IS NULL AND list_contains($listed::VARCHAR[], d.id)
""",
    (),
)
# A medium in «Papelera» or marked «borrado» goes into no package, as a file or as a row (D-956,
# D-968), so the read leaves it out and no builder has to remember.
_MEDIA: Final = ScopedQuery(
    """
SELECT cm.id, cm.deployment, cm.sequence, cm.file_name, cm.capture_method, cm.timestamp,
  m.kind, m.file_state, m.file_public, cm.store_path, cm.time_unrecoverable, cm.carries_gps
FROM media.card_medium cm
JOIN media.media m ON m.id = cm.id
WHERE list_contains($listed::VARCHAR[], cm.deployment) AND m.file_state NOT IN ($binned, $erased)
""",
    (_CARD_MEDIA, _MEDIA_FILES),
)
_WITHOUT_FILE: Final = {
    "binned": FileState.IN_THE_RECYCLE_BIN.value,
    "erased": FileState.ERASED.value,
}
"""The states of a medium that goes into no package, by the names that the queries give them."""
# Annotation keeps the mark, one row for each answer or proposal that set it. A medium is marked
# while one row stays unlifted, and a later answer adds a row (D-966).
_MARKED: Final = ScopedQuery(
    """
SELECT DISTINCT medium AS id FROM annotation.not_public_mark
WHERE lifted = 0 AND list_contains($listed::VARCHAR[], medium)
""",
    (ScopedTable(Module.ANNOTATION, "not_public_mark", "medium"),),
)
# A person answered a sequence when Annotation keeps an answer of hers in force for it. A package
# for publication keeps the files of any other sequence out, since nobody has yet said whether a
# person shows in them (UC-11 rules, D-883).
_ANSWERED: Final = ScopedQuery(
    """
SELECT DISTINCT o.sequence AS id FROM annotation.observation o
JOIN annotation.answer a ON a.id = o.id
WHERE a.state = $current AND list_contains($listed::VARCHAR[], o.sequence)
""",
    (_OBSERVATIONS, _ANSWERS),
)
# A medium in «Papelera» or erased goes into no package, so the preview counts them apart (D-956).
_TRASHED: Final = ScopedQuery(
    """
SELECT cm.deployment, cm.timestamp FROM media.card_medium cm
JOIN media.media m ON m.id = cm.id
WHERE list_contains($listed::VARCHAR[], cm.deployment) AND m.file_state IN ($binned, $erased)
""",
    (_CARD_MEDIA, _MEDIA_FILES),
)
# A track that a removal ended, or that counts on another track of the same animal, is no animal of
# the package. Annotation names both in removal_record, so the reads leave out these tracks with
# their fields, and one animal enters once (UC-02 V7.4, UC-37, UC-11).
_TRACKS_OF: Final = ScopedQuery(
    "SELECT id FROM annotation.track WHERE list_contains($listed::VARCHAR[], sequence)",
    (ScopedTable(Module.ANNOTATION, "track", "sequence"),),
)
_ENDED_TRACKS: Final = ScopedQuery(
    "SELECT removed FROM annotation.removal_record"
    " WHERE list_contains($listed::VARCHAR[], removed)",
    (ScopedTable(Module.ANNOTATION, "removal_record", "removed"),),
)
# One row for each field of a sequence, with who may read it, so the preview counts the fields that
# gave no value and the restricted fields that stay out (D-360, D-955).
_FIELD_ROWS: Final = ScopedQuery(
    """
SELECT f.sequence, f.track, fld.id AS field, fld.readers
FROM annotation.field_of_a_sequence f
JOIN annotation.observation_field fld ON fld.id = f.field
WHERE list_contains($listed::VARCHAR[], f.sequence)
""",
    (_SEQUENCE_FIELDS,),
)
_TRACKS: Final = ScopedQuery(
    """
SELECT t.id, t.sequence, t."number", t.kind, i.code AS individual
FROM annotation.track t LEFT JOIN annotation.individual i ON i.id = t.individual
WHERE list_contains($listed::VARCHAR[], t.sequence)
""",
    (ScopedTable(Module.ANNOTATION, "track", "sequence"),),
)
# A restricted field stays out of every package (D-360, D-955), and only a Final field gives
# values at this level.
_FINAL_FIELDS: Final = ScopedQuery(
    """
SELECT f.id, f.sequence, f.track, f.final_kind, f.final_number,
  fld.id AS field, fld.name, fld.camtrap_column AS "column", fld.has_standard_column AS standard
FROM annotation.field_of_a_sequence f
JOIN annotation.observation_field fld ON fld.id = f.field
WHERE f.state = $final AND fld.readers = $every_member
  AND list_contains($listed::VARCHAR[], f.sequence)
""",
    (_SEQUENCE_FIELDS,),
)
_FINAL_VALUES: Final = ScopedQuery(
    """
SELECT v.field_of_a_sequence AS id, fv.id AS value, fv.name, fv.camtrap_term AS term,
  sp.scientific_name
FROM annotation.field_of_a_sequence_final_values v
JOIN annotation.field_value fv ON fv.id = v.field_value
LEFT JOIN annotation.species sp ON sp.id = fv.id
WHERE list_contains($listed::VARCHAR[], v.field_of_a_sequence)
""",
    (ScopedTable(Module.ANNOTATION, "field_of_a_sequence_final_values", "field_of_a_sequence"),),
)
# A field of a sequence that is not Final keeps the values that its vote puts ahead, one row for
# each value (D-530). It keeps a number ahead in the field's own row.
_AHEAD_VALUES: Final = ScopedQuery(
    """
SELECT v.field_of_a_sequence AS id, fv.id AS value, fv.name, fv.camtrap_term AS term,
  sp.scientific_name
FROM annotation.field_of_a_sequence_values_ahead v
JOIN annotation.field_value fv ON fv.id = v.field_value
LEFT JOIN annotation.species sp ON sp.id = fv.id
WHERE list_contains($listed::VARCHAR[], v.field_of_a_sequence)
""",
    (ScopedTable(Module.ANNOTATION, "field_of_a_sequence_values_ahead", "field_of_a_sequence"),),
)
# The vote keeps the spans of each animal's behaviours that it put in force (D-689).
_SPANS: Final = ScopedQuery(
    """
SELECT sequence, track, value, span FROM annotation.span_in_force
WHERE list_contains($listed::VARCHAR[], sequence)
""",
    (ScopedTable(Module.ANNOTATION, "span_in_force", "sequence"),),
)
# The levels that count people's answers read every readable field of the sequences with what
# Annotation kept on it. An answer counts as the vote counts it: it arrived, it counts and it is
# the latest of its author (D-370, D-241). An expert's answer that a doubt flags gives no vote,
# so it does not make the field one that an expert answered. The detector's vote is no answer.
_READINGS: Final = ScopedQuery(
    """
WITH given AS (
  SELECT o.field_of_a_sequence AS id,
    bool_or(a.author_role IN ($expert, $specialist) AND a.flagged = 0) AS expert
  FROM annotation.observation o JOIN annotation.answer a ON a.id = o.id
  WHERE a.counted = 1 AND a.state = $current AND o.arrived_at IS NOT NULL
    AND list_contains($listed::VARCHAR[], o.sequence)
  GROUP BY o.field_of_a_sequence
)
SELECT f.id, f.sequence, f.track, f.state, f.final_kind, f.final_number, f.number_ahead,
  fld.id AS field, fld.name, fld.camtrap_column AS "column", fld.has_standard_column AS standard,
  g.id IS NOT NULL AS answered, coalesce(g.expert, false) AS expert
FROM annotation.field_of_a_sequence f
JOIN annotation.observation_field fld ON fld.id = f.field
LEFT JOIN given g ON g.id = f.id
WHERE fld.readers = $every_member AND list_contains($listed::VARCHAR[], f.sequence)
""",
    (_OBSERVATIONS, _ANSWERS, _SEQUENCE_FIELDS),
)
# The level «models only» reads the proposals of runs that finished with the organisation's usual
# settings. A recompute only its annotator sees, and a run that did not finish covers nothing
# (D-835, D-570). A proposal counts from its arrival, as an answer does (D-370). The store keeps
# every proposal with its probability and applies no threshold (UC-33), so the read hands the
# probability on, and the level compares it with the category's threshold (D-316, D-837).
_PROPOSALS: Final = ScopedQuery(
    """
SELECT o.id, o.sequence, f.track, p.proposed_by AS model, o.classification_timestamp AS made_at,
  p.classification_probability AS probability,
  fld.id AS field, fld.name, fld.camtrap_column AS "column", fld.has_standard_column AS standard
FROM annotation.proposal p
JOIN annotation.observation o ON o.id = p.id
JOIN annotation.field_of_a_sequence f ON f.id = o.field_of_a_sequence
JOIN annotation.observation_field fld ON fld.id = f.field
JOIN models.inference_run r ON r.id = p.inference_run
WHERE r.state = $finished AND r.uses_usual_settings = 1 AND o.arrived_at IS NOT NULL
  AND fld.readers = $every_member AND list_contains($listed::VARCHAR[], o.sequence)
""",
    (_MADE_PROPOSALS, _OBSERVATIONS, _SEQUENCE_FIELDS),
)
_PROPOSED_VALUES: Final = ScopedQuery(
    """
SELECT ov.observation AS id, fv.id AS value, fv.name, fv.camtrap_term AS term, sp.scientific_name
FROM annotation.observation_values ov
JOIN annotation.field_value fv ON fv.id = ov.field_value
LEFT JOIN annotation.species sp ON sp.id = fv.id
WHERE list_contains($listed::VARCHAR[], ov.observation)
""",
    (ScopedTable(Module.ANNOTATION, "observation_values", "observation"),),
)


@dataclasses.dataclass(frozen=True, slots=True)
class _PeriodSpans:
    """The behaviour spans in force, as the export's period leaves them.

    Attributes:
        inside: The spans that share an instant with the export's period, or every span when no
            period is set.
        cut_away: The behaviours of an animal whose spans all lie outside the period.
    """

    inside: Sequence[SpanRow]
    cut_away: frozenset[AnimalBehaviour]


@dataclasses.dataclass(frozen=True, slots=True)
class _Reads:  # pylint: disable=too-many-instance-attributes  # One per read that a package picks from.
    """Everything that one session read, which the package of each design picks from.

    Attributes:
        designs_of: The designs of the packages that hold each deployment of the scope.
        deployments: The deployments that the period left, cut to it.
        media: The media of those deployments that a package may name.
        sequences: The sequences of those media.
        tracks: The tracks of those sequences.
        fields: What each field of those sequences gives at the export's level.
        unclassified: The sequences that the level covers and no field classifies, which go out as
            unclassified.
        trashed: The media in «Papelera» or erased of each deployment, inside the period.
        readable: The readable fields of each sequence.
        restricted: The restricted fields of each sequence.
        spans: The behaviour spans in force, as the period leaves them.
    """

    designs_of: Mapping[DeploymentId, frozenset[SamplingDesign]]
    deployments: Mapping[DeploymentId, DeploymentRow]
    media: Sequence[MediumRow]
    sequences: Sequence[SequenceRow]
    tracks: Sequence[TrackRow]
    fields: Sequence[FieldValues]
    unclassified: frozenset[SequenceId]
    trashed: Mapping[DeploymentId, int]
    readable: Mapping[SequenceId, int]
    restricted: Mapping[SequenceId, frozenset[ObservationFieldId]]
    spans: _PeriodSpans


def read_packages(
    session: CopiedTables,
    scope: ExportScope,
    designs: Mapping[SamplingDesign, frozenset[SurveyId]],
    *,
    level: EvidenceLevel,
    automated: AutomatedCategories,
) -> dict[SamplingDesign, PackageSources]:
    """Read the deployments, media and observations of the scope, one package for each design.

    The session must hold the Field register, Media and Annotation, and Models and datasets at the
    level «models only». Each deployment goes once into the package of each design that reaches
    it, and its row names the other designs (UC-11 main.1). A period cuts the deployments' dates
    and keeps the media taken inside it (D-764).

    Args:
        session: The modules' files as they stood when the session opened, so every package holds
            the rows of one moment (UC-11 main.2, D-587).
        scope: The surveys, deployments and period that the coordinator chose.
        designs: The surveys of each design that the scope reaches, as
            ``DeploymentView.sampling_designs_of`` groups them (D-766).
        level: The level of evidence that the observations must reach (D-530, D-316). The caller
            names it, so that no export reads a level that nobody chose.
        automated: The categories that each accepted model labels by itself, each with its
            threshold, which the level «models only» reads and the other levels leave unread; pass
            ``NO_AUTOMATION`` at those. The export does not yet read them from Models and
            datasets, so the caller hands the mapping in.

    Returns:
        The sources of the package of each design that the scope reaches. A package that no
        deployment reaches, or that the period cut away, holds no deployment, medium or
        observation.
    """
    reached = [survey for surveys in designs.values() for survey in surveys]
    holders = _holders(session, reached)
    by_design = deployments_by_design(designs, holders, scope)
    reads = _read(session, by_design, scope.period, level, automated)
    return {
        design: _package(reads, design, designs[design], found, level)
        for design, found in by_design.items()
    }


def _read(
    connection: CopiedTables,
    by_design: Mapping[SamplingDesign, tuple[DeploymentId, ...]],
    period: Period | None,
    level: EvidenceLevel,
    automated: AutomatedCategories,
) -> _Reads:
    """Read, once for every package, what the deployments of the scope hold."""
    wanted = {deployment for found in by_design.values() for deployment in found}
    deployments = _deployments(connection, wanted, period)
    media = _media(connection, deployments, period)
    sequences = _sequences(media)
    ended = _ended_tracks(connection, sequences)
    fields, unclassified = _fields_at(connection, sequences, ended, level, automated)
    readable, restricted = _field_counts(connection, sequences, ended)
    return _Reads(
        designs_of=other_designs(by_design),
        deployments=deployments,
        media=media,
        sequences=sequences,
        tracks=_tracks(connection, sequences),
        fields=fields,
        unclassified=unclassified,
        trashed=_trashed(connection, deployments, period),
        readable=readable,
        restricted=restricted,
        spans=_spans(connection, sequences, deployments, period, level),
    )


def _spans(
    connection: CopiedTables,
    sequences: Iterable[SequenceRow],
    deployments: Mapping[DeploymentId, DeploymentRow],
    days: Period | None,
    level: EvidenceLevel,
) -> _PeriodSpans:
    """Read the behaviour spans in force, and set apart the behaviours that the period cuts away.

    Only people's answers give a span, so the level «models only» reads none.
    """
    if level is EvidenceLevel.MODELS_ONLY:
        return _PeriodSpans([], frozenset())
    deployment_of = {str(item.id): deployments[item.deployment] for item in sequences}
    inside: list[SpanRow] = []
    outside: set[AnimalBehaviour] = set()
    for row in connection.scoped_rows(_SPANS, _listed(deployment_of)):
        when = cast("Interval[dt.datetime]", from_column(Interval[dt.datetime], str(row["span"])))
        span = SpanRow(
            track=TrackId(_uuid(row["track"])),
            value=FieldValueId(_uuid(row["value"])),
            start=when.start,
            # The vote keeps both ends of every span, so none stays open.
            end=cast("dt.datetime", when.end),
        )
        # A sequence that straddles an edge of the period keeps only its media inside the period,
        # so a span wholly outside the period stays out too (D-764). The deployment's own dates
        # decide nothing here, because a photo taken outside them can stay in the package
        # (UC-14 E2).
        if days is None or _overlaps_period(span, deployment_of[str(row["sequence"])], days):
            inside.append(span)
        else:
            outside.add((span.track, span.value))
    # One span inside the period keeps the behaviour, with the rows of its spans inside alone.
    kept = {(span.track, span.value) for span in inside}
    return _PeriodSpans(inside, frozenset(outside - kept))


def _overlaps_period(span: SpanRow, deployment: DeploymentRow, days: Period) -> bool:
    """Tell whether a span shares an instant with the period, by the clock of its deployment."""
    first, last = period_window(days, deployment.utc_offset)
    return span.end >= first and span.start <= last


def _package(
    reads: _Reads,
    design: SamplingDesign,
    surveys: frozenset[SurveyId],
    found: Iterable[DeploymentId],
    level: EvidenceLevel,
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
    observations = observations_of(
        own_sequences,
        reads.tracks,
        reads.fields,
        unclassified=reads.unclassified,
        spans=reads.spans.inside,
        cut_away=reads.spans.cut_away,
    )
    return PackageSources(
        design=design,
        surveys=surveys,
        deployments=tuple(own),
        media=tuple(own_media),
        sequences=tuple(own_sequences),
        observations=tuple(observations),
        left_out=_left_out(reads, held, own_sequences, level),
    )


def _trashed(
    connection: CopiedTables,
    deployments: Mapping[DeploymentId, DeploymentRow],
    days: Period | None,
) -> dict[DeploymentId, int]:
    """Count the media in «Papelera» or erased that each deployment holds inside the period."""
    counts: dict[DeploymentId, int] = defaultdict(int)
    for row in connection.scoped_rows(_TRASHED, _listed(deployments), **_WITHOUT_FILE):
        deployment = DeploymentId(_uuid(row["deployment"]))
        if days is not None:
            first, last = period_window(days, deployments[deployment].utc_offset)
            if not first <= _instant(row["timestamp"]) <= last:
                continue
        counts[deployment] += 1
    return dict(counts)


def _field_counts(
    connection: CopiedTables, sequences: Iterable[SequenceRow], ended: AbstractSet[str]
) -> tuple[dict[SequenceId, int], dict[SequenceId, frozenset[ObservationFieldId]]]:
    """Count the readable fields of each sequence, and name its restricted fields."""
    readable: dict[SequenceId, int] = defaultdict(int)
    restricted: dict[SequenceId, set[ObservationFieldId]] = defaultdict(set)
    rows = connection.scoped_rows(_FIELD_ROWS, _listed(item.id for item in sequences))
    for row in _of_animals(rows, ended):
        sequence = SequenceId(_uuid(row["sequence"]))
        if str(row["readers"]) == FieldReaders.EVERY_MEMBER.value:
            readable[sequence] += 1
        else:
            restricted[sequence].add(ObservationFieldId(_uuid(row["field"])))
    return dict(readable), {sequence: frozenset(found) for sequence, found in restricted.items()}


def _left_out(
    reads: _Reads,
    held: set[DeploymentId],
    sequences: Iterable[SequenceRow],
    level: EvidenceLevel,
) -> LeftOutFacts:
    """Say what one package's reads kept out and no row of the package shows (UC-11 main.2)."""
    own = {item.id for item in sequences}
    # The level «models only» reads no field of the answers, so no field falls below it.
    below = 0
    if level is not EvidenceLevel.MODELS_ONLY:
        # Each field that gives a value is one readable row of its sequence, so a sequence holds a
        # field below the level when it has more readable rows than rows that gave a value. The
        # preview counts the sequences and not the rows, as UC-11 main.2 shows them.
        given = Counter(item.sequence for item in reads.fields if item.sequence in own)
        below = sum(1 for sequence in own if reads.readable.get(sequence, 0) > given[sequence])
    return LeftOutFacts(
        trashed_media=sum(reads.trashed.get(deployment, 0) for deployment in held),
        restricted_fields=frozenset(
            field for sequence in own for field in reads.restricted.get(sequence, ())
        ),
        sequences_below_level=below,
    )


def _listed(identifiers: Iterable[object]) -> frozenset[str]:
    """Write identifiers as the files write them, for the list of a scoped query."""
    return frozenset(str(identifier) for identifier in identifiers)


def _holders(
    connection: CopiedTables, surveys: Iterable[SurveyId]
) -> list[tuple[SurveyId, DeploymentId]]:
    rows = connection.scoped_rows(_HOLDERS, _listed(surveys))
    return [
        (SurveyId(_uuid(row["survey"])), DeploymentId(_uuid(row["deployment"]))) for row in rows
    ]


def _deployments(
    connection: CopiedTables, wanted: Iterable[DeploymentId], days: Period | None
) -> dict[DeploymentId, DeploymentRow]:
    """Read the deployments and cut them to the period; one that lies outside it is left out."""
    rows: dict[DeploymentId, DeploymentRow] = {}
    for row in connection.scoped_rows(_DEPLOYMENTS, _listed(wanted)):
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
    connection: CopiedTables,
    deployments: Mapping[DeploymentId, DeploymentRow],
    days: Period | None,
) -> list[MediumRow]:
    """Read the media of the deployments that a package may name, in the period when one is set."""
    rows = connection.scoped_rows(_MEDIA, _listed(deployments), **_WITHOUT_FILE)
    marked = {
        _uuid(row["id"]) for row in connection.scoped_rows(_MARKED, _listed(_medium_ids(rows)))
    }
    sequences = _listed(row["sequence"] for row in rows)
    answered = {
        _uuid(row["id"])
        for row in connection.scoped_rows(_ANSWERED, sequences, current=AnswerState.CURRENT.value)
    }
    media = [_medium(row, marked, answered) for row in rows]
    if days is not None:
        media = [item for item in media if _in_period(item, deployments[item.deployment], days)]
    return sorted(media, key=lambda item: (item.timestamp, str(item.id)))


def _medium_ids(rows: Iterable[_Row]) -> list[object]:
    return [row["id"] for row in rows]


def _in_period(medium: MediumRow, deployment: DeploymentRow, days: Period) -> bool:
    """Tell whether the medium was taken in the period, by the clock of its deployment (D-764)."""
    first, last = period_window(days, deployment.utc_offset)
    return first <= medium.timestamp <= last


def _medium(row: _Row, marked: set[uuid.UUID], answered: set[uuid.UUID]) -> MediumRow:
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
        answered=_uuid(row["sequence"]) in answered,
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


def _ended_tracks(connection: CopiedTables, sequences: Iterable[SequenceRow]) -> frozenset[str]:
    """Name the tracks of the sequences that are no animal of the package, as the file writes them.

    Returns:
        The tracks that a removal ended, and those that count on another track of their animal.
    """
    drawn = connection.scoped_rows(_TRACKS_OF, _listed(item.id for item in sequences))
    ended = connection.scoped_rows(_ENDED_TRACKS, _listed(row["id"] for row in drawn))
    return frozenset(str(row["removed"]) for row in ended)


def _of_animals(rows: Iterable[_Row], ended: AbstractSet[str]) -> list[_Row]:
    """Keep the rows of the whole sequence, which name no track, and of the tracks that stand."""
    return [row for row in rows if str(row["track"]) not in ended]


def _tracks(connection: CopiedTables, sequences: Iterable[SequenceRow]) -> list[TrackRow]:
    rows = connection.scoped_rows(_TRACKS, _listed(item.id for item in sequences))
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


def _fields_at(
    connection: CopiedTables,
    sequences: Iterable[SequenceRow],
    ended: AbstractSet[str],
    level: EvidenceLevel,
    automated: AutomatedCategories,
) -> tuple[list[FieldValues], frozenset[SequenceId]]:
    """Read what each field of the sequences gives at the level of evidence.

    Returns:
        The fields, and the sequences that go out as unclassified, which only the level «models
        only» names.
    """
    if level is EvidenceLevel.FINAL_FIELDS:
        return _final_fields(connection, sequences, ended), frozenset()
    if level is EvidenceLevel.MODELS_ONLY:
        labels = model_labels(_proposals(connection, sequences, ended), automated)
        return list(labels.fields), labels.unclassified
    return people_fields(level, _people_readings(connection, sequences, ended)), frozenset()


def _final_fields(
    connection: CopiedTables, sequences: Iterable[SequenceRow], ended: AbstractSet[str]
) -> list[FieldValues]:
    """Read what each Final field of the sequences took, from the rows that Annotation keeps."""
    found = connection.scoped_rows(
        _FINAL_FIELDS,
        _listed(item.id for item in sequences),
        final=FieldState.FINAL.value,
        every_member=FieldReaders.EVERY_MEMBER.value,
    )
    rows = _of_animals(found, ended)
    values = _values_of(connection, _FINAL_VALUES, (_uuid(row["id"]) for row in rows))
    return [
        FieldValues(
            sequence=SequenceId(_uuid(row["sequence"])),
            track=_track_of(row),
            field=_field_facts(row),
            kind=FinalKind(str(row["final_kind"])),
            number=_maybe(_number, row["final_number"]),
            values=tuple(values.get(_uuid(row["id"]), [])),
        )
        for row in rows
    ]


def _people_readings(
    connection: CopiedTables, sequences: Iterable[SequenceRow], ended: AbstractSet[str]
) -> list[FieldReading]:
    """Read every readable field of the sequences with what Annotation kept on it."""
    found = connection.scoped_rows(
        _READINGS,
        _listed(item.id for item in sequences),
        expert=Role.EXPERT.value,
        specialist=Role.SPECIALIST.value,
        current=AnswerState.CURRENT.value,
        every_member=FieldReaders.EVERY_MEMBER.value,
    )
    rows = _of_animals(found, ended)
    identifiers = [_uuid(row["id"]) for row in rows]
    final = _values_of(connection, _FINAL_VALUES, identifiers)
    ahead = _values_of(connection, _AHEAD_VALUES, identifiers)
    return [_reading(row, final, ahead) for row in rows]


def _reading(
    row: _Row,
    final: Mapping[uuid.UUID, list[ValueFacts]],
    ahead: Mapping[uuid.UUID, list[ValueFacts]],
) -> FieldReading:
    """Make the reading of one field: what it took if it is Final, else what its vote puts ahead."""
    identifier = _uuid(row["id"])
    number_ahead = _maybe(_number, row["number_ahead"])
    values_ahead = tuple(ahead.get(identifier, []))
    is_final = row["state"] == FieldState.FINAL.value
    leads = number_ahead is not None or bool(values_ahead)
    return FieldReading(
        sequence=SequenceId(_uuid(row["sequence"])),
        track=_track_of(row),
        field=_field_facts(row),
        final=(
            Outcome(
                FinalKind(str(row["final_kind"])),
                _maybe(_number, row["final_number"]),
                tuple(final.get(identifier, [])),
            )
            if is_final
            else None
        ),
        ahead=Outcome(FinalKind.VALUE, number_ahead, values_ahead)
        if leads and not is_final
        else None,
        answered=bool(row["answered"]),
        expert_answered=bool(row["expert"]),
    )


def _proposals(
    connection: CopiedTables, sequences: Iterable[SequenceRow], ended: AbstractSet[str]
) -> list[ProposedLabel]:
    """Read the proposals that the usual runs made on the sequences' fields."""
    found = connection.scoped_rows(
        _PROPOSALS,
        _listed(item.id for item in sequences),
        finished=InferenceRunState.FINISHED.value,
        every_member=FieldReaders.EVERY_MEMBER.value,
    )
    rows = _of_animals(found, ended)
    values = _values_of(connection, _PROPOSED_VALUES, (_uuid(row["id"]) for row in rows))
    return [
        ProposedLabel(
            proposal=ObservationId(_uuid(row["id"])),
            sequence=SequenceId(_uuid(row["sequence"])),
            track=_track_of(row),
            field=_field_facts(row),
            model=ModelId(_uuid(row["model"])),
            made_at=_instant(row["made_at"]),
            values=tuple(values.get(_uuid(row["id"]), [])),
            probability=_maybe(_number, row["probability"]),
        )
        for row in rows
    ]


def _track_of(row: _Row) -> TrackId | None:
    return _maybe(lambda text: TrackId(_uuid(text)), row["track"])


def _field_facts(row: _Row) -> FieldFacts:
    return FieldFacts(
        id=ObservationFieldId(_uuid(row["field"])),
        name=_english(row["name"]),
        column=_maybe(_text, row["column"]),
        standard=bool(row["standard"]),
    )


def _values_of(
    connection: CopiedTables, query: ScopedQuery, owners: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[ValueFacts]]:
    """Read the values that one of the queries above lists for each owner, by its identifier."""
    found: dict[uuid.UUID, list[ValueFacts]] = defaultdict(list)
    for row in connection.scoped_rows(query, _listed(owners)):
        found[_uuid(row["id"])].append(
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
