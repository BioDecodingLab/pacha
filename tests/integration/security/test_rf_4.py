"""Threat RF-4: a volunteer looks for exact coordinates in a folder of the organisation.

Row RF-4 of docs/security/threat-model.md tells the threat. The first two tests let three running
cores exchange a coordinator's stations through one drive, and then scan the drive and each
computer's data folder with ``tools.coordinate_scan``. An exact position lies in the coordinators'
folder and on the coordinator's computer alone, even after someone copied a record file of that
folder into the shared folder (QA-0, D-354, D-970, UC-10 E22).

The other tests check who can open each folder (UC-10 E10). At every exchange,
Greta's computer, a coordinator's, reads who can open each folder from the storage. It removes
at once a non-coordinator's access to the coordinators' folder, access to the third folder outside
coordinators, experts and specialists, and any link open to anyone, and it alerts her. Any other
extra access stays in the alert of every exchange until a coordinator removes it in the storage
(D-357, D-595, D-877, D-955). A person who was deleted or set inactive loses every access to the
three folders, so that she reads nothing sent after she left (UC-10 E8, D-769). Each test asserts
what PACHA removes, what the alert says and which
folders each member keeps.
"""

import datetime as dt
import json
import stat
import uuid
from collections.abc import Sequence
from contextlib import closing
from dataclasses import replace
from pathlib import Path, PurePath
from typing import Any, Final

import pytest

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.local_api.data_folder_lock import kept_key
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FolderKind,
    NoticeKind,
    Role,
    SamplingDesign,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, StorageAccountId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation.adapters.folder_access import EVERYONE_ELSE
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import FolderAccess, FolderAccessId
from pacha.synchronisation.records import Audience
from tests.support.core_lock import core_files_unlocked
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import PERSON, SHARED, world_in
from tests.support.field_register import camera_details, new_deployment
from tests.support.file_keyring import FileKeyring, keyring_file
from tests.support.folder_access import (
    GRETA,
    LINK,
    AccessScene,
    access_scene,
    account,
    end_access,
    member,
)
from tests.support.misplaced_copy import COORDINATORS, THIRD
from tests.support.network_drive import FakeNetworkDrives
from tests.support.notice_audience import FakeAudience
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    Member,
    found_organisation,
    organisation_folder,
    sign_up_members,
)
from tests.support.running_cores import playing
from tests.support.store_room import KeptNotices
from tools.coordinate_scan import ListedPosition, scan_folder

_IKER = "iker@example.org"
_NADIA = "nadia@example.org"
_OLGA = "olga@example.org"
_STRANGER = "stranger@example.net"
_BEA = PersonId(uuid.UUID("b0b0b0b0-0000-4000-8000-00000000be00"))
"""Bea, a second coordinator, whose computer reads the coordinators' folder."""
_BEAS_ACCOUNT = "bea@example.org"

OPEN: Final = ListedPosition(name="ST22", latitude=-0.612345, longitude=-78.298765, protected=False)
"""An invented station, which every member may see at about 1 km."""
PROTECTED: Final = ListedPosition(
    name="ST23", latitude=-0.917182, longitude=-78.183846, protected=True
)
"""An invented station of a sensitive species, which every member may see at about 11 km."""
STATIONS: Final = (OPEN, PROTECTED)
UNPROTECTED: Final = (OPEN, PROTECTED.model_copy(update={"protected": False}))
"""The same stations before anyone saw the sensitive species, each shown at about 1 km."""


def test_exact_positions_stay_in_the_coordinators_folder_and_on_the_coordinators_computer(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS) as computers:
        greta = found_organisation(computers)
        members = sign_up_members(
            computers, greta, tmp_path, {"nadia": Role.ANNOTATOR, "olga": Role.EXPERT}
        )
        _place_a_camera_at_each_station(greta)
        greta.synchronise()
        _protect(greta, PROTECTED)
        _exchange(greta, *members.values())

    # Every core has stopped, so each file and each log holds all that its core wrote.
    drive = organisation_folder(tmp_path)
    assert _stations_by_top_folder(drive, STATIONS) == {"coordinators": {"ST22", "ST23"}}
    assert _stations_in(tmp_path / "office", STATIONS) == {"ST22", "ST23"}
    for name in members:
        assert _stations_in(tmp_path / name, STATIONS) == set()
        assert _holds_the_stations(tmp_path / name)


