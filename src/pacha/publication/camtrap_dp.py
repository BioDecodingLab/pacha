"""Write one Camtrap DP package: its three tables and its descriptor, into a folder.

The tables follow Camtrap DP 1.0.2 (D-083, D-084, TC-5). Each row comes from the rows that
``pacha.publication.sources`` read, and each cell is text that the standard's schema accepts.
The writer decides nothing about what leaves PACHA: it writes the rows it gets, and the rules for
what leaves (``places`` and ``package``) hand it rows that already follow them. It copies no media
file.

The writer fills only the columns that PACHA has facts for, and leaves the others empty. One stays
empty by rule in every package: ``setupBy``, because a package for publication names no person and
a task adds the names to internal packages (UC-11 V1). ``observations.csv`` holds the rows of the
level «event», with the sequence as the event, and then the rows of the level «media», one for
each box, which alone fill ``mediaID`` and the four columns of the box (UC-11 main.2).

A medium's ``filePath`` is where the package holds the file, when ``pacha.publication.package``
copied it, and the file's name otherwise, which is the reference that a package without the file
carries.
"""

import csv
import datetime as dt
import itertools
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.publication.cell_text import flag_text, instant_text, number_text, whole_text
from pacha.publication.descriptor import package_descriptor
from pacha.publication.metadata import PackageMetadata
from pacha.publication.rows import (
    BoxRow,
    DeploymentRow,
    MediumRow,
    ObservationRow,
    ObservationTag,
    PackageSources,
)
from pacha.publication.standard import DESCRIPTOR_FILE, MEDIA_TYPES, Table
from pacha.shared_kernel.enumerations import MediaKind
from pacha.shared_kernel.identifiers import DeploymentId


class DeploymentColumn(StrEnum):
    """The columns of Camtrap DP's deployments table, in the order of the standard."""

    DEPLOYMENT_ID = "deploymentID"
    LOCATION_ID = "locationID"
    LOCATION_NAME = "locationName"
    LATITUDE = "latitude"
    LONGITUDE = "longitude"
    COORDINATE_UNCERTAINTY = "coordinateUncertainty"
    DEPLOYMENT_START = "deploymentStart"
    DEPLOYMENT_END = "deploymentEnd"
    SETUP_BY = "setupBy"
    CAMERA_ID = "cameraID"
    CAMERA_MODEL = "cameraModel"
    CAMERA_DELAY = "cameraDelay"
    CAMERA_HEIGHT = "cameraHeight"
    CAMERA_DEPTH = "cameraDepth"
    CAMERA_TILT = "cameraTilt"
    CAMERA_HEADING = "cameraHeading"
    DETECTION_DISTANCE = "detectionDistance"
    TIMESTAMP_ISSUES = "timestampIssues"
    BAIT_USE = "baitUse"
    FEATURE_TYPE = "featureType"
    HABITAT = "habitat"
    DEPLOYMENT_GROUPS = "deploymentGroups"
    DEPLOYMENT_TAGS = "deploymentTags"
    DEPLOYMENT_COMMENTS = "deploymentComments"


class MediaColumn(StrEnum):
    """The columns of Camtrap DP's media table, in the order of the standard."""

    MEDIA_ID = "mediaID"
    DEPLOYMENT_ID = "deploymentID"
    CAPTURE_METHOD = "captureMethod"
    TIMESTAMP = "timestamp"
    FILE_PATH = "filePath"
    FILE_PUBLIC = "filePublic"
    FILE_NAME = "fileName"
    FILE_MEDIATYPE = "fileMediatype"
    EXIF_DATA = "exifData"
    FAVORITE = "favorite"
    MEDIA_COMMENTS = "mediaComments"


