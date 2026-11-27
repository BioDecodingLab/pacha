"""Tests of the view reads that the Field register and Media take from each other's files.

Each test arranges the owner's rows with ModuleFiles, then reads them through the view, which
opens the owner's file read-only (D-1038, D-1057). The reads are the organisation of the data
folder, a deployment's last confirmed time, whether Media holds a card, and the visits and the
deployment that an import reads, with the visits' answers on the camera's clock (D-1036).
"""

import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import DeploymentState, EndCause, VisitAction
from pacha.shared_kernel.errors import UnknownIdentifierError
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
from pacha.shared_kernel.views import (
    BatchView,
    CardView,
    DeploymentView,
    MediaView,
    OrganisationView,
    Visit,
    VisitView,
)
from tests.support.media_world import deployment_view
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


def _deployment_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": str(DEPLOYMENT),
        "code": "ST07-CAM205",
        "period": Interval(PLACED, RETRIEVED),
        "utc_offset": UTC_MINUS_5,
        "camera_delay": dt.timedelta(seconds=30),
        "capture_setting": "3 photos",
        "camera_height": 0.6,
        "state": DeploymentState.ENDED,
        "end_cause": EndCause.RETRIEVED_AND_WORKING,
        "trap_nights": 42,
        "covered_trap_nights": 40,
        "bait_use": False,
        "timestamp_issues": True,
        "camera": str(CAMERA),
        "station": str(STATION),
    }
    return row | changes


def _visit_row(
    visit: VisitId, action: VisitAction, moment: dt.datetime, **changes: object
) -> dict[str, object]:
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


def _arrange_register(files: ModuleFiles, **deployment: object) -> None:
    """Arrange a deployment and its three visits, written in the reverse order of their times.

    The visits are its placement, a revision that answers both questions on the clock, and the
    retrieval that took the card out.
    """
    files.arrange(Module.FIELD_REGISTER, "station", {"id": str(STATION), "code": "ST07"})
    files.arrange(Module.FIELD_REGISTER, "deployment", _deployment_row(**deployment))
    files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        _visit_row(RETRIEVAL, VisitAction.RETRIEVAL, RETRIEVED, card_taken_out=CARD),
        _visit_row(
            REVISION,
            VisitAction.REVISION,
            REVISED,
            clock_found_wrong=True,
            camera_time_before_correction=CAMERA_TIME_BEFORE,
            clock_offset_on_arrival=OFFSET_ON_ARRIVAL,
            photo_dates=Interval(dt.date(2029, 3, 1), dt.date(2029, 3, 20)),
        ),
        _visit_row(PLACEMENT, VisitAction.PLACEMENT, PLACED),
    )


# The camera's clock ran 7 minutes fast, so each medium's camera time differs from its corrected
# time, as after the clock correction of UC-14 E4; the confirmed time is the corrected one (D-664).
CLOCK_FAST_BY: Final = dt.timedelta(minutes=7)


def _medium(
    deployment: DeploymentId, timestamp: dt.datetime, *, confirmed: bool
) -> dict[str, object]:
    return {
        "deployment": str(deployment),
        "timestamp": timestamp,
        "camera_timestamp": timestamp + CLOCK_FAST_BY,
        "time_confirmed": confirmed,
    }


def _media_view(files: ModuleFiles) -> MediaView:
    # Media's view reads a batch's sequences through Annotation's view and a camera's
    # deployments through the register's. A confirmed time touches neither and no file of the
    # local store, so both files and the store stay empty.
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    store = files.folder / MEDIA_STORE_FOLDER
    return MediaView(files.owner_file(Module.MEDIA), batches, deployments, local_store=store)


def test_the_organisation_of_the_data_folder_is_the_one_synchronisation_holds(
    module_files: ModuleFiles,
) -> None:
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": str(ORGANISATION)})

    current = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION)).current()

    assert current == ORGANISATION


def test_a_data_folder_that_joined_no_organisation_answers_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.SYNCHRONISATION)
    view = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(UnknownIdentifierError, match="no organisation"):
        view.current()


def test_the_bin_s_days_are_the_setting_that_synchronisation_holds(
    module_files: ModuleFiles,
) -> None:
    row = {"id": str(ORGANISATION), "recycle_bin_days": 45}
    module_files.arrange(Module.SYNCHRONISATION, "organisation", row)

    days = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION)).recycle_bin_days()

    assert days == 45


def test_a_data_folder_that_joined_no_organisation_has_no_bin_s_days(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.SYNCHRONISATION)
    view = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(UnknownIdentifierError, match="no organisation"):
        view.recycle_bin_days()


def test_a_deployment_without_a_confirmed_medium_has_no_last_confirmed_time(
    module_files: ModuleFiles,
) -> None:
    # The deployment's only medium waits for its time, and another deployment has a confirmed one.
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _medium(DEPLOYMENT, REVISED, confirmed=False),
        _medium(OTHER_DEPLOYMENT, REVISED, confirmed=True),
    )

    latest = _media_view(module_files).last_confirmed_time(DEPLOYMENT)

    assert latest is None


