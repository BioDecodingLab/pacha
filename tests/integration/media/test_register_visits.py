"""Tests that Media's adapter of CardVisits reads what the Field register's own commands wrote.

The register writes its file through its service, and the adapter reads it only through the
kernel's views, opened read-only (D-1038, D-1057). Each visit must reach Media with the values
that the register holds, the answers on the camera's clock among them, since the import corrects
the card's times from them (D-1036, UC-14 E4).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.field_register import domain
from pacha.field_register.records import entity_of
from pacha.field_register.tables import DeploymentRow, VisitRow
from pacha.media.adapters import ADAPTERS, RegisterVisits, recorded_paths
from pacha.media.tables import open_own_file as open_media_file
from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId, StationId
from pacha.shared_kernel.views import (
    Deployment,
    DeploymentView,
    OrganisationView,
    OwnerFile,
    Visit,
    VisitView,
)
from tests.support.field_register import COORDINATOR, RegisterWorld, new_visit
from tests.support.module_files import ModuleFiles

# The team found the clock 12 minutes slow at the revision and read it before setting it.
REVISED: Final = dt.datetime(2026, 7, 2, 16, 20, tzinfo=dt.UTC)
CAMERA_TIME_BEFORE: Final = dt.datetime(2026, 7, 2, 16, 8, tzinfo=dt.UTC)
RETRIEVED: Final = dt.datetime(2026, 9, 30, 15, 5, tzinfo=dt.UTC)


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


def _as_view[V: (Visit, Deployment)](kind: type[V], entity: object) -> V:
    """Give the view's copy of a register object, from the attributes that the copy keeps."""
    return kind.model_validate({name: getattr(entity, name) for name in kind.model_fields})


@pytest.fixture
def register(data_folder: Path) -> Iterator[Register]:
    with RegisterWorld.open(data_folder) as world:
        camera = world.camera()
        deployment = world.deployment(camera, frozenset({world.survey()}))
        revision = new_visit(
            VisitAction.REVISION,
            REVISED,
            clock_found_wrong=True,
            camera_time_before_correction=CAMERA_TIME_BEFORE,
        )
        world.service.add_visit_by_hand(COORDINATOR, deployment, revision)
        retrieval = new_visit(VisitAction.RETRIEVAL, RETRIEVED)
        world.service.add_visit_by_hand(COORDINATOR, deployment, retrieval)
        owner = OwnerFile.of(data_folder, Module.FIELD_REGISTER)
        adapter = RegisterVisits(
            VisitView(owner),
            DeploymentView(owner),
            OrganisationView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)),
        )
        yield Register(world, adapter, deployment)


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


_DEPLOYMENT: Final = DeploymentId(uuid.uuid4())
_UNBUILT: Final[dict[str, Callable[[RegisterVisits], object]]] = {
    "get_visits_by_id": lambda reads: reads.get_visits_by_id(_DEPLOYMENT),
    "find_visits": lambda reads: reads.find_visits(StationId(uuid.uuid4()), None),
    "find_station": lambda reads: reads.find_station("ST03"),
    "find_deployment": lambda reads: reads.find_deployment(_DEPLOYMENT),
    "survey_name_of": lambda reads: reads.survey_name_of(_DEPLOYMENT),
    "get_camera": lambda reads: reads.get_camera(_DEPLOYMENT),
    "entry_control_photos": lambda reads: reads.entry_control_photos(_DEPLOYMENT),
    "taking_out": lambda reads: reads.taking_out(_DEPLOYMENT, CardId(uuid.uuid4())),
    "arrival_photo_tolerance": lambda reads: reads.arrival_photo_tolerance(),
}


@pytest.mark.parametrize("read", sorted(_UNBUILT))
def test_a_read_that_no_view_serves_yet_answers_as_not_built(register: Register, read: str) -> None:
    # The local API answers NotImplementedError with 501 until a task fills the view (D-1114).
    with pytest.raises(NotImplementedError):
        _UNBUILT[read](register.adapter)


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
