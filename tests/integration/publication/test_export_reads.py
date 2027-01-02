"""The export's reads against the real SQLite files of four modules and real DuckDB (UC-11 main.1).

An invented season sits in the files of the Field register, Media and Annotation, beside the
Synchronisation file of an organisation that the real service founded. DuckDB reads copies of the
tables of the locked files, and the tests read the packages that the scope reaches (D-880, D-1050,
D-1119). Each test reads its own folder.
"""

import dataclasses
import datetime as dt
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import duckdb
import pytest

from pacha.publication.rows import ObservationRow, ObservationTag, ObservationType, PackageSources
from pacha.shared_kernel import copied_tables
from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.enumerations import (
    AnswerState,
    CaptureMethod,
    FieldState,
    FileState,
    FinalKind,
    MediaKind,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    MediaId,
    ObservationFieldId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Interval
from tests.support.plain_copies import plain_copy
from tests.support.publication import PublicationWorld
from tests.support.publication_season import (
    EAST_ROUNDED,
    END,
    OFFSET,
    SEASON,
    START,
    WEST_PLACE,
    moment,
)

SIMPLE, TARGETED = SamplingDesign.SIMPLE_RANDOM, SamplingDesign.TARGETED
COAT = ObservationFieldId(SEASON.fields["Coat"])


@dataclasses.dataclass
class Reading:
    """A world with the season arranged, and the way to read the packages of a scope."""

    world: PublicationWorld

    def packages(self, scope: ExportScope | None = None) -> dict[SamplingDesign, PackageSources]:
        """Read the packages of a scope, which is the season's survey unless the test gives one."""
        scope = scope or ExportScope(
            surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
        )
        return self.world.packages_of(scope)

    def only(self, scope: ExportScope | None = None) -> PackageSources:
        """Read the one package of a scope that reaches one design."""
        ((_, package),) = self.packages(scope).items()
        return package


@pytest.fixture
def reading(tmp_path: Path) -> Iterator[Reading]:
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        yield Reading(world)


def test_a_scope_of_one_survey_gives_one_package_with_each_deployment_once(
    reading: Reading,
) -> None:
    package = reading.only()

    assert (package.design, [row.code for row in package.deployments]) == (
        SIMPLE,
        ["ST04_R1", "ST09_R1"],
    )


def test_a_deployment_comes_with_its_camera_and_both_places_of_its_station(
    reading: Reading,
) -> None:
    east, west = reading.only().deployments

    assert (east.camera.identifier, east.camera.make, east.camera.model) == (
        "CAM 04",
        "Acme",
        "Trail 9",
    )
    assert (east.camera.delay, east.camera.height, east.camera.tilt) == (
        dt.timedelta(seconds=2),
        1.2,
        10.0,
    )
    assert (east.station.generalised_position, east.station.protected) == (EAST_ROUNDED, False)
    assert (west.station.position, west.station.protected, west.station.random_code) == (
        WEST_PLACE,
        True,
        "X7Q2",
    )


def test_a_deployment_comes_with_the_facts_of_its_camera_setup_and_its_clock(
    reading: Reading,
) -> None:
    east, west = reading.only().deployments

    assert (east.camera.heading, east.camera.detection_distance) == (90.0, 15.0)
    assert (west.camera.heading, west.camera.detection_distance) == (None, None)
    assert (east.timestamp_issues, east.bait_use, east.feature_type) == (False, False, None)
    assert (west.timestamp_issues, west.bait_use, west.feature_type) == (True, True, "carcass")
    assert (east.utc_offset, east.station.location_name) == (OFFSET, "Quebrada alta")


def test_a_deleted_deployment_goes_into_no_package(reading: Reading) -> None:
    reading.world.files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {
            "id": uuid.UUID(int=43),
            "code": "ST04_R0",
            "period": Interval(START, END),
            "deleted_at": END,
            "camera": uuid.UUID(int=31),
            "station": uuid.UUID(int=11),
        },
    )
    reading.world.files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        {
            "survey": SEASON.survey,
            "deployment": uuid.UUID(int=43),
        },
    )

    codes = [row.code for row in reading.only().deployments]

    assert codes == ["ST04_R1", "ST09_R1"]


