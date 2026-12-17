"""Threat RF-4: someone who should not can open a folder of the organisation (UC-10 E10).

Row RF-4 of docs/security/threat-model.md tells the threat: a volunteer looks in a folder for
exact coordinates, or someone shares a folder through a link open to anyone. At every exchange,
Greta's computer, a coordinator's, reads who can open each folder from the storage. It removes
at once a non-coordinator's access to the coordinators' folder, access to the third folder outside
coordinators, experts and specialists, and any link open to anyone, and it alerts her. Any other
extra access stays in the alert of every exchange until a coordinator removes it in the storage
(D-357, D-595, D-877, D-955). Each test asserts what PACHA removes, what the alert says and which
folders each member keeps.
"""

import json
import stat
import uuid
from dataclasses import replace
from pathlib import Path, PurePath
from typing import Any

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind, Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.adapters.folder_access import EVERYONE_ELSE
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import FolderAccess, FolderAccessId
from pacha.synchronisation.records import Audience
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import PERSON, SHARED, world_in
from tests.support.folder_access import GRETA, LINK, AccessScene, access_scene, account, member
from tests.support.misplaced_copy import COORDINATORS, THIRD
from tests.support.network_drive import FakeNetworkDrives
from tests.support.notice_audience import FakeAudience
from tests.support.store_room import KeptNotices

_IKER = "iker@example.org"
_NADIA = "nadia@example.org"
_OLGA = "olga@example.org"
_STRANGER = "stranger@example.net"
_BEA = PersonId(uuid.UUID("b0b0b0b0-0000-4000-8000-00000000be00"))
"""Bea, a second coordinator, whose computer reads the coordinators' folder."""


def _alerts(notices: KeptNotices) -> list[dict[str, Any]]:
    """Read the FolderAccess notices in the order of the checks that listed them."""
    told = sorted(
        (occasion, text)
        for (_, kind, occasion), text in notices.told.items()
        if kind is NoticeKind.FOLDER_ACCESS
    )
    return [json.loads(text or "{}") for _, text in told]


def _accounts(scene: AccessScene, folder: str) -> set[str | None]:
    return {access.account for access in scene.remaining(folder)}


