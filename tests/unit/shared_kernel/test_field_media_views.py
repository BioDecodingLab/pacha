"""Tests of the view reads that the Field register and Media take from each other's files.

Each test arranges the owner's rows with ModuleFiles, then reads them through the view, which
opens the owner's file read-only (D-1038, D-1057). The reads are the organisation of the data
folder, the first and the last confirmed time of a deployment's media, whether Media holds a card,
a person's display name, and the visits and the deployment that an import reads, with the visits'
answers on the camera's clock (D-1036). Media's rows also give the days of the stretches whose
times cannot be rebuilt (D-981).
"""

import datetime as dt
import itertools
import uuid
from typing import Final

import pytest

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.dtos import CardVisit, MediaSummary, Period
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    EndCause,
    FileState,
    MediaFileStatus,
    MediaKind,
    VisitAction,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    MediaId,
    OrganisationId,
    PersonId,
    SequenceId,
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
    PeopleView,
    Visit,
    VisitView,
)
from tests.support.clock import FakeClock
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


def test_the_first_medium_s_time_is_the_earliest_corrected_time_of_the_deployment_s_media(
    module_files: ModuleFiles,
) -> None:
    first = dt.datetime(2029, 3, 1, 15, 4, 5, 1, tzinfo=dt.UTC)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _medium(DEPLOYMENT, REVISED, confirmed=True),
        _medium(DEPLOYMENT, first, confirmed=True),
        _medium(DEPLOYMENT, first + dt.timedelta(microseconds=1), confirmed=True),
        # An earlier photo of another deployment stays out.
        _medium(OTHER_DEPLOYMENT, PLACED, confirmed=True),
    )

    earliest = _media_view(module_files).first_medium_time(DEPLOYMENT)

    assert earliest == first


def test_an_unconfirmed_photo_that_a_failed_clock_dated_years_early_is_no_first_medium(
    module_files: ModuleFiles,
) -> None:
    # The clock fell back to its factory date in the middle of the deployment, so its later photos
    # keep an unconfirmed time that lies before every right one (UC-14 E4.3, D-664).
    factory_date = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _medium(DEPLOYMENT, PLACED, confirmed=True),
        _medium(DEPLOYMENT, factory_date, confirmed=False),
    )

    assert _media_view(module_files).first_medium_time(DEPLOYMENT) == PLACED


def test_a_deployment_without_a_medium_of_confirmed_time_has_no_first_medium_time(
    module_files: ModuleFiles,
) -> None:
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _medium(DEPLOYMENT, REVISED, confirmed=False),
        _medium(OTHER_DEPLOYMENT, REVISED, confirmed=True),
    )

    assert _media_view(module_files).first_medium_time(DEPLOYMENT) is None


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.ERASED])
def test_a_first_medium_whose_file_left_still_gives_the_first_time(
    module_files: ModuleFiles, state: FileState
) -> None:
    # The medium keeps its record and its link to the deployment, whatever its file does (D-956).
    gone, kept = str(uuid.uuid4()), str(uuid.uuid4())
    module_files.arrange(
        Module.MEDIA,
        "media",
        {"id": gone, "file_state": state},
        {"id": kept, "file_state": FileState.AVAILABLE},
    )
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        {"id": gone, **_medium(DEPLOYMENT, PLACED, confirmed=True)},
        {"id": kept, **_medium(DEPLOYMENT, REVISED, confirmed=True)},
    )

    assert _media_view(module_files).first_medium_time(DEPLOYMENT) == PLACED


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


# The media of a sequence, as the review screen reads them from Media's file and local store
# (UC-16 main.1, E4; D-956, D-968).

SEQUENCE: Final = SequenceId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600020"))
OTHER_SEQUENCE: Final = SequenceId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600021"))
TAKEN: Final = dt.datetime(2029, 3, 5, 21, 14, 3, tzinfo=dt.UTC)
_FALLING = itertools.count(10**9, -1)


def _keep_medium(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One medium has these parts.
    files: ModuleFiles,
    sequence: SequenceId,
    name: str,
    state: FileState,
    *,
    taken: dt.datetime = TAKEN,
    in_store: bool = True,
    kind: MediaKind = MediaKind.STILL,
    duration: int | None = None,
    reason: str | None = None,
) -> MediaId:
    """Record one medium of a sequence in Media's file and, when asked, its file in the store."""
    # The identifiers fall as media are kept, so the first medium kept has the largest one and an
    # order by identifier alone puts the media in reverse.
    medium = MediaId(uuid.UUID(int=next(_FALLING)))
    # Each medium has its own file, so a file in the store never stands for another medium's.
    store_path = f"ST07_R1/{medium}-{name}"
    row = {"id": str(medium), "kind": kind, "file_state": state, "file_state_reason": reason}
    files.arrange(Module.MEDIA, "media", row)
    files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": str(medium),
            "file_name": name,
            "timestamp": taken,
            "sequence": str(sequence),
            "store_path": store_path,
            "duration": duration,
        },
    )
    if in_store:
        target = files.folder / MEDIA_STORE_FOLDER / store_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"\xff\xd8")
    return medium


