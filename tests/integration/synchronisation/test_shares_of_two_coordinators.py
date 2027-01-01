"""Integration tests of a folder that one coordinator's computer closed and another one could share.

Beatriz and Greta coordinate, and each exchange of their computers runs the access check over one
storage. Félix is a coordinator and an expert, and Nadia annotates. One of the two ends what Félix
holds while another coordinator's computer has not applied that act yet. Her exchange failed, or the
act's file waits for its stamps or for its key, or somebody altered or deleted that file in the
store (UC-36 main-update.2, UC-10 V6, E13, E14, D-896). The people and their accounts are invented.
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypedDict, Unpack

import pytest

from pacha.shared_kernel.enumerations import PersonStatus, Role, SynchronisationScope
from pacha.shared_kernel.enumerations import SynchronisationTrigger as Trigger
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.record_files import Ed25519Signer, FirstLine
from pacha.shared_kernel.records import Record
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import ComputerKey, SpareKey
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState
from pacha.synchronisation.file_parts import (
    folder_of_path,
    key_start,
    number_in_name,
    store_path,
)
from pacha.synchronisation.folder_paths import LoneFolders
from pacha.synchronisation.ports import (
    CloudStoreFullError,
    CloudStoreUnreachableError,
    PersonFiles,
    StoreChanges,
)
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON,
    PERSON_REMOVAL,
    REGISTRATION_REJECTION,
    ROLE_GRANT,
    RecordMaker,
)
from pacha.synchronisation.records import ORGANISATION as ORGANISATION_RECORD
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.unapplied_files import keys_with_unapplied_files
from tests.support.exchange_world import (
    ORGANISATION,
    SHARED,
    Computer,
    HalfWritingStore,
    RoomWatchParts,
    World,
    back_up,
    world_in,
)
from tests.support.folder_access import account
from tests.support.membership import found, grant, person_of, put, set_status, sign_up
from tests.support.misplaced_copy import COORDINATORS, KINDS, THIRD
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_changes import NetworkListing
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom, KeptNotices
from tests.support.synchronisation import FakeCloudStore

if TYPE_CHECKING:
    from pydantic import JsonValue

_BEATRIZ: Final = StorageAccountId("beatriz@example.org")
_GRETA: Final = StorageAccountId("greta@example.org")
_FELIX: Final = StorageAccountId("felix@example.org")
_NADIA: Final = StorageAccountId("nadia@example.org")
_CARLA: Final = StorageAccountId("carla@example.org")
_ROLES: Final = {
    _BEATRIZ: (Role.COORDINATOR,),
    _GRETA: (Role.COORDINATOR,),
    _FELIX: (Role.COORDINATOR, Role.EXPERT),
    _NADIA: (Role.ANNOTATOR,),
}


# The founder's spare key countersigns her next computer's key through her recovery code (D-1004).
_SPARE: Final = SpareKey.create(person_of("beatriz"))


def _person(who: StorageAccountId) -> PersonId:
    return person_of(who.partition("@")[0])


class _Store(HalfWritingStore):
    """The fake store, which loses its connection on the download of the files that a test names."""

    def __init__(self) -> None:
        super().__init__()
        self.failing: set[str] = set()

    def read_file(self, path: str) -> bytes:
        if path in self.failing:
            message = "the connection stopped halfway through the file"
            raise CloudStoreUnreachableError(message)
        return super().read_file(path)


class _Parts(TypedDict, total=False):
    """What only some computers of these tests have."""

    author: PersonId
    signer: Ed25519Signer
    backup: Path
    changes: StoreChanges


def _add_computer(
    world: World,
    script: ConsoleScript,
    name: str,
    *,
    room: FakeRoom | None = None,
    **parts: Unpack[_Parts],
) -> Computer:
    """Add the computer of the person of that name, which shares the storage of the others.

    Every computer trusts the founder's first key, as a sign-up keeps it (``JoinedFounderKey``). Any
    other key waits for its countersignature (D-954).
    """
    parts.setdefault("author", person_of(name))
    return world.computer(
        name,
        register=name == "beatriz",
        countersigned=True,
        reacts=True,
        plan=FolderList((SHARED, THIRD, COORDINATORS)),
        kinds=KINDS,
        notices=KeptNotices(),
        sharing=ScriptedStorage(FakeCloudStore(), script),
        room=None if room is None else RoomWatchParts(room),
        **parts,
    )


@dataclass(frozen=True)
class _Office:
    """The computers of the two coordinators, their store and the storage's accesses."""

    world: World
    store: _Store
    beatriz: Computer
    greta: Computer
    script: ConsoleScript
    room: FakeRoom
    coordinates: Record
    """The record that made Félix a coordinator."""

    def run(self, *computers: Computer) -> None:
        """Run one exchange of each computer, five minutes apart."""
        for computer in computers:
            self.world.advance()
            computer.service.synchronise(
                computer.author, Trigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )

    def act(self, record: Record, by: Computer | None = None) -> None:
        """Apply an act on its author's own computer at once, as each command of the core does."""
        (by or self.beatriz).bus.hand_on_waiting([record])

    def end_his_coordinator_role(self, by: Computer | None = None) -> Record:
        """Let Beatriz, or another member, remove Félix's coordinator role; he stays an expert."""
        now, role = self.world.clock.now(), Role.COORDINATOR
        ended = self.coordinates.identifier
        return grant(by or self.beatriz, _person(_FELIX), role, now, removing=ended)

    def file_of(self, act: Callable[[], object], by: Computer | None = None) -> str:
        """Let Beatriz's or another computer send an act, and give the path of its shared file."""
        before = set(self.store.files)
        act()
        self.run(by or self.beatriz)
        (path,) = (path for path in self.store.files.keys() - before if path.startswith("shared/"))
        return path

    def close_to(self, who: StorageAccountId, *folders: str) -> None:
        """Take folders away from an account in the storage itself."""
        for folder in folders:
            kept = [each for each in self.script.accesses[folder] if each.account != who]
            self.script.accesses[folder] = kept

    def folders_of(self, who: StorageAccountId) -> set[str]:
        """Give the folders that an account opens through an access of its own."""
        return {
            folder
            for folder in KINDS
            if who in {access.account for access in self.script.accesses[folder]}
        }

    def last_outcome(self) -> ExchangeOutcome | None:
        """Tell how Greta's last exchange ended."""
        return self.greta.store.last_outcome(self.greta.key)

    def invite_carla(self) -> None:
        """Let Beatriz record Carla as a coordinator, whose computer has still to sign up."""
        about: dict[str, JsonValue] = {
            "person": str(_person(_CARLA)),
            "organisation": str(ORGANISATION),
        }
        put(self.beatriz, PERSON, about)
        grant(self.beatriz, _person(_CARLA), Role.COORDINATOR, self.world.clock.now())

    def countersign(self, computer: Computer) -> None:
        """Let Beatriz's computer countersign the key that a member's computer registered."""
        registered = _registered(computer)
        maker = RecordMaker(self.world.clock, self.beatriz.key)
        signed = registered.countersign(self.beatriz.key)
        self.beatriz.outbox.append(signed.record_of(maker, registered, self.beatriz.author))

    def admit(self, name: str) -> Computer:
        """Add a member's computer, whose key both coordinators' computers trust."""
        computer = _add_computer(self.world, self.script, name)
        sign_up(computer)
        self.run(computer)
        self.countersign(computer)
        self.run(self.beatriz, self.greta)
        return computer


