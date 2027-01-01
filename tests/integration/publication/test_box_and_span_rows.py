"""The boxes and the behaviour spans of an export over real files (UC-11 main.2).

Each test adds boxes and spans to the invented season, as the vote of Annotation keeps them, then
exports through the real service, DuckDB and destination and reads the package that arrived
(D-1119). Each test reads its own folder.
"""

import csv
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.publication.box_rows import read_box_rows
from pacha.publication.checks import validate_package
from pacha.publication.jobs import ExportAttemptId
from pacha.publication.kept import KeptExports
from pacha.publication.places import protect
from pacha.publication.rows import BoxRow
from pacha.publication.sources import read_packages
from pacha.shared_kernel.dtos import Box, ExportScope, Period
from pacha.shared_kernel.enumerations import (
    ClassificationMethod,
    EvidenceLevel,
    ExportPurpose,
    FieldReaders,
    FieldState,
    FinalKind,
    InferenceRunState,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    MediaId,
    ModelId,
    SurveyId,
    TaskId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import AnalysisFiles
from tests.support.package_sources import observation
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON, START, moment

TAPIR_TRACK: Final = uuid.UUID(int=4001)
GENUS_TRACK: Final = uuid.UUID(int=4002)
SILENT_TRACK: Final = uuid.UUID(int=4004)
TAPIR_BEHAVIOUR: Final = uuid.UUID(int=6003)
SILENT_SPECIES: Final = uuid.UUID(int=6009)
FIRST_PHOTO, SECOND_PHOTO = SEASON.media[SEASON.tapir]
CLIP: Final = SEASON.media[SEASON.genus][0]
WALKS: Final = SEASON.values["Walks"]
_BOX: Final = (0.451, 0.2, 0.3, 0.4)
"""A box whose left side copies the latitude of the east station, -0.4512, to three decimals."""
_COLUMNS: Final = ("bboxX", "bboxY", "bboxWidth", "bboxHeight")
_KEPT_DEPLOYMENT: Final = uuid.UUID(int=3)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PublicationWorld]:
    with PublicationWorld.open(tmp_path / "data") as opened:
        opened.season()
        opened.arrange_export()
        yield opened


def _box_in_force(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column of the row.
    world: PublicationWorld,
    number: int,
    sequence: uuid.UUID,
    track: uuid.UUID,
    medium: uuid.UUID,
    *,
    instant: int | None = None,
    box: tuple[float, ...] = _BOX,
) -> None:
    world.files.arrange(
        Module.ANNOTATION,
        "box_in_force",
        {
            "id": uuid.UUID(int=number),
            "sequence": sequence,
            "track": track,
            "medium": medium,
            "instant": instant,
            "box": json.dumps(box),
        },
    )


def _span_in_force(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column of the row.
    world: PublicationWorld,
    number: int,
    track: uuid.UUID,
    sequence: uuid.UUID,
    span: Interval[dt.datetime],
    *,
    value: uuid.UUID = WALKS,
) -> None:
    world.files.arrange(
        Module.ANNOTATION,
        "span_in_force",
        {
            "id": uuid.UUID(int=number),
            "sequence": sequence,
            "track": track,
            "value": value,
            "span": span,
        },
    )


def _package(world: PublicationWorld) -> Path:
    (package,) = (path for path in world.out.iterdir() if not path.name.startswith("."))
    return package


def _exported(world: PublicationWorld, **changes: object) -> list[dict[str, str]]:
    """Export the season and read the rows of the package's observations."""
    world.service.export_package(world.coordinator, world.request(**changes))
    return _rows(_package(world))