def test_a_copy_of_the_coordinators_folder_leaves_no_position_on_a_members_computer(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS) as computers:
        greta = found_organisation(computers)
        members = sign_up_members(
            computers, greta, tmp_path, {"nadia": Role.ANNOTATOR, "olga": Role.EXPERT}
        )
        _place_a_camera_at_each_station(greta)
        _open_the_third_folder(greta)
        _exchange(greta, *members.values())
        drive = organisation_folder(tmp_path)

        # Nadia reads the shared folder, and Olga, an expert, the third folder too (D-955).
        copies = [
            copy
            for folder in ("shared", "third")
            for copy in _copy_the_coordinators_records(drive, folder)
        ]
        shown = _stations_by_top_folder(drive, UNPROTECTED)
        for reader in members.values():
            reader.synchronise()
        taken = {name: _folders_of_received(tmp_path / name, copies) for name in members}
        _exchange(greta, *members.values())

    everywhere = {"ST22", "ST23"}
    assert shown == dict.fromkeys(("coordinators", "shared", "third"), everywhere)
    assert taken == {"nadia": {"shared"}, "olga": {"shared", "third"}}
    assert not [copy for copy in copies if copy.exists()]
    assert _stations_by_top_folder(drive, UNPROTECTED) == {"coordinators": everywhere}
    for name in members:
        assert _stations_in(tmp_path / name, UNPROTECTED) == set()


def _place_a_camera_at_each_station(greta: Member) -> None:
    """Register a deployment at each station with its exact position (UC-13 main)."""
    # The camera stands at UTC-5, where the first five hours of a UTC day belong to the day before.
    # From 15:00 UTC, the deployment and the survey start on one day, so no warning stops the
    # registration (UC-13 E5, D-609).
    today = dt.datetime.now(dt.UTC).replace(hour=15, minute=0, second=0, microsecond=0)
    start = today - dt.timedelta(days=30)
    survey = dtos.SurveyData(
        name="Invented river survey",
        period=dtos.Period(start=start.date(), end=today.date()),
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(),
    )
    greta.call("create_survey", coordinator=greta.person, survey=survey)
    surveys = greta.call("list_surveys", member=greta.person)
    assert isinstance(surveys, list)
    for station in STATIONS:
        name = f"CAM {station.name}"
        greta.call("create_camera", coordinator=greta.person, details=camera_details(name))
        cameras = greta.call("list_cameras", member=greta.person, state=None, owner=None)
        assert isinstance(cameras, list)
        (camera,) = [each.camera for each in cameras if each.identifier == name]
        place = dtos.NewStation(
            code=station.name,
            location_name=f"Lookout {station.name}",
            coordinates=dtos.Position(latitude=station.latitude, longitude=station.longitude),
        )
        request = new_deployment(camera, frozenset({surveys[0].survey}), start=start, place=place)
        greta.call("create_deployment", coordinator=greta.person, new_deployment=request)


def _protect(greta: Member, station: ListedPosition) -> None:
    """Mark a station as protected on Greta's computer, where a sensitive species was seen.

    The Field register derives this column from an answer that names a species the rule marks
    (FR9-10 of docs/design/field-register.md). This scene holds no imported media that such an
    answer could name, so the test sets the column by hand.
    """
    path = own_file_path(greta.computer.folder, Module.FIELD_REGISTER)
    now = dt.datetime.now(dt.UTC).isoformat()
    with core_files_unlocked(greta.computer.folder), closing(open_file(path)) as register:
        changed = register.execute(
            "UPDATE station SET protected_since = ? WHERE code = ?", (now, station.name)
        )
        register.commit()
        assert changed.rowcount == 1


def _exchange(greta: Member, *members: Member) -> None:
    """Exchange twice, so that what Greta's computer writes on the way reaches every member."""
    for _ in range(2):
        greta.synchronise()
        for each in members:
            each.synchronise()


def _open_the_third_folder(greta: Member) -> None:
    """Restrict one field to experts and specialists, whose computers then read that folder.

    No built operation lists the observation fields, so the scene reads the field's identifier
    through the module's read-only view and writes nothing (UC-43 V5.1, D-955).
    """
    annotation = OwnerFile.of(greta.computer.folder, Module.ANNOTATION)
    query = "SELECT id FROM observation_field WHERE camtrap_column = 'sex'"
    with core_files_unlocked(greta.computer.folder):
        ((field,),) = annotation.rows(query)
    greta.call(
        "restrict_observation_field",
        coordinator=greta.person,
        field=ObservationFieldId(uuid.UUID(str(field))),
        readers=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
        agreeing_answers=3,
        blank_answers=False,
        warning_confirmed=False,
    )


def _copy_the_coordinators_records(drive: Path, folder: str) -> list[Path]:
    """Copy each record file of the coordinators' folder, as someone who opens both could."""
    copies = []
    for original in sorted((drive / "coordinators" / "records").rglob("*.jsonl")):
        copy = drive / folder / original.relative_to(drive / "coordinators")
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(original.read_bytes())
        copies.append(copy)
    assert copies
    return copies


def _folders_of_received(data: Path, copies: Sequence[Path]) -> set[str]:
    """Name the folders whose copies a computer took, from the rows of its exchange."""
    file = OwnerFile.of(data, Module.SYNCHRONISATION)
    with core_files_unlocked(data):
        rows = file.rows("SELECT path FROM received_file")
    received = [PurePath(str(path)) for (path,) in rows]
    names = {copy.name for copy in copies}
    # A path is «.../shared/records/<day>/<name>», so the folder stands three above the file.
    return {path.parents[2].name for path in received if path.name in names}