def _registered(computer: Computer) -> ComputerKey:
    """Give the key of a computer as ``sign_up`` registers it."""
    identifier = ComputerId(uuid.uuid5(uuid.NAMESPACE_URL, computer.name))
    return ComputerKey.registered(computer.author, identifier, computer.signer.public_key())


def _record_every_member(beatriz: Computer, now: dt.datetime) -> Record:
    """Record the organisation and its members, and give the grant that made Félix a coordinator."""
    found(beatriz, spare=_SPARE)
    put(beatriz, ORGANISATION_RECORD, {"organisation": str(ORGANISATION), "name": "Bosque"})
    grants = {}
    for who, roles in _ROLES.items():
        about: dict[str, JsonValue] = {
            "person": str(_person(who)),
            "organisation": str(ORGANISATION),
        }
        put(beatriz, PERSON, about)
        for role in roles:
            grants[who, role] = grant(beatriz, _person(who), role, now)
    return grants[_FELIX, Role.COORDINATOR]


@pytest.fixture
def office(tmp_path: Path) -> Iterator[_Office]:
    """Every member recorded on both computers, with her folders shared."""
    store, script, room = _Store(), ConsoleScript(), FakeRoom(ROOMY)
    for folder in KINDS:
        script.accesses[folder] = [account(_BEATRIZ, owner=True), account(_GRETA)]
    with world_in(tmp_path, store) as world:
        world.acts = MembershipCheck()
        beatriz, greta = (
            _add_computer(world, script, name, room=room) for name in ("beatriz", "greta")
        )
        coordinates = _record_every_member(beatriz, world.clock.now())
        made = _Office(world, store, beatriz, greta, script, room, coordinates)
        sign_up(greta)
        made.run(beatriz, greta)
        made.countersign(greta)
        # The notaries stamp one file in each exchange, and Beatriz's first check left a record for
        # the coordinators' folder, so the countersignature gets its stamps in the second one.
        made.run(beatriz, beatriz, greta)
        for computer in (beatriz, greta):
            with computer.own.transaction() as connection:
                for who in _ROLES:
                    MembershipRows(connection).put_person_names(_person(who), who, who)
        made.run(beatriz)
        assert made.folders_of(_FELIX) == set(KINDS)
        assert made.folders_of(_NADIA) == {"shared"}
        assert not any(each.store.files_in(FileState.WAITING_FOR_KEY) for each in (beatriz, greta))
        yield made


