"""A copy of the coordinators' folder leaves the shared folder at once (UC-10 E22.1, D-970).

Olga's computer writes a file of the coordinators' folder, and someone copies it into the shared
folder. The computers of Lena, a coordinator, and of Greta, an annotator, exchange through real
record files, the Rust check and the shell's own file. In the first scene the store is a folder of
the test that rclone serves as a local remote (D-263). The people are invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

from pathlib import Path

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind, Role, SynchronisationTrigger
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.ports import CloudStoreFullError
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import PERSON, RoomWatchParts, world_in
from tests.support.misplaced_copy import KINDS, copy_found, copy_into_shared, lenas_computer
from tests.support.notice_audience import FakeAudience
from tests.support.store_room import RESERVE_LEFT, FakeRoom, KeptNotices, grant_role

REQUEST = SynchronisationTrigger.REQUEST


def test_the_copy_leaves_the_store_and_every_computer_and_the_coordinator_hears_once(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    (tmp_path / "shell").mkdir()
    remote = tmp_path / "store"
    remote.mkdir()
    cloud = RcloneStore(rclone_control, str(remote))
    with world_in(tmp_path / "world", cloud) as world, shell_in(tmp_path / "shell") as shell:
        copy, path = copy_into_shared(world)
        greta = world.computer("greta", kinds=KINDS)
        grant_role(greta.own, PERSON, Role.ANNOTATOR)
        greta.synchronise(REQUEST)
        took = ExchangeStore(greta.own).file_at(path)
        lena = lenas_computer(world, notices=ShellStoreNotices(shell.own, world.clock))
        grant_role(lena.own, PERSON, Role.COORDINATOR)
        audience = FakeAudience(coordinator_set=frozenset({PERSON}))
        lena.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
        shell.readings.allowed.add(PERSON)

        # The removal's record goes up in the exchange that found the copy, after its first
        # send, since the removal is an urgent act (UC-10 V1, D-970).
        lena.synchronise(REQUEST)
        removed = path not in {stored.path for stored in cloud.list_files("shared")}
        sent = [
            stored.path
            for stored in cloud.list_files("coordinators")
            if str(lena.key)[:16] in stored.path
        ]
        for _ in range(2):
            world.advance()
            lena.synchronise(REQUEST)
            greta.synchronise(REQUEST)

        # Greta's computer took the copy and kept none of its lines; once the copy left the
        # store, her computer forgets it too.
        assert took is not None
        assert took.content is None
        assert ExchangeStore(greta.own).file_at(path) is None
        assert removed
        assert sent
        notices = shell.service.list_notices(PERSON, None)
        assert [notice.kind for notice in notices] == [NoticeKind.COPY_REMOVED]
        assert copy.computer_key in (notices[0].text or "")


def test_the_removal_goes_up_into_the_reserve_while_the_answers_wait(tmp_path: Path) -> None:
    with world_in(tmp_path / "world") as world:
        _, path = copy_into_shared(world)
        room = FakeRoom(RESERVE_LEFT)
        lena = lenas_computer(world, room=RoomWatchParts(room, KeptNotices()))
        grant_role(lena.own, PERSON, Role.COORDINATOR)
        answers = lena.append(2)

        lena.synchronise(REQUEST)

        ours = [p for p in world.store.files if str(lena.key)[:16] in p]
        assert path not in world.store.files
        assert [p.split("/", 1)[0] for p in ours] == ["coordinators"]
        assert {record.identifier for record in lena.waiting()} >= {
            record.identifier for record in answers
        }


def test_the_copy_leaves_while_the_store_refuses_every_write(tmp_path: Path) -> None:
    with copy_found(tmp_path) as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        scene.lena.append(1)
        scene.world.store.refuse = _full

        # The send of the answer fails first, and the exchange still removes the copy (D-970).
        scene.lena.synchronise(REQUEST)

        assert scene.path not in scene.world.store.files
        assert MISPLACED_COPY_REMOVAL in {record.type for record in scene.lena.waiting()}


def _full() -> Exception:
    return CloudStoreFullError("the store refuses every write")
