"""Tests of the view reads that Media's import takes from the Field register and Synchronisation.

Each test arranges the owner's rows with ModuleFiles, then reads them through the view, which
opens the owner's file read-only (D-1038, D-1057). The reads give the visits that may have taken
a card out, the visits by identifier, a deployment by identifier, its survey's name, its camera's
make and model, the control photos of the visits' entries, the visit that took a card out, the
organisation's tolerance for the clock on arrival (UC-14 main.2, E4.1, E19) and the organisation's
grouping interval for an archive's cards (UC-14 V9.3, D-260).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import CardVisit, ControlPhotoOffer
from pacha.shared_kernel.enumerations import ControlPhotoSource, DeploymentState, VisitAction
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    MediaId,
    StationId,
    SurveyId,
    VisitId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import (
    CameraIdentity,
    CameraView,
    DeploymentView,
    OrganisationView,
    OwnerFile,
    StationView,
    SurveyView,
    VisitView,
)
from tests.support.media_world import deployment_view
from tests.support.module_files import ModuleFiles


def _uuid(number: int) -> uuid.UUID:
    return uuid.UUID(f"0190f2a4-7c3e-7d1a-9b2c-3d4e5f60{number:04}")


# Station ST07 holds two cameras: CAM 205, whose retrieval took the card out, and CAM 206, still
# working. Station ST08 holds a third camera, and a deployment at ST07 that a coordinator deleted
# keeps its visit. Every name, place and time is invented.
STATION: Final = StationId(_uuid(1))
OTHER_STATION: Final = StationId(_uuid(2))
CAM_205: Final = CameraId(_uuid(3))
CAM_206: Final = CameraId(_uuid(4))
FIRST: Final = DeploymentId(_uuid(5))
SECOND: Final = DeploymentId(_uuid(6))
ELSEWHERE: Final = DeploymentId(_uuid(7))
DELETED: Final = DeploymentId(_uuid(8))
UNKNOWN: Final = DeploymentId(_uuid(9))
# The identifiers sort against the moments, so a read that orders by identifier alone fails.
FIRST_PLACEMENT: Final = VisitId(_uuid(19))
FIRST_RETRIEVAL: Final = VisitId(_uuid(11))
SECOND_PLACEMENT: Final = VisitId(_uuid(18))
SECOND_REVISION: Final = VisitId(_uuid(12))
ELSEWHERE_RETRIEVAL: Final = VisitId(_uuid(13))
DELETED_RETRIEVAL: Final = VisitId(_uuid(14))
CARD: Final = CardId(_uuid(20))
NEVER_TAKEN_OUT: Final = CardId(_uuid(21))
PHONE_PHOTO: Final = _uuid(30)
LINKED_PHOTO: Final = _uuid(31)
LINKED_MEDIUM: Final = MediaId(_uuid(32))
UNREAD_PHOTO: Final = _uuid(33)
UNREAD_MEDIUM: Final = MediaId(_uuid(34))
MAKE: Final = _uuid(40)
MODEL: Final = _uuid(41)
UTC_MINUS_5: Final = dt.timedelta(hours=-5)
FIRST_PLACED: Final = dt.datetime(2029, 3, 1, 15, 0, tzinfo=dt.UTC)
SECOND_PLACED: Final = dt.datetime(2029, 3, 5, 14, 0, tzinfo=dt.UTC)
ELSEWHERE_RETRIEVED: Final = dt.datetime(2029, 3, 20, 16, 0, tzinfo=dt.UTC)
DELETED_RETRIEVED: Final = dt.datetime(2029, 3, 25, 16, 0, tzinfo=dt.UTC)
SECOND_REVISED: Final = dt.datetime(2029, 4, 1, 15, 30, tzinfo=dt.UTC)
FIRST_RETRIEVED: Final = dt.datetime(2029, 4, 12, 14, 45, tzinfo=dt.UTC)
# The phone in the placement's photo showed 10:02 at the place, two minutes after the typed time.
# The camera's screen in the same photo showed 10:06, so the camera's clock ran four minutes fast.
PHONE_SHOWED: Final = dt.datetime(2029, 3, 1, 15, 2, tzinfo=dt.UTC)
CAMERA_SHOWED: Final = PHONE_SHOWED + dt.timedelta(minutes=4)


def _deployment(
    deployment: DeploymentId, camera: CameraId, station: StationId, code: str, **changes: object
) -> dict[str, object]:
    row: dict[str, object] = {
        "id": str(deployment),
        "code": code,
        "period": Interval(FIRST_PLACED, None),
        "utc_offset": UTC_MINUS_5,
        "state": DeploymentState.ACTIVE,
        "bait_use": False,
        "timestamp_issues": False,
        "camera": str(camera),
        "station": str(station),
    }
    return row | changes


def _visit(
    visit: VisitId,
    deployment: DeploymentId,
    action: VisitAction,
    moment: dt.datetime,
    **changes: object,
) -> dict[str, object]:
    return {
        "id": str(visit),
        "deployment": str(deployment),
        "action": action,
        "moment": moment,
        "camera_found": True,
        "added_by_hand": True,
        "clock_disagrees": False,
        **changes,
    }


def _arrange_station(files: ModuleFiles) -> None:
    """Arrange the two stations, their four deployments and six visits, written out of order."""
    register = Module.FIELD_REGISTER
    files.arrange(
        register,
        "station",
        {"id": str(STATION), "code": "ST07"},
        {"id": str(OTHER_STATION), "code": "ST08"},
    )
    files.arrange(register, "camera_make", {"id": str(MAKE), "name": "ACME"})
    files.arrange(
        register, "camera_model", {"id": str(MODEL), "name": "TR-1", "camera_make": str(MAKE)}
    )
    files.arrange(
        register,
        "camera",
        {
            "id": str(CAM_205),
            "identifier": "CAM 205",
            "serial_number": "SN-0205",
            "camera_make": str(MAKE),
            "camera_model": str(MODEL),
        },
        {"id": str(CAM_206), "identifier": "CAM 206"},
    )
    files.arrange(
        register,
        "deployment",
        _deployment(
            FIRST,
            CAM_205,
            STATION,
            "ST07-CAM205",
            period=Interval(FIRST_PLACED, FIRST_RETRIEVED),
            state=DeploymentState.ENDED,
        ),
        _deployment(SECOND, CAM_206, STATION, "ST07-CAM206"),
        _deployment(ELSEWHERE, CAM_206, OTHER_STATION, "ST08-CAM206"),
        _deployment(
            DELETED,
            CAM_205,
            STATION,
            "ST07-CAM205-2",
            deleted_at=dt.datetime(2029, 4, 2, tzinfo=dt.UTC),
        ),
    )
    files.arrange(
        register,
        "visit",
        _visit(FIRST_RETRIEVAL, FIRST, VisitAction.RETRIEVAL, FIRST_RETRIEVED, card_taken_out=CARD),
        _visit(SECOND_REVISION, SECOND, VisitAction.REVISION, SECOND_REVISED),
        _visit(DELETED_RETRIEVAL, DELETED, VisitAction.RETRIEVAL, DELETED_RETRIEVED),
        _visit(ELSEWHERE_RETRIEVAL, ELSEWHERE, VisitAction.RETRIEVAL, ELSEWHERE_RETRIEVED),
        _visit(SECOND_PLACEMENT, SECOND, VisitAction.PLACEMENT, SECOND_PLACED),
        _visit(FIRST_PLACEMENT, FIRST, VisitAction.PLACEMENT, FIRST_PLACED),
    )


def _card_visit(
    visit: VisitId,
    deployment: DeploymentId,
    action: VisitAction,
    moment: dt.datetime,
    camera: CameraId,
) -> CardVisit:
    state = DeploymentState.ENDED if deployment == FIRST else DeploymentState.ACTIVE
    station = "ST08" if deployment == ELSEWHERE else "ST07"
    return CardVisit(
        visit=visit,
        action=action,
        moment=moment,
        camera=camera,
        deployment=deployment,
        deployment_state=state,
        station=station,
    )


FIRST_PLACEMENT_VISIT: Final = _card_visit(
    FIRST_PLACEMENT, FIRST, VisitAction.PLACEMENT, FIRST_PLACED, CAM_205
)
SECOND_PLACEMENT_VISIT: Final = _card_visit(
    SECOND_PLACEMENT, SECOND, VisitAction.PLACEMENT, SECOND_PLACED, CAM_206
)
ELSEWHERE_VISIT: Final = _card_visit(
    ELSEWHERE_RETRIEVAL, ELSEWHERE, VisitAction.RETRIEVAL, ELSEWHERE_RETRIEVED, CAM_206
)
SECOND_REVISION_VISIT: Final = _card_visit(
    SECOND_REVISION, SECOND, VisitAction.REVISION, SECOND_REVISED, CAM_206
)
FIRST_RETRIEVAL_VISIT: Final = _card_visit(
    FIRST_RETRIEVAL, FIRST, VisitAction.RETRIEVAL, FIRST_RETRIEVED, CAM_205
)


def _visits(files: ModuleFiles) -> VisitView:
    return VisitView(files.owner_file(Module.FIELD_REGISTER))


def test_the_visits_at_a_station_come_from_both_its_cameras_in_time_order(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).find_card_visits(STATION, ELSEWHERE)

    # The station wins over the deployment, and the deleted deployment's retrieval stays out.
    assert found == [
        FIRST_PLACEMENT_VISIT,
        SECOND_PLACEMENT_VISIT,
        SECOND_REVISION_VISIT,
        FIRST_RETRIEVAL_VISIT,
    ]


def test_without_a_station_the_visits_are_those_of_the_named_deployment(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).find_card_visits(None, SECOND)

    assert found == [SECOND_PLACEMENT_VISIT, SECOND_REVISION_VISIT]


def test_without_a_station_or_a_deployment_every_visit_of_a_live_deployment_comes(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).find_card_visits(None, None)

    assert found == [
        FIRST_PLACEMENT_VISIT,
        SECOND_PLACEMENT_VISIT,
        ELSEWHERE_VISIT,
        SECOND_REVISION_VISIT,
        FIRST_RETRIEVAL_VISIT,
    ]


def test_a_deleted_deployment_offers_no_visit_even_when_the_coordinator_names_it(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).find_card_visits(None, DELETED)

    assert found == []


def test_the_visits_by_identifier_keep_the_time_order_of_get_visits(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    view = _visits(module_files)

    by_id = view.get_visits_by_id(SECOND)

    assert list(by_id) == [SECOND_PLACEMENT, SECOND_REVISION]
    assert list(by_id.values()) == view.get_visits(SECOND)
    assert view.get_visits_by_id(UNKNOWN) == {}


# Hypothesis draws each visit's identifier with its minute, so an example replays from its seed.
_VISITS_DRAWN: Final = st.lists(
    st.tuples(st.integers(min_value=0, max_value=60 * 24 * 90), st.uuids().map(VisitId)),
    max_size=6,
    unique_by=lambda drawn: drawn[1],
)


# Two visits of one minute, written larger identifier first: a read that keeps the order of
# insertion for a tie fails here.
@example(drawn=[(30, VisitId(_uuid(61))), (30, VisitId(_uuid(60)))])
@given(drawn=_VISITS_DRAWN)
def test_any_visits_of_a_deployment_come_by_identifier_in_time_order(
    tmp_path_factory: pytest.TempPathFactory, drawn: list[tuple[int, VisitId]]
) -> None:
    # Each example writes a fresh file, since Hypothesis runs many examples in one test.
    files = ModuleFiles(tmp_path_factory.mktemp("register"))
    files.arrange(Module.FIELD_REGISTER, "station", {"id": str(STATION), "code": "ST07"})
    files.arrange(
        Module.FIELD_REGISTER, "deployment", _deployment(FIRST, CAM_205, STATION, "ST07-CAM205")
    )
    files.arrange(Module.FIELD_REGISTER, "camera", {"id": str(CAM_205), "identifier": "CAM 205"})
    moments = [FIRST_PLACED + dt.timedelta(minutes=minute) for minute, _ in drawn]
    visits = [visit for _, visit in drawn]
    files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        *(
            _visit(v, FIRST, VisitAction.REVISION, moment)
            for v, moment in zip(visits, moments, strict=True)
        ),
    )
    view = _visits(files)

    by_id = view.get_visits_by_id(FIRST)
    candidates = view.find_card_visits(STATION, None)

    expected = sorted(zip(moments, visits, strict=True), key=lambda pair: (pair[0], str(pair[1])))
    assert list(by_id) == [visit for _, visit in expected]
    assert [by_id[visit].moment for visit in by_id] == [moment for moment, _ in expected]
    assert [found.visit for found in candidates] == [visit for _, visit in expected]


def test_a_deployment_comes_by_its_identifier_with_its_period_offset_and_code(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    view = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))

    deployment = view.find_deployment(FIRST)

    assert deployment == deployment_view(Interval(FIRST_PLACED, FIRST_RETRIEVED)).model_copy(
        update={"code": "ST07-CAM205", "state": DeploymentState.ENDED}
    )


def test_a_deleted_deployment_comes_by_its_identifier_with_its_deletion_time(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    view = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))

    deployment = view.find_deployment(DELETED)

    assert deployment.deleted_at == dt.datetime(2029, 4, 2, tzinfo=dt.UTC)


def _arrange_surveys(files: ModuleFiles) -> None:
    """Group the deployments in surveys, some of which a coordinator deleted.

    FIRST stands in two live surveys, SECOND in a deleted one only, DELETED in a deleted one and
    a live one, and ELSEWHERE in none.
    """
    valley, andes, archived = SurveyId(_uuid(50)), SurveyId(_uuid(51)), SurveyId(_uuid(52))
    files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {"id": str(valley), "name": "Valley 2029", "code": "V29"},
        {"id": str(andes), "name": "Andes 2029", "code": "A29"},
        {
            "id": str(archived),
            "name": "Archived 2028",
            "code": "R28",
            "deleted_at": dt.datetime(2029, 1, 3, tzinfo=dt.UTC),
        },
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        {"survey": str(valley), "deployment": str(FIRST)},
        {"survey": str(andes), "deployment": str(FIRST)},
        {"survey": str(archived), "deployment": str(SECOND)},
        {"survey": str(archived), "deployment": str(DELETED)},
        {"survey": str(valley), "deployment": str(DELETED)},
    )


@pytest.mark.parametrize(
    ("deployment", "name"),
    [(FIRST, "Andes 2029"), (SECOND, None), (DELETED, "Valley 2029"), (ELSEWHERE, None)],
    ids=[
        "two surveys give the first by name",
        "a deleted survey names none",
        "a live survey wins over a deleted one",
        "no survey",
    ],
)
def test_the_survey_name_of_a_deployment_is_the_first_of_its_live_surveys(
    module_files: ModuleFiles, deployment: DeploymentId, name: str | None
) -> None:
    _arrange_station(module_files)
    _arrange_surveys(module_files)
    view = SurveyView(module_files.owner_file(Module.FIELD_REGISTER))

    found = view.survey_name_of(deployment)

    assert found == name


# Each list holds the expected name last, so a read that keeps the order of the rows fails. In the
# first three cases, SQLite's order of code points would give the other name (MV3). In the second,
# both names agree up to the accent, so a key that keeps the accent's mark gives «Alto 2029».
@pytest.mark.parametrize(
    ("names", "first"),
    [
        (["Bosque 2029", "Ámbito norte"], "Ámbito norte"),
        (["Alto 2029", "Álamos 2029"], "Álamos 2029"),
        (["Bosque 2029", "arroyo seco"], "arroyo seco"),
        (["valle alto", "Valle alto"], "Valle alto"),
    ],
    ids=[
        "an accented initial is ignored",
        "an accent is ignored where the letters agree",
        "case is ignored",
        "the name as written breaks a tie",
    ],
)
def test_the_survey_name_of_a_deployment_follows_alphabetical_order(
    module_files: ModuleFiles, names: list[str], first: str
) -> None:
    _arrange_station(module_files)
    surveys = [SurveyId(_uuid(70 + number)) for number in range(len(names))]
    module_files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        *(
            {"id": str(survey), "name": name, "code": f"S{number}"}
            for number, (survey, name) in enumerate(zip(surveys, names, strict=True))
        ),
    )
    module_files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        *({"survey": str(survey), "deployment": str(FIRST)} for survey in surveys),
    )
    view = SurveyView(module_files.owner_file(Module.FIELD_REGISTER))

    found = view.survey_name_of(FIRST)

    assert found == first


@pytest.mark.parametrize(
    ("deployment", "identity"),
    [
        (FIRST, CameraIdentity(make="ACME", model="TR-1", serial_number="SN-0205")),
        (SECOND, CameraIdentity(make=None, model=None, serial_number=None)),
    ],
    ids=["a record with a make and a model", "a record without them"],
)
def test_the_camera_of_a_deployment_comes_with_the_make_model_and_serial_of_its_record(
    module_files: ModuleFiles, deployment: DeploymentId, identity: CameraIdentity
) -> None:
    _arrange_station(module_files)
    view = CameraView(module_files.owner_file(Module.FIELD_REGISTER))

    found = view.identity_of(deployment)

    assert found == identity


def _arrange_control_photos(files: ModuleFiles) -> None:
    """Attach control photos to the visits of FIRST and of ELSEWHERE.

    The placement's entry carries a photo that a card's import linked to its medium, with the
    times that the camera's screen and the phone showed. The retrieval's entry carries a photo of
    a phone, which no card has linked yet, and a linked photo whose screen nobody has read yet.
    A photo marked camera setup on the card, and the entry photo of another deployment, stay out.
    """
    files.arrange(
        Module.FIELD_REGISTER,
        "control_photo",
        {
            "id": str(PHONE_PHOTO),
            "source": ControlPhotoSource.VISIT_ENTRY,
            "visit": str(FIRST_RETRIEVAL),
        },
        {
            "id": str(LINKED_PHOTO),
            "source": ControlPhotoSource.VISIT_ENTRY,
            "visit": str(FIRST_PLACEMENT),
            "medium": str(LINKED_MEDIUM),
            "camera_time": CAMERA_SHOWED,
            "real_time": PHONE_SHOWED,
        },
        {
            "id": str(UNREAD_PHOTO),
            "source": ControlPhotoSource.VISIT_ENTRY,
            "visit": str(FIRST_RETRIEVAL),
            "medium": str(UNREAD_MEDIUM),
        },
        {"source": ControlPhotoSource.MARKED_CAMERA_SETUP, "visit": str(FIRST_RETRIEVAL)},
        {"source": ControlPhotoSource.VISIT_ENTRY, "visit": str(ELSEWHERE_RETRIEVAL)},
    )


def test_each_entry_photo_of_a_deployment_s_visits_comes_as_an_offer_in_visit_order(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    _arrange_control_photos(module_files)

    offers = _visits(module_files).entry_control_photos(FIRST)

    assert offers == [
        # A linked photo names its medium and shows the camera's time, which the clock check
        # compares with the phone's real time.
        ControlPhotoOffer(
            control_photo=LINKED_MEDIUM,
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=FIRST_PLACEMENT,
            time_shown=CAMERA_SHOWED,
        ),
        # A photo that no card has linked names itself and shows its visit's typed time.
        ControlPhotoOffer(
            control_photo=str(PHONE_PHOTO),
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=FIRST_RETRIEVAL,
            time_shown=FIRST_RETRIEVED,
        ),
        # A linked photo whose screen nobody has read names its medium and shows its visit's
        # typed time, because the camera's time stays unknown until someone reads the screen.
        ControlPhotoOffer(
            control_photo=UNREAD_MEDIUM,
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=FIRST_RETRIEVAL,
            time_shown=FIRST_RETRIEVED,
        ),
    ]
    assert _visits(module_files).entry_control_photos(SECOND) == []


@pytest.mark.parametrize(
    ("card", "visit"),
    [(CARD, FIRST_RETRIEVAL), (NEVER_TAKEN_OUT, None)],
    ids=["a card that the retrieval took out", "a card that no visit names"],
)
def test_the_visit_that_took_a_card_out_of_a_deployment_is_the_one_that_names_it(
    module_files: ModuleFiles, card: CardId, visit: VisitId | None
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).taking_out(FIRST, card)

    assert found == visit


def test_of_two_visits_that_name_one_card_the_earlier_took_it_out(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    # A revision a day before the retrieval names the card too, as a field entry typed with the
    # wrong visit would. Its identifier sorts after the retrieval's, so only its moment wins.
    earlier = VisitId(_uuid(17))
    revised = FIRST_RETRIEVED - dt.timedelta(days=1)
    module_files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        _visit(earlier, FIRST, VisitAction.REVISION, revised, card_taken_out=CARD),
    )

    found = _visits(module_files).taking_out(FIRST, CARD)

    assert found == earlier


def test_a_card_that_a_visit_of_another_deployment_took_out_gives_no_visit(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)

    found = _visits(module_files).taking_out(SECOND, CARD)

    assert found is None


def test_the_station_of_a_code_is_the_one_that_holds_it_exactly(
    module_files: ModuleFiles,
) -> None:
    _arrange_station(module_files)
    view = StationView(module_files.owner_file(Module.FIELD_REGISTER))

    found = (view.find_station("ST08"), view.find_station("st08"), view.find_station("ST09"))

    assert found == (OTHER_STATION, None, None)


_READS_OF_A_DEPLOYMENT: Final[dict[str, Callable[[OwnerFile], object]]] = {
    "find_deployment": lambda owner: DeploymentView(owner).find_deployment(UNKNOWN),
    "survey_name_of": lambda owner: SurveyView(owner).survey_name_of(UNKNOWN),
    "identity_of": lambda owner: CameraView(owner).identity_of(UNKNOWN),
    "taking_out": lambda owner: VisitView(owner).taking_out(UNKNOWN, CARD),
}


@pytest.mark.parametrize("read", sorted(_READS_OF_A_DEPLOYMENT))
def test_a_deployment_that_the_register_lacks_answers_an_unknown_identifier(
    module_files: ModuleFiles, read: str
) -> None:
    _arrange_station(module_files)
    owner = module_files.owner_file(Module.FIELD_REGISTER)

    with pytest.raises(UnknownIdentifierError, match=str(UNKNOWN)):
        _READS_OF_A_DEPLOYMENT[read](owner)


@pytest.mark.parametrize(
    "tolerance",
    [dt.timedelta(minutes=30), dt.timedelta(minutes=45)],
    ids=["the default of 30 minutes", "another of 45 minutes"],
)
def test_the_tolerance_for_the_clock_on_arrival_is_the_organisation_s_own(
    module_files: ModuleFiles, tolerance: dt.timedelta
) -> None:
    module_files.arrange(
        Module.SYNCHRONISATION,
        "organisation",
        {"id": str(_uuid(60)), "arrival_photo_tolerance": tolerance},
    )
    view = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION))

    found = view.get_arrival_tolerance()

    assert found == tolerance


@pytest.mark.parametrize(
    "interval",
    [dt.timedelta(seconds=30), dt.timedelta(seconds=60)],
    ids=["the default of 30 seconds", "another of 60 seconds"],
)
def test_the_grouping_interval_of_an_archive_s_cards_is_the_organisation_s_own(
    module_files: ModuleFiles, interval: dt.timedelta
) -> None:
    module_files.arrange(
        Module.SYNCHRONISATION,
        "organisation",
        {"id": str(_uuid(60)), "default_grouping_interval": interval},
    )
    view = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION))

    found = view.get_default_grouping_interval()

    assert found == interval


def test_a_data_folder_without_an_organisation_has_no_tolerance(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    files.create(Module.SYNCHRONISATION)
    view = OrganisationView(files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(UnknownIdentifierError, match="no organisation"):
        view.get_arrival_tolerance()


def test_a_data_folder_with_two_organisations_gives_no_tolerance(
    module_files: ModuleFiles,
) -> None:
    # No act writes a second organisation into a data folder, so the read refuses to pick one of
    # the two tolerances.
    module_files.arrange(
        Module.SYNCHRONISATION,
        "organisation",
        {"id": str(_uuid(60)), "arrival_photo_tolerance": dt.timedelta(minutes=30)},
        {"id": str(_uuid(61)), "arrival_photo_tolerance": dt.timedelta(minutes=45)},
    )
    view = OrganisationView(module_files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(ValueError, match="too many values to unpack"):
        view.get_arrival_tolerance()