def _a_download_fails(office: _Office) -> None:
    office.store.failing |= office.store.files.keys()


def _the_store_gives_no_answer(office: _Office) -> None:
    office.store.unreachable = True


def _the_store_refuses_gretas_own_file(office: _Office) -> None:
    # The send comes before the receiving, so the refusal ends the exchange before any file came.
    office.greta.append()
    office.store.refuse = lambda: CloudStoreFullError("the store has no room")


@pytest.mark.parametrize(
    ("fault", "outcome"),
    [
        (_a_download_fails, ExchangeOutcome.STOPPED),
        (_the_store_gives_no_answer, ExchangeOutcome.UNREACHABLE),
        (_the_store_refuses_gretas_own_file, ExchangeOutcome.FULL),
    ],
)
def test_a_computer_that_missed_a_file_shares_nothing_until_an_exchange_applies_every_file(
    office: _Office, fault: Callable[[_Office], None], outcome: ExchangeOutcome
) -> None:
    office.act(office.end_his_coordinator_role())
    office.run(office.beatriz)
    closed = office.folders_of(_FELIX)
    office.close_to(_NADIA, "shared")
    fault(office)

    office.run(office.greta)
    during = office.last_outcome(), office.folders_of(_FELIX), office.folders_of(_NADIA)
    office.store.failing.clear()
    office.store.unreachable, office.store.refuse = False, None
    office.run(office.greta)

    assert closed == {"shared", "third"}
    assert during == (outcome, closed, set())
    assert office.folders_of(_FELIX) == closed
    assert office.folders_of(_NADIA) == {"shared"}


def _with_first_line(content: bytes, **changed: object) -> bytes:
    """Change values of a file's first line, as an editor that knows nothing of its signature."""
    first, _, rest = content.partition(b"\n")
    return json.dumps({**json.loads(first), **changed}).encode() + b"\n" + rest


def test_a_computer_that_left_a_newer_file_unread_shares_nothing(office: _Office) -> None:
    # Beatriz's computer updated PACHA first, and her file may end a role (UC-10 E6).
    path = office.file_of(office.beatriz.append)
    office.store.files[path] = _with_first_line(office.store.files[path], format=99)
    office.close_to(_NADIA, "shared")

    office.run(office.greta)

    assert office.last_outcome() is ExchangeOutcome.COMPLETED
    assert office.greta.store.files_in(FileState.LEFT_UNREAD)
    assert office.folders_of(_NADIA) == set()


def test_an_exchange_on_the_last_reserve_of_room_still_shares(office: _Office) -> None:
    # The exchange ends full, because other records wait for room, and it applied every file.
    office.room.reading = RESERVE_LEFT
    office.close_to(_NADIA, "shared")

    office.run(office.greta)

    assert office.last_outcome() is ExchangeOutcome.FULL
    assert office.folders_of(_NADIA) == {"shared"}