def _stations_in(folder: Path, stations: Sequence[ListedPosition]) -> set[str]:
    """Name the stations whose exact position a data folder shows, once every file was read.

    The scan takes the folder's key, as a volunteer who searches her own computer could.
    """
    key = kept_key(folder, KeyringSecretStore(FileKeyring(keyring_file(folder))))
    assert key is not None
    scan = scan_folder(folder, stations, key)
    assert not scan.unread
    return {finding.station for finding in scan.findings}


def _stations_by_top_folder(drive: Path, stations: Sequence[ListedPosition]) -> dict[str, set[str]]:
    """Name the stations that each folder of the organisation shows, leaving out a clean one."""
    scan = scan_folder(drive, stations)
    assert not scan.unread
    shown: dict[str, set[str]] = {}
    for finding in scan.findings:
        shown.setdefault(finding.file.split("/", 1)[0], set()).add(finding.station)
    return shown


def _holds_the_stations(data: Path) -> bool:
    """Tell whether a computer received the stations, so that a clean scan proves something."""
    with core_files_unlocked(data):
        rows = OwnerFile.of(data, Module.FIELD_REGISTER).rows("SELECT code FROM station")
    return {str(code) for (code,) in rows} == {station.name for station in STATIONS}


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


def _removed_from(alert: dict[str, Any], person: PersonId) -> dict[str, bool]:
    """Tell of each folder where an alert names a person whether her access was removed."""
    return {
        each["folder"]: each["removed"]
        for each in alert["accesses"]
        if each["holder"] == str(person)
    }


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


@pytest.mark.parametrize("deleted", [True, False])
@pytest.mark.parametrize("in_drive", [True, False])
def test_a_deleted_or_inactive_member_loses_the_three_folders(
    tmp_path: Path, *, deleted: bool, in_drive: bool
) -> None:
    # Bea was a coordinator, so her grants still name every folder. The storage reports them as
    # shared with her one by one, or through her membership of the drive that holds them.
    with access_scene(tmp_path) as scene:
        bea = member(scene.greta.own, _BEAS_ACCOUNT, Role.COORDINATOR, person=_BEA)
        member(scene.greta.own, _OLGA, Role.EXPERT)
        for folder in ("shared", "third", "coordinators"):
            if not in_drive:
                scene.script.accesses[folder].append(account(_BEAS_ACCOUNT))
        if in_drive:
            scene.script.drive_members.add(StorageAccountId(_BEAS_ACCOUNT))
        scene.script.accesses["shared"].append(account(_OLGA))
        end_access(scene.greta.own, bea, deleted=deleted)

        scene.synchronise()
        scene.synchronise()

        assert _accounts(scene, "coordinators") == _accounts(scene, "third") == {GRETA}
        assert _accounts(scene, "shared") == {GRETA, _OLGA}
        assert not scene.script.drive_members
        # The alert names her by her identifier, once, and the second exchange finds nothing.
        (alert,) = _alerts(scene.notices)
        assert [(a["folder"], a["holder"], a["removed"]) for a in alert["accesses"]] == [
            ("CoordinatorsFolder", str(_BEA), True),
            ("SharedFolder", str(_BEA), True),
            ("ThirdFolder", str(_BEA), True),
        ]
        assert _BEAS_ACCOUNT not in json.dumps(alert)


@pytest.mark.parametrize(
    ("kept", "opens_the_folder", "in_the_drive"),
    [("permission", {_IKER}, set()), ("member", set(), {_IKER})],
)
def test_an_ended_access_that_the_storage_keeps_repeats_the_alert(
    tmp_path: Path, kept: str, opens_the_folder: set[str], in_the_drive: set[str]
) -> None:
    # The storage keeps the access that the folder gives, or Iker's membership of the drive. The
    # check removes the other one all the same.
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        scene.script.accesses["shared"].append(account(_IKER))
        scene.script.drive_members.add(StorageAccountId(_IKER))
        scene.script.kept.add(f"{kept}-{_IKER}")
        end_access(scene.greta.own, iker, deleted=True)

        scene.synchronise()
        scene.synchronise()

        first, second = (_removed_from(alert, iker) for alert in _alerts(scene.notices))
        assert first["SharedFolder"] is second["SharedFolder"] is False
        assert _accounts(scene, "shared") - {GRETA} == opens_the_folder
        assert scene.script.drive_members == in_the_drive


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
            "not_shared": [],
        }


def test_an_organisation_founded_on_a_drive_opens_no_folder_to_the_drives_other_users(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS) as computers:
        greta = found_organisation(computers)
        _open_the_third_folder(greta)
        greta.synchronise()

        # The check read each folder after the exchange that made it, and found nothing to remove
        # (UC-10 E10.1, D-812).
        notices = greta.call("list_notices", member=greta.person, filter=None)

    organisation = organisation_folder(tmp_path)
    made = [organisation, *(organisation / name for name in ("shared", "coordinators", "third"))]
    assert not [folder for folder in made if folder.stat().st_mode & stat.S_IRWXO]
    assert isinstance(notices, list)
    assert NoticeKind.FOLDER_ACCESS not in {notice.kind for notice in notices}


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