def test_the_last_confirmed_time_is_the_latest_corrected_time_of_the_deployment_s_confirmed_media(
    module_files: ModuleFiles,
) -> None:
    confirmed = [
        dt.datetime(2029, 3, 2, 3, 15, tzinfo=dt.UTC),
        dt.datetime(2029, 4, 10, 23, 59, 59, 999999, tzinfo=dt.UTC),
        dt.datetime(2029, 3, 28, 12, 0, tzinfo=dt.UTC),
    ]
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *(_medium(DEPLOYMENT, moment, confirmed=True) for moment in confirmed),
        # A later medium of the deployment whose time is unconfirmed, and a later confirmed
        # medium of another deployment, both stay out.
        _medium(DEPLOYMENT, RETRIEVED, confirmed=False),
        _medium(OTHER_DEPLOYMENT, RETRIEVED, confirmed=True),
    )

    latest = _media_view(module_files).last_confirmed_time(DEPLOYMENT)

    assert latest == dt.datetime(2029, 4, 10, 23, 59, 59, 999999, tzinfo=dt.UTC)


def test_a_card_counts_as_imported_only_once_media_s_file_holds_it(
    module_files: ModuleFiles,
) -> None:
    module_files.arrange(Module.MEDIA, "card", {"id": str(CARD), "label": "ST07_R1"})
    view = CardView(module_files.owner_file(Module.MEDIA))
    never_imported = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600010"))

    answers = (view.is_imported(CARD), view.is_imported(never_imported))

    assert answers == (True, False)


def test_the_visits_of_a_deployment_come_in_time_order_with_the_clock_answers(
    module_files: ModuleFiles,
) -> None:
    _arrange_register(module_files)

    visits = VisitView(module_files.owner_file(Module.FIELD_REGISTER)).get_visits(DEPLOYMENT)

    common = {
        "camera_found": True,
        "camera_on": True,
        "photo_dates": None,
        "clock_found_wrong": None,
        "camera_time_before_correction": None,
        "added_by_hand": True,
        "clock_disagrees": False,
        "clock_offset_on_arrival": None,
        "card_taken_out": None,
        "card_put_in": None,
    }
    assert visits == [
        Visit.model_validate({**common, "moment": PLACED, "action": VisitAction.PLACEMENT}),
        Visit.model_validate(
            {
                **common,
                "moment": REVISED,
                "action": VisitAction.REVISION,
                "photo_dates": Interval(dt.date(2029, 3, 1), dt.date(2029, 3, 20)),
                "clock_found_wrong": True,
                "camera_time_before_correction": CAMERA_TIME_BEFORE,
                "clock_offset_on_arrival": OFFSET_ON_ARRIVAL,
            }
        ),
        Visit.model_validate(
            {**common, "moment": RETRIEVED, "action": VisitAction.RETRIEVAL, "card_taken_out": CARD}
        ),
    ]


def test_two_visits_of_one_moment_come_in_the_order_of_their_identifiers(
    module_files: ModuleFiles,
) -> None:
    _arrange_register(module_files)
    # A second visit at the placement's moment, whose identifier sorts before the placement's.
    early = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600000"))
    module_files.arrange(
        Module.FIELD_REGISTER, "visit", _visit_row(early, VisitAction.REVISION, PLACED)
    )

    visits = VisitView(module_files.owner_file(Module.FIELD_REGISTER)).get_visits(DEPLOYMENT)

    assert [visit.action for visit in visits[:2]] == [VisitAction.REVISION, VisitAction.PLACEMENT]


def test_a_deployment_that_the_register_lacks_has_no_visits(module_files: ModuleFiles) -> None:
    _arrange_register(module_files)

    visits = VisitView(module_files.owner_file(Module.FIELD_REGISTER)).get_visits(OTHER_DEPLOYMENT)

    assert visits == []


def test_the_visit_that_took_a_card_out_comes_with_its_deployment_camera_and_station(
    module_files: ModuleFiles,
) -> None:
    _arrange_register(module_files)

    visit = VisitView(module_files.owner_file(Module.FIELD_REGISTER)).get_visit(RETRIEVAL)

    assert visit == CardVisit(
        visit=RETRIEVAL,
        action=VisitAction.RETRIEVAL,
        moment=RETRIEVED,
        camera=CAMERA,
        deployment=DEPLOYMENT,
        deployment_state=DeploymentState.ENDED,
        station="ST07",
    )


def test_the_deployment_of_a_visit_keeps_its_period_offset_and_counts(
    module_files: ModuleFiles,
) -> None:
    _arrange_register(module_files)

    deployment = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER)).get_deployment(
        REVISION
    )

    # The plain view leaves every optional field empty, so the expected view names only the
    # fields that the arranged row fills.
    expected = deployment_view(Interval(PLACED, RETRIEVED)).model_copy(
        update={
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
    )
    assert deployment == expected


def test_a_deleted_deployment_still_comes_with_its_deletion_time(
    module_files: ModuleFiles,
) -> None:
    # Media refuses an import into a deployment that another computer deleted (UC-14 E17).
    deleted = dt.datetime(2029, 4, 13, 9, 0, tzinfo=dt.UTC)
    _arrange_register(module_files, deleted_at=deleted, period=Interval(PLACED, None))

    deployment = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER)).get_deployment(
        RETRIEVAL
    )

    assert (deployment.deleted_at, deployment.period.end) == (deleted, None)


@pytest.mark.parametrize("read", ["get_visit", "get_deployment"])
def test_a_visit_that_the_register_lacks_answers_an_unknown_identifier(
    module_files: ModuleFiles, read: str
) -> None:
    _arrange_register(module_files)
    owner = module_files.owner_file(Module.FIELD_REGISTER)
    view = VisitView(owner) if read == "get_visit" else DeploymentView(owner)
    unknown = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600011"))

    with pytest.raises(UnknownIdentifierError, match=str(unknown)):
        getattr(view, read)(unknown)