def test_a_deployment_of_a_camera_with_no_make_or_model_stays_in_the_package(
    reading: Reading,
) -> None:
    files = reading.world.files
    files.arrange(
        Module.FIELD_REGISTER, "camera", {"id": uuid.UUID(int=33), "identifier": "CAM 12"}
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {
            "id": uuid.UUID(int=44),
            "code": "ST04_R2",
            "period": Interval(START, END),
            "camera": uuid.UUID(int=33),
            "station": uuid.UUID(int=11),
        },
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        {"survey": SEASON.survey, "deployment": uuid.UUID(int=44)},
    )

    deployments = {row.code: row for row in reading.only().deployments}

    assert sorted(deployments) == ["ST04_R1", "ST04_R2", "ST09_R1"]
    camera = deployments["ST04_R2"].camera
    assert (camera.identifier, camera.make, camera.model) == ("CAM 12", None, None)


def test_a_deployment_that_no_period_cuts_keeps_its_dates_and_names_no_other_package(
    reading: Reading,
) -> None:
    east = reading.only().deployments[0]

    assert (east.period, east.partial, east.also_in) == (
        Interval(START, END),
        False,
        frozenset(),
    )


def test_the_media_of_the_package_leave_out_the_file_in_papelera_and_carry_the_mark(
    reading: Reading,
) -> None:
    media = reading.only().media

    assert [item.file_name for item in media] == [
        "IMG_0001.JPG",
        "IMG_0002.JPG",
        "ST09_0001.JPG",
        "IMG_0004.JPG",
        "IMG_0005.JPG",
    ]
    # The person's medium holds a mark that nobody lifted. The fourth sequence's mark was lifted,
    # so it no longer marks its medium (D-966).
    assert [item.file_name for item in media if item.marked_not_public] == ["IMG_0005.JPG"]


def test_a_medium_comes_with_the_facts_that_decide_whether_its_file_leaves(
    reading: Reading,
) -> None:
    media = {item.file_name: item for item in reading.only().media}

    assert [
        (name, item.kind, item.capture_method, item.file_public)
        for name, item in media.items()
        if name in {"IMG_0004.JPG", "IMG_0005.JPG", "ST09_0001.JPG"}
    ] == [
        ("ST09_0001.JPG", MediaKind.STILL, CaptureMethod.ACTIVITY_DETECTION, False),
        ("IMG_0004.JPG", MediaKind.CLIP, CaptureMethod.ACTIVITY_DETECTION, True),
        ("IMG_0005.JPG", MediaKind.STILL, CaptureMethod.TIME_LAPSE, True),
    ]
    assert [name for name, item in media.items() if item.carries_gps] == ["IMG_0002.JPG"]
    assert [name for name, item in media.items() if item.time_unrecoverable] == ["IMG_0004.JPG"]
    first = media["IMG_0001.JPG"]
    assert (first.id, first.deployment, first.sequence, first.timestamp) == (
        MediaId(SEASON.media[SEASON.tapir][0]),
        DeploymentId(SEASON.east),
        SequenceId(SEASON.tapir),
        moment(3),
    )
    assert (first.file_state, first.store_path) == (FileState.AVAILABLE, "cards/IMG_0001.JPG")


def test_a_medium_is_answered_when_an_answer_in_force_holds_its_sequence(
    reading: Reading,
) -> None:
    media = {item.file_name: item for item in reading.only().media}

    assert [name for name, item in media.items() if item.answered] == [
        "IMG_0001.JPG",
        "IMG_0002.JPG",
        "IMG_0004.JPG",
        "IMG_0005.JPG",
    ]
    assert not media["ST09_0001.JPG"].answered


def test_a_sequence_that_holds_only_a_replaced_answer_is_not_answered(reading: Reading) -> None:
    sequence, medium, answer = uuid.UUID(int=9001), uuid.UUID(int=9101), uuid.UUID(int=9201)
    files = reading.world.files
    files.arrange(Module.MEDIA, "sequence", {"id": sequence, "captured_at": START})
    files.arrange(
        Module.MEDIA,
        "media",
        {"id": medium, "kind": MediaKind.STILL, "file_state": FileState.AVAILABLE},
    )
    files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": medium,
            "file_name": "IMG_9001.JPG",
            "timestamp": moment(20),
            "deployment": SEASON.east,
            "sequence": sequence,
            "capture_method": CaptureMethod.ACTIVITY_DETECTION,
        },
    )
    files.arrange(Module.ANNOTATION, "observation", {"id": answer, "sequence": sequence})
    files.arrange(Module.ANNOTATION, "answer", {"id": answer, "state": AnswerState.SUPERSEDED})

    media = {item.file_name: item for item in reading.only().media}

    assert not media["IMG_9001.JPG"].answered


