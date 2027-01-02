"""The three tables and the descriptor that the writer puts into a folder (UC-11 main.2, main.4).

Each test writes a small package into its own folder and reads the CSV back, as a person who
receives the package would. The tests of the validation read the same files (QA-7).
"""

import csv
import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.publication import standard
from pacha.publication.camtrap_dp import COLUMNS, write_package
from pacha.publication.metadata import PackageMetadata, Places
from pacha.publication.rows import BoxRow, ObservationTag, PackageSources
from pacha.publication.standard import Table
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import (
    ClassificationMethod,
    MediaKind,
    SamplingDesign,
)
from pacha.shared_kernel.identifiers import DeploymentId, ObservationFieldId
from pacha.shared_kernel.values import Interval
from tests.support.package_sources import (
    METADATA,
    START,
    deployment,
    medium,
    observation,
    sources,
)


def _read(folder: Path, table: Table) -> list[dict[str, str]]:
    with (folder / table.file_name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _filled(row: dict[str, str]) -> dict[str, str]:
    """Keep the cells that hold a value, so a test names only what it is about."""
    return {name: cell for name, cell in row.items() if cell}


def _written(folder: Path, held: PackageSources, metadata: PackageMetadata = METADATA) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    write_package(folder, held, metadata)
    return folder


def test_the_writer_writes_a_group_of_box_rows_before_it_asks_for_the_next(
    tmp_path: Path,
) -> None:
    box = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)
    row = BoxRow(observation(), medium().id, box)
    first_written: list[bool] = []

    def groups() -> Iterator[list[BoxRow]]:
        # Enough rows to overflow the write buffer, so the disk shows some of them.
        yield [row] * 200
        table = tmp_path / Table.OBSERVATIONS.file_name
        first_written.append(",media," in table.read_text(encoding="utf-8"))
        yield [row]

    write_package(tmp_path, sources(), METADATA, groups())

    assert first_written == [True]


@pytest.mark.parametrize("table", list(Table))
def test_each_table_lists_the_columns_of_the_standard_in_its_order(
    table: Table, tmp_path: Path
) -> None:
    folder = _written(tmp_path, sources())

    with (folder / table.file_name).open(encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))

    assert tuple(header) == standard.column_names(table)
    assert tuple(column.value for column in COLUMNS[table]) == standard.column_names(table)


def test_a_deployment_row_holds_what_the_camera_and_the_station_give(tmp_path: Path) -> None:
    folder = _written(tmp_path, sources())

    (row,) = _read(folder, Table.DEPLOYMENTS)

    assert _filled(row) == {
        "deploymentID": "ST01_R1",
        "locationID": "ST01",
        "locationName": "Ridge pass",
        "latitude": "-0.5",
        "longitude": "-78.1",
        "deploymentStart": "2025-03-01T08:00:00-05:00",
        "deploymentEnd": "2025-03-31T08:00:00-05:00",
        "cameraID": "CAM 01",
        "cameraModel": "Acme-Trail 9",
        "cameraDelay": "2",
        "cameraHeight": "1.2",
        "cameraTilt": "10",
        "cameraHeading": "90",
        "detectionDistance": "15.0",
        "timestampIssues": "false",
        "baitUse": "false",
    }


def test_the_setup_person_stays_empty_in_every_package(tmp_path: Path) -> None:
    folder = _written(tmp_path, sources(deployments=(deployment(1), deployment(2))))

    assert [row["setupBy"] for row in _read(folder, Table.DEPLOYMENTS)] == ["", ""]


def test_the_table_carries_the_generalised_place_unless_the_package_asks_for_exact_ones(
    tmp_path: Path,
) -> None:
    generalised = _written(tmp_path / "generalised", sources())
    exact = _written(
        tmp_path / "exact", sources(), dataclasses.replace(METADATA, places=Places(exact=True))
    )

    (rounded,) = _read(generalised, Table.DEPLOYMENTS)
    (precise,) = _read(exact, Table.DEPLOYMENTS)

    assert (rounded["latitude"], rounded["longitude"]) == ("-0.5", "-78.1")
    assert (precise["latitude"], precise["longitude"]) == ("-0.4512", "-78.1406")


