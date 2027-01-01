"""A founding against the real SQLite files, the record file and the rclone remote.

The first test founds an organisation on one computer, writes its record file, checks the file
with the Rust check as another computer does, and builds a second computer's file from the
records that the file carries. The others make the folders of the organisation through rclone
over a local folder (D-263, D-779, D-1046, D-1119).
"""

import os
import uuid
from collections.abc import Mapping
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.synchronisation import records
from pacha.synchronisation.adapters.rclone import (
    RcloneControl,
    RcloneStorageProvider,
    RcloneStore,
)
from pacha.synchronisation.domain import folder_name_of
from pacha.synchronisation.ports import PersonFiles
from pacha.synchronisation.subscriber import REBUILT, SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founding_world,
    waiting_records,
)
from tests.support.rclones import listening_at
from tests.support.record_check import FileVerdict, check_file


def _write_the_record_file(world: FoundingWorld, path: Path) -> tuple[bytes, records.FoundingBody]:
    waiting = world.outbox.records_for(SHARED)
    founding = records.read_body(
        records.FoundingBody, waiting_records(world)[records.FOUNDING_RECORD]
    )
    signer = world.secrets.signer_of(founding.computer_key)
    world.outbox.write_file(SHARED, waiting, founding.organisation, signer, path)
    return read_locked(path), founding


def _rows_of(own: OwnFile, table: str) -> list[tuple[object, ...]]:
    sql = f'SELECT * FROM "{table}" ORDER BY "id"'  # noqa: S608  # A constant names the table.
    return own.connection.execute(sql).fetchall()


def _records_of(content: bytes) -> list[Record]:
    # The first line and the last are the file's own; the records lie between them (D-581).
    return [decode_record(line) for line in content.splitlines()[1:-1]]


def test_the_record_file_of_a_founding_passes_the_check_with_the_key_it_carries(
    tmp_path: Path,
) -> None:
    (tmp_path / "a").mkdir()
    with founding_world(tmp_path / "a") as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        content, founding = _write_the_record_file(world, tmp_path / "file.jsonl")

    checked = check_file(content, bytes.fromhex(founding.computer_public_key))
    assert checked.verdict is FileVerdict.ACCEPTED
    assert len(checked.records) == 4
    assert all(record.matches for record in checked.records)


def test_a_second_computer_builds_the_same_rows_from_the_records_of_the_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with founding_world(tmp_path / "a") as first:
        first.service.found_organisation(access(), PLACE, DETAILS)
        content, _ = _write_the_record_file(first, tmp_path / "file.jsonl")
        with open_own_file(tmp_path / "b") as second:
            history = History()
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(SynchronisationSubscriber(second).subscriber)
            for minute, record in enumerate(_records_of(content)):
                history.land(arrival(record, minute))
                first.arrivals.land(arrival(record, minute))
            bus.catch_up()
            # The founder's computer handed its records as waiting, and its exchange lands the
            # same file, so a row that keeps a record's place in the series holds the same stamp
            # on both computers (D-1091, C52 of D-1079).
            first.bus.catch_up()

            for table in sorted(REBUILT.keys() - {"person"}):
                assert _rows_of(second, table) == _rows_of(first.own, table), table
            # No record carries the full name and the contact, so only the founder's computer
            # holds them (D-770).
            person = (
                "SELECT id, display_name, status, anonymised, language, specialties, organisation"
                " FROM person"
            )
            assert (
                second.connection.execute(person).fetchall()
                == first.own.connection.execute(person).fetchall()
            )


def test_the_founding_records_key_checks_the_file_that_carries_it(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    with founding_world(tmp_path / "a") as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        content, _ = _write_the_record_file(world, tmp_path / "file.jsonl")

    founding = next(
        records.read_body(records.FoundingBody, record)
        for record in _records_of(content)
        if record.type == records.FOUNDING_RECORD
    )
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(founding.computer_public_key))
    assert check_file(content, key.public_bytes_raw()).verdict is FileVerdict.ACCEPTED
    wrong = bytes.fromhex(founding.spare_public_key)
    assert check_file(content, wrong).verdict is not FileVerdict.ACCEPTED


# -- The folders on a real rclone remote -------------------------------------------------------


@pytest.fixture
def provider(tmp_path: Path, rclone_control: RcloneControl) -> tuple[RcloneStorageProvider, Path]:
    store = tmp_path / "store"
    store.mkdir()
    return RcloneStorageProvider(RcloneStore(rclone_control, str(store)), []), store


def test_rclone_makes_the_folder_with_the_shared_and_the_coordinators_folders(
    provider: tuple[RcloneStorageProvider, Path],
) -> None:
    storage, root = provider

    storage.create_folders(PLACE, DETAILS.organisation_name)

    folder = root / PLACE / folder_name_of(DETAILS.organisation_name)
    assert (folder / "shared").is_dir()
    assert (folder / "coordinators").is_dir()