class ObservationsTableColumn(StrEnum):
    """The columns of Camtrap DP's observations table, in the order of the standard."""

    OBSERVATION_ID = "observationID"
    DEPLOYMENT_ID = "deploymentID"
    MEDIA_ID = "mediaID"
    EVENT_ID = "eventID"
    EVENT_START = "eventStart"
    EVENT_END = "eventEnd"
    OBSERVATION_LEVEL = "observationLevel"
    OBSERVATION_TYPE = "observationType"
    CAMERA_SETUP_TYPE = "cameraSetupType"
    SCIENTIFIC_NAME = "scientificName"
    COUNT = "count"
    LIFE_STAGE = "lifeStage"
    SEX = "sex"
    BEHAVIOR = "behavior"
    INDIVIDUAL_ID = "individualID"
    INDIVIDUAL_POSITION_RADIUS = "individualPositionRadius"
    INDIVIDUAL_POSITION_ANGLE = "individualPositionAngle"
    INDIVIDUAL_SPEED = "individualSpeed"
    BBOX_X = "bboxX"
    BBOX_Y = "bboxY"
    BBOX_WIDTH = "bboxWidth"
    BBOX_HEIGHT = "bboxHeight"
    CLASSIFICATION_METHOD = "classificationMethod"
    CLASSIFIED_BY = "classifiedBy"
    CLASSIFICATION_TIMESTAMP = "classificationTimestamp"
    CLASSIFICATION_PROBABILITY = "classificationProbability"
    OBSERVATION_TAGS = "observationTags"
    OBSERVATION_COMMENTS = "observationComments"


# The columns of each table, which a test compares with the copy of the standard's schema.
COLUMNS: Final[Mapping[Table, type[StrEnum]]] = {
    Table.DEPLOYMENTS: DeploymentColumn,
    Table.MEDIA: MediaColumn,
    Table.OBSERVATIONS: ObservationsTableColumn,
}

_FAMILIES: Final = {MediaKind.STILL: "image/*", MediaKind.CLIP: "video/*"}


def write_package(
    folder: Path,
    sources: PackageSources,
    metadata: PackageMetadata,
    boxes: Iterable[Sequence[BoxRow]] = (),
) -> None:
    """Write the three tables and the descriptor of one package into an existing folder.

    The files are ``deployments.csv``, ``media.csv``, ``observations.csv`` and
    ``datapackage.json``, and the writer replaces any file of those names that the folder holds.

    Args:
        folder: The folder of the package, which must exist.
        sources: What the package holds, as the reads of the export give it.
        metadata: What no table holds: the title, the licences, the version and the rest.
        boxes: The box rows, one group for each deployment. The writer asks for one group at a
            time, so a season of files never sits in memory at once (QA-6).

    Raises:
        ValueError: When a medium or an observation names a deployment that the package lacks,
            which only a bug in the reads can cause.
    """
    listed = {item.id: item for item in sources.deployments}
    _write_table(
        folder / Table.DEPLOYMENTS.file_name,
        DeploymentColumn,
        (_deployment_cells(item, metadata) for item in sources.deployments),
    )
    _write_table(
        folder / Table.MEDIA.file_name,
        MediaColumn,
        (_medium_cells(item, _listed(listed, item.deployment)) for item in sources.media),
    )
    written = _write_table(
        folder / Table.OBSERVATIONS.file_name,
        ObservationsTableColumn,
        itertools.chain(
            (
                _observation_cells(item, _listed(listed, item.deployment), metadata)
                for item in sources.observations
            ),
            (
                _box_cells(item, _listed(listed, item.observation.deployment), metadata)
                for group in boxes
                for item in group
            ),
        ),
    )
    descriptor = package_descriptor(
        sources, metadata, media_level=written > len(sources.observations)
    )
    text = json.dumps(descriptor, ensure_ascii=False, indent=2)
    (folder / DESCRIPTOR_FILE).write_text(f"{text}\n", encoding="utf-8")


def _write_table[C: StrEnum](path: Path, columns: type[C], rows: Iterable[Mapping[C, str]]) -> int:
    """Write a table's header and rows as UTF-8 CSV, an empty cell where a row gives no value.

    Returns:
        How many rows the table holds, which the writer learns only as it writes them.
    """
    written = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow([column.value for column in columns])
        for row in rows:
            writer.writerow([row.get(column, "") for column in columns])
            written += 1
    return written