def _delete_him(office: _Office) -> None:
    body: dict[str, JsonValue] = {
        "person": str(_person(_FELIX)),
        "organisation": str(ORGANISATION),
    }
    put(office.beatriz, PERSON_REMOVAL, body)


def _set_him_inactive(office: _Office) -> None:
    set_status(office.beatriz, _person(_FELIX), PersonStatus.INACTIVE)


def _set_him_active(office: _Office) -> None:
    set_status(office.beatriz, _person(_FELIX), PersonStatus.ACTIVE)


def _give_him_a_role_that_he_has(office: _Office) -> None:
    grant(office.beatriz, _person(_FELIX), Role.COORDINATOR, office.world.clock.now())


def _write_a_grant_that_does_not_read(office: _Office) -> None:
    put(office.beatriz, ROLE_GRANT, {"person": "nobody"})


def _replace_his_coordinator_role(office: _Office) -> None:
    # One file holds the three records. Neither the grant that does not read nor the new role may
    # hide the removal between them.
    _write_a_grant_that_does_not_read(office)
    office.end_his_coordinator_role()
    grant(office.beatriz, _person(_FELIX), Role.ANNOTATOR, office.world.clock.now())


@pytest.mark.parametrize(
    ("act", "opened"),
    [
        (_Office.end_his_coordinator_role, {"shared", "third"}),
        (_delete_him, set()),
        (_set_him_inactive, set()),
        (_set_him_active, set(KINDS)),
        (_give_him_a_role_that_he_has, set(KINDS)),
        (_write_a_grant_that_does_not_read, set(KINDS)),
        (_replace_his_coordinator_role, {"shared", "third"}),
    ],
)
def test_a_waiting_act_keeps_closed_the_folders_that_it_takes_away_and_no_other(
    office: _Office, act: Callable[[_Office], object], opened: set[str]
) -> None:
    office.world.silence_notaries()
    act(office)
    office.run(office.beatriz)
    office.close_to(_FELIX, *KINDS)
    office.close_to(_NADIA, "shared")

    office.run(office.greta)

    assert office.last_outcome() is ExchangeOutcome.COMPLETED
    assert office.greta.store.files_in(FileState.WAITING_FOR_STAMPS)
    assert office.folders_of(_FELIX) == opened
    assert office.folders_of(_NADIA) == {"shared"}


def test_a_former_coordinator_stays_out_of_the_shared_drive_while_his_removal_waits(
    office: _Office,
) -> None:
    office.script.drive_members |= {_BEATRIZ, _GRETA, _FELIX}
    office.close_to(_FELIX, *KINDS)
    office.world.silence_notaries()
    office.act(office.end_his_coordinator_role())

    office.run(office.beatriz, office.greta)

    assert office.script.drive_members == {_BEATRIZ, _GRETA}
    # Beatriz's own computer knows that he stays an expert, so it shares those folders at once.
    assert office.folders_of(_FELIX) == {"shared", "third"}


@pytest.mark.parametrize(
    ("signer", "named"), [("nadia", _NADIA), ("nadia", _BEATRIZ), ("felix", _BEATRIZ)]
)
def test_a_waiting_act_that_no_coordinator_signed_as_its_author_takes_nothing_away(
    office: _Office, signer: str, named: StorageAccountId
) -> None:
    # The signer chooses the author that the record names. The file's key tells who signed it, and
    # the arrival check refuses an act signed with another person's key (D-954).
    signers = office.admit(signer)
    office.world.silence_notaries()
    signers.author = _person(named)
    office.end_his_coordinator_role(by=signers)
    office.run(signers)
    office.close_to(_FELIX, *KINDS)

    office.run(office.greta)

    assert office.greta.store.files_in(FileState.WAITING_FOR_STAMPS)
    assert office.folders_of(_FELIX) == set(KINDS)