def test_an_annotators_access_to_the_coordinators_folder_is_removed_at_once(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        scene.script.accesses["coordinators"].append(account(_IKER))
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _accounts(scene, "coordinators") == {GRETA}
        assert _accounts(scene, "shared") == {GRETA, _IKER}
        (alert,) = _alerts(scene.notices)
        assert alert["accesses"] == [
            {
                "folder": "CoordinatorsFolder",
                "audience": "Account",
                "holder": str(iker),
                "account": None,
                "granter": str(PERSON),
                "granted_by": None,
                "granted_at": "2030-01-06T16:30:00Z",
                "removed": True,
            }
        ]


def test_every_other_coordinator_hears_of_a_removal_through_its_record(tmp_path: Path) -> None:
    # Greta's computer removes Iker's access at 9:05. At Bea's next exchange the storage no longer
    # reports it, so only the record in the coordinators' folder tells Bea (UC-10 E10.1, D-877).
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        scene.script.accesses["coordinators"].append(account(_IKER))
        bea = scene.world.computer(
            "bea", plan=FolderList((SHARED, THIRD, COORDINATORS)), author=_BEA
        )
        (scene.world.root / "bea-shell").mkdir()
        with shell_in(scene.world.root / "bea-shell") as shell:
            audience = FakeAudience(coordinator_set=frozenset({PERSON, _BEA}))
            bea.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
            shell.readings.allowed.add(_BEA)

            scene.synchronise()
            scene.synchronise()
            scene.world.advance()
            bea.synchronise(SynchronisationTrigger.CLOCK)

            (notice,) = shell.service.list_notices(_BEA, None)
            assert notice.kind is NoticeKind.FOLDER_ACCESS
            assert [
                (each["folder"], each["holder"], each["removed"])
                for each in json.loads(notice.text or "{}")["accesses"]
            ] == [("CoordinatorsFolder", str(iker), True)]


def test_an_annotators_access_to_the_third_folder_is_removed_while_an_expert_keeps_hers(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        nadia = member(scene.greta.own, _NADIA, Role.ANNOTATOR)
        member(scene.greta.own, _OLGA, Role.EXPERT)
        scene.script.accesses["third"] += [account(_NADIA), account(_OLGA)]
        scene.script.accesses["shared"] += [account(_NADIA), account(_OLGA)]

        scene.synchronise()

        assert _accounts(scene, "third") == {GRETA, _OLGA}
        assert _accounts(scene, "shared") == {GRETA, _NADIA, _OLGA}
        (alert,) = _alerts(scene.notices)
        assert [
            (each["folder"], each["holder"], each["removed"]) for each in alert["accesses"]
        ] == [("ThirdFolder", str(nadia), True)]


def test_a_link_open_to_anyone_is_removed_from_every_folder(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        for folder in ("shared", "third", "coordinators"):
            scene.script.accesses[folder].append(LINK)

        scene.synchronise()

        assert all(LINK not in scene.remaining(f) for f in ("shared", "third", "coordinators"))
        (alert,) = _alerts(scene.notices)
        assert sorted(
            (each["folder"], each["audience"], each["removed"]) for each in alert["accesses"]
        ) == [
            ("CoordinatorsFolder", "Anyone", True),
            ("SharedFolder", "Anyone", True),
            ("ThirdFolder", "Anyone", True),
        ]


def test_an_outsider_on_the_shared_folder_is_reported_at_every_exchange_until_removed(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        outsider = account(_STRANGER)
        scene.script.accesses["shared"].append(outsider)

        scene.synchronise()
        scene.synchronise()
        scene.script.accesses["shared"].remove(outsider)
        scene.synchronise()

        assert _accounts(scene, "shared") == {GRETA}
        reported = {"folder": "SharedFolder", "account": _STRANGER, "removed": False}
        alerts = _alerts(scene.notices)
        assert len(alerts) == 2
        for alert in alerts:
            (access,) = alert["accesses"]
            assert {key: access[key] for key in reported} == reported


def test_an_access_that_the_storage_keeps_is_reported_at_every_exchange(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        member(scene.greta.own, _IKER, Role.ANNOTATOR)
        # The storage would remove the owner's access; PACHA never asks it to.
        owner = replace(account(_IKER, owner=True), access=FolderAccessId("owner-of-the-folder"))
        scene.script.accesses["coordinators"].append(owner)
        scene.script.accesses["third"].append(account(_IKER))
        scene.script.kept.add(f"permission-{_IKER}")

        scene.synchronise()
        scene.synchronise()

        assert _IKER in _accounts(scene, "coordinators")
        assert _IKER in _accounts(scene, "third")
        alerts = _alerts(scene.notices)
        assert len(alerts) == 2
        for alert in alerts:
            assert [(each["folder"], each["removed"]) for each in alert["accesses"]] == [
                ("CoordinatorsFolder", False),
                ("ThirdFolder", False),
            ]


def test_editors_can_share_is_turned_off_on_each_folder(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.editors_can_share.update({"shared", "coordinators"})

        scene.synchronise()
        scene.synchronise()

        assert scene.script.editors_can_share == set()
        (alert,) = _alerts(scene.notices)
        assert alert == {
            "accesses": [],
            "sharing_turned_off": ["CoordinatorsFolder", "SharedFolder"],
        }


def test_a_network_drive_loses_its_permission_for_everyone_else(tmp_path: Path) -> None:
    drive = tmp_path / "drive"
    shared, coordinators = drive / "shared", drive / "coordinators"
    for folder in (shared, coordinators):
        folder.mkdir(parents=True)
        folder.chmod(0o770)
    coordinators.chmod(0o775)
    with world_in(tmp_path / "world") as world:
        storage = RcloneStorageProvider(
            world.cloud, (), drives=FakeNetworkDrives([PurePath(drive)])
        )
        notices = KeptNotices()
        kinds = {
            str(shared).strip("/"): FolderKind.SHARED_FOLDER,
            str(coordinators).strip("/"): FolderKind.COORDINATORS_FOLDER,
        }
        edda = world.computer(
            "edda",
            plan=FolderList((SharedFolder(folder=next(iter(kinds)), shared_by=""),)),
            kinds=kinds,
            notices=notices,
            sharing=storage,
        )
        member(edda.own, "edda@example.org", Role.COORDINATOR, person=PERSON)

        world.advance()
        edda.synchronise(SynchronisationTrigger.CLOCK)

        assert stat.S_IMODE(coordinators.stat().st_mode) == 0o770
        assert stat.S_IMODE(shared.stat().st_mode) == 0o770
        (alert,) = _alerts(notices)
        assert alert["accesses"] == [
            {
                "folder": "CoordinatorsFolder",
                "audience": "Anyone",
                "holder": None,
                "account": None,
                "granter": None,
                "granted_by": None,
                "granted_at": None,
                "removed": True,
            }
        ]
        assert not storage.accesses_of(str(coordinators).strip("/"))
        assert FolderAccess(EVERYONE_ELSE, Audience.ANYONE, None) not in storage.accesses_of(
            str(shared).strip("/")
        )
