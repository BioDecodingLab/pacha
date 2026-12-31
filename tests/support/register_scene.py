"""An invented deployment in the Field register's file and Media's view over it.

The view tests of the register's reads and those of Media's stretches share this arrangement, so
one set of identifiers and times serves both.
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.enumerations import DeploymentState, EndCause, VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    OrganisationId,
    StationId,
    VisitId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView
from tests.support.module_files import ModuleFiles

ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600001"))
CAMERA: Final = CameraId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600002"))
STATION: Final = StationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600003"))
DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600004"))
OTHER_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600005"))
# The visits' identifiers sort as retrieval, placement, revision: neither the order of their
# moments nor its reverse, so a read that orders by identifier alone fails the time-order test.
RETRIEVAL: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600006"))
PLACEMENT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600007"))
REVISION: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600008"))
CARD: Final = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600009"))
# An invented camera at an invented station, placed at UTC-5 for six weeks.
PLACED: Final = dt.datetime(2029, 3, 1, 15, 0, tzinfo=dt.UTC)
REVISED: Final = dt.datetime(2029, 3, 20, 16, 30, tzinfo=dt.UTC)
RETRIEVED: Final = dt.datetime(2029, 4, 12, 14, 45, tzinfo=dt.UTC)
UTC_MINUS_5: Final = dt.timedelta(hours=-5)
# At the revision, the team found the clock 7 minutes fast and read it before correcting it.
CAMERA_TIME_BEFORE: Final = dt.datetime(2029, 3, 20, 16, 37, tzinfo=dt.UTC)
OFFSET_ON_ARRIVAL: Final = dt.timedelta(minutes=7)


# The fields of the arranged deployment that its view carries as the row holds them.
FILLED_FIELDS: Final[Mapping[str, object]] = {
    "code": "ST07-CAM205",
    "utc_offset": UTC_MINUS_5,
    "camera_delay": dt.timedelta(seconds=30),
    "capture_setting": "3 photos",
    "camera_height": 0.6,
    "state": DeploymentState.ENDED,
    "end_cause": EndCause.RETRIEVED_AND_WORKING,
    "trap_nights": 42,
    "covered_trap_nights": 40,
    "timestamp_issues": True,
}


def deployment_row(**changes: object) -> dict[str, object]:
    """Give the row of the deployment, with the columns that a test changes."""
    row: dict[str, object] = {
        "id": str(DEPLOYMENT),
        "period": Interval(PLACED, RETRIEVED),
        "bait_use": False,
        "camera": str(CAMERA),
        "station": str(STATION),
    }
    return row | dict(FILLED_FIELDS) | changes


def visit_row(
    visit: VisitId, action: VisitAction, moment: dt.datetime, **changes: object
) -> dict[str, object]:
    """Give the row of one visit of the deployment, with the columns that a test changes."""
    row: dict[str, object] = {
        "id": str(visit),
        "moment": moment,
        "action": action,
        "camera_found": True,
        "camera_on": True,
        "added_by_hand": True,
        "clock_disagrees": False,
        "deployment": str(DEPLOYMENT),
    }
    return row | changes


def arrange_register(
    files: ModuleFiles,
    *,
    revision_card: CardId | None = None,
    retrieval_card: CardId | None = CARD,
    **deployment: object,
) -> None:
    """Arrange a deployment and its three visits, written in the reverse order of their times.

    The visits are its placement, a revision that answers both questions on the clock, and the
    retrieval. Unless a test says otherwise, the retrieval names the card that it took out.
    """
    files.arrange(Module.FIELD_REGISTER, "station", {"id": str(STATION), "code": "ST07"})
    files.arrange(Module.FIELD_REGISTER, "deployment", deployment_row(**deployment))
    files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        visit_row(RETRIEVAL, VisitAction.RETRIEVAL, RETRIEVED, card_taken_out=retrieval_card),
        visit_row(
            REVISION,
            VisitAction.REVISION,
            REVISED,
            card_taken_out=revision_card,
            clock_found_wrong=True,
            camera_time_before_correction=CAMERA_TIME_BEFORE,
            clock_offset_on_arrival=OFFSET_ON_ARRIVAL,
            photo_dates=Interval(dt.date(2029, 3, 1), dt.date(2029, 3, 20)),
        ),
        visit_row(PLACEMENT, VisitAction.PLACEMENT, PLACED),
    )


def media_view(files: ModuleFiles) -> MediaView:
    """Give Media's view over the files that a test arranges."""
    # Media's view reads a batch's sequences through Annotation's view and a camera's
    # deployments through the register's. A confirmed time touches neither and no file of the
    # local store, so both files and the store stay empty.
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    store = files.folder / MEDIA_STORE_FOLDER
    return MediaView(files.owner_file(Module.MEDIA), batches, deployments, local_store=store)