def test_a_waiting_act_from_before_its_author_lost_the_coordinator_role_keeps_the_folder_closed(
    office: _Office,
) -> None:
    # A witness may still prove that his act arrived before his role ended (D-908).
    felixs = office.admit("felix")
    office.world.silence_notaries()
    set_status(felixs, _person(_NADIA), PersonStatus.INACTIVE)
    office.run(felixs)
    office.world.silence_notaries(silent=False)
    office.act(office.end_his_coordinator_role())
    office.run(office.beatriz)
    office.close_to(_NADIA, "shared")

    office.run(office.greta)

    assert office.greta.store.files_in(FileState.WAITING_FOR_STAMPS)
    assert office.folders_of(_FELIX) == {"shared", "third"}
    assert office.folders_of(_NADIA) == set()


def _change_a_value_of_its_record(office: _Office, path: str) -> None:
    content = office.store.files[path]
    office.store.files[path] = content.replace(b'"version":1,', b'"version":10,')


def _give_it_the_place_of_the_first_file(office: _Office, path: str) -> None:
    content = office.store.files[path]
    office.store.files[path] = _with_first_line(content, number=1, previous=None)


def _give_it_an_unknown_key(office: _Office, path: str) -> None:
    office.store.files[path] = _with_first_line(office.store.files[path], key="0" * 64)


def _give_it_another_organisation(office: _Office, path: str) -> None:
    content = office.store.files[path]
    office.store.files[path] = _with_first_line(content, organisation=str(uuid.UUID(int=7)))


def _give_it_another_folder(office: _Office, path: str) -> None:
    office.store.files[path] = _with_first_line(office.store.files[path], folder="elsewhere")


def _spoil_its_first_line(office: _Office, path: str) -> None:
    office.store.files[path] = b"x" + office.store.files[path]


def _cut_it_short(office: _Office, path: str) -> None:
    office.store.files[path] = office.store.files[path][:-20]


def _change_a_value_and_its_name(office: _Office, path: str) -> None:
    _change_a_value_of_its_record(office, path)
    office.store.files[f"{path}.old.jsonl"] = office.store.files.pop(path)


def _delete_it_before_a_later_file(office: _Office, path: str) -> None:
    office.file_of(office.beatriz.append)
    del office.store.files[path]


def _earlier_files_of_its_series(office: _Office, path: str) -> list[str]:
    start = f"-{key_start(office.beatriz.key)}-"
    return [
        each
        for each in sorted(office.store.files)
        if each.startswith("shared/") and start in each and each < path
    ]


def _write_an_older_file_over_it(office: _Office, path: str) -> None:
    older = _earlier_files_of_its_series(office, path)[0]
    office.store.files[path] = office.store.files[older]


def _shift_the_series_by_one(office: _Office, path: str) -> None:
    # Each file takes the place of the next one, so the last name holds a file that applies.
    first, second = _earlier_files_of_its_series(office, path)[-2:]
    files = office.store.files
    files[path], files[second] = files[second], files[first]


@pytest.mark.parametrize(
    "change",
    [
        _change_a_value_of_its_record,
        _give_it_the_place_of_the_first_file,
        _give_it_an_unknown_key,
        _give_it_another_organisation,
        _give_it_another_folder,
        _spoil_its_first_line,
        _cut_it_short,
        _change_a_value_and_its_name,
        _delete_it_before_a_later_file,
        _write_an_older_file_over_it,
        _shift_the_series_by_one,
    ],
)
def test_a_removal_that_somebody_changed_in_the_store_stops_every_share_until_it_comes_back(
    office: _Office, change: Callable[[_Office, str], None]
) -> None:
    # Félix stays an expert, so he can still change files in the shared folder (UC-10 E13, E14).
    path = office.file_of(lambda: office.act(office.end_his_coordinator_role()))
    change(office, path)
    office.close_to(_NADIA, "shared")

    office.run(office.greta)
    during = office.last_outcome(), office.folders_of(_FELIX), office.folders_of(_NADIA)
    office.run(office.beatriz)
    office.close_to(_NADIA, "shared")
    office.run(office.greta)

    assert during == (ExchangeOutcome.COMPLETED, {"shared", "third"}, set())
    assert office.folders_of(_FELIX) == {"shared", "third"}
    assert office.folders_of(_NADIA) == {"shared"}