def _rows(package: Path) -> list[dict[str, str]]:
    with (package / "observations.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _of(rows: list[dict[str, str]], level: str, sequence: uuid.UUID) -> list[dict[str, str]]:
    return [
        row for row in rows if row["observationLevel"] == level and row["eventID"] == str(sequence)
    ]


def _levels(world: PublicationWorld) -> list[str]:
    descriptor = json.loads((_package(world) / "datapackage.json").read_text(encoding="utf-8"))
    levels: list[str] = descriptor["project"]["observationLevel"]
    return levels


def _without_behaviour(world: PublicationWorld) -> None:
    """Leave the tapir's behaviour open, so the animal gives one row of the level «event»."""
    world.change(Module.ANNOTATION, "field_of_a_sequence", TAPIR_BEHAVIOUR, state=FieldState.OPEN)


def test_a_tapir_of_two_photos_gives_one_row_that_counts_it_and_two_rows_with_its_box(
    world: PublicationWorld,
) -> None:
    _without_behaviour(world)
    _box_in_force(world, 1, SEASON.tapir, TAPIR_TRACK, FIRST_PHOTO)
    _box_in_force(world, 2, SEASON.tapir, TAPIR_TRACK, SECOND_PHOTO)
    preview = world.service.get_export_preview(world.coordinator, world.request())

    rows = _exported(world)

    (event,) = _of(rows, "event", SEASON.tapir)
    boxes = _of(rows, "media", SEASON.tapir)
    assert (event["count"], event["mediaID"], [event[name] for name in _COLUMNS]) == (
        "2",
        "",
        ["", "", "", ""],
    )
    assert [(row["mediaID"], row["count"], row["behavior"]) for row in boxes] == [
        (str(FIRST_PHOTO), "", ""),
        (str(SECOND_PHOTO), "", ""),
    ]
    for name in ("observationType", "scientificName", "individualID", "deploymentID"):
        assert [row[name] for row in boxes] == [event[name]] * 2
    assert [[row[name] for name in _COLUMNS] for row in boxes] == [
        ["0.451", "0.2", "0.3", "0.4"]
    ] * 2
    assert validate_package(_package(world)) == ()
    assert _levels(world) == ["media", "event"]
    # The preview counts the animals, one row of the level «event» each, and no box.
    assert preview.packages[0].observations == sum(
        row["observationLevel"] == "event" for row in rows
    )


@pytest.mark.parametrize("column", range(len(_COLUMNS)))
def test_a_share_that_copies_a_latitude_is_no_coordinate_in_any_column_of_a_box(
    world: PublicationWorld, column: int
) -> None:
    shares = [0.1, 0.2, 0.3, 0.4]
    shares[column] = _BOX[0]
    _box_in_force(world, 1, SEASON.tapir, TAPIR_TRACK, FIRST_PHOTO, box=tuple(shares))

    (box,) = _of(_exported(world), "media", SEASON.tapir)

    assert box[_COLUMNS[column]] == "0.451"


def test_a_package_without_a_box_names_the_level_event_alone(world: PublicationWorld) -> None:
    rows = _exported(world)

    assert {row["observationLevel"] for row in rows} == {"event"}
    assert _levels(world) == ["event"]


def test_a_clip_with_two_spans_of_a_behaviour_gives_a_row_for_each_and_a_box_at_its_frame(
    world: PublicationWorld,
) -> None:
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "id": uuid.UUID(int=6100),
            "track": GENUS_TRACK,
            "sequence": SEASON.genus,
            "field": SEASON.fields["Behaviour"],
            "state": FieldState.FINAL,
            "final_kind": FinalKind.VALUE,
        },
    )
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence_final_values",
        {"field_of_a_sequence": uuid.UUID(int=6100), "field_value": WALKS},
    )
    _span_in_force(world, 1, GENUS_TRACK, SEASON.genus, Interval(moment(10, 1), moment(10, 2)))
    _span_in_force(world, 2, GENUS_TRACK, SEASON.genus, Interval(moment(10, 6), moment(10, 9)))
    _box_in_force(world, 3, SEASON.genus, GENUS_TRACK, CLIP, instant=3_500_000)

    rows = _exported(world)

    events = _of(rows, "event", SEASON.genus)
    assert [(row["behavior"], row["eventStart"], row["eventEnd"]) for row in events] == [
        ("Walks", "2025-03-10T09:00:01-05:00", "2025-03-10T09:00:02-05:00"),
        ("Walks", "2025-03-10T09:00:06-05:00", "2025-03-10T09:00:09-05:00"),
    ]
    (box,) = _of(rows, "media", SEASON.genus)
    assert (box["eventStart"], box["eventEnd"]) == ("2025-03-10T09:00:03-05:00",) * 2
    assert validate_package(_package(world)) == ()


