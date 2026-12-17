"""The start after an exchange asks for the person's role before it reads the store's reach.

The reach of the cloud store reads Synchronisation's folders and resolves rclone's names. A member
never runs the check, so her computer reads none of that after each clock exchange (UC-10 E20.1).
"""

from contextlib import closing
from pathlib import Path

from pacha.local_api.core_thread import ThreadsApart
from pacha.local_api.store_check_start import store_check_start
from pacha.media.store_ports import StoreListing
from pacha.shared_kernel.enumerations import Role
from tests.support.media_world import MediaWorld
from tests.support.store_check import StoreScene


class _Reach:
    """Counts how often the start reads the folders that this computer reaches."""

    def __init__(self, listing: StoreListing) -> None:
        self.reads = 0
        self._listing = listing

    def listing_now(self) -> StoreListing:
        self.reads += 1
        return self._listing


def test_a_members_computer_reads_no_folder_of_the_store_after_an_exchange(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world, closing(ThreadsApart()) as apart:
        scene = StoreScene.over(world)
        scene.hold_roles(Role.ANNOTATOR)
        reach = _Reach(world.cloud)

        started = store_check_start(world.own, world.ports, reach, apart, None)()

        assert not started
        assert reach.reads == 0