def _add_medium(
    reading: Reading,
    number: int,
    name: str,
    taken: dt.datetime,
    *,
    state: FileState = FileState.AVAILABLE,
) -> None:
    """Add a still to the genus sequence at the east deployment, in a state of the test's choice."""
    files = reading.world.files
    files.arrange(
        Module.MEDIA,
        "media",
        {"id": uuid.UUID(int=number), "kind": MediaKind.STILL, "file_state": state},
    )
    files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": uuid.UUID(int=number),
            "file_name": name,
            "timestamp": taken,
            "deployment": SEASON.east,
            "sequence": SEASON.genus,
            "capture_method": CaptureMethod.ACTIVITY_DETECTION,
        },
    )


def test_a_medium_in_the_papelera_or_erased_goes_into_no_package(reading: Reading) -> None:
    _add_medium(reading, 1200, "IMG_0200.JPG", moment(4), state=FileState.ERASED)

    names = [item.file_name for item in reading.only().media]

    assert ("IMG_0200.JPG" in names, "IMG_0003.JPG" in names, len(names)) == (False, False, 5)


def test_each_sequence_comes_with_its_media_and_the_moments_of_the_first_and_the_last(
    reading: Reading,
) -> None:
    sequences = {item.id: item for item in reading.only().sequences}

    tapir = sequences[SequenceId(SEASON.tapir)]
    assert (tapir.deployment, tapir.start, tapir.end, len(tapir.media)) == (
        DeploymentId(SEASON.east),
        moment(3),
        moment(3, 5),
        2,
    )
    assert [item.id for item in reading.only().sequences] == [
        SequenceId(SEASON.tapir),
        SequenceId(SEASON.silent),
        SequenceId(SEASON.genus),
        SequenceId(SEASON.person),
    ]


def test_the_observations_hold_the_values_that_each_final_field_took(reading: Reading) -> None:
    by_sequence: defaultdict[SequenceId, list[ObservationRow]] = defaultdict(list)
    for row in reading.only().observations:
        by_sequence[row.sequence].append(row)

    tapir = by_sequence[SequenceId(SEASON.tapir)]
    assert [(row.behavior, row.scientific_name, row.count, row.individual) for row in tapir] == [
        ("Eats", "Tapirus pinchaque", 2, "T-001"),
        ("Walks", "Tapirus pinchaque", 2, "T-001"),
    ]
    # The genus is the rank at which the species field became Final, and its open count stays out.
    (genus,) = by_sequence[SequenceId(SEASON.genus)]
    assert (genus.scientific_name, genus.count, genus.observation_type) == (
        "Tapirus",
        None,
        ObservationType.ANIMAL,
    )
    (person,) = by_sequence[SequenceId(SEASON.person)]
    assert person.observation_type is ObservationType.HUMAN
    # Nothing was Final in the fourth sequence.
    assert SequenceId(SEASON.silent) not in by_sequence


def _answer(reading: Reading, item: int, track: uuid.UUID, field: str, took: str | float) -> None:
    """Make a field of the tapir sequence Final for one track, with a value's name or a number."""
    files = reading.world.files
    identifier = uuid.UUID(int=item)
    files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "id": identifier,
            "track": track,
            "sequence": SEASON.tapir,
            "field": SEASON.fields[field],
            "state": FieldState.FINAL,
            "final_kind": FinalKind.VALUE,
            "final_number": None if isinstance(took, str) else took,
        },
    )
    if isinstance(took, str):
        files.arrange(
            Module.ANNOTATION,
            "field_of_a_sequence_final_values",
            {"field_of_a_sequence": identifier, "field_value": SEASON.values[took]},
        )