def test_a_second_export_of_the_same_facts_repeats_the_identifiers(
    world: PublicationWorld,
) -> None:
    _box_in_force(world, 1, SEASON.tapir, TAPIR_TRACK, FIRST_PHOTO)
    _span_in_force(world, 2, TAPIR_TRACK, SEASON.tapir, Interval(moment(3, 1), moment(3, 4)))
    first = [row["observationID"] for row in _exported(world)]
    for path in world.out.iterdir():
        path.rename(world.out.parent / path.name)

    again = [row["observationID"] for row in _exported(world)]

    assert first == again
    assert len(set(first)) == len(first)


def test_a_restricted_behaviour_field_gives_no_span(world: PublicationWorld) -> None:
    _span_in_force(world, 1, TAPIR_TRACK, SEASON.tapir, Interval(moment(3, 1), moment(3, 2)))
    world.change(
        Module.ANNOTATION,
        "observation_field",
        SEASON.fields["Behaviour"],
        readers=FieldReaders.COORDINATORS_ONLY,
    )

    (event,) = _of(_exported(world), "event", SEASON.tapir)

    assert (event["behavior"], event["eventStart"], event["eventEnd"]) == (
        "",
        "2025-03-03T09:00:00-05:00",
        "2025-03-03T09:00:05-05:00",
    )


def test_a_box_that_the_vote_did_not_put_in_force_gives_no_row(world: PublicationWorld) -> None:
    # A person drew a box, and the vote has put none in force.
    world.files.arrange(
        Module.ANNOTATION,
        "bounding_box",
        {
            "id": uuid.UUID(int=1),
            "box": json.dumps(_BOX),
            "medium": FIRST_PHOTO,
            "observation": uuid.UUID(int=8001),
            "track": TAPIR_TRACK,
        },
    )

    assert {row["observationLevel"] for row in _exported(world)} == {"event"}


def _days(first: dt.date, last: dt.date) -> ExportScope:
    """Give the season's scope cut to the days of the cameras' clocks, both included."""
    return ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}),
        deployments=frozenset(),
        period=Period(start=first, end=last),
    )


def test_a_period_leaves_out_the_spans_that_lie_wholly_outside_it(world: PublicationWorld) -> None:
    scope = _days(dt.date(2025, 3, 3), dt.date(2025, 3, 3))
    # The period ends at midnight of the cameras' offset, 05:00 UTC of the next day.
    night = dt.datetime(2025, 3, 4, 5, 0, tzinfo=dt.UTC)
    second = dt.timedelta(seconds=1)
    morning = dt.datetime(2025, 3, 3, 5, 0, tzinfo=dt.UTC)
    last = night - dt.timedelta(microseconds=1)
    spans = [
        Interval(morning - 3 * second, morning - 2 * second),
        Interval(morning - second, morning + second),
        Interval(night - second, night + second),
        Interval(night + second, night + 2 * second),
        # These two touch the dates: one ends at their first instant and one starts at their last.
        Interval(morning - 2 * second, morning),
        Interval(last, last + second),
    ]
    for number, span in enumerate(spans):
        _span_in_force(world, 1 + number, TAPIR_TRACK, SEASON.tapir, span)

    rows = _of(_exported(world, scope=scope), "event", SEASON.tapir)

    assert [row["eventStart"] for row in rows if row["behavior"] == "Walks"] == [
        "2025-03-02T23:59:58-05:00",
        "2025-03-02T23:59:59-05:00",
        "2025-03-03T23:59:59-05:00",
        "2025-03-03T23:59:59-05:00",
    ]


