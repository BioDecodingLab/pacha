"""Two computers give the same join code once the founding record travels through rclone.

The founder founds the organisation with a storage client, so the founding record has a join
code, and her computer sends its record file to a folder of the test that rclone serves as a
local remote (D-263). A second computer of the organisation receives the file through its own
exchange. Both computers keep the fingerprint of the founding record's line in that file, so
both give the join code that a member pastes (D-772, D-1092, UC-46 main.4). A later version
that changes a handler makes the second computer replay its rows, and its join code stays. A
founding line that an earlier version stored with another order of keys keeps the SHA-256 of
those bytes on the second computer, whether its file arrives stamped or waits for its stamps.
The founder's exchange, composed as the running core composes it, also tells her of an edited
copy of a file and of a new key that waits (UC-10 E13, UC-44 V4.1).
"""

# pylint: disable=duplicate-code  # The founder's computer wires the module's parts as tests/support/exchange_world.py does.

import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.bus import Reactions, RecordBus
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import decode_record, encode_record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.synchronisation import records
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider, RcloneStore
from pacha.synchronisation.domain import ComputerKey, LocalSettings, read_join_code
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoExtraKeys,
)
from pacha.synchronisation.exchange_store import ArrivalHistory, FileState
from pacha.synchronisation.file_parts import last_line_of, lines_of, record_lines_of
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.exchange_world import (
    SHARED,
    Computer,
    FakeStampChecker,
    RecordingWork,
    World,
    world_in,
)
from tests.support.founding import (
    CLIENT,
    DETAILS,
    PLACE,
    FakeActivity,
    FakeLateWork,
    FakeOpenAssignments,
    NoChangedFields,
    access,
)
from tests.support.moved_answers import FieldRows
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import (
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
)

REQUEST: Final = SynchronisationTrigger.REQUEST
RECORDS_ONLY: Final = SynchronisationScope.RECORDS_ONLY
# The earlier version named the founding record's handler so, and the declaration in the file of
# a computer updated from it still keeps that name, which makes the subscriber replay its rows.
EARLIER_HANDLER: Final = "pacha.synchronisation.subscriber._RecordHandler"
ACCOUNT: Final = StorageAccountId("ana@example.org")
IKER: Final = PersonId(uuid.UUID("5c2e1d3f-8a4b-4c7d-9e0f-2a3b4c5d6e7f"))


@dataclass(frozen=True)
class _Founder:
    """The founder's computer: its file, its secure store and its service."""

    own: OwnFile
    secrets: FakeComputerKeyStore
    service: Synchronisation

    def person(self) -> PersonId:
        """Read the founder's identifier, the only person of the new organisation."""
        (row,) = self.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        return PersonId(uuid.UUID(row[0]))

    def organisation(self) -> OrganisationId:
        """Read the new organisation's identifier."""
        (row,) = self.own.connection.execute('SELECT "id" FROM "organisation"').fetchall()
        return OrganisationId(uuid.UUID(row[0]))

    def key(self) -> ComputerKeyId:
        """Read the first key, which the founding record carries."""
        query = 'SELECT "computer_key" FROM "founding_record"'
        (row,) = self.own.connection.execute(query).fetchall()
        return ComputerKeyId(row[0])


