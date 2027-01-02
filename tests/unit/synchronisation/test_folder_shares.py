"""The access check shares with each member the folders of her roles (UC-36 main-create.2, D-896).

Greta, a coordinator, synchronises, and a scripted storage answers who can open each folder. The
property over any members, roles and accesses holds the rule; the other tests hold what the storage
may answer and whom PACHA leaves out. The abuser tests of row RF-4 hold which acts share nothing
(``tests/integration/security/test_rf_4_web_storages.py``), and
``tests/integration/synchronisation/test_shares_of_two_coordinators.py`` holds what a computer
shares while it lacks another coordinator's act. Every person and account is invented.
"""

import json
import logging
import tempfile
import uuid
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import (
    FolderKind,
    NoticeKind,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.folder_shares import FolderReading
from pacha.synchronisation.ports import FolderAccess
from pacha.synchronisation.records import FOLDER_ACCESS_REMOVAL, Audience
from tests.support.exchange_world import PERSON as GRETAS_PERSON
from tests.support.folder_access import (
    GRETA,
    AccessScene,
    access_scene,
    account,
    give_role,
    member,
    person_record,
)
from tests.support.store_room import grant_role

_FOLDERS: Final = ("shared", "third", "coordinators")
_ROLES_THAT_OPEN: Final[Mapping[str, frozenset[Role]]] = {
    "shared": frozenset(Role),
    "third": frozenset({Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST}),
    "coordinators": frozenset({Role.COORDINATOR}),
}
"""The roles that open each folder, written out from D-354 and D-955 apart from the code."""

_IKER: Final = StorageAccountId("iker@example.org")
_NADIA: Final = StorageAccountId("nadia@example.org")
_OSCAR: Final = StorageAccountId("oscar@example.org")
_MEMBERS: Final = (_IKER, _NADIA, _OSCAR)


@settings(max_examples=40, deadline=None)
@given(
    roles=st.fixed_dictionaries({who: st.frozensets(st.sampled_from(Role)) for who in _MEMBERS}),
    opened=st.fixed_dictionaries(
        {name: st.frozensets(st.sampled_from(_MEMBERS)) for name in _FOLDERS}
    ),
    inactive=st.frozensets(st.sampled_from(_MEMBERS)),
    in_drive=st.none() | st.frozensets(st.sampled_from(_MEMBERS)),
)
def test_one_check_leaves_each_folder_open_to_exactly_the_members_whose_roles_open_it(
    roles: Mapping[StorageAccountId, frozenset[Role]],
    opened: Mapping[str, frozenset[StorageAccountId]],
    inactive: frozenset[StorageAccountId],
    in_drive: frozenset[StorageAccountId] | None,
) -> None:
    with tempfile.TemporaryDirectory() as folder, access_scene(Path(folder)) as scene:
        for who in _MEMBERS:
            _add(scene, who, roles[who], active=who not in inactive)
        for name in _FOLDERS:
            scene.script.accesses[name].extend(account(who) for who in sorted(opened[name]))
        if in_drive is not None:
            # A shared drive of Google holds the folders, and its members open all of them.
            scene.script.drive_members |= {GRETA, *in_drive}

        scene.synchronise()
        after_one, asked = _open_to(scene), list(scene.script.shares)
        scene.synchronise()

        expected = {
            name: {GRETA}
            | {
                who
                for who in _MEMBERS
                if who not in inactive and roles[who] & _ROLES_THAT_OPEN[name]
            }
            for name in _FOLDERS
        }
        assert after_one == expected
        assert _open_to(scene) == expected
        assert scene.script.shares == asked
        # A member of the drive opens the coordinators' folder, so nobody else belongs there
        # (D-878).
        assert scene.script.drive_members <= expected["coordinators"]


def test_a_new_coordinator_joins_the_shared_drive_and_an_expert_gets_her_folders_alone(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.drive_members.add(GRETA)
        _add(scene, _IKER, {Role.COORDINATOR, Role.EXPERT})
        _add(scene, _NADIA, {Role.EXPERT})

        scene.synchronise()

        assert set(scene.script.shares) == {
            ("drive", _IKER),
            ("shared", _NADIA),
            ("third", _NADIA),
        }
        assert len(scene.script.shares) == 3


def test_a_store_without_a_third_folder_shares_the_others(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.absent.add("third")
        _add(scene, _NADIA, {Role.EXPERT})

        scene.synchronise()

        assert scene.script.shares == [("shared", _NADIA)]


def test_a_refused_share_names_the_person_and_the_folder_and_the_log_holds_no_address(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with access_scene(tmp_path) as scene:
        nadia = _add(scene, _NADIA, {Role.EXPERT})
        scene.script.not_shared.add("third")

        with caplog.at_level(logging.DEBUG):
            scene.synchronise()
        (first,) = _alerts(scene)
        scene.synchronise()

        named = [{"folder": "ThirdFolder", "person": str(nadia)}]
        assert first == {"accesses": [], "sharing_turned_off": [], "not_shared": named}
        # The storage shared the other folder, and the alert repeats while this one is closed.
        assert _open_to(scene)["shared"] == {GRETA, _NADIA}
        assert [alert["not_shared"] for alert in _alerts(scene)] == [named, named]
        assert f"share third with the person {nadia}" in caplog.text
        assert _NADIA not in caplog.text
        # Nobody lost an access, so the other coordinators hear of no removal (D-877).
        assert FOLDER_ACCESS_REMOVAL not in {record.type for record in scene.greta.waiting()}


def test_a_drive_that_refuses_a_new_manager_names_the_drive_and_no_folder(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.drive_members.add(GRETA)
        iker = _add(scene, _IKER, {Role.COORDINATOR})
        scene.script.accesses["shared"].append(account(_IKER))
        scene.script.not_shared.add(_IKER)

        with caplog.at_level(logging.DEBUG):
            scene.synchronise()

        (alert,) = _alerts(scene)
        # Sharing the folders alone would leave a coordinator who cannot manage the drive.
        assert alert["not_shared"] == [{"folder": None, "person": str(iker)}]
        assert scene.script.shares == [("drive", _IKER)]
        assert _IKER not in caplog.text


def test_a_folder_that_the_storage_lost_stops_no_other_members_share_and_tells_nobody(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.drive_members.add(GRETA)
        _add(scene, _IKER, {Role.COORDINATOR})
        _add(scene, _OSCAR, {Role.COORDINATOR})
        _add(scene, _NADIA, {Role.ANNOTATOR})
        scene.script.gone_for |= {_IKER, _OSCAR}

        scene.synchronise()

        # The next exchange asks again for both coordinators, so neither gets a folder apart.
        assert set(scene.script.shares) == {
            ("drive", _IKER),
            ("drive", _OSCAR),
            ("shared", _NADIA),
        }
        assert not _alerts(scene)


@pytest.mark.parametrize(
    ("access", "is_open"),
    [
        (account("Iker@Example.ORG"), True),
        (replace(account(_IKER), audience=Audience.GROUP), False),
        (replace(account(_IKER), account=None), False),
        (account(_NADIA), False),
    ],
    ids=["another_case", "group_of_that_address", "hidden_account", "another_account"],
)
def test_a_folder_is_open_to_a_member_only_through_an_access_of_her_own_account(
    access: FolderAccess, *, is_open: bool
) -> None:
    reading = FolderReading("shared", FolderKind.SHARED_FOLDER, (access,))

    assert reading.is_open_to(_IKER) is is_open


def test_a_storage_that_falls_silent_on_a_share_is_asked_for_no_other_and_tells_nobody(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        _add(scene, _IKER, {Role.EXPERT})
        _add(scene, _NADIA, {Role.EXPERT})
        scene.script.silent_on |= {_IKER, _NADIA}

        scene.synchronise()
        asked = len(scene.script.shares)
        scene.script.silent_on.clear()
        scene.synchronise()

        assert asked == 1
        assert not _alerts(scene)
        assert _open_to(scene)["shared"] == _open_to(scene)["third"] == {GRETA, _IKER, _NADIA}


@pytest.mark.parametrize("silent_on", ["permission-stranger@example.net", "shared"])
def test_a_storage_that_fell_silent_on_an_earlier_change_shares_nothing_until_the_next_exchange(
    tmp_path: Path, silent_on: str
) -> None:
    # The storage falls silent on a removal, or on turning a folder's setting off.
    with access_scene(tmp_path) as scene:
        scene.script.accesses["coordinators"].append(account("stranger@example.net"))
        scene.script.editors_can_share.add("shared")
        _add(scene, _NADIA, {Role.ANNOTATOR})
        scene.script.silent_on.add(silent_on)

        scene.synchronise()
        asked = list(scene.script.shares)
        scene.script.silent_on.clear()
        scene.synchronise()

        assert not asked
        assert scene.script.shares == [("shared", _NADIA)]


def test_a_folder_whose_accesses_did_not_arrive_is_shared_with_nobody(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        _add(scene, _NADIA, {Role.EXPERT})
        scene.script.unread.add("shared")

        scene.synchronise()
        asked = list(scene.script.shares)
        scene.script.unread.clear()
        scene.synchronise()

        assert not asked
        assert not _alerts(scene)
        assert set(scene.script.shares) == {("shared", _NADIA), ("third", _NADIA)}


def test_her_own_computer_never_shares_a_folder_with_its_owner_whose_address_is_missing(
    tmp_path: Path,
) -> None:
    # OneDrive may give the owner by name alone.
    with access_scene(tmp_path) as scene:
        give_role(scene.greta.own, GRETAS_PERSON, Role.COORDINATOR)
        for name in _FOLDERS:
            owner = replace(account(GRETA, owner=True), account=None)
            scene.script.accesses[name] = [owner]
        _add(scene, _NADIA, {Role.ANNOTATOR})

        scene.synchronise()

        assert scene.script.shares == [("shared", _NADIA)]


@pytest.mark.parametrize("roles", [(Role.EXPERT, Role.ANNOTATOR), (Role.ANNOTATOR, Role.EXPERT)])
def test_two_records_of_one_account_get_no_folder_that_the_next_check_removes(
    tmp_path: Path, roles: tuple[Role, Role]
) -> None:
    # Two coordinators recorded Nadia at the same moment, each with another role (UC-36 E1).
    with access_scene(tmp_path) as scene:
        for number, role in enumerate(roles, start=1):
            person = member(scene.greta.own, _NADIA, person=PersonId(uuid.UUID(int=number)))
            give_role(scene.greta.own, person, role)

        scene.synchronise()
        after_one, asked = _open_to(scene), list(scene.script.shares)
        scene.synchronise()

        assert _open_to(scene) == after_one
        assert scene.script.shares == asked


def _add(
    scene: AccessScene, who: StorageAccountId, roles: AbstractSet[Role], *, active: bool = True
) -> PersonId:
    """Add a member whose roles and status arrived and count; no role means that hers ended."""
    own = scene.greta.own
    person = member(own, who, status=PersonStatus.ACTIVE if active else PersonStatus.INACTIVE)
    for role in sorted(roles):
        give_role(own, person, role)
    if not roles:
        grant_role(own, person, Role.EXPERT, RoleGrantState.WITHDRAWN)
    if not active:
        person_record(own, about=person, status=PersonStatus.INACTIVE)
    return person


def _open_to(scene: AccessScene) -> dict[str, set[str | None]]:
    """Give the accounts that open each folder, a shared drive's members included."""
    members = scene.script.drive_members
    return {
        name: {access.account for access in scene.remaining(name)} | members for name in _FOLDERS
    }


def _alerts(scene: AccessScene) -> list[dict[str, Any]]:
    """Read each alert of the access check, in the order of the checks."""
    told = scene.notices.told.items()
    return [
        json.loads(text or "{}") for (_, kind, _), text in told if kind is NoticeKind.FOLDER_ACCESS
    ]
