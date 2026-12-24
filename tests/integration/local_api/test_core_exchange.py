"""The composed core founds an organisation, then exchanges record files through rclone.

The cloud store is a folder of the test's own, which rclone serves as a local remote (D-263). The
bus reads the history that the exchange keeps, so the founding's records wait in the outbox until
``synchronise`` sends them, and a file that another computer sent reaches every subscriber
(D-1056, D-1091). The founder's own file counts on the founder's computer, since trust starts from
the founder's first key (D-954). The other computers' keys stand in for countersigned keys, which
task S4 reads.
"""

import dataclasses
import hashlib
import json
import shutil
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.desktop_shell.audience import NobodyKnown
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.running import KeptFolderRule
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FileState,
    FolderKind,
    NoticeKind,
    StorageKind,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE, FolderRule, MarkedTime, OneFolder
from pacha.shared_kernel.views import FieldView, StationView
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.blanked_lines import blank_records
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    PEOPLE_FOLDER,
    SHARED_FOLDER,
    folder_name_of,
)
from pacha.synchronisation.exchange_sources import (
    ORGANISATION_FOLDERS,
    ExchangeServices,
    FolderList,
    KeptFolders,
)
from pacha.synchronisation.exchange_store import OTHER_FOLDER, ExchangeStore, ReceivedFile
from pacha.synchronisation.exchange_store import FileState as ReceivedState
from pacha.synchronisation.ports import TimeSourceError
from pacha.synchronisation.records import (
    COORDINATOR_DAY,
    MISPLACED_COPY_REMOVAL,
    PERSON,
    PERSON_FILE_ERASURE,
    STATION,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.annotation import KEY
from tests.support.blanked_records import FIELD, RefusesSome, StationWorld, quoted
from tests.support.core_founding import found_on_network_drive, world_services
from tests.support.exchange_world import Computer, World, world_in
from tests.support.membership import person_of, put
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import FakeFieldReaders, InMemoryKeyring

if TYPE_CHECKING:
    from pydantic import JsonValue

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-exchange"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Camera Group"
_PLACE: Final = "Shared drive"
_ROOT: Final = f"{_PLACE}/{folder_name_of(_NAME)}"
"""Where the founding writes the organisation's folder. The exchange takes each folder by its name
and here reaches it from the store's root, since ``running_parts`` alone joins the kept path."""
_SHARED: Final = SharedFolder(folder=SHARED_FOLDER, shared_by="the founder")


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the composed exchange needs rclone on the PATH (D-263)"
    config = tmp_path_factory.mktemp("rclone-core") / "rclone.conf"
    with RcloneDaemon(Path(rclone), config) as running:
        yield running


def _found(client: TestClient, data: Path) -> str:
    found_on_network_drive(client, _HEADERS, _NAME, _PLACE)
    return _one("synchronisation", data, "SELECT id FROM person")


def _rows(module: str, folder: Path, query: str) -> list[tuple[str, ...]]:
    path = own_file_path(folder, Module(module)) if module != "outbox" else folder / OUTBOX_FILE
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
        return [tuple(str(value) for value in row) for row in connection.execute(query)]


def _one(module: str, folder: Path, query: str) -> str:
    rows = _rows(module, folder, query)
    return rows[0][0] if rows else ""


def _synchronise(client: TestClient, member: str) -> None:
    body = {"member": member, "trigger": "Request", "scope": "RecordsOnly"}
    response = client.post("/synchronisation/synchronise", json=body, headers=_HEADERS)
    assert response.status_code == 204, response.text


@dataclass(frozen=True)
class _Founded:
    """A composed core whose founder has founded, beside a world of other computers."""

    client: TestClient
    data: Path
    world: World
    founder: str
    remote: Path
    opened: list[Core] = field(default_factory=list)

    def synchronise(self) -> None:
        """Run one exchange of the founder's computer through the local API."""
        _synchronise(self.client, self.founder)

    def other(self, name: str) -> Computer:
        """Add a computer of the founder's organisation to the world."""
        plan = FolderList((_SHARED,))
        organisation = _organisation(self.data)
        return self.world.computer(
            name, plan=plan, organisation=organisation, author=person_of(name)
        )

    def sign_up(self, computer: Computer) -> Record:
        """Put the person of another computer in its outbox, as her sign-up writes it.

        The core runs the arrival check of acts, and a sign-up is an act about its author alone,
        which counts before she holds any role (UC-44, D-370).
        """
        body: dict[str, JsonValue] = {
            "person": str(computer.author),
            "organisation": str(_organisation(self.data)),
            "display_name": computer.name,
        }
        return put(computer, PERSON, body)


@dataclass(frozen=True)
class _KeptRoot:
    """The organisation's folder that the founding keeps, as the running core reads it."""

    root: str

    def keep(self, root: str, storage: StorageKind, founder_key: bytes | None = None) -> None:
        """Keep nothing, since the test names the folder."""
        # The founding keeps its folder in Synchronisation's file too.
        del root, storage, founder_key

    def forget(self) -> None:
        """Forget nothing, since the test names the folder."""

    def last(self) -> str:
        """Give the folder."""
        return self.root


@contextmanager
def _founded(
    control: RcloneControl,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    uploads: bool = False,
    kept_folder: bool = False,
) -> Iterator[_Founded]:
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    remote = tmp_path / "store"
    remote.mkdir()
    data = tmp_path / "pacha"
    feed = ChangeFeed()
    with world_in(tmp_path / "other", RcloneStore(control, str(remote))) as world:
        services, ports = _core_parts(
            world, control, remote, uploads=uploads, kept_folder=kept_folder
        )
        opened: list[Core] = []

        def open_core() -> Core:
            opened.append(Core.open(data, ports, feed, services))
            return opened[-1]

        with (
            CoreThread(open_core) as core,
            TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
        ):
            yield _Founded(client, data, world, _found(client, data), remote, opened)


def _core_parts(
    world: World, control: RcloneControl, remote: Path, *, uploads: bool, kept_folder: bool
) -> tuple[ExchangeServices, KernelPorts]:
    """Give the core the parts of its exchanges and the kernel's ports that a test asks for."""
    services = world_services(world, world.cloud, _SHARED)
    rule: FolderRule = OneFolder(_SHARED)
    if uploads:
        services = _with_uploads(services, control, remote)
    if kept_folder:
        services, rule = _with_kept_folder(services)
    return services, KernelPorts(None, None, rule, world.clock, KEY)


def _with_uploads(
    services: ExchangeServices, control: RcloneControl, remote: Path
) -> ExchangeServices:
    """Give the exchange the store's hashes and the kept folder, as the running core does."""
    # The running core checks each medium with its store's hashes and sends it into the kept
    # organisation's folder (D-584, D-227).
    hashes = RcloneHashes(control, str(remote))
    return dataclasses.replace(services, hashes=hashes, kept=_KeptRoot(_ROOT))


def _with_kept_folder(services: ExchangeServices) -> tuple[ExchangeServices, FolderRule]:
    """Give the exchange the kept shared folder and the folder rule of the running core."""
    # The running core exchanges every folder that the person's roles open (``RoleFolders``). The
    # records of these tests lie in the shared folder alone, so ``KeptFolders`` serves here. The
    # rule still files a record that only coordinators read into their folder (D-354, D-970).
    kept = _KeptRoot(_ROOT)
    return dataclasses.replace(services, folders=KeptFolders(kept), kept=kept), KeptFolderRule(
        kept, FakeFieldReaders()
    )


def test_the_core_sends_the_founding_and_hands_on_what_another_computer_sent(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        data, world = founded.data, founded.world
        assert _one("outbox", data, "SELECT COUNT(*) FROM outbox_records") != "0"

        founded.synchronise()
        sent = sorted(founded.remote.rglob("*.jsonl"))
        other = founded.other("other")
        record = founded.sign_up(other)
        world.advance()
        other.synchronise()
        world.advance()
        founded.synchronise()

    assert len(sent) == 1
    assert _one("outbox", data, "SELECT COUNT(*) FROM outbox_records") == "0"
    verdicts = _verdicts(data)
    assert verdicts[str(record.identifier)] == "counts"
    # The founder's own file counts on her computer, and so does the founding it carries.
    founding = "SELECT verdict FROM record WHERE type = 'FoundingRecord'"
    assert _rows("synchronisation", data, founding) == [("counts",)]
    states = _rows("synchronisation", data, "SELECT state FROM received_file")
    assert sorted(states) == [("accepted",), ("accepted",)]
    for module in Module:
        checkpoint = _one(module.value, data, "SELECT record FROM subscriber_checkpoint")
        assert checkpoint == str(record.identifier), module


def test_the_core_tells_the_coordinators_of_an_act_that_arrived_after_its_authors_access_ended(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        world, coordinator = founded.world, PersonId(UUID(founded.founder))
        # No module names the coordinators to the shell of the running core until task
        # D-AUDIENCE (#435), so the test names the founder in its place.
        monkeypatch.setattr(NobodyKnown, "coordinators", lambda _self, _as_of: {coordinator})
        founded.synchronise()
        bruno = founded.other("bruno")
        founded.sign_up(bruno)
        _exchange_in_turn(founded, bruno)
        body = {"coordinator": founded.founder, "person": str(bruno.author)}
        ended = founded.client.post("/synchronisation/delete_person", json=body, headers=_HEADERS)
        assert ended.status_code == 204, ended.text
        world.advance()
        founded.synchronise()
        late = founded.sign_up(bruno)
        _exchange_in_turn(founded, bruno)

        kept = "SELECT person, record, text FROM notice WHERE kind = 'RecordsKeptNotCounted'"
        ((person, record, text),) = _rows("desktop_shell", founded.data, kept)

    # The core hands the shell the view of the refused acts, which names the late act (D-1057).
    assert (person, record) == (founded.founder, str(late.identifier))
    assert json.loads(text)["acts"] == 1


def _exchange_in_turn(founded: _Founded, other: Computer) -> None:
    founded.world.advance()
    other.synchronise()
    founded.world.advance()
    founded.synchronise()


def test_the_founding_stays_when_a_record_lands_before_the_checkpoint(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        world = founded.world
        organisation = _organisation(founded.data)
        founded.synchronise()
        late, third = founded.other("late"), founded.other("third")
        # The late file goes up while no notary answers, and its stamps of 9:40 come in the
        # file of 9:55 (D-597).
        world.silence_notaries()
        pending = founded.sign_up(late)
        world.advance()
        late.synchronise()
        world.silence_notaries(silent=False)
        world.advance()
        late.synchronise()
        founded.sign_up(third)
        world.advance()
        third.synchronise()
        world.advance()
        founded.synchronise()  # The checkpoint passes 9:45, the arrival of the third file.
        world.advance()
        late.synchronise()

        world.advance()
        founded.synchronise()  # The late file counts from 9:40, so every subscriber replays.
        world.advance()
        founded.synchronise()

    data = founded.data
    verdicts = _verdicts(data)
    assert verdicts[str(pending.identifier)] == "counts"
    assert _rows("synchronisation", data, "SELECT id FROM organisation") == [(str(organisation),)]


def _post(client: TestClient, operation: str, body: "Mapping[str, JsonValue]") -> None:
    response = client.post(f"/synchronisation/{operation}", json=body, headers=_HEADERS)
    assert response.status_code == 204, response.text


def _sent_types(remote: Path) -> set[str]:
    lines = (line for path in remote.rglob("*.jsonl") for line in path.read_text().splitlines())
    return {str(json.loads(line).get("type")) for line in lines}


def test_a_coordinators_revocation_of_the_computer_she_uses_reaches_the_cloud_store(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        founded.synchronise()
        _post(founded.client, "make_computer_key", {"member": founded.founder})
        newest = "SELECT computer FROM computer_key ORDER BY rowid DESC LIMIT 1"
        computer = _one("synchronisation", founded.data, newest)
        body = {"coordinator": founded.founder, "person": founded.founder, "computer": computer}

        _post(founded.client, "revoke_computer_key", body)

        # A revocation is an urgent act, so its exchange runs on the core's thread after the
        # reply (D-372); this computer's key still signs that file (D-603).
        sent = _waits_for(lambda: "ComputerKeyRevocation" in _sent_types(founded.remote))
        waiting = "SELECT COUNT(*) FROM outbox_records"
        emptied = _waits_for(lambda: _one("outbox", founded.data, waiting) == "0")
    assert sent, "the revocation never reached the cloud store"
    assert emptied, "the revocation still waits in the outbox"


def _verdicts(data: Path) -> dict[str, str]:
    rows = _rows("synchronisation", data, "SELECT identifier, verdict FROM record")
    return {row[0]: row[1] for row in rows}


def _organisation(data: Path) -> OrganisationId:
    return OrganisationId(UUID(_one("synchronisation", data, "SELECT id FROM organisation")))


def _refuse_the_check() -> MarkedTime:
    # Every source of the time stays silent while the store still answers (D-371).
    message = "no source of the time answered"
    raise TimeSourceError(message)


def test_the_core_checks_the_time_when_it_opens_and_at_every_exchange(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        # The founding grants the founder the coordinator role, an urgent act, so its exchange
        # runs on the core's thread after the reply (D-372). The request waits behind it there.
        founded.synchronise()
        after_two_exchanges = founded.world.clock.checks
        founded.synchronise()

        # One check when the core opens, then one at each exchange (D-371).
        assert after_two_exchanges == 3
        assert founded.world.clock.checks == 4


def test_an_exchange_runs_when_its_time_check_is_refused(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        monkeypatch.setattr(founded.world.clock, "check", _refuse_the_check)

        founded.synchronise()

        sent = list(founded.remote.rglob("*.jsonl"))
    assert len(sent) == 1


def test_an_exchange_of_records_and_media_uploads_a_finished_card_through_the_core(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch, uploads=True) as founded:
        paths = _finished_card(founded.data, founded.founder)
        body = {"member": founded.founder, "trigger": "Request", "scope": "RecordsAndMedia"}

        response = founded.client.post("/synchronisation/synchronise", json=body, headers=_HEADERS)
        noted = "SELECT medium FROM uploaded_medium"
        up = _waits_for(lambda: len(_rows("synchronisation", founded.data, noted)) == len(paths))

    card_folder = founded.remote / SHARED_FOLDER / "media"
    sent = sorted(path.relative_to(card_folder).as_posix() for path in card_folder.rglob("*.JPG"))
    assert response.status_code == 204, response.text
    assert up, "the card's files never went up"
    assert sent == paths
    # Closing the core stopped its work apart before its files closed (UC-50 E2).
    assert founded.opened[0].apart.stopping


def _finished_card(data: Path, importer: str) -> list[str]:
    """Arrange a card that the founder imported and grouped, with its files in the local store."""
    files = ModuleFiles(data)
    card = files.arrange(Module.MEDIA, "card", {"label": "CAM03_R1"})[0]
    paths = [f"CAM03_R1/DCIM/0515{number:04}.JPG" for number in (1, 2)]
    for path in paths:
        content = f"invented photo at {path}".encode()
        local = data / MEDIA_STORE_FOLDER / path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(content)
        sequence = files.arrange(Module.MEDIA, "sequence", {})[0]
        row = {
            "fingerprint": hashlib.sha256(content).hexdigest(),
            "imported_by": importer,
            "file_state": FileState.AVAILABLE,
        }
        medium = files.arrange(Module.MEDIA, "media", row)[0]
        placed = {"id": medium, "card": card, "sequence": sequence, "store_path": path}
        files.arrange(Module.MEDIA, "card_medium", placed)
    # Media's records of the card's files would note the card through the bus (D-1056).
    note = "INSERT INTO changed_card (card, record) VALUES (?, ?)"
    own = own_file_path(data, Module.SYNCHRONISATION)
    with closing(sqlite3.connect(own)) as synchronisation:
        synchronisation.execute(note, (card, "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b0"))
        synchronisation.commit()
    return paths


def _waits_for(condition: Callable[[], bool], seconds: float = 60) -> bool:
    """Wait until a condition holds, looking again every 50 ms, or give False at the deadline."""
    deadline = time.monotonic() + seconds
    pause = threading.Event()
    while not condition():
        if time.monotonic() > deadline:
            return False
        pause.wait(0.05)
    return True


def _copy_into_shared(founded: _Founded) -> tuple["dict[str, JsonValue]", Path]:
    """Let another computer write a file of the coordinators' folder, then copy it on the disk.

    Returns:
        The file that the copy's first line names, as the local API reads it, and the copy.
    """
    coordinators_folder = ORGANISATION_FOLDERS[FolderKind.COORDINATORS_FOLDER]
    olga = founded.world.computer(
        "olga",
        plan=FolderList((coordinators_folder,)),
        organisation=_organisation(founded.data),
        author=person_of("olga"),
    )
    olga.append(1)
    olga.synchronise()
    coordinators = founded.remote / COORDINATORS_FOLDER
    (original,) = coordinators.rglob("*.jsonl")
    copy = founded.remote / SHARED_FOLDER / original.relative_to(coordinators)
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(original, copy)
    founded.world.advance()
    return {"computer_key": olga.key, "folder": COORDINATORS_FOLDER, "number": 1}, copy


def _waiting_removals(founded: _Founded) -> list[str]:
    """List the folder of each removal record that waits in the founder's outbox."""
    rows = _rows("outbox", founded.data, "SELECT folder, line FROM outbox_records")
    return [folder for folder, line in rows if MISPLACED_COPY_REMOVAL in line]


def test_a_coordinators_core_removes_a_copy_of_the_coordinators_folder_from_the_shared_folder(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch, kept_folder=True) as founded:
        founded.synchronise()
        _, copy = _copy_into_shared(founded)

        founded.synchronise()

        waiting = _waiting_removals(founded)
        shared = _sent_types(founded.remote / SHARED_FOLDER)
    # The founder coordinates, so her core removes the copy. Its record waits for the folder that
    # only coordinators read, which the core does not exchange yet (UC-10 E22.1, D-970).
    assert not copy.exists()
    assert waiting == [COORDINATORS_FOLDER]
    assert MISPLACED_COPY_REMOVAL not in shared


def _list_a_silence(founded: _Founded) -> None:
    """List, for the founder, the notice of an earlier silence of the coordinators' computers."""
    with closing(sqlite3.connect(own_file_path(founded.data, Module.DESKTOP_SHELL))) as shell:
        shell.execute(
            "INSERT INTO notice (id, notice, person, read, kind, raised_at)"
            " VALUES ('earlier', 'earlier', ?, 0, ?, '2030-01-04T09:30:00+00:00')",
            (founded.founder, NoticeKind.NO_COORDINATOR_SYNCHRONISED.value),
        )
        shell.commit()


def test_a_coordinators_core_signs_its_day_and_ends_the_notice_of_a_silence(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch, kept_folder=True) as founded:
        founded.synchronise()
        on_the_first_day = _sent_types(founded.remote)
        _list_a_silence(founded)
        founded.world.advance(24 * 60)

        founded.synchronise()

        sent = _sent_types(founded.remote / SHARED_FOLDER)
        notices = _rows("desktop_shell", founded.data, "SELECT kind FROM notice")
    assert COORDINATOR_DAY not in on_the_first_day
    assert COORDINATOR_DAY in sent
    assert (NoticeKind.NO_COORDINATOR_SYNCHRONISED.value,) not in notices


def test_a_coordinators_core_removes_an_erased_person_file_from_both_folders(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _every_act_counts(monkeypatch)
    with _founded(control, tmp_path, monkeypatch, kept_folder=True) as founded:
        founded.synchronise()
        other, erased = founded.other("other"), person_of("nadia")
        files = [
            founded.remote / folder / PEOPLE_FOLDER / f"{erased}.json"
            for folder in (SHARED_FOLDER, COORDINATORS_FOLDER)
        ]
        another = files[0].with_name(f"{founded.founder}.json")
        for file in (*files, another):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("{}")
        for folder in (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER):
            put(other, PERSON_FILE_ERASURE, {"person": str(erased), "folder": folder.value})

        _send(founded, other)

        left = [file for file in files if file.exists()]
        kept = another.exists()
    assert not left
    assert kept


def test_the_command_of_the_core_removes_a_copy_that_an_exchange_could_not_remove(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch, kept_folder=True) as founded:
        founded.synchronise()
        misplaced, copy = _copy_into_shared(founded)
        # An exchange that finds the copy removes it at once, so only a copy whose deletion the
        # store refused keeps the row that the arrival check noted (UC-10 E22).
        found = ReceivedFile(
            path=copy.relative_to(founded.remote).as_posix(),
            key=ComputerKeyId(str(misplaced["computer_key"])),
            folder=str(misplaced["folder"]),
            number=1,
            fingerprint=None,
            state=ReceivedState.REJECTED,
            reason=OTHER_FOLDER,
            arrived_at=None,
            seen_at=founded.world.clock.now(),
            content=None,
        )
        with open_own_file(founded.data) as own:
            ExchangeStore(own).note_file(found)
        body: dict[str, JsonValue] = {
            "coordinator": founded.founder,
            "misplaced_copy": misplaced,
            "found_in": FolderKind.SHARED_FOLDER.value,
        }

        _post(founded.client, "remove_misplaced_copy", body)

        waiting = _waiting_removals(founded)
    assert not copy.exists()
    assert waiting == [str(misplaced["folder"])]


# The records whose text an act takes ----------------------------------------------------------

_TEXT: Final = "the owner's phone is 555 0101"


def _in_store(founded: _Founded, text: str) -> int:
    """Count the record files of the store that hold a text."""
    return sum(quoted(text) in path.read_bytes() for path in founded.remote.rglob("*.jsonl"))


def _in_core(data: Path, text: str) -> int:
    """Count the arrived records that hold a text in the file of the core's exchange."""
    return sum(
        text in body for (body,) in _rows("synchronisation", data, "SELECT body FROM record")
    )


def _send(founded: _Founded, *computers: Computer) -> None:
    """Run one exchange of each computer, and then one of the core."""
    for computer in computers:
        founded.world.advance()
        computer.synchronise()
    founded.world.advance()
    founded.synchronise()


def _every_act_counts(monkeypatch: pytest.MonkeyPatch) -> set[RecordId]:
    """Let every act count but those that the test adds to the set given back."""
    # The roles have tests of their own; these tests ask what the core does with acts that count.
    check = RefusesSome()
    monkeypatch.setattr(MembershipCheck, "judge", lambda _, *acts: check.judge(*acts))
    return check.refused


def test_the_core_takes_the_text_of_an_erased_message_out_of_its_rows_and_the_store(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _every_act_counts(monkeypatch)
    with _founded(control, tmp_path, monkeypatch) as founded:
        founded.synchronise()
        other = founded.other("other")
        message = put(other, "Message", {"text": _TEXT})
        _send(founded, other)
        before = (_in_store(founded, _TEXT), _in_core(founded.data, _TEXT))
        put(other, "MessageErasure", {"message": str(message.identifier)})
        _send(founded, other)

        assert before == (1, 1)
        assert (_in_store(founded, _TEXT), _in_core(founded.data, _TEXT)) == (0, 0)


def test_the_core_holds_a_file_that_was_blanked_before_it_arrived_until_the_act_arrives(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _every_act_counts(monkeypatch)
    with _founded(control, tmp_path, monkeypatch) as founded:
        founded.synchronise()
        other = founded.other("other")
        message = put(other, "Message", {"text": _TEXT})
        founded.world.advance()
        other.synchronise()
        (path,) = [each for each in founded.remote.rglob("*.jsonl") if _TEXT in each.read_text()]
        path.write_bytes(blank_records(path.read_bytes(), lambda record: record.type == "Message"))
        states = "SELECT state FROM received_file ORDER BY state"
        _send(founded)
        before = _rows("synchronisation", founded.data, states)
        put(other, "MessageErasure", {"message": str(message.identifier)})
        _send(founded, other)

        assert before == [("accepted",), ("waiting for act",)]
        assert ("waiting for act",) not in _rows("synchronisation", founded.data, states)
        assert _verdicts(founded.data)[str(message.identifier)] == "counts"


def test_the_core_takes_the_fine_position_of_a_station_that_became_protected_out_of_the_store(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _every_act_counts(monkeypatch)
    with _founded(control, tmp_path, monkeypatch) as founded:
        founded.synchronise()
        other = founded.other("other")
        with StationWorld.open(founded.world) as stations:
            fine, station = stations.fine_position(), stations.station
            other.outbox.append(*(each for each in stations.placed() if each.type == STATION))
        _send(founded, other)
        before = _in_store(founded, fine)
        monkeypatch.setattr(StationView, "protected", lambda _: frozenset({station}))
        _send(founded)
        _send(founded)

        assert (before, _in_store(founded, fine)) == (1, 0)


def test_the_core_takes_the_answer_of_a_restricted_field_out_of_the_shared_folder(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refused = _every_act_counts(monkeypatch)
    with _founded(control, tmp_path, monkeypatch, kept_folder=True) as founded:
        founded.synchronise()
        other = founded.other("other")
        answer = put(other, "Answer", {"field": str(FIELD), "value": _TEXT})
        # An answer that counts would first wait for its copy in the coordinators' folder.
        refused.add(answer.identifier)
        _send(founded, other)
        before = _in_store(founded, _TEXT)
        monkeypatch.setattr(FieldView, "readers_of", lambda *_: FieldReaders.COORDINATORS_ONLY)
        put(
            other,
            "Answer",
            {"field": str(FIELD), "answer": str(answer.identifier), "blanked": True},
            author=PersonId(uuid.UUID(founded.founder)),
            superseded_record=answer.identifier,
        )
        _send(founded, other)
        _send(founded)

        assert (before, _in_store(founded, _TEXT)) == (1, 0)