def test_the_uncertainty_of_the_place_is_recorded_for_each_deployment_that_has_one(
    tmp_path: Path,
) -> None:
    placeless = dataclasses.replace(
        deployment(2), station=dataclasses.replace(deployment(2).station, generalised_position=None)
    )
    held = sources(deployments=(deployment(1), placeless))
    made = dataclasses.replace(METADATA, places=Places(uncertainty=11000))

    rows = _read(_written(tmp_path, held, made), Table.DEPLOYMENTS)

    assert [row["coordinateUncertainty"] for row in rows] == ["11000", ""]


def test_a_deployment_that_still_runs_has_no_end(tmp_path: Path) -> None:
    running = dataclasses.replace(deployment(), period=Interval(START, None))

    (row,) = _read(_written(tmp_path, sources(deployments=(running,))), Table.DEPLOYMENTS)

    assert row["deploymentEnd"] == ""


def test_the_comments_say_that_a_period_cut_the_deployment_and_which_packages_hold_it_too(
    tmp_path: Path,
) -> None:
    others = frozenset(d for d in SamplingDesign if d is not SamplingDesign.SIMPLE_RANDOM)
    cut = dataclasses.replace(deployment(1), partial=True, also_in=others)
    alone = deployment(2)

    rows = _read(_written(tmp_path, sources(deployments=(cut, alone))), Table.DEPLOYMENTS)

    # Five designs in a set leave one chance in 120 that its order is already the sorted one.
    assert [row["deploymentComments"] for row in rows] == [
        "; ".join(
            [
                "parcial",
                *(
                    f"also in the package of design {name}"
                    for name in (
                        "clusteredRandom",
                        "experimental",
                        "opportunistic",
                        "systematicRandom",
                        "targeted",
                    )
                ),
            ]
        ),
        "",
    ]


@pytest.mark.parametrize(
    ("make", "model", "written"),
    [
        ("Acme", "Trail 9", "Acme-Trail 9"),
        ("Acme", None, "Acme"),
        (None, "Trail 9", "Trail 9"),
        (None, None, ""),
    ],
)
def test_the_camera_model_joins_the_make_and_the_model_with_a_hyphen(
    make: str | None, model: str | None, written: str, tmp_path: Path
) -> None:
    camera = dataclasses.replace(deployment().camera, make=make, model=model)
    held = sources(deployments=(dataclasses.replace(deployment(), camera=camera),))

    (row,) = _read(_written(tmp_path, held), Table.DEPLOYMENTS)

    assert row["cameraModel"] == written


def test_a_tilt_and_a_heading_are_written_as_whole_degrees_and_a_delay_as_whole_seconds(
    tmp_path: Path,
) -> None:
    camera = dataclasses.replace(
        deployment().camera, tilt=-12.5, heading=359.6, delay=dt.timedelta(milliseconds=1500)
    )
    held = sources(deployments=(dataclasses.replace(deployment(), camera=camera),))

    (row,) = _read(_written(tmp_path, held), Table.DEPLOYMENTS)

    assert (row["cameraTilt"], row["cameraHeading"], row["cameraDelay"]) == ("-12", "360", "2")


def test_a_measure_of_zero_is_a_value_and_gives_a_cell(tmp_path: Path) -> None:
    flat = dataclasses.replace(
        deployment().camera,
        delay=dt.timedelta(0),
        height=0.0,
        tilt=0.0,
        heading=0.0,
        detection_distance=0.0,
    )
    held = sources(
        deployments=(dataclasses.replace(deployment(), camera=flat),),
        observations=(dataclasses.replace(observation(), classification_probability=0.0, count=0),),
    )

    folder = _written(tmp_path, held)

    (row,) = _read(folder, Table.DEPLOYMENTS)
    measured = ["cameraDelay", "cameraHeight", "cameraTilt", "cameraHeading", "detectionDistance"]
    assert [row[name] for name in measured] == ["0", "0.0", "0", "0", "0.0"]
    (seen,) = _read(folder, Table.OBSERVATIONS)
    assert (seen["classificationProbability"], seen["count"]) == ("0.0", "0")


