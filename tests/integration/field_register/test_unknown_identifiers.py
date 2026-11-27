"""A camera, an event or a survey name that the register lacks names nothing, which answers 404.

The screens of Manage cameras and of the surveys offer only what the register holds, so an
identifier or a name that it lacks breaks a precondition that the screen assures. Each lookup
raises the kernel's ``UnknownIdentifierError`` and writes nothing, so the local API answers 404
instead of a fault of the core. Each test opens the register over a real SQLite file of its own.
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.service import FieldRegister
from pacha.shared_kernel.enumerations import CameraEventKind, RetrievalResult
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CameraEventId, CameraId
from tests.contract_bindings.field_register.camera_events import event
from tests.support.field_register import COORDINATOR, RegisterWorld

NO_SUCH_CAMERA: Final = CameraId(uuid.UUID(int=0x404))
NO_SUCH_EVENT: Final = CameraEventId(uuid.UUID(int=0x405))

CAMERA_ACTS: Final[dict[str, Callable[[FieldRegister, CameraId], object]]] = {
    "delete_camera": lambda service, camera: service.delete_camera(
        COORDINATOR, camera, warning_confirmed=True
    ),
    "restore_camera": lambda service, camera: service.restore_camera(COORDINATOR, camera, []),
    "undo_camera_restore": lambda service, camera: service.undo_camera_restore(COORDINATOR, camera),
    "correct_register_camera_grouping": lambda service, camera: (
        service.correct_register_camera_grouping(COORDINATOR, "CAM 207", camera)
    ),
    "record_camera_event": lambda service, camera: service.record_camera_event(
        COORDINATOR, camera, event(CameraEventKind.REPAIRED)
    ),
}
"""Each act of Manage cameras whose P2 names a camera that exists and is not deleted."""

CAMERA_QUERIES: Final[dict[str, Callable[[FieldRegister, CameraId], object]]] = {
    "get_undo_preview": lambda service, camera: service.get_undo_preview(COORDINATOR, camera),
    "get_undo_refusal": lambda service, camera: service.get_undo_refusal(COORDINATOR, camera),
    "get_result_change_preview": lambda service, camera: service.get_result_change_preview(
        COORDINATOR, camera
    ),
}
"""Each query of the undo and of a changed result whose P2 names a camera that exists."""

EVENT_ACTS: Final[dict[str, Callable[[FieldRegister, CameraId], object]]] = {
    "undo_last_camera_event": lambda service, camera: service.undo_last_camera_event(
        COORDINATOR, camera, NO_SUCH_EVENT
    ),
    "change_retrieval_result": lambda service, camera: service.change_retrieval_result(
        COORDINATOR, camera, NO_SUCH_EVENT, RetrievalResult.RETRIEVED_FAILED
    ),
}
"""Each act whose P3 names an event of the camera's history."""


@pytest.mark.parametrize("act", CAMERA_ACTS.values(), ids=CAMERA_ACTS.keys())
def test_an_act_on_a_camera_that_the_register_lacks_names_nothing(
    tmp_path: Path, act: Callable[[FieldRegister, CameraId], object]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.camera()
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError, match="no camera"):
            act(world.service, NO_SUCH_CAMERA)

        assert world.snapshot() == before


@pytest.mark.parametrize("query", CAMERA_QUERIES.values(), ids=CAMERA_QUERIES.keys())
def test_a_query_on_a_camera_that_the_register_lacks_names_nothing(
    tmp_path: Path, query: Callable[[FieldRegister, CameraId], object]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.camera()

        with pytest.raises(UnknownIdentifierError, match="no camera"):
            query(world.service, NO_SUCH_CAMERA)


@pytest.mark.parametrize("act", EVENT_ACTS.values(), ids=EVENT_ACTS.keys())
def test_an_act_on_an_event_that_the_register_lacks_names_nothing(
    tmp_path: Path, act: Callable[[FieldRegister, CameraId], object]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera()
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError, match="no camera event"):
            act(world.service, camera)

        assert world.snapshot() == before


def test_a_name_that_no_survey_carries_names_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.survey()

        with pytest.raises(UnknownIdentifierError, match="no survey"):
            world.service.get_survey_by_name(COORDINATOR, "A name that no survey carries")