def test_each_animal_of_a_sequence_keeps_the_values_of_its_own_track(reading: Reading) -> None:
    second = uuid.UUID(int=4005)
    reading.world.files.arrange(
        Module.ANNOTATION,
        "track",
        {"id": second, "number": 2, "kind": TrackKind.ANIMAL, "sequence": SEASON.tapir},
    )
    _answer(reading, 6101, second, "Species", "Tapir")
    _answer(reading, 6102, second, "Count", 1.0)

    tapir = [row for row in reading.only().observations if row.sequence == SEASON.tapir]

    assert [(row.individual, row.behavior, row.scientific_name, row.count) for row in tapir] == [
        ("T-001", "Eats", "Tapirus pinchaque", 2),
        ("T-001", "Walks", "Tapirus pinchaque", 2),
        (None, None, "Tapirus", 1),
    ]


def test_a_value_of_a_field_with_no_column_goes_as_a_tag_and_a_restricted_field_stays_out(
    reading: Reading,
) -> None:
    tapir = [r for r in reading.only().observations if r.sequence == SEASON.tapir]

    assert [row.tags for row in tapir] == [(ObservationTag("Pelaje", "Wet", COAT),)] * 2


def test_the_package_names_the_fields_that_its_observations_carry_as_tags(
    reading: Reading,
) -> None:
    package = reading.only()

    assert package.tag_fields == frozenset({COAT})


def test_a_period_cuts_the_deployments_and_keeps_the_media_taken_inside_it(
    reading: Reading,
) -> None:
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}),
        deployments=frozenset(),
        period=Period(start=dt.date(2025, 3, 9), end=dt.date(2025, 3, 11)),
    )

    package = reading.only(scope)

    assert [(row.code, row.partial) for row in package.deployments] == [
        ("ST04_R1", True),
        ("ST09_R1", True),
    ]
    assert [item.file_name for item in package.media] == ["IMG_0004.JPG"]
    assert [row.scientific_name for row in package.observations] == ["Tapirus"]


def test_a_period_keeps_the_media_taken_from_its_first_midnight_to_its_last_microsecond(
    reading: Reading,
) -> None:
    # The season's offset is -5 hours, so the day of 10 March runs from 05:00 UTC to 04:59:59.999999
    # UTC of the 11th.
    first = dt.datetime(2025, 3, 10, 5, 0, tzinfo=dt.UTC)
    last = dt.datetime(2025, 3, 11, 5, 0, tzinfo=dt.UTC) - dt.timedelta(microseconds=1)
    edges = {"in-first": first, "in-last": last}
    edges |= {
        "before": first - dt.timedelta(microseconds=1),
        "after": last + dt.timedelta(microseconds=1),
    }
    for number, (name, taken) in enumerate(edges.items(), start=1300):
        _add_medium(reading, number, name, taken)
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}),
        deployments=frozenset(),
        period=Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 10)),
    )

    names = [item.file_name for item in reading.only(scope).media]

    assert names == ["in-first", "IMG_0004.JPG", "in-last"]


def test_a_period_after_the_season_leaves_every_deployment_out(reading: Reading) -> None:
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey)}),
        deployments=frozenset(),
        period=Period(start=dt.date(2025, 4, 2), end=dt.date(2025, 4, 3)),
    )

    package = reading.only(scope)

    assert (package.deployments, package.media, package.observations) == ((), (), ())


def test_a_deployment_of_two_surveys_of_different_designs_goes_into_both_packages(
    reading: Reading,
) -> None:
    second = uuid.UUID(int=2)
    files = reading.world.files
    files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": second,
            "name": "Corredor 2025",
            "code": "C25",
            "sampling_design": TARGETED,
            "period": Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31)),
        },
    )
    files.arrange(
        Module.FIELD_REGISTER, "survey_deployments", {"survey": second, "deployment": SEASON.west}
    )
    scope = ExportScope(
        surveys=frozenset({SurveyId(SEASON.survey), SurveyId(second)}),
        deployments=frozenset(),
        period=None,
    )

    packages = reading.packages(scope)

    simple, targeted = packages[SIMPLE], packages[TARGETED]
    assert [(row.code, row.also_in) for row in simple.deployments] == [
        ("ST04_R1", frozenset()),
        ("ST09_R1", frozenset({TARGETED})),
    ]
    assert [(row.code, row.also_in) for row in targeted.deployments] == [
        ("ST09_R1", frozenset({SIMPLE}))
    ]
    assert targeted.surveys == frozenset({SurveyId(second)})
    assert [item.file_name for item in targeted.media] == ["ST09_0001.JPG"]
    # The east deployment's sequences and observations stay in the simple design's package alone.
    assert ([item.id for item in targeted.sequences], targeted.observations) == (
        [SequenceId(SEASON.silent)],
        (),
    )
    assert SequenceId(SEASON.tapir) in {row.sequence for row in simple.observations}