def test_a_camera_that_the_organisation_never_measured_gives_empty_cells(tmp_path: Path) -> None:
    camera = dataclasses.replace(
        deployment().camera,
        delay=None,
        height=None,
        tilt=None,
        heading=None,
        detection_distance=None,
    )
    held = sources(deployments=(dataclasses.replace(deployment(), camera=camera),))

    (row,) = _read(_written(tmp_path, held), Table.DEPLOYMENTS)

    measured = ["cameraDelay", "cameraHeight", "cameraTilt", "cameraHeading", "detectionDistance"]
    assert [row[name] for name in measured] == [""] * 5


def test_a_deployment_that_a_carcass_baited_names_its_feature_and_the_bait(tmp_path: Path) -> None:
    baited = dataclasses.replace(
        deployment(), bait_use=True, feature_type="carcass", timestamp_issues=True
    )

    (row,) = _read(_written(tmp_path, sources(deployments=(baited,))), Table.DEPLOYMENTS)

    assert (row["featureType"], row["baitUse"], row["timestampIssues"]) == (
        "carcass",
        "true",
        "true",
    )


def test_a_medium_row_names_its_file_and_its_moment_at_the_offset_of_its_deployment(
    tmp_path: Path,
) -> None:
    (row,) = _read(_written(tmp_path, sources()), Table.MEDIA)

    assert _filled(row) == {
        "mediaID": str(medium().id),
        "deploymentID": "ST01_R1",
        "captureMethod": "activityDetection",
        "timestamp": "2025-03-03T09:00:05-05:00",
        "filePath": "IMG_0001.JPG",
        "filePublic": "true",
        "fileName": "IMG_0001.JPG",
        "fileMediatype": "image/jpeg",
    }


@pytest.mark.parametrize(
    ("file_public", "marked", "written"),
    [(True, False, "true"), (False, False, "false"), (True, True, "false"), (False, True, "false")],
)
def test_a_file_is_public_only_when_media_allows_it_and_no_mark_not_public_holds(
    tmp_path: Path, *, file_public: bool, marked: bool, written: str
) -> None:
    held = sources(
        media=(dataclasses.replace(medium(), file_public=file_public, marked_not_public=marked),)
    )

    (row,) = _read(_written(tmp_path, held), Table.MEDIA)

    assert row["filePublic"] == written


@pytest.mark.parametrize(
    ("file_name", "kind", "media_type"),
    [
        ("a.JPG", MediaKind.STILL, "image/jpeg"),
        ("a.heic", MediaKind.STILL, "image/heic"),
        ("a.MP4", MediaKind.CLIP, "video/mp4"),
        ("a.avi", MediaKind.CLIP, "video/x-msvideo"),
        ("a.mpg", MediaKind.CLIP, "video/*"),
        ("a.raw", MediaKind.STILL, "image/*"),
        ("noextension", MediaKind.STILL, "image/*"),
    ],
)
def test_a_media_type_comes_from_the_extension_or_else_from_the_kind(
    file_name: str, kind: MediaKind, media_type: str, tmp_path: Path
) -> None:
    held = sources(media=(dataclasses.replace(medium(), file_name=file_name, kind=kind),))

    (row,) = _read(_written(tmp_path, held), Table.MEDIA)

    assert row["fileMediatype"] == media_type


def test_an_observation_row_sits_at_the_level_event_with_its_sequence_as_the_event(
    tmp_path: Path,
) -> None:
    (row,) = _read(_written(tmp_path, sources()), Table.OBSERVATIONS)

    assert _filled(row) == {
        "observationID": str(observation().observation_id),
        "deploymentID": "ST01_R1",
        "eventID": str(observation().sequence),
        "eventStart": "2025-03-03T09:00:00-05:00",
        "eventEnd": "2025-03-03T09:00:05-05:00",
        "observationLevel": "event",
        "observationType": "animal",
        "scientificName": "Tapirus pinchaque",
        "count": "2",
        "classificationMethod": "human",
        "classifiedBy": "PACHA, regla de consenso v7",
    }


def test_an_observation_that_a_model_classified_names_the_method_and_its_confidence(
    tmp_path: Path,
) -> None:
    guessed = dataclasses.replace(
        observation(),
        classification_method=ClassificationMethod.MACHINE,
        classification_probability=0.87,
    )

    (row,) = _read(_written(tmp_path, sources(observations=(guessed,))), Table.OBSERVATIONS)

    assert (row["classificationMethod"], row["classificationProbability"]) == ("machine", "0.87")