def test_each_file_state_gives_its_status_and_a_file_outside_the_store_is_not_on_this_computer(
    module_files: ModuleFiles,
) -> None:
    # The mark of a lost, damaged, binned or erased file decides whatever the store holds, so
    # each of those files lies in the store here, and the whole one that the store lacks reads
    # «not on this computer».
    marks = {
        FileState.AVAILABLE: None,
        FileState.UNVERIFIED: None,
        FileState.UNREADABLE: MediaFileStatus.DAMAGED,
        FileState.LOST: MediaFileStatus.MISSING,
        FileState.IN_THE_RECYCLE_BIN: MediaFileStatus.IN_RECYCLE_BIN,
        FileState.ERASED: MediaFileStatus.ERASED,
    }
    media = {
        state: _keep_medium(module_files, SEQUENCE, f"{place}.JPG", state)
        for place, state in enumerate(marks)
    }
    absent = _keep_medium(module_files, SEQUENCE, "9.JPG", FileState.AVAILABLE, in_store=False)

    shown = _media_view(module_files).summaries(SEQUENCE)

    assert {each.medium: each.status for each in shown} == {
        **{medium: marks[state] for state, medium in media.items()},
        absent: MediaFileStatus.NOT_ON_THIS_COMPUTER,
    }


def test_the_media_of_a_sequence_come_in_the_camera_s_order_with_their_kind_and_length(
    module_files: ModuleFiles,
) -> None:
    # The files are written in an order that differs from the order of their times and names, and
    # two of them share a moment, so only the camera's order sorts them (UC-16 main.1).
    later = _keep_medium(
        module_files, SEQUENCE, "c.JPG", FileState.AVAILABLE, taken=TAKEN + dt.timedelta(seconds=2)
    )
    clip = _keep_medium(
        module_files,
        SEQUENCE,
        "a.MP4",
        FileState.AVAILABLE,
        taken=TAKEN - dt.timedelta(seconds=9),
        kind=MediaKind.CLIP,
        duration=12_500_000,
    )
    first = _keep_medium(module_files, SEQUENCE, "a.JPG", FileState.AVAILABLE)
    second = _keep_medium(module_files, SEQUENCE, "b.JPG", FileState.AVAILABLE)
    _keep_medium(module_files, OTHER_SEQUENCE, "z.JPG", FileState.AVAILABLE)

    shown = _media_view(module_files).summaries(SEQUENCE)

    assert shown == [
        MediaSummary(
            medium=clip,
            kind=MediaKind.CLIP,
            taken_at=TAKEN - dt.timedelta(seconds=9),
            status=None,
            duration=dt.timedelta(seconds=12.5),
        ),
        MediaSummary(
            medium=first, kind=MediaKind.STILL, taken_at=TAKEN, status=None, duration=None
        ),
        MediaSummary(
            medium=second, kind=MediaKind.STILL, taken_at=TAKEN, status=None, duration=None
        ),
        MediaSummary(
            medium=later,
            kind=MediaKind.STILL,
            taken_at=TAKEN + dt.timedelta(seconds=2),
            status=None,
            duration=None,
        ),
    ]


def test_a_sequence_that_media_s_file_lacks_has_no_media(module_files: ModuleFiles) -> None:
    _keep_medium(module_files, OTHER_SEQUENCE, "z.JPG", FileState.AVAILABLE)

    assert _media_view(module_files).summaries(SEQUENCE) == []


def test_a_sequence_lies_here_only_when_every_file_of_it_lies_in_the_store(
    module_files: ModuleFiles,
) -> None:
    whole, part, none = (SequenceId(uuid.uuid4()) for _ in range(3))
    for name in ("a.JPG", "b.JPG"):
        _keep_medium(module_files, whole, name, FileState.AVAILABLE)
    _keep_medium(module_files, part, "a.JPG", FileState.AVAILABLE)
    _keep_medium(module_files, part, "b.JPG", FileState.AVAILABLE, in_store=False)
    _keep_medium(module_files, none, "a.JPG", FileState.AVAILABLE, in_store=False)
    view = _media_view(module_files)

    here = {
        name: view.holds_here(sequence)
        for name, sequence in (("whole", whole), ("part", part), ("none", none))
    }

    assert here == {"whole": True, "part": False, "none": False}


@pytest.mark.parametrize("state", [FileState.LOST, FileState.ERASED, FileState.IN_THE_RECYCLE_BIN])
def test_a_file_that_never_comes_holds_no_sequence_back(
    module_files: ModuleFiles, state: FileState
) -> None:
    mixed, gone = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    _keep_medium(module_files, mixed, "a.JPG", FileState.AVAILABLE)
    _keep_medium(module_files, mixed, "b.JPG", state, in_store=False)
    _keep_medium(module_files, gone, "c.JPG", state, in_store=False)
    view = _media_view(module_files)

    assert view.holds_here(mixed) is True
    assert view.holds_here(gone) is False


