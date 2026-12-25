"""The camera commands on the real SQLite file and record file: their rules and their records.

Each test drives the service of a RegisterWorld, whose rows follow from the records that the
commands append (D-1056). The last test writes the records into a signed record file, and a
second computer rebuilds the same rows from it (QA-4, S2 of D-1061).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.domain import Camera, CameraEvent, CameraSpelling, Deployment
from pacha.field_register.errors import (
    CameraEditedMeanwhile,
    CameraIdentifierInUse,
    RestoreConflictUnresolved,
    RestoreUndoBlocked,
)
from pacha.field_register.records import Entity, RecordWriter, entity_of
from pacha.field_register.tables import (
    CameraMakeRow,
    CameraModelRow,
    CameraRow,
    CameraSpellingRow,
    DeploymentRow,
    OwnerRow,
)
from pacha.shared_kernel.dtos import CameraRow as CameraListRow
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    RegistrationOutcomeKind,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import CameraId, SurveyId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import OwnerFile
from tests.contract_bindings.field_register.cameras import (
    ANOTHER_LABEL,
    LATER,
    OTHER_COORDINATOR,
    changed_by_another,
    deleted,
    details,
    register,
    restored_as_another,
    row_of,
)
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    ORGANISATION,
    RegisterWorld,
    second_computer,
)


def _row(
    identifier: str, make: str | None = None, model: str | None = None, owner: str | None = None
) -> CameraListRow:
    return CameraListRow(identifier=identifier, camera_make=make, camera_model=model, owner=owner)


def test_her_second_change_meets_no_refusal_when_nobody_else_changed_it(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 212")
        world.service.update_camera(COORDINATOR, camera, details("CAM 212", comment="64 GB card"))

        world.service.update_camera(COORDINATOR, camera, details("CAM 212", serial_number="SN-9"))

        row = row_of(world, camera)
    assert (row.comment, row.serial_number) == ("64 GB card", "SN-9")


def test_a_change_after_another_coordinator_s_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 212")
        world.service.update_camera(COORDINATOR, camera, details("CAM 212", comment="64 GB card"))
        changed_by_another(world, camera, "Strap worn")

        with pytest.raises(CameraEditedMeanwhile):
            world.service.update_camera(COORDINATOR, camera, details("CAM 212", comment="Both"))
        assert row_of(world, camera).comment == "Strap worn"


def test_each_change_supersedes_the_record_that_wrote_the_camera_before(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 212")
        first = row_of(world, camera).record

        world.service.update_camera(COORDINATOR, camera, details("CAM 213"))

        row = row_of(world, camera)
        (change,) = [r for r in world.outbox.waiting.made if r.type == "Camera"][1:]
    assert change.superseded_record == uuid.UUID(first)
    assert (row.record, row.superseded_record) == (str(change.identifier), first)


def test_a_label_that_only_a_deleted_camera_holds_is_free_for_a_change(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deleted(world, "CAM 211")
        camera = world.camera("CAM 213")

        world.service.update_camera(COORDINATOR, camera, details("CAM 211"))

        assert row_of(world, camera).identifier == "CAM 211"
        (spelling,) = world.rows(CameraSpellingRow)
    assert spelling.text == "CAM 213"


def test_keeping_the_label_adds_no_spelling_and_a_held_label_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 213")
        world.camera("CAM 205")
        world.service.update_camera(COORDINATOR, camera, details("CAM 213", comment="Lent"))

        with pytest.raises(CameraIdentifierInUse):
            world.service.update_camera(COORDINATOR, camera, details("CAM 205"))
        assert not world.rows(CameraSpellingRow)


def test_another_make_without_a_model_drops_the_model_of_the_earlier_make(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 217")
        given = details("CAM 217", camera_make="Reconix", camera_model="HyperFire 2")
        world.service.update_camera(COORDINATOR, camera, given)

        world.service.update_camera(COORDINATOR, camera, details("CAM 217", camera_make="Reconyx"))

        row = row_of(world, camera)
        (reconyx,) = world.rows(CameraMakeRow, CameraMakeRow.name == "Reconyx")
    assert (row.camera_make, row.camera_model) == (reconyx.id, None)


def test_the_same_make_without_a_model_keeps_the_model(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 217")
        given = details("CAM 217", camera_make="Reconyx", camera_model="HyperFire 2")
        world.service.update_camera(COORDINATOR, camera, given)

        world.service.update_camera(COORDINATOR, camera, details("CAM 217", camera_make="Reconyx"))

        row = row_of(world, camera)
        (hyperfire,) = world.rows(CameraModelRow)
    assert row.camera_model == hyperfire.id
    assert hyperfire.name == "HyperFire 2"


def test_recorded_names_serve_a_change_and_a_list_without_a_second_row(tmp_path: Path) -> None:
    names = {"camera_make": "Reconyx", "camera_model": "HyperFire 2", "owner": "Andes Trust"}
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_camera(COORDINATOR, details("CAM 221", **names))
        camera = world.camera("CAM 222")

        world.service.update_camera(COORDINATOR, camera, details("CAM 222", **names))
        world.service.create_cameras(COORDINATOR, [_row("CAM 223", *names.values())])

        cameras = world.rows(CameraRow)
        (make,) = world.rows(CameraMakeRow)
        (model,) = world.rows(CameraModelRow)
        (owner,) = world.rows(OwnerRow)
    assert {(c.camera_make, c.camera_model, c.owner) for c in cameras} == {
        (make.id, model.id, owner.id)
    }


def test_a_model_without_its_make_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 217")
        with pytest.raises(ValueError, match="make"):
            world.service.update_camera(COORDINATOR, camera, details("CAM 217", camera_model="X"))
        with pytest.raises(ValueError, match="make"):
            world.service.create_cameras(COORDINATOR, [_row("CAM 218", model="X")])


def test_a_list_adds_each_new_name_once_and_refuses_a_repeated_row(tmp_path: Path) -> None:
    rows = [
        _row("CAM 214", "Reconyx", "HyperFire 2", "Andes Trust"),
        _row("CAM 216", "Reconyx", "HyperFire 2", "Alto Tambo"),
        _row("CAM 214", "Browning", None, None),
    ]
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_cameras(COORDINATOR, rows)

        cameras = sorted(row.identifier for row in world.rows(CameraRow))
        codes = sorted(row.code for row in world.rows(OwnerRow))
        names = [len(world.rows(model)) for model in (CameraMakeRow, CameraModelRow)]
    assert cameras == ["CAM 214", "CAM 216"]
    assert codes == ["AT", "AT-2"]
    assert names == [1, 1]


def test_rows_that_share_a_new_owner_add_that_owner_once(tmp_path: Path) -> None:
    rows = [_row(f"CAM {number}", owner="Andes Trust") for number in (224, 225, 226)]
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_cameras(COORDINATOR, rows)

        (owner,) = world.rows(OwnerRow)
        cameras = world.rows(CameraRow)
    assert owner.code == "AT"
    assert [camera.owner for camera in cameras] == [owner.id] * 3


def test_a_list_proposes_to_restore_a_deleted_camera_of_the_same_owner(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = deleted(world, "CAM 211")

        world.service.create_cameras(COORDINATOR, [_row("CAM 211")])

        cameras = world.rows(CameraRow, CameraRow.identifier == "CAM 211")
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211"])
    assert [row.id for row in cameras] == [str(camera)]
    assert [o.outcome for o in outcomes] == [RegistrationOutcomeKind.RESTORE_PROPOSED]


def test_a_list_registers_a_label_that_a_deleted_camera_of_another_owner_holds(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deleted(world, "CAM 211")

        world.service.create_cameras(COORDINATOR, [_row("CAM 211", owner="Owl Ridge Trust")])

        cameras = world.rows(CameraRow, CameraRow.identifier == "CAM 211")
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211"])
    assert sorted(camera.deleted_at is None for camera in cameras) == [False, True]
    assert [o.outcome for o in outcomes] == [RegistrationOutcomeKind.REGISTERED]


def _deleted_of_owner(world: RegisterWorld, identifier: str, owner: str) -> CameraId:
    """Register a camera of a recorded owner, delete it and let the clock move on."""
    world.service.create_camera(COORDINATOR, details(identifier, owner=owner))
    camera = world.camera_id(identifier)
    world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
    world.clock.advance(LATER)
    return camera


def test_a_row_of_the_deleted_cameras_recorded_owner_proposes_its_restore(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = _deleted_of_owner(world, "CAM 211", "Owl Ridge Trust")

        world.service.create_cameras(COORDINATOR, [_row("CAM 211", owner="Owl Ridge Trust")])

        cameras = world.rows(CameraRow, CameraRow.identifier == "CAM 211")
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211"])
    assert [row.id for row in cameras] == [str(camera)]
    assert [o.outcome for o in outcomes] == [RegistrationOutcomeKind.RESTORE_PROPOSED]


@pytest.mark.parametrize("owner", ["Lakeside Group", None])
def test_a_row_of_another_or_no_owner_registers_a_camera_beside_the_deleted_one(
    tmp_path: Path, owner: str | None
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_camera(COORDINATOR, details("CAM 230", owner="Lakeside Group"))
        _deleted_of_owner(world, "CAM 211", "Owl Ridge Trust")

        world.service.create_cameras(COORDINATOR, [_row("CAM 211", owner=owner)])

        cameras = world.rows(CameraRow, CameraRow.identifier == "CAM 211")
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211"])
    assert sorted(camera.deleted_at is None for camera in cameras) == [False, True]
    assert [o.outcome for o in outcomes] == [RegistrationOutcomeKind.REGISTERED]


def test_a_list_whose_rows_are_all_held_appends_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.camera("CAM 205")
        made = len(world.outbox.waiting.made)

        world.service.create_cameras(COORDINATOR, [_row("CAM 205")])

        assert len(world.outbox.waiting.made) == made


def test_a_deleted_camera_keeps_its_state_and_its_deployments_keep_the_link(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 205")
        deployment = world.deployment(camera, frozenset({world.survey()}))

        world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)

        row = row_of(world, camera)
        (placed,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
    assert row.deleted_at is not None
    assert row.state == CameraState.DEPLOYED.value
    assert placed.camera == str(camera)


def test_a_camera_whose_only_deployment_is_deleted_needs_no_warning(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 205")
        deployment = world.deployment(camera, frozenset({world.survey()}))
        (placed,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
        with world.own.bound():
            gone = dataclasses.replace(entity_of(Deployment, placed), deleted_at=world.clock.now())
        _write_as_another(world, gone)

        world.service.delete_camera(COORDINATOR, camera, warning_confirmed=False)

        assert row_of(world, camera).deleted_at is not None


def test_a_restore_without_a_conflict_keeps_the_label(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = deleted(world)
        deleted(world, "CAM 203")

        world.service.restore_camera(COORDINATOR, camera, [])

        row = row_of(world, camera)
    assert (row.deleted_at, row.identifier) == (None, "CAM 203")


def test_a_fix_that_names_another_held_label_leaves_the_conflict(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = deleted(world)
        register(world, "CAM 203-b")

        with pytest.raises(RestoreConflictUnresolved):
            world.service.restore_camera(COORDINATOR, camera, [ANOTHER_LABEL])


def test_a_change_since_the_restore_blocks_its_undo(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = restored_as_another(world)
        world.service.update_camera(COORDINATOR, camera, details("CAM 203-b", comment="Back"))

        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_camera_restore(COORDINATOR, camera)


def test_an_undo_runs_once(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = restored_as_another(world)
        world.service.undo_camera_restore(COORDINATOR, camera)
        world.service.restore_camera(COORDINATOR, camera, [ANOTHER_LABEL])
        world.service.undo_camera_restore(COORDINATOR, camera)

        with pytest.raises(LookupError):
            world.service.undo_camera_restore(COORDINATOR, camera)


def _write_as_another(world: RegisterWorld, *entities: Entity) -> None:
    """Append records of another coordinator, as if they arrived from her computer."""
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(OTHER_COORDINATOR, *entities)


def _joined(kind: str, camera: Camera) -> Entity:
    if kind == "event":
        return CameraEvent.create(CameraEventKind.REGISTERED, dt.date(2026, 10, 20), camera)
    return CameraSpelling.create("CAM203", camera)


@pytest.mark.parametrize("kind", ["event", "spelling"])
def test_an_event_or_a_spelling_since_the_restore_blocks_its_undo(
    tmp_path: Path, kind: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = restored_as_another(world)
        world.clock.advance(dt.timedelta(days=1))
        with world.own.bound():
            restored = entity_of(Camera, row_of(world, camera))
        _write_as_another(world, _joined(kind, restored))

        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_camera_restore(COORDINATOR, camera)


def test_another_camera_s_deployment_since_the_restore_leaves_its_undo_open(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = restored_as_another(world)
        other = register(world, "CAM 207")
        world.clock.advance(dt.timedelta(days=1))
        world.deployment(other, frozenset({world.survey()}))

        world.service.undo_camera_restore(COORDINATOR, camera)

        assert row_of(world, camera).deleted_at is not None


def test_another_camera_s_spelling_since_the_restore_leaves_its_undo_open(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = restored_as_another(world)
        other = register(world, "CAM 207")
        world.clock.advance(dt.timedelta(days=1))
        with world.own.bound():
            seven = entity_of(Camera, row_of(world, other))
        _write_as_another(world, CameraSpelling.create("CAM207", seven))

        world.service.undo_camera_restore(COORDINATOR, camera)

        assert row_of(world, camera).deleted_at is not None


def _placed_deleted_and_restored(
    world: RegisterWorld,
) -> tuple[CameraId, SurveyId, list[Record]]:
    """Place CAM 203, delete it and restore it; give the camera, its survey and its placement."""
    camera = register(world, "CAM 203")
    survey = world.survey()
    before = len(world.outbox.waiting.made)
    world.deployment(camera, frozenset({survey}))
    placement = world.outbox.waiting.made[before:]
    world.clock.advance(dt.timedelta(days=1))
    world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
    world.clock.advance(LATER)
    world.service.restore_camera(COORDINATOR, camera, [])
    return camera, survey, list(placement)


def test_a_deployment_since_the_restore_blocks_the_undo_on_a_computer_that_lacks_older_ones(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        camera, survey, placement = _placed_deleted_and_restored(author)
        others = [r for r in author.outbox.waiting.made if r not in placement]
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _arrive(reader, others)
            reader.clock.advance(author.clock.now() - reader.clock.now() + dt.timedelta(days=1))
            reader.deployment(camera, frozenset({survey}))

            with pytest.raises(RestoreUndoBlocked):
                reader.service.undo_camera_restore(COORDINATOR, camera)


def test_a_deployment_older_than_the_restore_that_arrives_late_leaves_the_undo_open(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        camera, _, placement = _placed_deleted_and_restored(author)
        others = [r for r in author.outbox.waiting.made if r not in placement]
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _arrive(reader, others)
            _arrive(reader, placement, after=len(others))

            reader.service.undo_camera_restore(COORDINATOR, camera)

            assert row_of(reader, camera).deleted_at is not None


@dataclasses.dataclass
class _KeptRecords:
    """An outbox that only keeps the records, so that a test lands the ones it chooses."""

    records: list[Record] = dataclasses.field(default_factory=list)

    def append(self, *records: Record) -> None:
        self.records += records


def test_a_restore_known_only_from_the_coordinators_copy_leaves_its_undo_waiting(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        gone = Camera.create("CAM 203", ORGANISATION).mark_deleted(world.clock.now())
        kept = _KeptRecords()
        RecordWriter(kept, world.clock, KEY, world.own).append(
            OTHER_COORDINATOR, gone.restore(None)
        )
        _, for_coordinators = kept.records
        _arrive(world, [for_coordinators])

        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_camera_restore(COORDINATOR, gone.id)


def _arrive(world: RegisterWorld, records: list[Record], *, after: int = 0) -> None:
    """Land the records a minute apart from a given minute, and let the subscriber catch up."""
    world.outbox.waiting.history.land(*[arrival(r, after + m) for m, r in enumerate(records)])
    world.outbox.bus.catch_up()


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.FIELD_REGISTER)).digest()


def test_a_second_computer_rebuilds_the_same_cameras_from_the_record_file(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        camera = restored_as_another(author)
        author.service.update_camera(COORDINATOR, camera, details("CAM 203-c", comment="Back"))
        author.service.create_cameras(COORDINATOR, [_row("CAM 214", "Reconyx", "HyperFire 2")])
        with second_computer(author, tmp_path / "reader") as (reader, read_back):
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            labels = sorted(row.identifier for row in reader.rows(CameraRow))
        assert read_back == author.outbox.waiting.made
    assert labels == ["CAM 203", "CAM 203-c", "CAM 214"]