def test_a_former_coordinator_stays_out_of_the_shared_drive_when_he_changes_his_removal(
    office: _Office,
) -> None:
    office.script.drive_members |= {_BEATRIZ, _GRETA, _FELIX}
    path = office.file_of(lambda: office.act(office.end_his_coordinator_role()))
    _change_a_value_of_its_record(office, path)

    office.run(office.greta)

    assert office.script.drive_members == {_BEATRIZ, _GRETA}


def test_a_changed_removal_shares_nothing_though_another_series_holds_its_number(
    office: _Office,
) -> None:
    # Each key numbers one series in each folder (D-581). Greta's removal takes a number that her
    # key holds in the coordinators' folder and that Beatriz's key holds in the shared one.
    for _ in range(3):
        office.greta.append(record_type=FOLDER_ACCESS_REMOVAL)
        office.run(office.greta)
    path = office.file_of(lambda: office.end_his_coordinator_role(office.greta), office.greta)
    number = f"{number_in_name(path):04d}.jsonl"
    twins = {each for each in office.store.files if each.endswith(number)} - {path}
    _change_a_value_of_its_record(office, path)
    office.close_to(_FELIX, "coordinators")

    office.run(office.beatriz)

    assert {folder_of_path(each) for each in twins} == {"shared", "coordinators"}
    assert office.folders_of(_FELIX) == {"shared", "third"}


def _reading_person_files(office: _Office) -> StoreChanges:
    """Write the files that tell a new computer which member holds each account (D-770)."""
    folders = LoneFolders(shared="shared", coordinators="coordinators")
    writer = RcloneStorageProvider(office.store, (), organisation=folders)
    for who in (*_ROLES, _CARLA):
        writer.write_person_file(PersonFiles(_person(who), who, None, who))
        writer.write_contact_file(_person(who), who)
    return NetworkListing(office.store)


def _a_new_coordinator_signs_up(office: _Office) -> Computer:
    changes = _reading_person_files(office)
    carlas = _add_computer(office.world, office.script, "carla", changes=changes)
    sign_up(carlas)
    return carlas


def _an_update_replaces_the_founders_tables(office: _Office) -> Computer:
    # An update rebuilds a module's tables from the record files (S2 of D-1061).
    kept = back_up(office.beatriz, office.world.root / "beatriz-kept")
    own_file_path(kept, Module.SYNCHRONISATION).unlink()
    return _add_computer(
        office.world,
        office.script,
        "beatriz-updated",
        author=office.beatriz.author,
        signer=office.beatriz.signer,
        backup=kept,
        changes=_reading_person_files(office),
    )


def _a_new_coordinator_finds_gretas_files_renamed(office: _Office) -> Computer:
    for path in [each for each in office.store.files if key_start(office.greta.key) in each]:
        office.store.files[f"{path}.old.jsonl"] = office.store.files.pop(path)
    return _a_new_coordinator_signs_up(office)


@pytest.mark.parametrize("on_a_shared_drive", [False, True])
@pytest.mark.parametrize(
    "begin",
    [
        _a_new_coordinator_signs_up,
        _an_update_replaces_the_founders_tables,
        _a_new_coordinator_finds_gretas_files_renamed,
    ],
)
def test_a_first_exchange_opens_no_folder_that_another_coordinators_act_closed(
    office: _Office, begin: Callable[[_Office], Computer], *, on_a_shared_drive: bool
) -> None:
    # A countersignature counts once the rows name its signer a coordinator. The first exchange
    # fills the rows after it read the files, so Greta's files wait for her key (UC-10 V6).
    office.invite_carla()
    if on_a_shared_drive:
        office.script.drive_members |= {_BEATRIZ, _GRETA, _CARLA, _FELIX}
    office.act(office.end_his_coordinator_role(office.greta), office.greta)
    office.run(office.greta, office.beatriz)
    closed = office.folders_of(_FELIX)
    office.close_to(_NADIA, "shared")
    joining = begin(office)

    office.run(joining)
    waiting = {file.key for file in joining.store.files_in(FileState.WAITING_FOR_KEY)}
    during = office.folders_of(_FELIX), office.folders_of(_NADIA)
    office.run(joining)

    assert waiting == {office.greta.key}
    assert closed == {"shared", "third"}
    assert during == (closed, set())
    assert office.folders_of(_FELIX) == closed
    assert office.folders_of(_NADIA) == {"shared"}
    assert _FELIX not in office.script.drive_members


