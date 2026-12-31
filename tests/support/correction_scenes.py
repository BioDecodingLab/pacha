"""A scene in which two experts may correct the Final fields that a test arranges (UC-18)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, OrganisationId
from tests.scenario_bindings.annotation.uc_18_computers import Beside
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.annotation import PartitionWorld
from tests.support.consensus import FakeExperts
from tests.support.review_queries import ReviewQueue
from tests.support.scenario_worlds import ShellBeside


def _no_computer() -> NoReturn:
    message = "these tests open no computer of Synchronisation"
    raise AssertionError(message)


@contextmanager
def correction_scene(folder: Path) -> Iterator[CorrectionScene]:
    """Open a scene with the active experts Greta and Henrik and no field of its own.

    Args:
        folder: A folder of the test's own.

    Yields:
        The scene, whose files close at the end of the block.
    """
    experts = FakeExperts(organisation=OrganisationId(uuid.UUID(int=3)))
    with (
        PartitionWorld.open(folder / "annotation", experts=experts) as world,
        ShellBeside.beside(world, folder / "shell") as shell,
    ):
        scene = CorrectionScene(
            ReviewQueue.take(world), experts, shell, Beside(_no_computer, _no_computer)
        )
        scene.person("Greta", Role.EXPERT)
        scene.person("Henrik", Role.EXPERT)
        yield scene


def states_of(scene: CorrectionScene) -> FieldStates:
    """Give the reader of the fields' states over the scene's file and experts."""
    return FieldStates(scene.queue.world.own.connection, scene.experts)


def another_animal(scene: CorrectionScene, *rows: FieldOfASequenceId) -> list[FieldOfASequenceId]:
    """Give a second animal of the scene's sequence the same observation fields.

    Args:
        scene: The scene.
        *rows: The first animal's fields.

    Returns:
        The second animal's fields, in the order of the first one's.
    """
    track = scene.animal()
    return [scene.row_of_the_same_field(row, track) for row in rows]
