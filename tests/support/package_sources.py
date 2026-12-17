"""Invented rows and metadata for the tests of the package writer and its checks (D-1082).

A test builds the sources of a small package from these makers and changes one fact with
``dataclasses.replace``, so each test names the one fact that it is about. Every name, place and
person is invented.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.publication.metadata import Contributor, Licences, PackageMetadata
from pacha.publication.rows import (
    CameraRow,
    CamtrapObservationId,
    DeploymentRow,
    MediumRow,
    ObservationRow,
    ObservationType,
    PackageSources,
    SequenceRow,
    StationRow,
)
from pacha.shared_kernel.dtos import ExportRequest, ExportScope, Position
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    EvidenceLevel,
    ExportPurpose,
    FileState,
    MediaContent,
    MediaKind,
    SamplingDesign,
)
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    MediaId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.values import Interval

OFFSET: Final = dt.timedelta(hours=-5)
"""The offset of the invented cameras' clocks, which the tables write their moments at."""
START: Final = dt.datetime(2025, 3, 1, 13, 0, tzinfo=dt.UTC)
END: Final = dt.datetime(2025, 3, 31, 13, 0, tzinfo=dt.UTC)
SEEN: Final = dt.datetime(2025, 3, 3, 14, 0, tzinfo=dt.UTC)
"""09:00 on 3 March 2025 at the offset: the first medium's moment."""
CREATED: Final = dt.datetime(2026, 12, 17, 10, 30, tzinfo=dt.UTC)
SURVEY: Final = SurveyId(uuid.UUID(int=500))

METADATA: Final = PackageMetadata(
    title="Highland survey 2025",
    contributors=(
        Contributor("Dana Whitfield", "principalInvestigator"),
        Contributor("Northern Ridge Trust", "rightsHolder"),
    ),
    licences=Licences(data="CC BY 4.0", media="CC BY-NC 4.0"),
    evidence_level=EvidenceLevel.FINAL_FIELDS,
    classified_by="PACHA, regla de consenso v7",
    created=CREATED,
)
"""The metadata of an internal package, which takes no version number."""


def deployment(number: int = 1) -> DeploymentRow:
    """Make a deployment of March 2025 at an invented station, with a whole camera setup.

    Args:
        number: Tells the deployments of one package apart: its code is «ST01_R1» for 1.

    Returns:
        The row.
    """
    station = StationRow(
        id=StationId(uuid.UUID(int=100 + number)),
        code=f"ST{number:02d}",
        location_name="Ridge pass",
        position=Position(latitude=-0.4512, longitude=-78.1406),
        generalised_position=Position(latitude=-0.5, longitude=-78.1),
        protected=False,
        random_code=None,
    )
    camera = CameraRow(
        identifier=f"CAM {number:02d}",
        make="Acme",
        model="Trail 9",
        delay=dt.timedelta(seconds=2),
        height=1.2,
        tilt=10.0,
        heading=90.0,
        detection_distance=15.0,
    )
    return DeploymentRow(
        id=DeploymentId(uuid.UUID(int=number)),
        code=f"ST{number:02d}_R1",
        period=Interval(START, END),
        partial=False,
        also_in=frozenset(),
        utc_offset=OFFSET,
        camera=camera,
        station=station,
        timestamp_issues=False,
        bait_use=False,
        feature_type=None,
    )


def medium(number: int = 1) -> MediumRow:
    """Make a photo of the first deployment, taken a few seconds after the one before it."""
    return MediumRow(
        id=MediaId(uuid.UUID(int=1000 + number)),
        deployment=DeploymentId(uuid.UUID(int=1)),
        sequence=SequenceId(uuid.UUID(int=2000 + number)),
        file_name=f"IMG_{number:04d}.JPG",
        capture_method=CaptureMethod.ACTIVITY_DETECTION,
        timestamp=SEEN + dt.timedelta(seconds=5 * number),
        kind=MediaKind.STILL,
        file_state=FileState.AVAILABLE,
        file_public=True,
        marked_not_public=False,
        store_path=f"store/IMG_{number:04d}.JPG",
        time_unrecoverable=False,
        carries_gps=False,
    )


def observation(number: int = 1) -> ObservationRow:
    """Make the observation of an animal in the first deployment's first sequence."""
    return ObservationRow(
        observation_id=CamtrapObservationId(uuid.UUID(int=3000 + number)),
        deployment=DeploymentId(uuid.UUID(int=1)),
        sequence=SequenceId(uuid.UUID(int=2001)),
        event_start=SEEN,
        event_end=SEEN + dt.timedelta(seconds=5),
        observation_type=ObservationType.ANIMAL,
        scientific_name="Tapirus pinchaque",
        count=2,
    )


def sources(
    deployments: tuple[DeploymentRow, ...] | None = None,
    media: tuple[MediumRow, ...] | None = None,
    observations: tuple[ObservationRow, ...] | None = None,
    design: SamplingDesign = SamplingDesign.SIMPLE_RANDOM,
) -> PackageSources:
    """Make the sources of one package; each part defaults to one row of its kind."""
    held = deployments if deployments is not None else (deployment(),)
    shown = media if media is not None else (medium(),)
    return PackageSources(
        design=design,
        surveys=frozenset({SURVEY}),
        deployments=held,
        media=shown,
        sequences=tuple(
            SequenceRow(
                id=item.sequence,
                deployment=item.deployment,
                start=item.timestamp,
                end=item.timestamp,
                media=(item.id,),
            )
            for item in shown
        ),
        observations=observations if observations is not None else (observation(),),
    )


def request(**changes: object) -> ExportRequest:
    """Make the request of an internal package of files, which keeps no exact place.

    Args:
        **changes: The fields of the request that the test is about, such as ``purpose``.

    Returns:
        The request.
    """
    fields: dict[str, object] = {
        "scope": ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None),
        "evidence_level": EvidenceLevel.FINAL_FIELDS,
        "media_content": MediaContent.FILES,
        "people_files": False,
        "exact_places": False,
        "password": None,
        "title": "Highland survey 2025",
        "data_licence": "CC BY 4.0",
        "media_licence": "CC BY-NC 4.0",
        "destination": "exports",
        "purpose": ExportPurpose.INTERNAL,
        "earlier_package": None,
        "version": None,
    }
    return ExportRequest.model_validate(fields | changes)
