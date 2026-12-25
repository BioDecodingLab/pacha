"""Changing, deleting and restoring deployments, on the real SQLite file and a real record file."""

# pylint: disable=duplicate-code  # A record file is written as the rebuild test of FR1 writes it.

import datetime as dt
from pathlib import Path

import pytest

from pacha.field_register.domain import Deployment, PeriodWithoutWork
from pacha.field_register.errors import DatesConflict, DeploymentEditedMeanwhile
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.tables import CameraRow, DeploymentRow, PeriodWithoutWorkRow
from pacha.shared_kernel.enumerations import CameraState, DeploymentState, RetrievalResult
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import OwnerFile
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    SECOND_COORDINATOR,
    change,
    periods_of,
    placed,
    restored_with_fixes,
    retrieve,
)
from tests.support.bus import arrival
from tests.support.field_register import COORDINATOR, KEY, ORGANISATION, PLACED, RegisterWorld
from tests.support.field_register_reactions import (
    Placed,
    Scene,
    copy,
    hand,
    ingested,
    medium,
    state_of,
)
from tests.support.records import signer_for_test


def _state(world: RegisterWorld, label: str) -> str:
    (row,) = world.rows(CameraRow, CameraRow.identifier == label)
    return str(row.state)


def test_a_second_computer_rebuilds_a_restore_and_its_undo_from_the_record_file(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with RegisterWorld.open(tmp_path / "author") as author:
        scene = restored_with_fixes(author)
        author.service.undo_deployment_restore(COORDINATOR, scene.deployment)
        records = list(author.outbox.waiting.made)
        first = FirstLine(
            format=1,
            organisation=ORGANISATION,
            folder="shared",
            key=signer.key,
            number=1,
            previous=None,
        )
        written = write_record_file(first, [encode_record(r) for r in records], signer)
        lines = written.content.split(b"\n")[1 : 1 + len(records)]
        read_back = [decode_record(line) for line in lines]
        author.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(records)])
        author.outbox.bus.catch_up()
        with RegisterWorld.open(tmp_path / "reader") as reader:
            reader.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(read_back)])
            reader.outbox.bus.catch_up()
            digests = {
                OwnerFile(own_file_path(tmp_path / name, Module.FIELD_REGISTER)).digest()
                for name in ("author", "reader")
            }
            assert len(digests) == 1
            # The undo removed the restore's idle period and corrected its retrieval, so the
            # later retrieval of the same day decides the camera's state again (D-612).
            assert not reader.rows(PeriodWithoutWorkRow)
            assert _state(reader, "CAM 207") == CameraState.REGISTERED.value


def test_a_deleted_active_deployment_returns_its_camera_and_a_restore_takes_it_back(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.delete_deployment(
            COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=True
        )
        assert _state(world, "CAM 207") == CameraState.REGISTERED.value
        world.service.restore_deployment(COORDINATOR, scene.deployment, None)
        assert _state(world, "CAM 207") == CameraState.DEPLOYED.value


def test_her_own_earlier_change_raises_nothing_and_another_coordinators_change_does(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"a"}))
        )
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"b"}))
        )
        world.service.update_deployment(
            SECOND_COORDINATOR, scene.deployment, change(set_up_by=frozenset({"c"}))
        )
        with pytest.raises(DeploymentEditedMeanwhile):
            world.service.update_deployment(COORDINATOR, scene.deployment, change())


def test_a_change_that_another_coordinator_reverts_still_raises_edited_meanwhile(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"a"}))
        )
        for team in ("b", "a"):
            world.service.update_deployment(
                SECOND_COORDINATOR, scene.deployment, change(set_up_by=frozenset({team}))
            )
        # The values match her version again, but two records wrote the deployment after hers,
        # so her change would hide them (UC-13 E7, D-580).
        with pytest.raises(DeploymentEditedMeanwhile):
            world.service.update_deployment(COORDINATOR, scene.deployment, change())


def test_a_change_names_the_record_that_last_wrote_the_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        current = _row_record(world, scene.deployment)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(set_up_by=frozenset({"a"}))
        )
        (revision,) = _records_of(world, scene.deployment)[1:]
        assert str(revision.superseded_record) == current