def test_a_behaviour_whose_spans_all_lie_outside_the_period_gives_no_row(
    world: PublicationWorld,
) -> None:
    # The tapir walked only just after midnight, which the package of the day before leaves out.
    night = dt.datetime(2025, 3, 4, 5, 0, tzinfo=dt.UTC)
    span = Interval(night + dt.timedelta(seconds=2), night + dt.timedelta(seconds=6))
    _span_in_force(world, 1, TAPIR_TRACK, SEASON.tapir, span)
    # Two spans lie inside the day: the tapir eats, and a second animal walks. Neither one brings
    # the tapir's walking back.
    other = uuid.UUID(int=4005)
    world.files.arrange(
        Module.ANNOTATION,
        "track",
        {"id": other, "number": 5, "kind": TrackKind.ANIMAL, "sequence": SEASON.tapir},
    )
    inside = Interval(moment(3), moment(3, 1))
    _span_in_force(world, 2, TAPIR_TRACK, SEASON.tapir, inside, value=SEASON.values["Eats"])
    _span_in_force(world, 3, other, SEASON.tapir, inside)
    third = dt.date(2025, 3, 3)

    rows = _of(_exported(world, scope=_days(third, third)), "event", SEASON.tapir)

    assert [(row["behavior"], row["count"]) for row in rows] == [("Eats", "2")]


def test_a_period_keeps_the_span_of_photos_taken_before_the_deployment_started(
    world: PublicationWorld,
) -> None:
    # The camera's photos of the tapir are of 07:00 on 1 March, an hour before its placement. The
    # period of the whole month keeps them, and so it keeps the span among them.
    early = START - dt.timedelta(hours=1)
    second = dt.timedelta(seconds=1)
    for photo, taken in ((FIRST_PHOTO, early), (SECOND_PHOTO, early + 5 * second)):
        world.change(Module.MEDIA, "card_medium", photo, timestamp=taken)
    span = Interval(early + second, early + 4 * second)
    _span_in_force(world, 1, TAPIR_TRACK, SEASON.tapir, span)
    march = _days(dt.date(2025, 3, 1), dt.date(2025, 3, 31))

    rows = _of(_exported(world, scope=march), "event", SEASON.tapir)

    assert [row["eventStart"] for row in rows if row["behavior"] == "Walks"] == [
        "2025-03-01T07:00:01-05:00"
    ]


def test_each_span_is_cut_by_the_clock_of_its_own_deployment(world: PublicationWorld) -> None:
    # The west camera now writes its times an hour ahead of the east one. One instant is then
    # 23:30 on 5 March at the east station and 00:30 on 6 March at the west station.
    world.change(
        Module.FIELD_REGISTER, "deployment", SEASON.west, utc_offset=dt.timedelta(hours=-4)
    )
    walking = uuid.UUID(int=6010)
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "id": walking,
            "track": SILENT_TRACK,
            "sequence": SEASON.silent,
            "field": SEASON.fields["Behaviour"],
            "state": FieldState.FINAL,
            "final_kind": FinalKind.VALUE,
        },
    )
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence_final_values",
        {"field_of_a_sequence": walking, "field_value": WALKS},
    )
    night = dt.datetime(2025, 3, 6, 4, 30, tzinfo=dt.UTC)
    span = Interval(night, night + dt.timedelta(seconds=1))
    _span_in_force(world, 1, TAPIR_TRACK, SEASON.tapir, span)
    _span_in_force(world, 2, SILENT_TRACK, SEASON.silent, span)

    rows = _exported(world, scope=_days(dt.date(2025, 3, 3), dt.date(2025, 3, 5)))

    assert [(row["eventID"], row["eventStart"]) for row in rows if row["behavior"] == "Walks"] == [
        (str(SEASON.tapir), "2025-03-05T23:30:00-05:00")
    ]


def test_without_a_period_a_span_outside_the_deployment_still_goes_out(
    world: PublicationWorld,
) -> None:
    # A corrected clock moves the photos and leaves a span where the person marked it.
    early = moment(3) - dt.timedelta(days=9)
    _span_in_force(
        world, 1, TAPIR_TRACK, SEASON.tapir, Interval(early, early + dt.timedelta(seconds=1))
    )

    rows = _of(_exported(world), "event", SEASON.tapir)

    assert [row["eventStart"] for row in rows if row["behavior"] == "Walks"] == [
        "2025-02-22T09:00:00-05:00"
    ]


