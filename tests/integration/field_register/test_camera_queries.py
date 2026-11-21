"""Integration tests of the camera queries over the register's real SQLite file (UC-12).

RegisterWorld opens the module's own file in the test's folder, and the commands write each row
through the record bus, so every query here reads rows that SQLite holds (D-1057).
"""

from pathlib import Path

from pacha.shared_kernel.dtos import CameraRow
from pacha.shared_kernel.enumerations import RegistrationOutcomeKind, Role
from tests.contract_bindings.field_register.cameras import deleted, details, register
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.surveys import EXPERT
from tests.support.field_register import COORDINATOR, RegisterWorld


def test_an_expert_lists_the_cameras_with_the_station_code_and_no_owner(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        placed(world)
        world.service.create_camera(COORDINATOR, details("CAM 216", owner="Owl Ridge Trust"))

        listed = world.service.list_cameras(EXPERT, None, None)
        coordinator_sees = world.service.list_cameras(COORDINATOR, None, None)

        assert [(item.identifier, item.station, item.owner) for item in listed] == [
            ("CAM 207", "ST22", None),
            ("CAM 216", None, None),
        ]
        assert [item.owner for item in coordinator_sees] == [None, "Owl Ridge Trust"]


def test_a_table_row_of_a_deleted_cameras_identifier_waits_for_its_restore(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deleted(world, "CAM 211")
        rows = [
            CameraRow(identifier=label, camera_make=None, camera_model=None, owner=None)
            for label in ("CAM 211", "CAM 214")
        ]

        world.service.create_cameras(COORDINATOR, rows)
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211", "CAM 214"])

        assert [item.outcome for item in outcomes] == [
            RegistrationOutcomeKind.RESTORE_PROPOSED,
            RegistrationOutcomeKind.REGISTERED,
        ]
        assert world.service.list_cameras(COORDINATOR, None, None)[0].identifier == "CAM 214"


def test_a_live_holder_comes_before_the_deleted_camera_of_the_same_identifier(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        old = deleted(world)
        new = register(world, "CAM 203")

        holder = world.service.get_camera_holding_identifier(COORDINATOR, "CAM 203")
        offers = world.service.list_deleted_cameras(COORDINATOR)

        assert holder is not None
        assert (holder.camera, holder.deleted) == (new, False)
        assert [(offer.camera.camera, offer.needs_fix) for offer in offers] == [(old, True)]