def _beatrizs_computer_countersigns_carlas_key(office: _Office) -> Computer:
    office.invite_carla()
    office.run(office.beatriz, office.greta)
    carlas = _a_new_coordinator_signs_up(office)
    office.run(carlas)
    office.world.silence_notaries()
    office.countersign(carlas)
    office.run(office.beatriz)
    return carlas


def _beatrizs_spare_key_countersigns_her_next_key(office: _Office) -> Computer:
    # Her first file holds both the registration and the countersignature (D-1004).
    author, changes = office.beatriz.author, _reading_person_files(office)
    laptop = _add_computer(
        office.world, office.script, "beatriz-laptop", author=author, changes=changes
    )
    sign_up(laptop)
    registered, maker = _registered(laptop), RecordMaker(office.world.clock, laptop.key)
    laptop.outbox.append(_SPARE.countersign(laptop.key).record_of(maker, registered, author))
    office.world.silence_notaries()
    office.run(laptop)
    return laptop


@pytest.mark.parametrize(
    "countersign",
    [_beatrizs_computer_countersigns_carlas_key, _beatrizs_spare_key_countersigns_her_next_key],
)
def test_a_removal_under_a_key_whose_countersignature_waits_for_its_stamps_stops_every_share(
    office: _Office, countersign: Callable[[_Office], Computer]
) -> None:
    hers = countersign(office)
    office.run(office.greta)
    office.file_of(lambda: office.end_his_coordinator_role(by=hers), by=hers)
    office.close_to(_FELIX, "coordinators")
    office.close_to(_NADIA, "shared")

    office.run(office.greta)

    assert hers.key in {file.key for file in office.greta.store.files_in(FileState.WAITING_FOR_KEY)}
    assert office.folders_of(_FELIX) == {"shared", "third"}
    assert office.folders_of(_NADIA) == set()


def test_a_changed_file_that_nobody_holds_stops_the_shares_until_it_leaves_the_store(
    office: _Office,
) -> None:
    path = office.file_of(office.beatriz.append)
    _change_a_value_of_its_record(office, path)
    office.close_to(_NADIA, "shared")

    office.run(office.greta)
    while_it_lies_there = office.folders_of(_NADIA)
    del office.store.files[path]
    office.run(office.greta)

    assert while_it_lies_there == set()
    assert office.folders_of(_NADIA) == {"shared"}


def _a_file_of_a_key_that_nobody_registered(office: _Office) -> None:
    # Anyone who writes in the shared folder can make such a file in Beatriz's name.
    unknown = _add_computer(office.world, office.script, "unknown", author=_person(_BEATRIZ))
    office.end_his_coordinator_role(by=unknown)
    office.run(unknown)


def _countersign_in_her_name(office: _Office, signer: str) -> None:
    """Let a member's computer countersign an unknown key in a waiting record of Beatriz's name."""
    signers = office.admit(signer)
    office.world.silence_notaries()
    unknown = _add_computer(office.world, office.script, "unknown", author=_person(_BEATRIZ))
    registered, maker = _registered(unknown), RecordMaker(office.world.clock, signers.key)
    signed = registered.countersign(office.beatriz.key)
    signers.outbox.append(signed.record_of(maker, registered, _person(_BEATRIZ)))
    office.end_his_coordinator_role(by=unknown)
    office.run(signers, unknown)


def _a_key_that_an_annotator_countersigned(office: _Office) -> None:
    _countersign_in_her_name(office, "nadia")


def _a_key_that_another_coordinators_key_countersigned(office: _Office) -> None:
    _countersign_in_her_name(office, "felix")


def _a_new_annotators_key_whose_countersignature_waits(office: _Office) -> None:
    nadias = _add_computer(office.world, office.script, "nadia")
    sign_up(nadias)
    office.world.silence_notaries()
    office.countersign(nadias)
    office.run(nadias, office.beatriz)


def _refuse_the_key_of(office: _Office, computer: Computer) -> None:
    body: dict[str, JsonValue] = {
        "person": str(computer.author),
        "computer_key": computer.key,
        "signed_by": office.beatriz.key,
        "reason": "another account wrote the registration",
    }
    put(office.beatriz, REGISTRATION_REJECTION, body)
    office.run(office.beatriz, office.greta)