def test_an_observation_carries_its_life_stage_sex_behaviour_individual_and_comments(
    tmp_path: Path,
) -> None:
    full = dataclasses.replace(
        observation(),
        life_stage="adult",
        sex="female",
        behavior="Eats",
        individual="T-001",
        comments="Seen twice",
    )

    (row,) = _read(_written(tmp_path, sources(observations=(full,))), Table.OBSERVATIONS)

    assert [row[name] for name in ("lifeStage", "sex", "behavior", "individualID")] == [
        "adult",
        "female",
        "Eats",
        "T-001",
    ]
    assert row["observationComments"] == "Seen twice"


def test_the_tags_of_an_observation_are_name_value_pairs_between_pipes(tmp_path: Path) -> None:
    field = ObservationFieldId(uuid.UUID(int=7))
    tagged = dataclasses.replace(
        observation(),
        tags=(ObservationTag("Coat", "Wet", field), ObservationTag("Band|zone", "Low|High", field)),
    )

    (row,) = _read(_written(tmp_path, sources(observations=(tagged,))), Table.OBSERVATIONS)

    assert row["observationTags"] == "Coat:Wet|Band/zone:Low/High"


def test_a_medium_of_an_unlisted_deployment_stops_the_writer(tmp_path: Path) -> None:
    stray = dataclasses.replace(medium(), deployment=DeploymentId(uuid.UUID(int=99)))

    with pytest.raises(ValueError, match="does not list"):
        write_package(tmp_path, sources(media=(stray,)), METADATA)


def test_an_observation_of_an_unlisted_deployment_stops_the_writer(tmp_path: Path) -> None:
    stray = dataclasses.replace(observation(), deployment=DeploymentId(uuid.UUID(int=99)))

    with pytest.raises(ValueError, match="does not list"):
        write_package(tmp_path, sources(observations=(stray,)), METADATA)


def test_text_with_accents_commas_and_quotes_reads_back_as_written(tmp_path: Path) -> None:
    named = dataclasses.replace(deployment().station, location_name='Quebrada "alta", páramo norte')
    held = sources(deployments=(dataclasses.replace(deployment(), station=named),))

    (row,) = _read(_written(tmp_path, held), Table.DEPLOYMENTS)

    assert row["locationName"] == 'Quebrada "alta", páramo norte'


def test_the_descriptor_is_utf_8_with_its_characters_written_as_they_are(tmp_path: Path) -> None:
    made = dataclasses.replace(METADATA, title="Páramo alto")

    folder = _written(tmp_path, sources(), made)

    text = (folder / standard.DESCRIPTOR_FILE).read_bytes().decode("utf-8")
    assert '"title": "Páramo alto"' in text


def test_the_files_end_their_lines_with_a_line_feed_on_every_system(tmp_path: Path) -> None:
    folder = _written(tmp_path, sources())

    assert all(b"\r" not in (folder / table.file_name).read_bytes() for table in Table)


def test_the_writer_replaces_the_files_of_an_earlier_package_in_the_folder(tmp_path: Path) -> None:
    write_package(tmp_path, sources(deployments=(deployment(1), deployment(2))), METADATA)
    write_package(
        tmp_path, sources(deployments=(deployment(3),), media=(), observations=()), METADATA
    )

    assert [row["deploymentID"] for row in _read(tmp_path, Table.DEPLOYMENTS)] == ["ST03_R1"]
    assert json.loads((tmp_path / standard.DESCRIPTOR_FILE).read_text(encoding="utf-8"))["name"]
    assert not _read(tmp_path, Table.MEDIA)


def test_a_package_writes_its_three_tables_and_its_descriptor_and_nothing_else(
    tmp_path: Path,
) -> None:
    folder = _written(tmp_path, sources())

    assert sorted(path.name for path in folder.iterdir()) == [
        "datapackage.json",
        "deployments.csv",
        "media.csv",
        "observations.csv",
    ]


def test_the_media_keep_the_order_of_their_sources(tmp_path: Path) -> None:
    media = tuple(medium(number) for number in (3, 1, 2))

    rows = _read(_written(tmp_path, sources(media=media)), Table.MEDIA)

    assert [row["fileName"] for row in rows] == ["IMG_0003.JPG", "IMG_0001.JPG", "IMG_0002.JPG"]