@contextmanager
def _founder_computer(
    world: World, folder: Path, notices: KeptNotices | None = None
) -> Iterator[_Founder]:
    # The core's own parts: the bus reads the exchange's history and the outbox, and the exchange
    # signs with the key that the founding keeps in the secure store (D-885). The organisation's
    # folders go to a fake store, and only the record files go through rclone.
    folder.mkdir()
    secrets = FakeComputerKeyStore()
    folders = FolderList((SHARED,))
    console = ConsoleScript()
    console.accounts[CLIENT.client_id] = ACCOUNT
    with (
        open_own_file(folder) as own,
        RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        waiting = ThisComputersWaiting(own, outbox, folders)
        bus = RecordBus(ArrivalHistory(own), waiting)
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        services = ExchangeServices(
            cloud=world.cloud,
            folders=folders,
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            extra_keys=NoExtraKeys(),
            time=world.clock,
        )
        parts = ExchangeParts(
            own,
            outbox,
            bus,
            RecordingWork(),
            world.clock,
            secrets,
            services,
            folder / "outgoing",
            FieldRows(),
            notices=notices,
        )
        collaborators = Collaborators(
            storage=ScriptedStorage(FakeCloudStore(), console),
            secrets=secrets,
            clock=world.clock,
            settings=LocalSettings(FakeInterfaceLocale("en_US")),
            outbox=outbox,
            bus=bus,
            assignments=FakeOpenAssignments(),
            disk_lock=FakeDiskLock(),
            exchange=FoundedExchange(parts),
            activity=FakeActivity(),
            waiting=waiting,
            annotation=FakeLateWork(),
            people_read=SeenVersions.following(bus),
            fields=NoChangedFields(),
        )
        yield _Founder(own, secrets, Synchronisation(own, collaborators))


def _join_code_of(computer: Computer, world: World, member: PersonId, secret: str) -> str:
    # The coordinator pasted the join code at her sign-up, so her computer keeps the client's
    # secret, which the code carries (D-772).
    secrets = FakeComputerKeyStore()
    secrets.keep_client_secret(CLIENT.client_id, secret)
    collaborators = Collaborators(
        storage=RcloneStorageProvider(world.cloud, ()),
        secrets=secrets,
        clock=world.clock,
        settings=LocalSettings(FakeInterfaceLocale("en_US")),
        outbox=computer.outbox,
        bus=computer.bus,
        assignments=FakeOpenAssignments(),
        disk_lock=FakeDiskLock(),
        exchange=computer.exchange,
        activity=FakeActivity(),
        waiting=computer.waiting_records,
        annotation=FakeLateWork(),
        people_read=SeenVersions.following(computer.bus),
        fields=NoChangedFields(),
    )
    return Synchronisation(computer.own, collaborators).get_join_code(member)


def _founding_file(remote: Path) -> bytes:
    """Read the one file in the remote that carries the founding record."""
    (sent,) = (
        content
        for content in (path.read_bytes() for path in remote.rglob("*.jsonl"))
        if any(
            decode_record(line).type == records.FOUNDING_RECORD for line in record_lines_of(content)
        )
    )
    return sent


def _founding_line(remote: Path) -> bytes:
    lines = record_lines_of(_founding_file(remote))
    return next(line for line in lines if decode_record(line).type == records.FOUNDING_RECORD)


def _store_as_earlier_version(founder: _Founder, outbox: Path) -> bytes:
    """Replace the founding line in the outbox with one that an earlier version wrote.

    Returns:
        The stored line, whose keys come in the reverse order of ``encode_record``'s.
    """
    ((identifier,),) = founder.own.connection.execute(
        'SELECT "id" FROM "founding_record"'
    ).fetchall()
    with closing(open_file(outbox)) as connection:
        (kept,) = connection.execute(
            "SELECT line FROM outbox_records WHERE identifier = ?", (identifier,)
        ).fetchone()
        fields = json.loads(bytes(kept))
        fields["body"] = dict(reversed(fields["body"].items()))
        line = json.dumps(dict(reversed(fields.items())), separators=(",", ":")).encode()
        connection.execute(
            "UPDATE outbox_records SET line = ?, fingerprint = ? WHERE identifier = ?",
            (line, hashlib.sha256(line).hexdigest(), identifier),
        )
        connection.commit()
    return line


def _replay(computer: Computer) -> str | None:
    """Start the second computer as a version that changed a handler, which replays its rows.

    Returns:
        The founding fingerprint that the file holds between the clearing and the replay.
    """
    current = SynchronisationSubscriber(computer.own).subscriber.reactions
    earlier = Reactions(
        handlers={**current.handlers, records.FOUNDING_RECORD: EARLIER_HANDLER},
        rebuilt=current.rebuilt,
    )
    with computer.own.transaction() as connection:
        connection.execute(
            "UPDATE subscriber_reactions SET declaration = ? WHERE subscriber = ?",
            (earlier.to_json(), Module.SYNCHRONISATION.value),
        )
    restarted = SynchronisationSubscriber(computer.own)
    with computer.own.transaction() as connection:
        cleared = MembershipRows(connection).founding_fingerprint()
    bus = RecordBus(computer.history, computer.waiting_records)
    bus.subscribe(restarted.subscriber)
    bus.catch_up()
    return cleared


def test_the_founder_and_a_second_computer_give_the_same_join_code_also_after_a_replay(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    remote = tmp_path / "store"
    remote.mkdir()
    cloud = RcloneStore(rclone_control, str(remote))
    with (
        world_in(tmp_path / "world", cloud) as world,
        _founder_computer(world, tmp_path / "founder") as founder,
    ):
        founder.service.found_organisation(access(), PLACE, DETAILS)
        person = founder.person()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        world.registry.add(founder.secrets.signer_of(founder.key()))
        plan = FolderList((SHARED,))
        second = world.computer(
            "second", plan=plan, organisation=founder.organisation(), reacts=True
        )
        world.advance()
        second.synchronise(REQUEST, RECORDS_ONLY)

        on_founder = founder.service.get_join_code(person)
        secret = founder.secrets.client_secrets[CLIENT.client_id]
        on_second = _join_code_of(second, world, person, secret)
        cleared = _replay(second)
        replayed = _join_code_of(second, world, person, secret)
        line = _founding_line(remote)

    assert on_second == on_founder
    assert cleared is None
    assert replayed == on_founder
    assert read_join_code(on_founder).founding_fingerprint == hashlib.sha256(line).hexdigest()


def test_a_second_computer_gives_the_join_code_of_a_founding_line_that_another_writer_made(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    remote = tmp_path / "store"
    remote.mkdir()
    cloud = RcloneStore(rclone_control, str(remote))
    with (
        world_in(tmp_path / "world", cloud) as world,
        _founder_computer(world, tmp_path / "founder") as founder,
    ):
        founder.service.found_organisation(access(), PLACE, DETAILS)
        person = founder.person()
        line = _store_as_earlier_version(founder, tmp_path / "founder" / OUTBOX_FILE)
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        world.registry.add(founder.secrets.signer_of(founder.key()))
        second = world.computer(
            "second", plan=FolderList((SHARED,)), organisation=founder.organisation(), reacts=True
        )
        world.advance()
        second.synchronise(REQUEST, RECORDS_ONLY)

        secret = founder.secrets.client_secrets[CLIENT.client_id]
        on_second = _join_code_of(second, world, person, secret)
        sent = _founding_line(remote)

    assert line != encode_record(decode_record(line))
    assert sent == line
    assert read_join_code(on_second).founding_fingerprint == hashlib.sha256(line).hexdigest()


def test_a_founding_line_that_another_writer_made_keeps_its_sha256_when_its_stamps_come_later(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    remote = tmp_path / "store"
    remote.mkdir()
    cloud = RcloneStore(rclone_control, str(remote))
    with (
        world_in(tmp_path / "world", cloud) as world,
        _founder_computer(world, tmp_path / "founder") as founder,
    ):
        founder.service.found_organisation(access(), PLACE, DETAILS)
        person = founder.person()
        line = _store_as_earlier_version(founder, tmp_path / "founder" / OUTBOX_FILE)
        # No notary answers the first exchange, so the founding file goes out without stamps.
        # The second exchange obtains the stamps, and the third sends them in the founder's next
        # file. The second computer applies the founding file once that next file arrives (D-597).
        world.silence_notaries()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        world.silence_notaries(silent=False)
        world.advance()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        world.advance()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        world.registry.add(founder.secrets.signer_of(founder.key()))
        second = world.computer(
            "second", plan=FolderList((SHARED,)), organisation=founder.organisation(), reacts=True
        )
        world.advance()
        second.synchronise(REQUEST, RECORDS_ONLY)

        secret = founder.secrets.client_secrets[CLIENT.client_id]
        on_second = _join_code_of(second, world, person, secret)
        unstamped = last_line_of(_founding_file(remote)).stamps
        waiting = second.store.files_in(FileState.WAITING_FOR_STAMPS)

    assert unstamped == ()
    assert waiting == []
    assert read_join_code(on_second).founding_fingerprint == hashlib.sha256(line).hexdigest()


def test_the_founders_exchange_tells_her_of_an_edited_copy_of_her_founding_file(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    remote = tmp_path / "store"
    remote.mkdir()
    notices = KeptNotices()
    with (
        world_in(tmp_path / "world", RcloneStore(rclone_control, str(remote))) as world,
        _founder_computer(world, tmp_path / "founder", notices) as founder,
    ):
        founder.service.found_organisation(access(), PLACE, DETAILS)
        person = founder.person()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        lines = lines_of(_founding_file(remote))
        # A space inside a record line keeps it JSON and changes its fingerprint (UC-10 E13).
        lines[1] = lines[1][:-1] + b" }"
        edited = f"{SHARED.folder}/records/2030-01-08/edited.jsonl"
        world.cloud.write_file(edited, b"\n".join(lines) + b"\n")
        world.advance()

        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)

    # The core composes the findings over the shell's notices, and the founder coordinates.
    ((told_to, kind, _), text) = next(iter(notices.told.items()))
    assert len(notices.told) == 1
    assert (told_to, kind) == (person, NoticeKind.RECORD_FILE_REJECTED)
    assert json.loads(text or "{}")["path"] == edited


def test_the_founders_exchange_tells_her_of_a_new_key_that_waits(tmp_path: Path) -> None:
    notices = KeptNotices()
    with (
        world_in(tmp_path / "world") as world,
        _founder_computer(world, tmp_path / "founder", notices) as founder,
    ):
        founder.service.found_organisation(access(), PLACE, DETAILS)
        person = founder.person()
        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)
        laptop = world.computer("laptop", register=False, organisation=founder.organisation())
        computer = ComputerId(uuid.uuid4())
        key = ComputerKey.registered(IKER, computer, laptop.signer.public_key())
        maker = RecordMaker(world.clock, laptop.key)
        laptop.outbox.append(key.record_of(maker, act="register_computer_key"))
        laptop.synchronise(REQUEST, RECORDS_ONLY)
        world.advance()

        founder.service.synchronise(person, REQUEST, RECORDS_ONLY)

    # The core composes the notices of the waiting keys over the shell's list (UC-44 V4.1).
    assert set(notices.told) == {(person, NoticeKind.COMPUTER_ADDED, laptop.key)}