def _classify_the_silent_sequence(world: PublicationWorld) -> None:
    """Make the species of the sequence at the west station Final, so its animal gets a row."""
    world.change(
        Module.ANNOTATION,
        "field_of_a_sequence",
        SILENT_SPECIES,
        state=FieldState.FINAL,
        final_kind=FinalKind.VALUE,
    )
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence_final_values",
        {"field_of_a_sequence": SILENT_SPECIES, "field_value": SEASON.values["Tapir"]},
    )


def test_a_publication_holds_the_random_code_of_a_protected_station_in_every_box_row(
    world: PublicationWorld,
) -> None:
    world.files.arrange(
        Module.ANNOTATION, "individual", {"id": uuid.UUID(int=5002), "code": "ST09-T1"}
    )
    world.change(Module.ANNOTATION, "track", SILENT_TRACK, individual=uuid.UUID(int=5002))
    _classify_the_silent_sequence(world)
    (west_photo,) = SEASON.media[SEASON.silent]
    _box_in_force(world, 1, SEASON.silent, SILENT_TRACK, west_photo)

    rows = _exported(world, purpose=ExportPurpose.PUBLICATION)

    (box,) = _of(rows, "media", SEASON.silent)
    assert (box["deploymentID"], box["individualID"]) == ("X7Q2_R1", "X7Q2-T1")
    assert "ST09" not in (_package(world) / "observations.csv").read_text(encoding="utf-8")


def _box_groups(
    world: PublicationWorld, level: EvidenceLevel
) -> list[tuple[DeploymentId, list[BoxRow]]]:
    """Read the box rows of the season as an export at a level would."""
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
    )
    ((_, package),) = world.packages_of(scope).items()
    protected = protect(package, world.request())
    with world.analysis_files().reading() as session:
        return list(read_box_rows(session, protected, level))


def _read_boxes(world: PublicationWorld, level: EvidenceLevel) -> list[BoxRow]:
    return [row for _, group in _box_groups(world, level) for row in group]


def test_the_box_rows_of_each_deployment_come_as_a_group_of_their_own(
    world: PublicationWorld,
) -> None:
    _classify_the_silent_sequence(world)
    (west_photo,) = SEASON.media[SEASON.silent]
    _box_in_force(world, 1, SEASON.tapir, TAPIR_TRACK, FIRST_PHOTO)
    _box_in_force(world, 2, SEASON.silent, SILENT_TRACK, west_photo)

    groups = _box_groups(world, EvidenceLevel.FINAL_FIELDS)

    assert {deployment: [row.medium for row in rows] for deployment, rows in groups} == {
        SEASON.east: [FIRST_PHOTO],
        SEASON.west: [west_photo],
    }


def test_the_level_of_models_alone_reads_no_box(world: PublicationWorld) -> None:
    _box_in_force(world, 1, SEASON.tapir, TAPIR_TRACK, FIRST_PHOTO)

    assert len(_read_boxes(world, EvidenceLevel.FINAL_FIELDS)) == 1
    assert _read_boxes(world, EvidenceLevel.MODELS_ONLY) == []


def test_the_level_of_models_alone_reads_no_span(world: PublicationWorld) -> None:
    model, run, answer = uuid.UUID(int=70), uuid.UUID(int=71), uuid.UUID(int=72)
    world.files.arrange(
        Module.MODELS,
        "inference_run",
        {"id": run, "state": InferenceRunState.FINISHED, "uses_usual_settings": True},
    )
    world.files.arrange(
        Module.ANNOTATION,
        "observation",
        {
            "id": answer,
            "classification_method": ClassificationMethod.MACHINE,
            "classification_timestamp": moment(3),
            "arrived_at": moment(3),
            "sequence": SEASON.tapir,
            "field_of_a_sequence": TAPIR_BEHAVIOUR,
        },
    )
    world.files.arrange(
        Module.ANNOTATION,
        "proposal",
        {
            "id": answer,
            "proposed_by": model,
            "inference_run": run,
            "classification_probability": 0.99,
        },
    )
    world.files.arrange(
        Module.ANNOTATION, "observation_values", {"observation": answer, "field_value": WALKS}
    )
    _span_in_force(world, 1, TAPIR_TRACK, SEASON.tapir, Interval(moment(3, 1), moment(3, 2)))
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
    )
    designs = world.deployments().sampling_designs_of(scope)

    files = AnalysisFiles(
        world.files.folder,
        [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION, Module.MODELS],
    )
    with files.reading() as session:
        ((_, package),) = read_packages(
            session,
            scope,
            designs,
            level=EvidenceLevel.MODELS_ONLY,
            automated={ModelId(model): {FieldValueId(WALKS): 0.9}},
        ).items()

    (row,) = (row for row in package.observations if row.behavior == "Walks")
    assert (row.event_start, row.event_end) == (moment(3), moment(3, 5))