def _listed(
    deployments: Mapping[DeploymentId, DeploymentRow], deployment: DeploymentId
) -> DeploymentRow:
    """Give the row of the deployment that a medium or an observation names."""
    try:
        return deployments[deployment]
    except KeyError:
        message = f"the package holds a row of deployment {deployment}, which it does not list"
        raise ValueError(message) from None


def _given[C: StrEnum, T](
    cells: dict[C, str], column: C, value: T | None, text: Callable[[T], str]
) -> None:
    """Fill a cell when the facts hold a value, and leave it empty otherwise."""
    if value is not None:
        cells[column] = text(value)


def _deployment_cells(
    deployment: DeploymentRow, metadata: PackageMetadata
) -> dict[DeploymentColumn, str]:
    camera, station, offset = deployment.camera, deployment.station, deployment.utc_offset
    place = metadata.places.of(station)
    cells = {
        DeploymentColumn.DEPLOYMENT_ID: deployment.code,
        DeploymentColumn.LOCATION_ID: station.code,
        DeploymentColumn.LOCATION_NAME: station.location_name or "",
        DeploymentColumn.DEPLOYMENT_START: instant_text(deployment.period.start, offset),
        DeploymentColumn.CAMERA_ID: camera.identifier,
        DeploymentColumn.CAMERA_MODEL: "-".join(p for p in (camera.make, camera.model) if p),
        DeploymentColumn.TIMESTAMP_ISSUES: flag_text(deployment.timestamp_issues),
        DeploymentColumn.BAIT_USE: flag_text(deployment.bait_use),
        DeploymentColumn.FEATURE_TYPE: deployment.feature_type or "",
        DeploymentColumn.DEPLOYMENT_COMMENTS: _deployment_comments(deployment),
    }
    _given(cells, DeploymentColumn.DEPLOYMENT_END, deployment.period.end, _at(offset))
    _given(cells, DeploymentColumn.LATITUDE, place, lambda found: number_text(found.latitude))
    _given(cells, DeploymentColumn.LONGITUDE, place, lambda found: number_text(found.longitude))
    if place is not None:
        _given(cells, DeploymentColumn.COORDINATE_UNCERTAINTY, metadata.places.uncertainty, str)
    _given(cells, DeploymentColumn.CAMERA_DELAY, camera.delay, _seconds)
    _given(cells, DeploymentColumn.CAMERA_HEIGHT, camera.height, number_text)
    _given(cells, DeploymentColumn.CAMERA_TILT, camera.tilt, whole_text)
    _given(cells, DeploymentColumn.CAMERA_HEADING, camera.heading, whole_text)
    _given(cells, DeploymentColumn.DETECTION_DISTANCE, camera.detection_distance, number_text)
    return cells


def _at(offset: dt.timedelta) -> Callable[[dt.datetime], str]:
    """Give the function that writes a moment at a deployment's offset."""
    return lambda moment: instant_text(moment, offset)


def _seconds(delay: dt.timedelta) -> str:
    return whole_text(delay.total_seconds())


def _deployment_comments(deployment: DeploymentRow) -> str:
    """Say that a period cut the deployment (D-764) and which other packages hold it (D-766).

    The comment names each other package by its sampling design, which tells the packages of one
    export apart. A package's full name takes the marks that the export adds (UC-11 main.2), so
    the export decides how a comment names it.
    """
    notes = ["parcial"] if deployment.partial else []
    notes.extend(
        f"also in the package of design {design.value}"
        for design in sorted(deployment.also_in, key=lambda item: item.value)
    )
    return "; ".join(notes)


