"""The steps of UC-10 flow E10: someone who should not can open a folder.

Greta's computer, a coordinator's, synchronises at 9:05 over a scripted storage that reports who
can open each folder, as Drive would (D-595). The access check runs at the end of her exchange,
and its alert reaches the Desktop shell through the shell's own adapter over a shell file of its
own, so each step that names the alert reads it through the shell's ``list_notices``. The record
that tells every other coordinator waits in her outbox for the coordinators' folder. The
second episode gives the Ridge Trust a network drive, a folder of the test whose permissions
open the coordinators' folder to everyone else (D-812). Every step's text is the feature file's.
"""

import json
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any, Final

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    NoticeKind,
    Role,
    SynchronisationTrigger,
)
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    FolderAccessRemovalBody,
    read_body,
)
from tests.acceptance.steps.scenario import Step
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import PERSON, SHARED, Computer
from tests.support.folder_access import GRETA, LINK, account, member, member_id
from tests.support.misplaced_copy import COORDINATORS, KINDS, THIRD
from tests.support.network_drive import FakeNetworkDrives
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.synchronisation import FakeCloudStore

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

ACCESS_FLOWS: Final = frozenset({"E10"})
"""The flows of UC-10 whose steps this module performs."""

_IKER: Final = "iker@example.org"
_NADIA: Final = "nadia@example.org"
_OLGA: Final = "olga@example.org"
_FOLDERS: Final = ("shared", "third", "coordinators")

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class AccessEpisode:
    """Greta's computer, her storage's script and her shell, then the Ridge Trust's drive.

    Attributes:
        greta: Greta's computer, which reads every folder.
        script: What the storage reports, which the access check changes.
        shell: The Desktop shell, whose file lists the alert.
        drive: The folder that stands for the Ridge Trust's network drive, once a step made it.
    """

    greta: Computer
    script: ConsoleScript
    shell: ShellSetup
    drive: Path | None = None


def _open(world: "Uc10World") -> AccessEpisode:
    """Open Greta's computer with a storage that shares each folder with her, once."""
    if world.access is not None:
        return world.access
    world.open_episode(START.replace(hour=9, minute=0))
    folder = world.world.root / "greta-shell"
    folder.mkdir(parents=True)
    shell = world.keep_open(shell_in(folder))
    script = ConsoleScript()
    greta = world.world.computer(
        "greta",
        plan=FolderList((SHARED, THIRD, COORDINATORS)),
        kinds=KINDS,
        notices=ShellStoreNotices(shell.own, shell.clock),
        sharing=ScriptedStorage(FakeCloudStore(), script),
    )
    member(greta.own, GRETA, Role.COORDINATOR, person=PERSON)
    for each in _FOLDERS:
        script.accesses[each] = [account(GRETA, owner=True)]
    world.access = AccessEpisode(greta=greta, script=script, shell=shell)
    return world.access


def _alert(world: "Uc10World") -> dict[str, Any]:
    """Read Greta's one FolderAccess notice through the shell's list."""
    notices = _open(world).shell.service.list_notices(PERSON, None)
    (notice,) = [notice for notice in notices if notice.kind is NoticeKind.FOLDER_ACCESS]
    return dict(json.loads(notice.text or "{}"))


def _accounts(world: "Uc10World", folder: str) -> set[str | None]:
    return {access.account for access in _open(world).script.accesses[folder]}


def _named(world: "Uc10World") -> set[tuple[str, str | None, bool]]:
    """Name each access of the alert by its folder, its holder's identifier and its removal."""
    return {(each["folder"], each["holder"], each["removed"]) for each in _alert(world)["accesses"]}


def _removed_by_the_check() -> set[tuple[str, str | None]]:
    """Give the folder and the holder of each access that the scenario's check removes."""
    return {
        ("CoordinatorsFolder", str(member_id(_IKER))),
        ("SharedFolder", None),
        ("ThirdFolder", str(member_id(_NADIA))),
    }