def test_the_end_that_a_visit_by_hand_records_names_the_record_it_supersedes(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        current = _row_record(world, scene.deployment)
        retrieve(world, scene.deployment, camera_on=True)
        (ending,) = _records_of(world, scene.deployment)[1:]
        assert ending.body["state"] == DeploymentState.ENDED.value
        assert str(ending.superseded_record) == current


def _row_record(world: RegisterWorld, deployment: DeploymentId) -> str:
    """Give the shared record that last wrote a deployment's row, which the row must hold."""
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
    assert row.record is not None
    return str(row.record)


def _records_of(world: RegisterWorld, deployment: DeploymentId) -> list[Record]:
    """Give the shared records of one deployment that this computer made, in their order."""
    return [
        r
        for r in world.outbox.waiting.made
        if r.type == "Deployment" and r.body["id"] == str(deployment)
    ]


@pytest.mark.parametrize(
    ("camera_on", "result", "state", "idle"),
    [
        (True, RetrievalResult.RETRIEVED_FAILED, CameraState.FAULTY, 1),
        (False, RetrievalResult.RETRIEVED_WORKING, CameraState.REGISTERED, 0),
        (True, RetrievalResult.RETRIEVED_WORKING, CameraState.REGISTERED, 0),
    ],
)
def test_a_corrected_result_changes_the_camera_and_the_idle_period(
    tmp_path: Path, *, camera_on: bool, result: RetrievalResult, state: CameraState, idle: int
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=camera_on)
        world.service.update_deployment(
            COORDINATOR, scene.deployment, change(retrieval_result=result)
        )
        assert _state(world, "CAM 207") == state.value
        assert len(world.rows(PeriodWithoutWorkRow)) == idle


def test_a_change_of_the_start_alone_checks_the_end_it_keeps(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=True)
        later = dt.datetime(2026, 6, 1, tzinfo=dt.UTC)
        with pytest.raises(DatesConflict, match="EndBeforeStart"):
            world.service.update_deployment(COORDINATOR, scene.deployment, change(start=later))


def test_a_result_corrected_to_working_keeps_a_period_typed_by_hand(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=False)
        with world.own.bound():
            row = DeploymentRow.get_by_id(str(scene.deployment))
            deployment = entity_of(Deployment, row)
        idle = Interval(PLACED + dt.timedelta(days=1), PLACED + dt.timedelta(days=2))
        typed = PeriodWithoutWork.create(idle, deployment, reason="lens fogged")
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, typed)
        world.service.update_deployment(
            COORDINATOR,
            scene.deployment,
            change(retrieval_result=RetrievalResult.RETRIEVED_WORKING),
        )
        # Q25 removes only the period that the failed retrieval added (UC-13 V7, D-784).
        assert [row.id for row in periods_of(world, scene.deployment)] == [str(typed.id)]


def test_an_end_corrected_with_the_same_failed_result_keeps_one_idle_period(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=False)
        same = change(
            end=RETRIEVED - dt.timedelta(hours=1), retrieval_result=RetrievalResult.RETRIEVED_FAILED
        )
        world.service.update_deployment(COORDINATOR, scene.deployment, same)
        assert len(periods_of(world, scene.deployment)) == 1


def test_a_state_derived_from_a_backup_raises_no_edited_meanwhile(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1))
        # The import's record wrote the deployment after its placement, so her version starts
        # with her own change, as a coordinator who saw no earlier version (UC-13 E7.1).
        world.service.update_deployment(
            SECOND_COORDINATOR, first, change(set_up_by=frozenset({"a"}))
        )
        hand(world, copy(world, 1, place=7, minute=3))
        assert state_of(world, first) is DeploymentState.ARCHIVED
        # The backup changed only a state that the register derives, and a derived state
        # writes no record of the deployment, so her version stands.
        world.service.update_deployment(
            SECOND_COORDINATOR, first, change(set_up_by=frozenset({"b"}))
        )
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(first))
        assert row.setup_by == "b"