def test_a_deployment_chosen_by_itself_goes_into_the_package_of_its_survey_alone(
    reading: Reading,
) -> None:
    scope = ExportScope(
        surveys=frozenset(), deployments=frozenset({DeploymentId(SEASON.west)}), period=None
    )

    package = reading.only(scope)

    assert (
        package.surveys,
        [row.code for row in package.deployments],
        [item.file_name for item in package.media],
    ) == (frozenset({SurveyId(SEASON.survey)}), ["ST09_R1"], ["ST09_0001.JPG"])


def test_the_reads_write_no_file(reading: Reading) -> None:
    modules = (Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION)
    before = [reading.world.files.owner_file(module).digest() for module in modules]

    reading.packages()

    assert [reading.world.files.owner_file(module).digest() for module in modules] == before


def test_the_package_from_locked_files_is_that_from_open_ones(
    reading: Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    locked = reading.only()

    def open_in_the_clear(
        path: Path, *, read_only: bool, check_same_thread: bool
    ) -> sqlite3.Connection:
        opened = open_file(path, read_only=read_only, check_same_thread=check_same_thread)
        with closing(opened) as own:
            return plain_copy(own)

    monkeypatch.setattr(copied_tables, "open_file", open_in_the_clear)

    assert reading.only() == locked
    assert locked.observations


def test_one_deployment_is_read_from_a_table_that_outgrows_the_memory(
    reading: Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = ExportScope(
        surveys=frozenset(), deployments=frozenset({DeploymentId(SEASON.east)}), period=None
    )
    before = reading.only(scope)
    # The other seasons of the store, in 16 rows of one megabyte in place of many short ones.
    long = {"file_state_reason": "x" * 2**20}
    reading.world.files.arrange(Module.MEDIA, "media", *[long] * 16)
    _limit_the_memory(monkeypatch, "12MB")

    assert reading.only(scope) == before
    with pytest.raises(duckdb.OutOfMemoryException):
        reading.world.analysis_files().rows("SELECT count(*) FROM media.media")


def _limit_the_memory(monkeypatch: pytest.MonkeyPatch, limit: str) -> None:
    """Give each session a few megabytes, which some long rows fill, in place of its 2 GiB.

    DuckDB starts one thread for each processor, and each thread takes some of the memory. On a
    computer with many processors, the threads alone could use up a few megabytes, so the session
    runs one thread.
    """
    connect = duckdb.connect
    monkeypatch.setattr(
        duckdb,
        "connect",
        lambda place, config: connect(
            place, config={**config, "memory_limit": limit, "threads": 1}
        ),
    )


def test_a_scope_whose_media_outgrow_the_memory_is_read_whole(
    reading: Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The media of 64 more deployments of the survey hold 32 MB, half a megabyte in each row.
    files = reading.world.files
    deployments = [uuid.UUID(int=9300 + number) for number in range(64)]
    files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        *(
            {
                "id": deployment,
                "code": f"ST04_R{number}",
                "period": Interval(START, END),
                "camera": uuid.UUID(int=31),
                "station": uuid.UUID(int=11),
            }
            for number, deployment in enumerate(deployments, start=10)
        ),
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        *({"survey": SEASON.survey, "deployment": deployment} for deployment in deployments),
    )
    media = files.arrange(
        Module.MEDIA,
        "media",
        *[
            {
                "kind": MediaKind.STILL,
                "file_state": FileState.AVAILABLE,
                "file_state_reason": "x" * 2**19,
            }
        ]
        * len(deployments),
    )
    files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            {
                "id": medium,
                "timestamp": moment(20),
                "deployment": deployment,
                "sequence": uuid.uuid4(),
                "capture_method": CaptureMethod.ACTIVITY_DETECTION,
            }
            for medium, deployment in zip(media, deployments, strict=True)
        ),
    )
    before = reading.only()
    _limit_the_memory(monkeypatch, "24MB")

    assert reading.only() == before
    assert {item.id for item in before.media} > {MediaId(uuid.UUID(medium)) for medium in media}
    with pytest.raises(duckdb.OutOfMemoryException):
        reading.world.analysis_files().rows("SELECT count(*) FROM media.media")