def _medium_cells(medium: MediumRow, deployment: DeploymentRow) -> dict[MediaColumn, str]:
    return {
        MediaColumn.MEDIA_ID: str(medium.id),
        MediaColumn.DEPLOYMENT_ID: deployment.code,
        MediaColumn.CAPTURE_METHOD: medium.capture_method.value,
        MediaColumn.TIMESTAMP: instant_text(medium.timestamp, deployment.utc_offset),
        MediaColumn.FILE_PATH: medium.package_path or medium.file_name,
        # A mark not public wins: no file of a marked medium is public (D-760, D-966).
        MediaColumn.FILE_PUBLIC: flag_text(medium.file_public and not medium.marked_not_public),
        MediaColumn.FILE_NAME: medium.file_name,
        MediaColumn.FILE_MEDIATYPE: _media_type(medium),
    }


def _media_type(medium: MediumRow) -> str:
    extension = PurePosixPath(medium.file_name).suffix.lower()
    return MEDIA_TYPES.get(extension, _FAMILIES[medium.kind])


def _observation_cells(
    observation: ObservationRow, deployment: DeploymentRow, metadata: PackageMetadata
) -> dict[ObservationsTableColumn, str]:
    at = _at(deployment.utc_offset)
    cells = {
        ObservationsTableColumn.OBSERVATION_ID: str(observation.observation_id),
        ObservationsTableColumn.DEPLOYMENT_ID: deployment.code,
        ObservationsTableColumn.EVENT_ID: str(observation.sequence),
        ObservationsTableColumn.EVENT_START: at(observation.event_start),
        ObservationsTableColumn.EVENT_END: at(observation.event_end),
        ObservationsTableColumn.OBSERVATION_LEVEL: "event",
        ObservationsTableColumn.OBSERVATION_TYPE: observation.observation_type.value,
        ObservationsTableColumn.SCIENTIFIC_NAME: observation.scientific_name or "",
        ObservationsTableColumn.LIFE_STAGE: observation.life_stage or "",
        ObservationsTableColumn.SEX: observation.sex or "",
        ObservationsTableColumn.BEHAVIOR: observation.behavior or "",
        ObservationsTableColumn.INDIVIDUAL_ID: observation.individual or "",
        ObservationsTableColumn.CLASSIFICATION_METHOD: observation.classification_method.value,
        ObservationsTableColumn.CLASSIFIED_BY: metadata.classified_by,
        ObservationsTableColumn.OBSERVATION_TAGS: _tags(observation.tags),
        ObservationsTableColumn.OBSERVATION_COMMENTS: observation.comments or "",
    }
    _given(cells, ObservationsTableColumn.COUNT, observation.count, str)
    _given(
        cells,
        ObservationsTableColumn.CLASSIFICATION_PROBABILITY,
        observation.classification_probability,
        number_text,
    )
    return cells


def _box_cells(
    item: BoxRow, deployment: DeploymentRow, metadata: PackageMetadata
) -> dict[ObservationsTableColumn, str]:
    """Write the row of the level «media» of one box, from the facts of its animal's row."""
    cells = _observation_cells(item.observation, deployment, metadata)
    box = item.box
    cells.update(
        {
            ObservationsTableColumn.OBSERVATION_LEVEL: "media",
            ObservationsTableColumn.MEDIA_ID: str(item.medium),
            ObservationsTableColumn.BBOX_X: number_text(box.bbox_x),
            ObservationsTableColumn.BBOX_Y: number_text(box.bbox_y),
            ObservationsTableColumn.BBOX_WIDTH: number_text(box.bbox_width),
            ObservationsTableColumn.BBOX_HEIGHT: number_text(box.bbox_height),
        }
    )
    return cells


def _tags(tags: Iterable[ObservationTag]) -> str:
    """Write the tags as Camtrap DP asks: «name:value» pairs, a pipe between two of them.

    A pipe inside a name or a value would split the pair, so it becomes a slash.
    """
    return "|".join(f"{_without_pipe(tag.name)}:{_without_pipe(tag.value)}" for tag in tags)


def _without_pipe(text: str) -> str:
    return text.replace("|", "/")
