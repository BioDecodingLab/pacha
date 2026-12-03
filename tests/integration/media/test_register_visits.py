"""Tests that Media's adapter of CardVisits reads what the Field register's own commands wrote.

The register writes its file through its service, and Synchronisation founds the organisation
through its own store; the adapter reads both files only through the kernel's views, opened
read-only (D-1038, D-1057). Each visit must reach Media with the values that the register holds,
the answers on the camera's clock among them, since the import corrects the card's times from
them (D-1036, UC-14 E4). The import's queries and a move read the rest: the candidate visits,
the deployment, its survey and camera, the entries' control photos, the visit that took a card
out and the organisation's tolerance for the clock on arrival (UC-14 main.2, E4.1, E19).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.field_register import domain
from pacha.field_register.records import entity_of
from pacha.field_register.tables import ControlPhotoRow, DeploymentRow, VisitRow
from pacha.media.adapters import ADAPTERS, RegisterViews, RegisterVisits, recorded_paths
from pacha.media.card_files import CameraTags
from pacha.media.tables import open_own_file as open_media_file
from pacha.shared_kernel.dtos import CardVisit, ControlPhotoOffer
from pacha.shared_kernel.enumerations import ControlPhotoSource, VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId, OrganisationId, VisitId
from pacha.shared_kernel.views import Deployment, OrganisationView, OwnerFile, Visit
from pacha.synchronisation.records import OrganisationBody
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.tables import open_own_file as open_synchronisation_file
from tests.contract_bindings.field_register.epicollect import confirm_all, season
from tests.support.field_register import (
    COORDINATOR,
    RegisterWorld,
    camera_details,
    card_record,
    new_visit,
)
from tests.support.module_files import ModuleFiles

# The team found the clock 12 minutes slow at the revision and read it before setting it.
REVISED: Final = dt.datetime(2026, 7, 2, 16, 20, tzinfo=dt.UTC)
CAMERA_TIME_BEFORE: Final = dt.datetime(2026, 7, 2, 16, 8, tzinfo=dt.UTC)
RETRIEVED: Final = dt.datetime(2026, 9, 30, 15, 5, tzinfo=dt.UTC)
# The camera's record names its make, its model and its serial number, as UC-12 registers them.
CAMERA: Final = camera_details("CAM 207").model_copy(
    update={"camera_make": "ACME", "camera_model": "TR-1", "serial_number": "SN-0207"}
)
CARD: Final = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6072b1"))


@dataclasses.dataclass(frozen=True)
class Register:
    """A register written by its own service, and the adapter that reads it.

    Attributes:
        world: The register's world, which holds its file and its service.
        adapter: Media's adapter over the views of that file.
        deployment: The deployment that the test placed.
    """

    world: RegisterWorld
    adapter: RegisterVisits
    deployment: DeploymentId

    def own_visits(self) -> list[domain.Visit]:
        """Read the deployment's visits as the register itself reads them, in time order."""
        rows = self.world.rows(VisitRow, VisitRow.deployment == str(self.deployment))
        with self.world.own.bound():
            visits = [entity_of(domain.Visit, row) for row in rows]
        return sorted(visits, key=lambda visit: visit.moment)

    def own_deployment(self) -> domain.Deployment:
        """Read the deployment as the register itself reads it."""
        (row,) = self.world.rows(DeploymentRow, DeploymentRow.id == str(self.deployment))
        with self.world.own.bound():
            return entity_of(domain.Deployment, row)


def _adapter(data_folder: Path) -> RegisterVisits:
    """Give Media's adapter over the views of the data folder's files, as the core composes it."""
    register = OwnerFile.of(data_folder, Module.FIELD_REGISTER)
    organisations = OrganisationView(OwnerFile.of(data_folder, Module.SYNCHRONISATION))
    return RegisterVisits(RegisterViews.over(register), organisations)


def _as_view[V: (Visit, Deployment)](kind: type[V], entity: object) -> V:
    """Give the view's copy of a register object, from the attributes that the copy keeps."""
    return kind.model_validate({name: getattr(entity, name) for name in kind.model_fields})


@pytest.fixture
def register(data_folder: Path) -> Iterator[Register]:
    with RegisterWorld.open(data_folder) as world:
        world.service.create_camera(COORDINATOR, CAMERA)
        deployment = world.deployment(world.camera_id("CAM 207"), frozenset({world.survey()}))
        revision = new_visit(
            VisitAction.REVISION,
            REVISED,
            clock_found_wrong=True,
            camera_time_before_correction=CAMERA_TIME_BEFORE,
        )
        world.service.add_visit_by_hand(COORDINATOR, deployment, revision)
        retrieval = new_visit(VisitAction.RETRIEVAL, RETRIEVED)
        world.service.add_visit_by_hand(COORDINATOR, deployment, retrieval)
        yield Register(world, _adapter(data_folder), deployment)


def test_each_visit_reaches_media_with_the_values_that_the_register_holds(
    register: Register,
) -> None:
    visits = register.adapter.get_visits(register.deployment)

    own = register.own_visits()
    assert visits == [_as_view(Visit, visit) for visit in own]
    # The revision keeps both answers on the clock, as the coordinator typed them (D-1036).
    revision = visits[1]
    assert (revision.action, revision.clock_found_wrong) == (VisitAction.REVISION, True)
    assert revision.camera_time_before_correction == CAMERA_TIME_BEFORE


def test_the_deployment_of_each_visit_is_the_one_that_the_register_holds(
    register: Register,
) -> None:
    expected = _as_view(Deployment, register.own_deployment())

    deployments = [register.adapter.get_deployment(v.id) for v in register.own_visits()]

    assert deployments == [expected] * 3