def _a_later_file_of_a_key_that_was_refused(office: _Office) -> None:
    felixs = office.admit("felix")
    _refuse_the_key_of(office, felixs)
    felixs.append()
    office.run(felixs)


def _a_refused_key_whose_new_countersignature_waits(office: _Office) -> None:
    felixs = office.admit("felix")
    _refuse_the_key_of(office, felixs)
    office.world.silence_notaries()
    office.countersign(felixs)
    felixs.append()
    office.run(office.beatriz, felixs)


def _a_file_of_another_organisation(office: _Office) -> None:
    content = next(iter(office.store.files.values()))
    first = FirstLine(
        format=1,
        organisation=OrganisationId(uuid.UUID(int=7)),
        key=ComputerKeyId("7" * 64),
        folder="shared",
        number=1,
        previous=None,
    )
    path = store_path(first, office.world.clock.now())
    office.store.files[path] = first.model_dump_json().encode() + content[content.index(b"\n") :]


def _a_text_that_is_no_record_file(office: _Office) -> None:
    office.store.files["shared/records/2026-01-05/notes.jsonl"] = b"notes of the season\n"


def _a_text_with_the_name_of_an_unknown_keys_file(office: _Office) -> None:
    path = "shared/records/2026-01-05/094500-aaaaaaaaaaaaaaaa-0001.jsonl"
    office.store.files[path] = b"notes of the season\n"


def _an_unknown_keys_file_cut_short(office: _Office) -> None:
    path = "shared/records/2026-01-05/094500-aaaaaaaaaaaaaaaa-0001.jsonl"
    office.store.files[path] = b"half a li"


def _a_changed_file_of_an_annotator(office: _Office) -> None:
    nadias = office.admit("nadia")
    _change_a_value_of_its_record(office, office.file_of(nadias.append, nadias))


def _a_gap_in_the_series_of_an_annotator(office: _Office) -> None:
    nadias = office.admit("nadia")
    path = office.file_of(nadias.append, nadias)
    office.file_of(nadias.append, nadias)
    del office.store.files[path]


@pytest.mark.parametrize(
    "plant",
    [
        _a_file_of_a_key_that_nobody_registered,
        _a_key_that_an_annotator_countersigned,
        _a_key_that_another_coordinators_key_countersigned,
        _a_new_annotators_key_whose_countersignature_waits,
        _a_later_file_of_a_key_that_was_refused,
        _a_refused_key_whose_new_countersignature_waits,
        _a_file_of_another_organisation,
        _a_text_that_is_no_record_file,
        _a_text_with_the_name_of_an_unknown_keys_file,
        _an_unknown_keys_file_cut_short,
        _a_changed_file_of_an_annotator,
        _a_gap_in_the_series_of_an_annotator,
    ],
)
def test_a_file_that_hides_no_act_of_a_coordinator_holds_back_no_share(
    office: _Office, plant: Callable[[_Office], None]
) -> None:
    plant(office)
    office.close_to(_FELIX, *KINDS)

    office.run(office.greta)

    # The exchange met the file that it could not apply, so the trace was there to judge.
    unapplied = keys_with_unapplied_files(office.greta.store, office.store.files.keys())
    assert office.last_outcome() is ExchangeOutcome.COMPLETED
    assert unapplied or plant is _a_text_that_is_no_record_file
    assert office.folders_of(_FELIX) == set(KINDS)


def test_a_misplaced_copy_holds_back_no_share_in_the_exchange_that_removes_it(
    office: _Office,
) -> None:
    # Greta's files of the coordinators' folder go further than hers of the shared one, so the
    # copy's name tells a place of the shared folder that no file holds.
    for _ in range(3):
        office.greta.append(record_type=FOLDER_ACCESS_REMOVAL)
        office.run(office.greta)
    start = key_start(office.greta.key)
    last = max(path for path in office.store.files if "coordinators/" in path and start in path)
    copy = last.replace("coordinators/", "shared/", 1)
    office.store.files[copy] = office.store.files[last]
    office.close_to(_FELIX, *KINDS)

    office.run(office.beatriz)

    assert copy not in office.store.files
    assert office.folders_of(_FELIX) == set(KINDS)