def _shared_with_iker(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    member(episode.greta.own, _IKER, Role.ANNOTATOR)
    episode.script.accesses["coordinators"].append(account(_IKER))
    episode.script.accesses["shared"].append(account(_IKER))
    return True


def _a_link_is_open(world: "Uc10World", _step: Step) -> bool:
    _open(world).script.accesses["shared"].append(LINK)
    return True


def _third_shared_with_nadia_and_olga(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    member(episode.greta.own, _NADIA, Role.ANNOTATOR)
    member(episode.greta.own, _OLGA, Role.EXPERT)
    for each in (_NADIA, _OLGA):
        episode.script.accesses["third"].append(account(each))
        episode.script.accesses["shared"].append(account(each))
    return True


def _editors_can_share(world: "Uc10World", _step: Step) -> bool:
    _open(world).script.editors_can_share.add("shared")
    return True


def _greta_synchronises(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    world.world.advance(5)
    episode.greta.synchronise(SynchronisationTrigger.CLOCK)
    return True


def _greta_reads_each_folder(world: "Uc10World", _step: Step) -> bool:
    return sorted(_open(world).script.read) == sorted(_FOLDERS)


def _every_coordinator_is_alerted(world: "Uc10World", _step: Step) -> bool:
    # Greta hears at once; the record tells every other coordinator, whose computer finds the
    # accesses already gone (D-877).
    expected = _removed_by_the_check()
    waiting = _open(world).greta.waiting()
    (record,) = [record for record in waiting if record.type == FOLDER_ACCESS_REMOVAL]
    told = read_body(FolderAccessRemovalBody, record).accesses
    return {(folder, name) for folder, name, _ in _named(world)} == expected and {
        (access.folder.value, None if access.holder is None else str(access.holder))
        for access in told
    } == expected


def _iker_and_the_link_are_removed(world: "Uc10World", _step: Step) -> bool:
    script = _open(world).script
    return _accounts(world, "coordinators") == {GRETA} and LINK not in script.accesses["shared"]


def _nadia_is_removed_and_olga_stays(world: "Uc10World", _step: Step) -> bool:
    return _accounts(world, "third") == {GRETA, _OLGA}


def _the_alert_says_what_was_removed(world: "Uc10World", _step: Step) -> bool:
    alert = _alert(world)
    removed = {(folder, name) for folder, name, gone in _named(world) if gone}
    return removed == _removed_by_the_check() and alert["sharing_turned_off"] == [
        FolderKind.SHARED_FOLDER.value
    ]


def _iker_keeps_the_shared_folder(world: "Uc10World", _step: Step) -> bool:
    return _IKER in _accounts(world, "shared")


def _editors_can_share_is_off(world: "Uc10World", _step: Step) -> bool:
    return _open(world).script.editors_can_share == set()


def _the_ridge_trust_uses_a_network_drive(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    drive = world.world.root / "ridge-drive"
    for each in ("shared", "coordinators"):
        (drive / each).mkdir(parents=True)
        (drive / each).chmod(0o770)
    # Someone on the office's server opened the coordinators' folder to everyone else.
    (drive / "coordinators").chmod(0o775)
    episode.drive = drive
    return True


def _edda_synchronises(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    drive = episode.drive
    assert drive is not None  # nosec B101 # The Given above makes the drive.
    kinds = {
        str(drive / "shared").strip("/"): FolderKind.SHARED_FOLDER,
        str(drive / "coordinators").strip("/"): FolderKind.COORDINATORS_FOLDER,
    }
    edda = world.world.computer(
        "edda",
        plan=FolderList((SharedFolder(folder=next(iter(kinds)), shared_by=""),)),
        kinds=kinds,
        notices=ShellStoreNotices(episode.shell.own, episode.shell.clock),
        sharing=RcloneStorageProvider(
            world.world.cloud, (), drives=FakeNetworkDrives([PurePath(drive)])
        ),
    )
    member(edda.own, "edda@example.org", Role.COORDINATOR, person=PERSON)
    world.world.advance()
    edda.synchronise(SynchronisationTrigger.CLOCK)
    return True


def _edda_reads_the_drives_permissions(world: "Uc10World", _step: Step) -> bool:
    drive = _open(world).drive
    assert drive is not None  # nosec B101 # The Given above makes the drive.
    modes = {
        each: stat.S_IMODE((drive / each).stat().st_mode) for each in ("shared", "coordinators")
    }
    alerts = [
        json.loads(notice.text or "{}")
        for notice in _open(world).shell.service.list_notices(PERSON, None)
        if notice.kind is NoticeKind.FOLDER_ACCESS
    ]
    drive_alert = {"folder": "CoordinatorsFolder", "audience": "Anyone", "removed": True}
    return modes == {"shared": 0o770, "coordinators": 0o770} and any(
        [{key: each[key] for key in drive_alert} for each in alert["accesses"]] == [drive_alert]
        for alert in alerts
    )


GIVEN: Final[Mapping[str, Handler]] = {
    "the coordinators' folder is shared in Drive with Iker, an annotator": _shared_with_iker,
    "a link to the shared folder is open to anyone": _a_link_is_open,
    "the coordinators opened a restricted field to experts and specialists, and the third folder "
    "that holds its values is shared with Nadia, an annotator, and with Olga, an expert": (
        _third_shared_with_nadia_and_olga
    ),
    "«editors can share» is turned on for the shared folder": _editors_can_share,
    "the Ridge Trust is an organisation whose store is a network drive": (
        _the_ridge_trust_uses_a_network_drive
    ),
}
WHEN: Final[Mapping[str, Handler]] = {
    "Greta's computer synchronises at 9:05": _greta_synchronises,
    "the computer of Edda, the Ridge Trust's coordinator, synchronises": _edda_synchronises,
}
THEN: Final[Mapping[str, Handler]] = {
    "Greta's computer reads who can open each folder from Drive": _greta_reads_each_folder,
    "PACHA alerts every coordinator, naming each folder and access": (
        _every_coordinator_is_alerted
    ),
    "PACHA removes at once Iker's access to the coordinators' folder and the open link": (
        _iker_and_the_link_are_removed
    ),
    "PACHA removes at once Nadia's access to the third folder, while Olga keeps hers": (
        _nadia_is_removed_and_olga_stays
    ),
    "the alert says what PACHA removed": _the_alert_says_what_was_removed,
    "Iker keeps the shared folder, as a member": _iker_keeps_the_shared_folder,
    "Greta's computer turns «editors can share» off for the shared folder": (
        _editors_can_share_is_off
    ),
    "Edda's computer reads who can open each folder from the network drive's own permissions": (
        _edda_reads_the_drives_permissions
    ),
}