@pytest.mark.parametrize(
    ("state", "reason"),
    [(FileState.ERASED, "a ranger asked for it"), (FileState.RETAINED, None)],
)
def test_a_medium_gives_its_state_and_an_erasure_reason_only_once_erased(
    module_files: ModuleFiles, state: FileState, reason: str | None
) -> None:
    medium = _keep_medium(module_files, SEQUENCE, "1.JPG", state, reason="a ranger asked for it")

    view = _media_view(module_files)

    assert view.file_state(medium) is state
    assert view.erase_reason(medium) == reason
    assert view.file_state(MediaId(uuid.uuid4())) is FileState.AVAILABLE
    assert view.erase_reason(MediaId(uuid.uuid4())) is None


def test_a_sequence_with_no_medium_does_not_lie_here(module_files: ModuleFiles) -> None:
    _keep_medium(module_files, OTHER_SEQUENCE, "z.JPG", FileState.AVAILABLE)

    assert _media_view(module_files).holds_here(SEQUENCE) is False


# The name that PACHA shows beside a person's work (UC-16 main.4, D-810).

NAMED: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600030"))
UNNAMED: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600031"))
STRANGER: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600032"))
DELETED: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600033"))


def _people_view(files: ModuleFiles) -> PeopleView:
    files.arrange(
        Module.SYNCHRONISATION,
        "person",
        {"id": str(NAMED), "full_name": "Freya Invented", "display_name": "Freya"},
        # A coordinator typed her full name, and she has not signed up yet.
        {"id": str(UNNAMED), "full_name": "Runa Invented", "display_name": None},
    )
    # A deletion takes the person's row and keeps the removal, which names her (D-228).
    files.arrange(Module.SYNCHRONISATION, "person_removal", {"id": str(DELETED)})
    return PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())


def test_a_person_shows_her_display_name_and_never_the_full_name_that_a_coordinator_typed(
    module_files: ModuleFiles,
) -> None:
    view = _people_view(module_files)

    assert (view.display_name_of(NAMED), view.display_name_of(UNNAMED)) == ("Freya", "")


def test_a_deleted_person_shows_an_empty_name(module_files: ModuleFiles) -> None:
    # A survey may still credit her, since delete_person reads only the records that she signed
    # (X1 of its contract), so her name must not fail the whole read.
    assert _people_view(module_files).display_name_of(DELETED) == ""


def test_an_unknown_person_has_no_display_name(module_files: ModuleFiles) -> None:
    view = _people_view(module_files)

    with pytest.raises(UnknownIdentifierError):
        view.display_name_of(STRANGER)


def _clock_medium(
    card: CardId, number: int, timestamp: dt.datetime, *, unrecoverable: bool = False
) -> dict[str, object]:
    return {
        "card": str(card),
        "deployment": str(DEPLOYMENT),
        "store_path": f"ST07_R1/IMG_{number}.JPG",
        "camera_timestamp": timestamp,
        "timestamp": timestamp,
        "time_confirmed": not unrecoverable,
        "time_unrecoverable": unrecoverable,
    }


def _arrange_failed_clock(files: ModuleFiles) -> MediaView:
    """Arrange the card of the retrieval, whose clock failed after 21 March and was never set.

    Its last confirmed photo reads 03:00 UTC, so it is of 20 March at the station's UTC-5.
    """
    _arrange_register(files)
    fallen = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)
    files.arrange(Module.MEDIA, "card", {"id": str(CARD), "period": Interval(PLACED, RETRIEVED)})
    files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(CARD, 1, dt.datetime(2029, 3, 21, 3, 0, tzinfo=dt.UTC)),
        _clock_medium(CARD, 2, fallen, unrecoverable=True),
    )
    return _media_view(files)


def test_a_stretch_of_media_s_rows_is_given_in_the_days_of_the_deployment_s_place(
    module_files: ModuleFiles,
) -> None:
    view = _arrange_failed_clock(module_files)

    found = view.unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 20), end=dt.date(2029, 4, 12))]


def test_a_period_cuts_a_stretch_and_a_stretch_left_within_one_day_is_none(
    module_files: ModuleFiles,
) -> None:
    view = _arrange_failed_clock(module_files)
    april = dt.datetime(2029, 4, 1, 12, 0, tzinfo=dt.UTC)

    later = view.unrecoverable_spans(DEPLOYMENT, Interval(april, None))
    inside = view.unrecoverable_spans(DEPLOYMENT, Interval(PLACED, april))
    one_day = view.unrecoverable_spans(DEPLOYMENT, Interval(april, april + dt.timedelta(hours=1)))
    outside = view.unrecoverable_spans(
        DEPLOYMENT, Interval(RETRIEVED, RETRIEVED + dt.timedelta(days=9))
    )

    assert later == [Period(start=dt.date(2029, 4, 1), end=dt.date(2029, 4, 12))]
    assert inside == [Period(start=dt.date(2029, 3, 20), end=dt.date(2029, 4, 1))]
    assert (one_day, outside) == ([], [])


def test_a_deployment_without_a_marked_medium_has_no_stretch(module_files: ModuleFiles) -> None:
    module_files.arrange(Module.MEDIA, "card", {"id": str(CARD), "period": Interval(PLACED, None)})
    module_files.arrange(Module.MEDIA, "card_medium", _clock_medium(CARD, 1, REVISED))

    found = _media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert not found
