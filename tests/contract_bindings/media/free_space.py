"""The contract binding of free_space: a coordinator frees the backed-up card of a deployment."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media import records, restore_rows
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId
from tests.contract_bindings.media.repair_scene import open_scene
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import KEY
from tests.support.restores import GPS_PHOTO, RestoreScene

FILES = ("IMG_0001.JPG", "IMG_0002.JPG", GPS_PHOTO)
"""The three photos of the card, the last with GPS."""


class FreeingWorld:
    """A world whose card is backed up and whole in the cloud store."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Back the card up, put each photo whole in its folder of the cloud store, then call."""
        del clause
        scene = self.scene
        scene.back_up()
        with scene.world.own.bound():
            for name in FILES:
                folder = (
                    FolderKind.COORDINATORS_FOLDER
                    if name == GPS_PHOTO
                    else FolderKind.SHARED_FOLDER
                )
                path = records.media_named([scene.medium(name)])[0].store_path
                content = scene.world.store.copies[path]
                scene.world.cloud.restored[scene.medium(name), folder] = content
        return Call(
            scene.world.service,
            {
                "coordinator": scene.world.coordinator,
                "this_computer": ComputerKeyId(KEY),
                "deployments": {scene.deployment()},
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4: the coordinator, this computer, the deployment and its whole files."""
        scene = self.scene
        world = scene.world
        with world.own.bound():
            backed_up = all(restore_rows.held_anywhere(scene.medium(name)) for name in FILES)
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": call.arguments["this_computer"] == KEY,
            "P3": call.arguments["deployments"] == {scene.deployment()},
            "P4": backed_up and all(world.store.holds(scene.medium(name)) for name in FILES),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: no photo that passed its check stays on this computer."""
        del clause, call
        return result is None and not any(
            self.scene.world.store.holds(self.scene.medium(name)) for name in FILES
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[FreeingWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield FreeingWorld(scene)