class _ClaimsEditorSharing(RcloneControl):
    """A control that tells «operations/fsinfo» that the remote lists «writers-can-share».

    A local folder stands in for Google Drive, which lists the name, so the store takes its
    path of the copy; every other command goes to the real daemon.

    Attributes:
        commands: Each command that the store sent, in order.
    """

    def __init__(self, daemon: RcloneControl) -> None:
        super().__init__(listening_at(daemon.address))
        self._daemon = daemon
        self.commands: list[str] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.commands.append(command)
        if command == "operations/fsinfo":
            return {"MetadataInfo": {"System": {"writers-can-share": {"ReadOnly": False}}}}
        return self._daemon.call(command, params)


def test_rclone_accepts_the_copy_that_makes_the_folders_with_editors_can_share_off(
    tmp_path: Path, rclone_control: RcloneControl
) -> None:
    root = tmp_path / "store"
    root.mkdir()
    control = _ClaimsEditorSharing(rclone_control)
    storage = RcloneStorageProvider(RcloneStore(control, str(root)), [])

    storage.create_folders(PLACE, DETAILS.organisation_name)

    folder = root / PLACE / folder_name_of(DETAILS.organisation_name)
    assert (folder / "shared").is_dir()
    assert (folder / "coordinators").is_dir()
    assert control.commands == ["operations/fsinfo", "sync/copy"]


def _keeps_extended_attributes(folder: Path) -> bool:
    # Only Linux has os.setxattr, and a temporary file system may refuse a user attribute, so the
    # test of D-357 below skips on every other system.
    setter = getattr(os, "setxattr", None)
    if setter is None:
        return False
    try:
        setter(folder, "user.probe", b"1")
    except OSError:
        return False
    return True


def _metadata_of(control: RcloneControl, root: Path, path: str) -> Mapping[str, str]:
    reply = control.call(
        "operations/stat", {"fs": str(root), "remote": path, "opt": {"metadata": True}}
    )
    item = reply["item"]
    assert isinstance(item, dict)
    metadata: Mapping[str, str] = item["Metadata"]
    return metadata


def test_rclone_sets_writers_can_share_off_on_the_two_folders_it_creates_and_on_no_other(
    tmp_path: Path, rclone_control: RcloneControl
) -> None:
    # rclone ignores a metadata name it does not know and answers no error, so only the stored
    # value tells that the names of the copy are right (D-357).
    if not _keeps_extended_attributes(tmp_path):
        pytest.skip("this file system keeps no extended attributes, where rclone stores metadata")
    root = tmp_path / "store"
    root.mkdir()
    storage = RcloneStorageProvider(
        RcloneStore(_ClaimsEditorSharing(rclone_control), str(root)), []
    )

    storage.create_folders(PLACE, DETAILS.organisation_name)

    folder = f"{PLACE}/{folder_name_of(DETAILS.organisation_name)}"
    assert _metadata_of(rclone_control, root, f"{folder}/shared")["writers-can-share"] == "false"
    assert (
        _metadata_of(rclone_control, root, f"{folder}/coordinators")["writers-can-share"] == "false"
    )
    assert "writers-can-share" not in _metadata_of(rclone_control, root, folder)


def test_the_copy_leaves_the_files_of_folders_that_exist(
    tmp_path: Path, rclone_control: RcloneControl
) -> None:
    root = tmp_path / "store"
    kept = root / PLACE / folder_name_of(DETAILS.organisation_name) / "shared" / "people" / "a.json"
    kept.parent.mkdir(parents=True)
    kept.write_text("{}")
    storage = RcloneStorageProvider(
        RcloneStore(_ClaimsEditorSharing(rclone_control), str(root)), []
    )

    storage.create_folders(PLACE, DETAILS.organisation_name)

    assert kept.read_text() == "{}"


def test_rclone_writes_the_two_person_files_and_removes_the_folder_with_them(
    provider: tuple[RcloneStorageProvider, Path],
) -> None:
    storage, root = provider
    files = PersonFiles(
        person=PersonId(uuid.uuid4()),
        full_name=DETAILS.full_name,
        display_name=DETAILS.display_name,
        contact=DETAILS.contact,
    )
    storage.create_folders(PLACE, DETAILS.organisation_name)

    storage.write_person_files(PLACE, DETAILS.organisation_name, files, StorageKind.NETWORK_DRIVE)

    folder = root / PLACE / folder_name_of(DETAILS.organisation_name)
    assert (folder / "shared" / "people" / f"{files.person}.json").is_file()
    assert (folder / "coordinators" / "people" / f"{files.person}.json").is_file()
    storage.remove_folders(PLACE, DETAILS.organisation_name)
    assert not folder.exists()
    assert (root / PLACE).is_dir()


def test_rclone_removes_a_folder_that_does_not_exist_without_error(
    provider: tuple[RcloneStorageProvider, Path],
) -> None:
    storage, root = provider

    storage.remove_folders(PLACE, "An organisation that was never made")

    assert not list(root.iterdir())