def test_the_retrieval_reaches_media_with_its_deployment_camera_and_station(
    register: Register,
) -> None:
    retrieval = register.own_visits()[-1]
    deployment = register.own_deployment()

    visit = register.adapter.get_visit(retrieval.id)

    assert visit == CardVisit(
        visit=retrieval.id,
        action=VisitAction.RETRIEVAL,
        moment=RETRIEVED,
        camera=deployment.camera,
        deployment=register.deployment,
        deployment_state=deployment.state,
        station="ST22",
    )


def _card_visit(register: Register, visit: domain.Visit) -> CardVisit:
    """Give a visit of the test's deployment as the import names it, at the new station ST22."""
    deployment = register.own_deployment()
    return CardVisit(
        visit=visit.id,
        action=visit.action,
        moment=visit.moment,
        camera=deployment.camera,
        deployment=register.deployment,
        deployment_state=deployment.state,
        station="ST22",
    )


def test_each_way_of_finding_the_card_s_visits_gives_the_deployment_s_visits(
    register: Register,
) -> None:
    station = register.world.station_of(register.deployment)
    expected = [_card_visit(register, visit) for visit in register.own_visits()]

    found = [
        register.adapter.find_visits(station, None),
        register.adapter.find_visits(None, register.deployment),
        register.adapter.find_visits(None, None),
    ]

    # The preview reads the station's visits, the named deployment's or every one (MQ1).
    assert found == [expected] * 3


def test_a_station_s_code_finds_the_station_that_the_placement_created(
    register: Register,
) -> None:
    station = register.world.station_of(register.deployment)

    found = (register.adapter.find_station("ST22"), register.adapter.find_station("ST23"))

    assert found == (station, None)


def test_the_visits_by_identifier_are_the_visits_that_the_register_holds(
    register: Register,
) -> None:
    own = register.own_visits()

    by_id = register.adapter.get_visits_by_id(register.deployment)

    assert by_id == {visit.id: _as_view(Visit, visit) for visit in own}
    assert list(by_id) == [visit.id for visit in own]


def test_the_deployment_survey_and_camera_reach_media_as_the_register_recorded_them(
    register: Register,
) -> None:
    deployment = register.adapter.find_deployment(register.deployment)
    survey = register.adapter.survey_name_of(register.deployment)
    camera = register.adapter.get_camera(register.deployment)

    assert deployment == _as_view(Deployment, register.own_deployment())
    assert survey == "Monitoring 2026"
    assert camera == CameraTags(make="ACME", model="TR-1", serial_number="SN-0207")


def test_the_visit_that_took_a_card_out_is_found_once_media_s_card_record_arrives(
    register: Register,
) -> None:
    retrieval = register.own_visits()[-1]
    before = register.adapter.taking_out(register.deployment, CARD)

    # The register reacts to Media's record of the card, which names the retrieval (D-1056).
    register.world.outbox.append(card_record(register.world, "ST22_R1", retrieval.id, card=CARD))
    after = register.adapter.taking_out(register.deployment, CARD)

    assert (before, after) == (None, retrieval.id)


def test_the_control_photos_of_an_imported_entry_reach_media_as_offers_of_its_visit(
    data_folder: Path,
) -> None:
    with RegisterWorld.open(data_folder) as world:
        # The season's placement entry carries two photos that the team took with a phone.
        season(world)
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({world.survey()})))
        photos = world.rows(ControlPhotoRow)
        (placement,) = world.rows(VisitRow, VisitRow.id == photos[0].visit)
        deployment = DeploymentId(uuid.UUID(placement.deployment))

        offers = _adapter(data_folder).entry_control_photos(deployment)

    moment = dt.datetime.fromisoformat(placement.moment)
    assert len(photos) == 2
    assert sorted(offers, key=lambda offer: str(offer.control_photo)) == [
        ControlPhotoOffer(
            control_photo=photo,
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=VisitId(uuid.UUID(placement.id)),
            time_shown=moment,
        )
        for photo in sorted(row.id for row in photos)
    ]


@pytest.mark.parametrize(
    "changed",
    [None, dt.timedelta(minutes=45)],
    ids=["the founding's 30 minutes", "a coordinator's 45 minutes"],
)
def test_the_tolerance_for_the_clock_on_arrival_is_the_one_that_synchronisation_keeps(
    data_folder: Path, changed: dt.timedelta | None
) -> None:
    founded = OrganisationBody(
        organisation=OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6072b2")),
        name="Invented valley trust",
    )
    with open_synchronisation_file(data_folder) as own, own.transaction() as connection:
        MembershipRows(connection).put_organisation(founded)
        # No command of the catalog changes the tolerance yet, so the test writes the column.
        if changed is not None:
            connection.execute(
                'UPDATE "organisation" SET "arrival_photo_tolerance" = ?',
                (changed // dt.timedelta(microseconds=1),),
            )

    tolerance = _adapter(data_folder).arrival_photo_tolerance()

    assert tolerance == (changed or dt.timedelta(minutes=30))


def test_the_store_finds_each_medium_by_the_path_that_its_import_recorded(
    module_files: ModuleFiles,
) -> None:
    (medium,) = module_files.arrange(
        Module.MEDIA, "card_medium", {"store_path": "ST22_R1/DCIM/100MEDIA/IMG_0001.JPG"}
    )
    never_imported = MediaId(uuid.uuid4())

    with open_media_file(module_files.folder) as own:
        path_of = recorded_paths(own)
        found = (path_of(MediaId(uuid.UUID(medium))), path_of(never_imported))

    assert found == (PurePosixPath("ST22_R1/DCIM/100MEDIA/IMG_0001.JPG"), None)


def test_media_s_table_of_adapters_reads_the_register_through_its_views() -> None:
    assert ADAPTERS.card_visits is RegisterVisits
