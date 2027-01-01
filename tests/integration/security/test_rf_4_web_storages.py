"""Threat RF-4 on Google Drive and OneDrive: someone opens a folder that no role gives her.

Row RF-4 of docs/security/threat-model.md tells the threat. At every exchange, the computer of
Greta, a coordinator, reads who can open each folder from the storage's own API and removes at once
what no role explains (UC-10 E10.2, D-877). ``test_rf_4.py`` holds the rules of the check over a
scripted storage. The tests here run the running core's own adapters over the documented
«permissions» of each web storage, so they hold what the storage keeps after the check. The agents
hold no account of Google or Microsoft, so no test reaches a real one.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest

from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.synchronisation.ended_access import EndedAccess
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    FolderAccessRemovalBody,
    read_body,
)
from tests.support.folder_access import GRETA, AccessScene, access_scene, end_access, member
from tests.support.web_accesses import (
    Entry,
    FakeGoogleDrive,
    FakeOneDrive,
    core_store_over,
    drive_entry,
    graph_entry,
    graph_link_entry,
    graph_owner,
    refusal,
)

_IKER: Final = "iker@example.org"
_NADIA: Final = "nadia@example.org"
_OLGA: Final = "olga@example.org"
_STRANGER: Final = "stranger@example.net"
_TANIA: Final = "tania@example.org"
_DRIVE: Final = "0AInvented"


def _google(folders: dict[str, list[str]]) -> FakeGoogleDrive:
    """Give a Drive whose folders Greta owns, each open to some accounts and to a link."""
    return FakeGoogleDrive(
        entries={
            folder: [
                drive_entry("user", GRETA, "owner"),
                drive_entry("anyone"),
                *(drive_entry("user", account) for account in accounts),
            ]
            for folder, accounts in folders.items()
        }
    )


def _one_drive(folders: dict[str, list[str]]) -> FakeOneDrive:
    """Give a OneDrive whose folders Greta owns, each open to some accounts and to a link."""
    return FakeOneDrive(
        entries={
            folder: [
                graph_owner(GRETA),
                graph_link_entry("anyone", "anonymous"),
                *(graph_entry(account) for account in accounts),
            ]
            for folder, accounts in folders.items()
        }
    )


def _alert(scene: AccessScene) -> dict[str, Any]:
    """Read the one alert of the access check."""
    (text,) = (
        text
        for (_, kind, _), text in scene.notices.told.items()
        if kind is NoticeKind.FOLDER_ACCESS
    )
    alert: dict[str, Any] = json.loads(text or "{}")
    return alert


def _told(alert: dict[str, Any]) -> list[tuple[object, ...]]:
    return [
        (each["folder"], each["holder"] or each["account"], each["removed"])
        for each in alert["accesses"]
    ]


@pytest.mark.parametrize("storage_with", [_google, _one_drive], ids=["google drive", "onedrive"])
def test_a_link_a_stranger_and_a_former_coordinator_lose_the_coordinators_folder(
    tmp_path: Path, storage_with: Callable[[dict[str, list[str]]], FakeGoogleDrive | FakeOneDrive]
) -> None:
    storage = storage_with(
        {"shared": [_NADIA, _STRANGER], "third": [_NADIA], "coordinators": [_NADIA, _STRANGER]}
    )
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        # Nadia was a coordinator, and an annotator's role is all that is left to her.
        nadia = str(member(scene.greta.own, _NADIA, Role.ANNOTATOR))

        scene.synchronise()

        greta, stranger = f"p-{GRETA}", f"p-{_STRANGER}"
        assert storage.held("coordinators") == storage.held("third") == {greta}
        # Nadia keeps the shared folder, and a coordinator removes a stranger there (D-357).
        assert storage.held("shared") == {greta, f"p-{_NADIA}", stranger}
        assert _told(_alert(scene)) == [
            ("CoordinatorsFolder", None, True),
            ("CoordinatorsFolder", nadia, True),
            ("CoordinatorsFolder", _STRANGER, True),
            ("SharedFolder", None, True),
            ("SharedFolder", _STRANGER, False),
            ("ThirdFolder", None, True),
            ("ThirdFolder", nadia, True),
        ]


def test_nobody_but_a_coordinator_stays_a_member_of_the_shared_drive(tmp_path: Path) -> None:
    # Nadia was a coordinator and is an annotator now. A group's members would open every folder.
    managers = [drive_entry("user", each, "organizer") for each in (GRETA, _NADIA)]
    team = drive_entry("group", "team@example.org")
    storage = FakeGoogleDrive(
        entries={_DRIVE: [*managers, team], "shared": [drive_entry("user", _NADIA)]},
        drives=dict.fromkeys(("shared", "third", "coordinators"), _DRIVE),
    )
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        member(scene.greta.own, _NADIA, Role.ANNOTATOR)

        scene.synchronise()

    assert storage.held(_DRIVE) == {f"p-{GRETA}"}
    # Her own share of the shared folder outlives her membership.
    assert storage.held("shared") == {f"p-{_NADIA}"}


def test_an_account_that_onedrive_does_not_name_stays_until_a_coordinator_looks(
    tmp_path: Path,
) -> None:
    unnamed: Entry = {
        "id": "7",
        "roles": ["write"],
        "grantedToV2": {"user": {"displayName": "Bea"}},
    }
    storage = FakeOneDrive(entries={"coordinators": [graph_owner(GRETA), unnamed]})
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        scene.synchronise()

        # The account may be another coordinator's, so PACHA shuts nobody out (UC-10 E10.2).
        assert storage.held("coordinators") == {f"p-{GRETA}", "7"}
        alert = _alert(scene)
        assert _told(alert) == [("CoordinatorsFolder", None, False)]
        assert "Bea" not in json.dumps(alert)


def test_a_link_of_onedrive_loses_only_the_people_who_should_not_hold_it(tmp_path: Path) -> None:
    # Greta deleted Iker. Tania is a coordinator, and Nadia and Olga are annotators.
    storage = FakeOneDrive(
        entries={
            "coordinators": [
                graph_owner(GRETA),
                graph_link_entry("office", "users", _TANIA, _NADIA),
            ],
            "shared": [graph_owner(GRETA), graph_link_entry("all", "users", _IKER, _NADIA, _OLGA)],
        }
    )
    store = core_store_over(storage)
    with access_scene(tmp_path, sharing=store) as scene:
        member(scene.greta.own, _TANIA, Role.COORDINATOR)
        nadia, _, iker = (
            member(scene.greta.own, who, Role.ANNOTATOR) for who in (_NADIA, _OLGA, _IKER)
        )
        end_access(scene.greta.own, iker, deleted=True)

        scene.synchronise()

        opened = {
            folder: [access.account for access in store.accesses_of(folder)]
            for folder in ("coordinators", "shared")
        }
        assert opened == {"coordinators": [GRETA, _TANIA], "shared": [GRETA, _NADIA, _OLGA]}
        assert _told(_alert(scene)) == [
            ("CoordinatorsFolder", str(nadia), True),
            ("SharedFolder", str(iker), True),
        ]


def test_a_deleted_person_whom_onedrive_named_late_leaves_by_the_kept_account(
    tmp_path: Path,
) -> None:
    # Greta deletes Iker while OneDrive gives the access by name alone, and its address later.
    late = graph_entry(_IKER)
    invitation = late.pop("invitation")
    storage = FakeOneDrive(
        entries={folder: [graph_owner(GRETA), late] for folder in ("shared", "third")}
    )
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        iker = member(scene.greta.own, _IKER, Role.EXPERT)
        end_access(scene.greta.own, iker, deleted=True)
        scene.synchronise()
        late["invitation"] = invitation

        scene.synchronise()

        assert storage.held("shared") == storage.held("third") == {f"p-{GRETA}"}
        (record,) = (each for each in scene.greta.waiting() if each.type == FOLDER_ACCESS_REMOVAL)
        removed = read_body(FolderAccessRemovalBody, record).accesses
        # A signed record keeps what it holds for good, so it names Iker by identifier (D-770).
        assert [(each.holder, each.account) for each in removed] == [(iker, None), (iker, None)]
        assert not EndedAccess(scene.greta.own.connection).kept_accounts()


def test_a_coordinator_whom_drive_refuses_changes_nothing_and_hears_what_stays(
    tmp_path: Path,
) -> None:
    storage = _google({"coordinators": [_STRANGER]})
    storage.editors_can_share.add("coordinators")
    storage.refuses = refusal(403, "insufficientFilePermissions")
    before = storage.held("coordinators")
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        scene.synchronise()

        assert storage.held("coordinators") == before
        alert = _alert(scene)
        assert [removed for _, _, removed in _told(alert)] == [False, False]
        assert alert["sharing_turned_off"] == []


def test_editors_can_share_goes_off_on_the_folders_of_drive(tmp_path: Path) -> None:
    storage = FakeGoogleDrive(editors_can_share={"shared", "coordinators"})
    with access_scene(tmp_path, sharing=core_store_over(storage)) as scene:
        scene.synchronise()

        assert storage.editors_can_share == set()
        assert _alert(scene)["sharing_turned_off"] == ["CoordinatorsFolder", "SharedFolder"]