def _box_row(number: int) -> BoxRow:
    box = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)
    return BoxRow(observation(), MediaId(uuid.UUID(int=number)), box)


def _kept_row(
    world: PublicationWorld,
) -> tuple[KeptExports, TaskId, ExportAttemptId, DeploymentId]:
    """Keep one box row of one deployment, as an export does while its session is open."""
    kept = KeptExports(world.files.folder / "export-staging")
    task, attempt = TaskId(uuid.UUID(int=1)), ExportAttemptId(uuid.UUID(int=2))
    deployment = DeploymentId(_KEPT_DEPLOYMENT)
    row = _box_row(4)
    kept.keep_boxes(task, attempt, SamplingDesign.TARGETED, [(deployment, [row])])
    ((found,),) = kept.read_boxes(task, attempt, SamplingDesign.TARGETED, [deployment])
    assert found == row
    return kept, task, attempt, deployment


def test_box_rows_that_are_lost_raise_an_error(world: PublicationWorld) -> None:
    kept, task, attempt, deployment = _kept_row(world)

    kept.discard_files(task)

    with pytest.raises(FileNotFoundError):
        list(kept.read_boxes(task, attempt, SamplingDesign.TARGETED, [deployment]))


def test_the_box_rows_that_an_export_keeps_are_locked(world: PublicationWorld) -> None:
    kept, task, attempt, deployment = _kept_row(world)

    (path,) = (world.files.folder / "export-staging").rglob(_KEPT_DEPLOYMENT.hex)

    assert b"scientific_name" not in path.read_bytes()
    assert list(kept.read_boxes(task, attempt, SamplingDesign.TARGETED, [deployment]))


def test_each_design_keeps_its_own_box_rows_of_a_deployment(world: PublicationWorld) -> None:
    # A deployment of two surveys goes into the package of each design, and each package hides the
    # codes of its own protected stations (UC-11 V1).
    kept, task, attempt, deployment = _kept_row(world)
    design = SamplingDesign.SIMPLE_RANDOM

    kept.keep_boxes(task, attempt, design, [(deployment, [_box_row(5)])])

    assert list(kept.read_boxes(task, attempt, SamplingDesign.TARGETED, [deployment])) == [
        [_box_row(4)]
    ]


def test_the_box_rows_are_kept_and_read_one_deployment_at_a_time(world: PublicationWorld) -> None:
    staging = world.files.folder / "export-staging"
    kept = KeptExports(staging)
    task, attempt = TaskId(uuid.UUID(int=1)), ExportAttemptId(uuid.UUID(int=2))
    first_name, second_name = uuid.UUID(int=3), uuid.UUID(int=4)
    first, second = DeploymentId(first_name), DeploymentId(second_name)
    first_on_disk: list[bool] = []

    def groups() -> Iterator[tuple[DeploymentId, list[BoxRow]]]:
        yield first, [_box_row(1)]
        first_on_disk.append(any(staging.rglob(first_name.hex)))
        yield second, [_box_row(2)]

    kept.keep_boxes(task, attempt, SamplingDesign.TARGETED, groups())
    (lost,) = staging.rglob(second_name.hex)
    lost.unlink()
    read = kept.read_boxes(task, attempt, SamplingDesign.TARGETED, [first, second])

    assert (first_on_disk, next(read)) == ([True], [_box_row(1)])
