"""The core that ``serve`` composes founds on a network drive, synchronises and keeps its session.

``serve`` starts rclone, the store, the clock and the folder rule of a release, with the outside
services that the test gives: a drive that PACHA_NETWORK_DRIVES names, two notaries that OpenSSL
runs on the loopback address and a time source that states the time (D-1119). The founder founds
through the local API, and the drive then holds the organisation's folders and the founding's
record file. After a restart over the same data folder, the core reaches the same folder without
a new sign-in (D-361). A core whose rclone does not start still answers, and its founding answers
503. No log line and no reply holds rclone's configuration or the drive's login (QA-0). Media
backs up an imported card to a folder of the test through the same rclone, and a backup while no
drive holds the organisation's folder answers 503 (UC-15 main.4, D-591). A second core, with a data
folder and a secure store of its own, joins the organisation that the first one founded and keeps
its folder after a restart (UC-44 main.2 to main.4, D-361). It also joins through a path of its
own to the drive, and both computers then accept each other's files (UC-10 E22). The core reminds
its person of a clock that is off when it opens and at each exchange (UC-10 E19.2). A coordinator
who joined by a code hands the client's secret on in the next code, and a code without the secret
meets the name of the storage's refusal (UC-36 Create, UC-44 E11). An exchange
that finds the drive gone makes the core refuse the acts that need the store, and a computer
without its key still makes a new one (CE-4, UC-10 E12).
"""

# pylint: disable=too-many-lines  # Every test starts its cores through the fixtures and helpers here.

import datetime as dt
import hashlib
import json
import logging
import os
import shutil
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
import requests
from cryptography.hazmat.primitives.serialization import Encoding

from pacha.local_api.__main__ import RCLONE_CONFIG, STARTS
from pacha.local_api.outside import OutsideServices
from pacha.shared_kernel.dtos import Period, PersonChanges, SurveyData
from pacha.shared_kernel.enumerations import (
    BackupPlaceKind,
    Role,
    SamplingDesign,
    StorageKind,
    VisitAction,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import CameraId, SurveyId, VisitId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.synchronisation.adapters.clock import TimeSources
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
    store_path,
)
from pacha.synchronisation.adapters.notaries import ListedNotary, RootSource
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.store_changes import RcloneCalls
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    folder_name_of,
    read_join_code,
)
from tests.support.core_lock import core_files_unlocked
from tests.support.failing_rclone import failing_rclone
from tests.support.field_register import camera_details, new_deployment, new_visit
from tests.support.lone_folder import LONE_FOLDER, drives_with_a_lone_folder
from tests.support.media_world import jpeg, plain_confirmation
from tests.support.network_drive import FOUNDER_ACCESS, PASSWORD
from tests.support.outside import ServedCore, served_core
from tests.support.people import grant_of, no_changes
from tests.support.plain_copies import contents_in_the_clear
from tests.support.storage_server import google_on_this_computer
from tests.support.synchronisation import (
    FakeServerTime,
    InMemoryKeyring,
    LocalNotary,
    PresentServerTime,
    local_notary,
)
from tests.support.web_sign_in import ACCOUNTS, WEB_CLIENT, alone_at_rclone_page

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-running-core"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_WAIT: Final = 120
_NAME: Final = "Invented Cloud Forest Group"
_FOUNDER: Final = FOUNDER_ACCESS
_DETAILS: Final = {
    "organisation_name": _NAME,
    "full_name": "Marta Invented",
    "display_name": "Marta Q.",
    "contact": "marta@example.org",
}
_SURVEY_NAME: Final = "Invented river survey"
_SURVEY: Final = {
    "name": _SURVEY_NAME,
    "period": {"start": "2030-01-01", "end": "2030-12-31"},
    "design": "systematicRandom",
    "contributors": [],
}
# A sign-in to a web storage writes a remote with its token into rclone's file. The token is
# invented, and no log line or reply may hold it (D-568, QA-0).
_TOKEN: Final = "invented-access-token-7f3a9c2e51"  # noqa: S105  # An invented token for a test.
_RCLONE_REMOTE: Final = f'[pacha-invented]\ntype = drive\ntoken = {{"access_token":"{_TOKEN}"}}\n'


@dataclass(frozen=True)
class _World:
    """A data folder, a drive with one place, and the services that the core reaches."""

    data: Path
    drive: Path
    place: str
    outside: OutsideServices
    secure_store: InMemoryKeyring

    @property
    def organisation_folder(self) -> Path:
        """The folder «PACHA · name» that a founding makes in the place."""
        return Path(self.place) / folder_name_of(_NAME)


@pytest.fixture
def closed_folders() -> Iterator[None]:
    """Make every new folder closed to everyone else on the drive, whatever the process's umask."""
    # Once the founder's grant has arrived, the access check clears a drive folder's permission
    # for everyone else and records it (UC-10 E10, D-812). The umask decides that permission for
    # the founding's folders, so the test sets it and restores it, and shares no state (D-1119).
    previous = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(previous)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the running core's tests need rclone on the PATH (D-263)"
    # The node's keyring refuses every key, so the core keeps its keys in one store of the
    # test's own, which both starts of the restart test share (C12 of D-1066).
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    drive = tmp_path / "office drive"
    (drive / "Proyectos").mkdir(parents=True)
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(drive))
    data = tmp_path / "pacha"
    data.mkdir()
    (data / RCLONE_CONFIG).write_text(_RCLONE_REMOTE, encoding="utf-8")
    with core_files_unlocked(data, secure_store), ExitStack() as notaries:
        listed = tuple(
            _listed(name, notaries.enter_context(local_notary(tmp_path / name)))
            for name in ("Invented notary A", "Invented notary B")
        )
        outside = OutsideServices(
            rclone=Path(rclone),
            notaries=listed,
            time=TimeSources((FakeServerTime(dt.datetime.now(dt.UTC)),)),
            drives=SystemNetworkDrives(),
        )
        yield _World(data, drive, (drive / "Proyectos").as_posix(), outside, secure_store)


def _listed(name: str, notary: LocalNotary) -> ListedNotary:
    return ListedNotary(
        name=name,
        address=notary.address,
        root=notary.root,
        root_sha256=hashlib.sha256(notary.root.public_bytes(Encoding.DER)).hexdigest(),
        source=RootSource.NOTARY_SITE,
    )


class _Calls:
    """Posts to the served core and keeps every reply's text for the scan of QA-0."""

    def __init__(self, core: ServedCore, replies: list[str]) -> None:
        self._core = core
        self._replies = replies

    def post(self, address: str, body: Mapping[str, object]) -> requests.Response:
        response = requests.post(
            f"{self._core.origin}{address}", json=body, headers=_HEADERS, timeout=_WAIT
        )
        self._replies.append(response.text)
        return response

    def act(self, address: str, body: Mapping[str, object]) -> object:
        response = self.post(address, body)
        assert response.status_code in {200, 204}, (address, response.status_code, response.text)
        return response.json() if response.status_code == 200 else None


def _found(calls: _Calls, place: str) -> None:
    calls.act("/synchronisation/list_storage_places", {"access": _FOUNDER})
    check = {"founder": _FOUNDER, "place": place, "organisation_name": _NAME}
    calls.act("/synchronisation/get_folder_check", check)
    body = {"founder": _FOUNDER, "place": place, "details": _DETAILS}
    calls.act("/synchronisation/found_organisation", body)
    calls.act("/synchronisation/get_founding_summary", check)


def _synchronise(calls: _Calls, member: str) -> None:
    sync = {"member": member, "trigger": "Request", "scope": "RecordsOnly"}
    calls.act("/synchronisation/synchronise", sync)


def _rows(data: Path, module: Module, query: str) -> list[tuple[object, ...]]:
    path = own_file_path(data, module)
    with closing(open_file(path, read_only=True)) as connection:
        return connection.execute(query).fetchall()


def _founder(data: Path) -> str:
    ((founder,),) = _rows(data, Module.SYNCHRONISATION, "SELECT id FROM person")
    return str(founder)


def _record_lines(folder: Path) -> list[str]:
    files = sorted(folder.rglob("*.jsonl"))
    return [line for path in files for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.usefixtures("closed_folders")
def test_the_served_core_founds_on_a_network_drive_and_sends_the_founding(
    world: _World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    replies: list[str] = []

    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        _found(calls, world.place)
        founder = _founder(world.data)
        # The founding made this computer's key while the core ran, so the next act of another
        # module names it (D-580).
        calls.act("/field_register/create_survey", {"coordinator": founder, "survey": _SURVEY})
        _synchronise(calls, founder)

    shared = world.organisation_folder / SHARED_FOLDER
    ((key,),) = _rows(
        world.data, Module.SYNCHRONISATION, "SELECT computer_key FROM founding_record"
    )
    lines = _record_lines(shared)
    assert (world.organisation_folder / COORDINATORS_FOLDER).is_dir()
    assert any('"FoundingRecord"' in line for line in lines)
    survey_lines = [line for line in lines if _SURVEY_NAME in line]
    assert len(survey_lines) == 1
    assert str(key) in survey_lines[0]
    # The founding's records left the outbox once their file reached the drive (UC-10 main.2).
    # The access check writes a record only when it runs after the founder's grant has arrived
    # and finds a folder open to everyone else; the new folders open to no one else (D-812).
    assert _outbox(world.data) == []
    # Neither rclone's file of sign-ins nor PACHA's own login of the drive reaches a log line or
    # a reply (QA-0, TC-9).
    seen = caplog.text + "".join(replies)
    assert _TOKEN not in seen
    assert _RCLONE_REMOTE.splitlines()[0] not in seen
    assert PASSWORD not in seen


@pytest.mark.usefixtures("closed_folders")
def test_an_exchange_that_finds_the_drive_gone_refuses_acts_until_one_finds_it_again(
    world: _World,
) -> None:
    unplugged = world.drive.with_name("unplugged drive")
    surveys = "SELECT id FROM survey"
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, [])
        _found(calls, world.place)
        founder = _founder(world.data)
        survey = {"coordinator": founder, "survey": _SURVEY}
        # The drive goes away under the running core, as when the office's server stops (CE-4).
        world.drive.rename(unplugged)
        _synchronise(calls, founder)
        refused = calls.post("/field_register/create_survey", survey)
        written = _rows(world.data, Module.FIELD_REGISTER, surveys)
        unplugged.rename(world.drive)
        _synchronise(calls, founder)
        admitted = calls.post("/field_register/create_survey", survey)

    assert (refused.status_code, refused.json()) == (503, {"exception": "CloudStoreUnavailable"})
    assert written == []
    assert admitted.status_code == 204
    assert len(_rows(world.data, Module.FIELD_REGISTER, surveys)) == 1


@pytest.mark.usefixtures("closed_folders")
def test_a_computer_without_its_key_makes_a_new_one_after_an_exchange_met_a_silent_store(
    world: _World, monkeypatch: pytest.MonkeyPatch
) -> None:
    unplugged = world.drive.with_name("unplugged drive")
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, [])
        _found(calls, world.place)
        founder = _founder(world.data)
        world.drive.rename(unplugged)
        _synchronise(calls, founder)
    unplugged.rename(world.drive)
    # The secure store lost the computer's key and kept the key of the data folder, so no exchange
    # runs there and none can end the silence (UC-10 E12).
    store = InMemoryKeyring()
    store.passwords.update(
        {
            place: secret
            for place, secret in world.secure_store.passwords.items()
            if "data-folder-key:" in place[1]
        }
    )
    monkeypatch.setattr(keyring, "get_keyring", lambda: store)

    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, [])
        made = calls.post("/synchronisation/make_computer_key", {"member": founder})
        # The new key has met no silence, so the next act needs no exchange first.
        survey = {"coordinator": founder, "survey": _SURVEY}
        created = calls.post("/field_register/create_survey", survey)

    assert (made.status_code, created.status_code) == (204, 204)


@pytest.mark.usefixtures("closed_folders")
def test_a_restarted_core_reaches_the_same_folder_without_a_new_sign_in(world: _World) -> None:
    replies: list[str] = []
    with served_core(_LAUNCH, world.data, world.outside) as core:
        _found(_Calls(core, replies), world.place)
    founder = _founder(world.data)
    ((key,),) = _rows(
        world.data, Module.SYNCHRONISATION, "SELECT computer_key FROM founding_record"
    )
    person = {
        "full_name": "Lia Invented",
        "contact": "lia@example.org",
        "roles": ["annotator"],
        "specialty": [],
    }

    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        calls.act("/synchronisation/create_person", {"coordinator": founder, "person": person})
        # A Field register act names this computer's key, which the founding made before the
        # restart, so the key comes from the secure store (D-580).
        calls.act("/field_register/create_survey", {"coordinator": founder, "survey": _SURVEY})
        _synchronise(calls, founder)

    shared = world.organisation_folder / SHARED_FOLDER
    people = {path.stem for path in (shared / "people").glob("*.json")}
    assert len(people) == 2
    assert founder in people
    assert len(list((world.organisation_folder / COORDINATORS_FOLDER / "people").glob("*"))) == 2
    survey_lines = [line for line in _record_lines(shared) if _SURVEY_NAME in line]
    assert len(survey_lines) == 1
    assert str(key) in survey_lines[0]
    # The folder rule keeps the survey's record for coordinators out of the shared folder, and a
    # coordinator's computer sends it to the coordinators' folder (D-354). The later checks may
    # run after the founder's grant has arrived, but the new folders open to no one else, so the
    # access check adds no record (UC-10 E10, D-812).
    for_coordinators = _record_lines(world.organisation_folder / COORDINATORS_FOLDER)
    assert any('"SurveyForCoordinators"' in line for line in for_coordinators)
    assert not any('"SurveyForCoordinators"' in line for line in _record_lines(shared))
    assert _outbox(world.data) == []


def test_before_a_founding_a_founding_outside_every_drive_answers_503_and_records_nothing(
    world: _World, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "not a drive" / "Proyectos"
    elsewhere.mkdir(parents=True)
    body = {"founder": _FOUNDER, "place": elsewhere.as_posix(), "details": _DETAILS}

    with served_core(_LAUNCH, world.data, world.outside) as core:
        refused = _Calls(core, []).post("/synchronisation/found_organisation", body)

    assert refused.status_code == 503
    assert refused.json() == {"exception": "CloudStoreUnavailable"}
    assert not list(elsewhere.iterdir())
    assert _rows(world.data, Module.SYNCHRONISATION, "SELECT id FROM organisation") == []
    assert _outbox(world.data) == []


# The time source states a time this far ahead of the computer's own clock.
_AHEAD: Final = dt.timedelta(minutes=10)


def _clock_reminders(data: Path) -> list[tuple[object, ...]]:
    return _rows(
        data, Module.DESKTOP_SHELL, "SELECT person, text FROM notice WHERE kind = 'ClockOff'"
    )


@pytest.mark.usefixtures("closed_folders")
def test_the_core_reminds_its_person_once_in_each_episode_of_a_clock_that_is_off(
    world: _World,
) -> None:
    source = FakeServerTime(dt.datetime.now(dt.UTC))
    outside = replace(world.outside, time=TimeSources((source,)))
    with served_core(_LAUNCH, world.data, outside) as core:
        _found(_Calls(core, []), world.place)
    founder = _founder(world.data)
    while_right = _clock_reminders(world.data)

    source.stated = dt.datetime.now(dt.UTC) + _AHEAD
    with served_core(_LAUNCH, world.data, outside) as core:
        when_opened = _clock_reminders(world.data)
        source.stated = dt.datetime.now(dt.UTC)
        _synchronise(_Calls(core, []), founder)
        source.stated = dt.datetime.now(dt.UTC) + _AHEAD
        _synchronise(_Calls(core, []), founder)
        after_an_exchange = _clock_reminders(world.data)
    with served_core(_LAUNCH, world.data, outside) as core:
        _synchronise(_Calls(core, []), founder)
    after_a_restart = _clock_reminders(world.data)

    # The reminder needs no exchange when PACHA opens on a clock that is off. A check that finds
    # the clock right ends the episode, and a restart does not (UC-10 E19.2, D-371).
    assert while_right == []
    ((person, seconds),) = when_opened
    assert person == founder
    # The computer's clock runs on while the source states one time, so the error may shrink.
    assert _AHEAD.total_seconds() - 60 <= int(str(seconds)) <= _AHEAD.total_seconds()
    assert len(after_an_exchange) == 2
    assert after_a_restart == after_an_exchange


@pytest.mark.usefixtures("closed_folders")
def test_the_reminder_of_the_start_stays_when_the_start_replays_the_records(world: _World) -> None:
    source = FakeServerTime(dt.datetime.now(dt.UTC))
    outside = replace(world.outside, time=TimeSources((source,)))
    with served_core(_LAUNCH, world.data, outside) as core:
        calls = _Calls(core, [])
        _found(calls, world.place)
        _synchronise(calls, _founder(world.data))
    # The last session stopped after it received a late record and before its shell handled it,
    # so the records up to the shell's checkpoint are one more than the shell handled.
    shell = own_file_path(world.data, Module.DESKTOP_SHELL)
    with closing(open_file(shell)) as connection:
        connection.execute("UPDATE subscriber_checkpoint SET arrived = arrived - 1")
        connection.commit()

    source.stated = dt.datetime.now(dt.UTC) + _AHEAD
    with served_core(_LAUNCH, world.data, outside):
        reminders = _clock_reminders(world.data)

    # The replay clears every notice, and no record carries the reminder (C52 of D-1079).
    assert len(reminders) == 1


def test_a_clock_that_is_off_reminds_nobody_on_a_computer_of_no_organisation(
    world: _World,
) -> None:
    source = FakeServerTime(dt.datetime.now(dt.UTC) + _AHEAD)

    with served_core(_LAUNCH, world.data, replace(world.outside, time=TimeSources((source,)))):
        off_since = _rows(world.data, Module.SYNCHRONISATION, "SELECT off_since FROM clock_error")
        notices = _rows(world.data, Module.DESKTOP_SHELL, "SELECT person, kind FROM notice")

    assert off_since != [(None,)]
    assert notices == []


@pytest.mark.parametrize("failure", ["removed", "blocked", "ends"])
def test_a_core_whose_rclone_does_not_start_answers_a_founding_with_503(
    world: _World, tmp_path: Path, caplog: pytest.LogCaptureFixture, failure: str
) -> None:
    caplog.set_level(logging.DEBUG)
    outside = replace(world.outside, rclone=failing_rclone(tmp_path, failure, _TOKEN))
    body = {"founder": _FOUNDER, "place": world.place, "details": _DETAILS}

    with served_core(_LAUNCH, world.data, outside) as core:
        refused = _Calls(core, []).post("/synchronisation/found_organisation", body)

    assert refused.status_code == 503
    assert refused.json() == {"exception": "CloudStoreUnavailable"}
    assert not list(Path(world.place).iterdir())
    assert _rows(world.data, Module.SYNCHRONISATION, "SELECT id FROM organisation") == []
    starts = [record for record in caplog.records if record.name == STARTS.name]
    assert [record.levelno for record in starts] == [logging.ERROR]
    assert starts[0].getMessage().startswith("rclone did not start")
    # The program's own log line holds a token, and no log line may repeat it (QA-0).
    assert _TOKEN not in caplog.text


def _outbox(data: Path) -> list[tuple[str, str]]:
    """List each waiting record's folder and type."""
    with closing(open_file(data / OUTBOX_FILE, read_only=True)) as connection:
        rows = connection.execute("SELECT folder, line FROM outbox_records").fetchall()
    return [(str(folder), json.loads(line)["type"]) for folder, line in rows]


# The camera stood from 30 days before the test until its retrieval 2 days before, and it took
# three photos 10 days before, 10 seconds apart, on its own clock in UTC-5 (new_deployment).
_TODAY: Final = dt.datetime.now(dt.UTC).replace(hour=15, minute=0, second=0, microsecond=0)
_CAMERA_TIMES: Final = tuple(
    _TODAY - dt.timedelta(days=10, hours=5) + dt.timedelta(seconds=10 * n) for n in range(3)
)
_BACKUP_WORDS: Final = "invented words that lock the backup"


def _register_id(world: _World, query: str) -> str:
    """Give the identifier that a query of the Field register's file finds in its one row."""
    ((identifier,),) = _rows(world.data, Module.FIELD_REGISTER, query)
    return str(identifier)


def _register_a_retrieval(calls: _Calls, world: _World, founder: str) -> VisitId:
    """Register a survey, a camera and its deployment, then its retrieval by hand (UC-13)."""
    survey = SurveyData(
        name=_SURVEY_NAME,
        period=Period(start=(_TODAY - dt.timedelta(days=365)).date(), end=_TODAY.date()),
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(),
    )
    asked = {"coordinator": founder}
    calls.act("/field_register/create_survey", {**asked, "survey": survey.model_dump(mode="json")})
    details = camera_details("CAM 207").model_dump(mode="json")
    calls.act("/field_register/create_camera", {**asked, "details": details})
    placed = new_deployment(
        CameraId(UUID(_register_id(world, "SELECT id FROM camera"))),
        frozenset({SurveyId(UUID(_register_id(world, "SELECT id FROM survey")))}),
        start=_TODAY - dt.timedelta(days=30),
    )
    deployment = {"new_deployment": placed.model_dump(mode="json")}
    calls.act("/field_register/create_deployment", {**asked, **deployment})
    retrieval = new_visit(VisitAction.RETRIEVAL, _TODAY - dt.timedelta(days=2))
    visit = {
        "deployment": _register_id(world, "SELECT id FROM deployment"),
        "visit": retrieval.model_dump(mode="json"),
    }
    calls.act("/field_register/add_visit_by_hand", {**asked, **visit})
    return VisitId(UUID(_register_id(world, "SELECT id FROM visit WHERE action = 'retrieval'")))


def _import_a_card(calls: _Calls, world: _World, founder: str) -> str:
    """Import the card of three photos that a retrieval took out, and give its id (UC-14)."""
    visit = _register_a_retrieval(calls, world, founder)
    card = world.data.parent / "cards" / "ST22_R1"
    (card / "DCIM").mkdir(parents=True)
    for number, taken in enumerate(_CAMERA_TIMES, start=1):
        (card / "DCIM" / f"IMG_{number:04}.JPG").write_bytes(jpeg(taken))
    confirmation = plain_confirmation(str(card), visit=visit).model_dump(mode="json")
    calls.act("/media/import_card", {"coordinator": founder, "confirmation": confirmation})
    ((card_id,),) = _rows(world.data, Module.MEDIA, "SELECT id FROM card")
    return str(card_id)


def _record_a_place(calls: _Calls, world: _World, founder: str, place: Path) -> str:
    """Set the coordinators' backup password and record a folder as a disk (UC-15 V8, V2)."""
    words = {"backup_password": _BACKUP_WORDS, "repeated_password": _BACKUP_WORDS}
    calls.act("/media/set_backup_password", {"coordinator": founder, **words})
    new_place = {
        "name": "Invented backup disk",
        "kind": BackupPlaceKind.DISK,
        "location": place.as_posix(),
        "keeper": founder,
    }
    calls.act("/media/create_backup_place", {"coordinator": founder, "new_place": new_place})
    ((place_id,),) = _rows(world.data, Module.MEDIA, "SELECT id FROM backup_place")
    return str(place_id)


def _backup_request(card: str, place: str) -> dict[str, object]:
    return {
        "deployments": [],
        "cards": [card],
        "every_card_not_backed_up": False,
        "backup_place": place,
        "verify_again": False,
        "only_what_the_place_lacks": False,
    }


def test_a_coordinator_backs_up_an_imported_card_to_a_folder_through_the_served_core(
    world: _World, tmp_path: Path
) -> None:
    backup = tmp_path / "invented backup disk"
    replies: list[str] = []

    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        _found(calls, world.place)
        founder = _founder(world.data)
        card = _import_a_card(calls, world, founder)
        place = _record_a_place(calls, world, founder, backup)
        request = {"coordinator": founder, "request": _backup_request(card, place)}
        calls.act("/media/back_up_media", request)

    media = _rows(world.data, Module.MEDIA, "SELECT id, fingerprint FROM media")
    copied = {
        str(medium): hashlib.sha256((backup / "media" / str(medium)).read_bytes()).hexdigest()
        for medium, _ in media
    }
    verified = _rows(
        world.data, Module.MEDIA, "SELECT media, counts_as_verified FROM verified_copy"
    )
    # The place holds each file of the card, which equals its fingerprint (UC-15 main.4, D-584),
    # and the run recorded a verified copy of each (UC-15 main.4).
    assert len(media) == len(_CAMERA_TIMES)
    assert copied == {str(medium): fingerprint for medium, fingerprint in media}
    assert sorted(verified) == sorted((medium, 1) for medium, _ in media)
    # The place's location stays on this computer, in its data folder (UC-15 V2.1).
    assert backup.as_posix() in (world.data / "backup_places.json").read_text(encoding="utf-8")


def test_a_backup_while_no_drive_holds_the_organisation_answers_503_and_records_nothing(
    world: _World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup = tmp_path / "invented backup disk"
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, [])
        _found(calls, world.place)
        founder = _founder(world.data)
        card = _import_a_card(calls, world, founder)
        place = _record_a_place(calls, world, founder, backup)
    waiting = _outbox(world.data)
    # The office's drive is gone, so no storage that this computer reaches holds the folder
    # «PACHA · name», as before a sign-in (D-812).
    elsewhere = tmp_path / "another drive"
    elsewhere.mkdir()
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(elsewhere))

    with served_core(_LAUNCH, world.data, world.outside) as core:
        request = {"coordinator": founder, "request": _backup_request(card, place)}
        refused = _Calls(core, []).post("/media/back_up_media", request)

    assert refused.status_code == 503
    assert refused.json() == {"exception": "CloudStoreUnavailable"}
    # Nothing reached the place, and Media wrote no record (D-591).
    assert not list(backup.rglob("*"))
    assert _rows(world.data, Module.MEDIA, "SELECT id FROM verified_copy") == []
    assert _rows(world.data, Module.MEDIA, "SELECT id FROM backup_run") == []
    assert _outbox(world.data) == waiting


_LIA: Final = {
    "full_name": "Lia Invented",
    "contact": "lia@example.org",
    "roles": ["coordinator"],
    "specialty": [],
}
# A founder's access to a web storage, whose organisation has a client and so a join code (D-772).
_WEB_FOUNDER: Final = {
    "storage": "GoogleDrive",
    "client": WEB_CLIENT.model_dump(mode="json"),
    "account": _DETAILS["contact"],
    "login": None,
}


@pytest.fixture
def lias(world: _World, tmp_path: Path) -> Iterator[_World]:
    """Give Lia's computer: a data folder of its own over the drive that the founder reaches.

    Her secure store holds no key of the founder's (D-580).
    """
    data = tmp_path / "Lia's pacha"
    hers = InMemoryKeyring()
    with core_files_unlocked(data, hers):
        yield replace(world, data=data, secure_store=hers)


@contextmanager
def _at_the_computer_of(world: _World, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Give the cores that start in the block the secure store of one computer."""
    with monkeypatch.context() as at_the_computer:
        at_the_computer.setattr(keyring, "get_keyring", lambda: world.secure_store)
        yield


def _sign_up_request(organisation: object) -> dict[str, object]:
    return {
        "organisation": organisation,
        "full_name": _LIA["full_name"],
        "display_name": "Lia I.",
        "language": "Spanish",
        "commitment_accepted": True,
        "credentials": None,
    }


def _this_key(world: _World) -> object:
    """Give the key that signs the record files which a computer sent."""
    ((key,),) = _rows(
        world.data, Module.SYNCHRONISATION, "SELECT DISTINCT computer_key FROM exchange_log"
    )
    return key


def _languages(data: Path) -> dict[str, object]:
    """Give the language of each person whom a computer holds, under her display name."""
    people = _rows(data, Module.SYNCHRONISATION, "SELECT display_name, language FROM person")
    languages = {str(name): language for name, language in people}
    assert len(languages) == len(people), "two rows show one display name"
    return languages


def _record_lia(world: _World, replies: list[str]) -> tuple[str, str, object]:
    """Found the organisation on a web storage, record Lia, and give both people and the code."""
    with served_core(_LAUNCH, world.data, world.outside) as core:
        body = {"founder": _WEB_FOUNDER, "place": world.place, "details": _DETAILS}
        _Calls(core, replies).act("/synchronisation/found_organisation", body)
    founder = _founder(world.data)
    # A core asks a notary once in 15 seconds, and each start asks anew, so a second start stamps
    # the file that records Lia at once (D-371).
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        calls.act("/synchronisation/create_person", {"coordinator": founder, "person": _LIA})
        code = calls.act("/synchronisation/get_join_code", {"coordinator": founder})
        _synchronise(calls, founder)
    files = (world.organisation_folder / SHARED_FOLDER / "people").glob("*.json")
    (lia,) = {path.stem for path in files} - {founder}
    return founder, lia, code


def _stating_the_present(computer: _World) -> _World:
    """Give the computer a time source that states the present instant at each question."""
    # A role counts from the time that its giver's clock showed. With one instant stated to every
    # core, Lia's role would start after her clock's time whenever the founder's core had run
    # longer than hers (D-371).
    present = TimeSources((PresentServerTime(),))
    return replace(computer, outside=replace(computer.outside, time=present))


def _joined_by_code(calls: _Calls, code: object) -> object:
    """Sign Lia up through the one folder that matches her code, and give the result she reads."""
    found = calls.act(
        "/synchronisation/list_organisations_found",
        {"storage_account": _LIA["contact"], "join_codes": [code]},
    )
    assert isinstance(found, list)
    account = {"storage_account": _LIA["contact"]}
    organisation = found[0]["organisation"]
    calls.act("/synchronisation/sign_up", account | {"request": _sign_up_request(organisation)})
    return calls.act(
        "/synchronisation/get_sign_up_result", account | {"organisation": organisation}
    )


@pytest.mark.usefixtures("closed_folders")
def test_a_recorded_member_joins_by_a_lone_folder_and_both_computers_hold_one_person_for_her(
    world: _World, lias: _World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies: list[str] = []
    founder, lia, code = _record_lia(world, replies)
    shared_folder = world.organisation_folder / SHARED_FOLDER
    drives = drives_with_a_lone_folder(shared_folder, tmp_path / "Lia's", monkeypatch)
    lias = _stating_the_present(replace(lias, outside=replace(lias.outside, drives=drives)))

    with _at_the_computer_of(lias, monkeypatch):
        with served_core(_LAUNCH, lias.data, lias.outside) as core:
            calls = _Calls(core, replies)
            result = _joined_by_code(calls, code)
            # Annotation reads the trusted time for this answer, which a core without a key refuses
            # with 503 (D-371, D-580).
            calls.act("/annotation/get_review_reminder", {"coordinator": lia})
        with served_core(_LAUNCH, lias.data, lias.outside) as core:
            # The restarted core reaches the folder that the sign-up kept (D-361).
            calls = _Calls(core, replies)
            calls.act("/field_register/create_survey", {"coordinator": lia, "survey": _SURVEY})
            # Her computer took the client from the founding record and the storage from her
            # sign-up (UC-46 V3.1).
            assert calls.act("/synchronisation/get_storage_client", {"coordinator": lia}) == {
                "storage": "GoogleDrive",
                "client_id": WEB_CLIENT.client_id,
                "audience": "External",
                "secret_expiry": None,
            }
            _synchronise(calls, lia)
    # No test reaches Google Drive, so the test gives its word on who wrote Lia's file.
    monkeypatch.setattr(RcloneStorageProvider, "account_that_wrote", lambda *_: _LIA["contact"])
    with served_core(_LAUNCH, world.data, _stating_the_present(world).outside) as core:
        calls = _Calls(core, replies)
        # The first exchange vouches for her key, and her records then count (UC-10 V6.1, D-954).
        for _ in range(2):
            _synchronise(calls, founder)

    assert isinstance(result, dict)
    assert result["roles"] == ["coordinator"]
    # One person each, and the coordinator's older record leaves the language that Lia chose.
    languages = _languages(lias.data)
    assert set(languages) == {"Marta Q.", "Lia I."}
    assert languages["Lia I."] == "Spanish"
    assert _languages(world.data) == languages
    shared = "\n".join(_record_lines(shared_folder))
    assert shared.count(_SURVEY_NAME) == 1
    # Her computer keeps the path of the shared folder alone, and no file that travels names it.
    assert _rows(
        lias.data, Module.SYNCHRONISATION, "SELECT root, shared FROM organisation_folder"
    ) == [(None, store_path(tmp_path / "Lia's" / LONE_FOLDER))]
    assert LONE_FOLDER not in shared


@pytest.mark.usefixtures("closed_folders")
def test_the_coordinator_of_a_running_core_reads_which_account_wrote_a_refused_key(
    world: _World, lias: _World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies: list[str] = []
    founder, lia, code = _record_lia(world, replies)
    drives = drives_with_a_lone_folder(
        world.organisation_folder / SHARED_FOLDER, tmp_path / "Lia's", monkeypatch
    )
    lias = _stating_the_present(replace(lias, outside=replace(lias.outside, drives=drives)))
    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        _joined_by_code(calls, code)
        _synchronise(calls, lia)
    # The storage names another account than the one that Marta recorded for Lia (UC-44 E15.1).
    writer = "bruno.salas@example.org"
    monkeypatch.setattr(RcloneStorageProvider, "account_that_wrote", lambda *_: writer)

    with served_core(_LAUNCH, world.data, _stating_the_present(world).outside) as core:
        calls = _Calls(core, replies)
        _synchronise(calls, founder)
        listed = calls.act("/desktop_shell/list_notices", {"member": founder, "filter": None})

    assert isinstance(listed, list)
    (refused,) = [each for each in listed if each["kind"] == "KeyRegistrationRefused"]
    told = json.loads(refused["text"])
    assert (told["account"], told["person"]) == (writer, lia)


def _confirm_newcomer(calls: _Calls, founder: str) -> None:
    """Give the annotator's role to the one person whom «Personas» shows without a role."""
    asked = {"coordinator": founder, "role": None, "status": None}
    listing = calls.act("/synchronisation/get_people_listing", asked)
    assert isinstance(listing, dict)
    (lia,) = [one["person"] for one in listing["people"] if not one["roles"]]
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
    )
    made = {"coordinator": founder, "person": lia, "changes": changes.model_dump(mode="json")}
    calls.act("/synchronisation/update_person", made)


@pytest.mark.usefixtures("closed_folders")
def test_a_person_joins_through_the_folder_that_she_opens_on_a_network_drive(
    world: _World, lias: _World, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies: list[str] = []
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        _found(calls, world.place)
        founder = _founder(world.data)
        _synchronise(calls, founder)

    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        ((organisation,),) = _rows(
            world.data, Module.SYNCHRONISATION, "SELECT id FROM organisation"
        )
        request = {"storage_account": None, "request": _sign_up_request(organisation)}
        # A drive lists no shared folder, so PACHA knows none before she opens one (UC-44 E3).
        unopened = calls.post("/synchronisation/sign_up", request)
        found = calls.act(
            "/synchronisation/get_organisation_in_folder",
            {"drive_folder": world.organisation_folder.as_posix()},
        )
        calls.act("/synchronisation/sign_up", request)
    with served_core(_LAUNCH, world.data, _stating_the_present(world).outside) as core:
        calls = _Calls(core, replies)
        _synchronise(calls, founder)
        # Her file waits for her key, and the founder still finds her and confirms her (D-1003).
        _confirm_newcomer(calls, founder)

    # The rows tell the role, since the two clocks of the core restart from the fake's one instant.
    granted = _rows(world.data, Module.SYNCHRONISATION, "SELECT role FROM role_grant ORDER BY role")
    assert granted == [("annotator",), ("coordinator",)]
    assert unopened.status_code == 404
    assert found == {"organisation": organisation, "name": _NAME, "shared_by": ""}
    # The founder's record came from the folder, and hers waits there for the founder's computer.
    assert set(_languages(lias.data)) == {"Marta Q.", "Lia I."}
    lines = _record_lines(world.organisation_folder / SHARED_FOLDER)
    assert len([line for line in lines if "Lia I." in line]) == 1


def _file_states(world: _World) -> dict[object, set[object]]:
    """Give the states of the record files that a computer found, by the key that signed them."""
    states: dict[object, set[object]] = {}
    for key, state in _rows(
        world.data, Module.SYNCHRONISATION, "SELECT file_key, state FROM received_file"
    ):
        states.setdefault(key, set()).add(state)
    return states


def _kept_root(world: _World) -> object:
    """Give the path at which a computer reaches the organisation's folder."""
    ((root,),) = _rows(world.data, Module.SYNCHRONISATION, "SELECT root FROM organisation_folder")
    return root


def _over_a_mount_of_her_own(computer: _World, mount: Path) -> _World:
    """Let a computer reach the office's drive at another path than the founder's computer does."""
    # The link gives the drive a second place in the file system, as on two computers that mount
    # it at «Z:/» and at «Y:/» (D-812).
    mount.symlink_to(computer.drive, target_is_directory=True)
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: str(mount)})
    return replace(
        computer,
        drive=mount,
        place=(mount / "Proyectos").as_posix(),
        outside=replace(computer.outside, drives=drives),
    )


@pytest.mark.usefixtures("closed_folders")
def test_two_computers_that_reach_one_drive_at_two_paths_accept_each_other_s_files(
    world: _World, lias: _World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lias = _over_a_mount_of_her_own(lias, tmp_path / "Lia's drive")
    replies: list[str] = []
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        _found(calls, world.place)
        founder = _founder(world.data)
        _synchronise(calls, founder)

    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        found = calls.act(
            "/synchronisation/get_organisation_in_folder",
            {"drive_folder": lias.organisation_folder.as_posix()},
        )
        assert isinstance(found, dict)
        organisation = found["organisation"]
        request = {"storage_account": None, "request": _sign_up_request(organisation)}
        calls.act("/synchronisation/sign_up", request)
        result = calls.act(
            "/synchronisation/get_sign_up_result",
            {"storage_account": None, "organisation": organisation},
        )
    present = _stating_the_present(world).outside
    # One exchange here stamps two files, and the core asks each listed notary once in 15 seconds.
    present = replace(present, notaries=present.notaries * 3)
    with served_core(_LAUNCH, world.data, present) as core:
        calls = _Calls(core, replies)
        _synchronise(calls, founder)
        _confirm_newcomer(calls, founder)
        # The next exchange vouches for the confirmed key, and her file then counts (D-1003).
        for _ in range(2):
            _synchronise(calls, founder)

    # Her computer accepted the founder's file, so the sign-up has its answer (UC-44 main.4),
    # and the founder's computer then accepts hers.
    assert isinstance(result, dict)
    assert (result["organisation"], result["computer_key"]) == (_NAME, _this_key(lias))
    assert _file_states(lias)[_this_key(world)] == {"accepted"}
    assert _file_states(world)[_this_key(lias)] == {"accepted"}
    # Each computer keeps its own path, and no file that travels holds either (D-581).
    assert _kept_root(world) != _kept_root(lias)
    travelled = "\n".join(_record_lines(world.organisation_folder))
    assert "/Proyectos" not in travelled
    assert str(tmp_path) not in travelled


_COMMITMENT: Final = "Guardo en reserva a las personas que vea en las fotos."


def _nothing_of_the_organisation(data: Path, secrets: InMemoryKeyring) -> None:
    """Check that a data folder and a secure store hold nothing of any organisation."""
    for query in (
        "SELECT id FROM organisation",
        "SELECT id FROM person",
        "SELECT * FROM record",
        "SELECT * FROM organisation_folder",
    ):
        assert _rows(data, Module.SYNCHRONISATION, query) == [], query
    assert _outbox(data) == []
    # The key of the data folder locks this computer's own files and names no organisation.
    ((_, kept),) = secrets.passwords
    assert kept.startswith("data-folder-key:")
    # The core keeps SQLite files and its own locks; none holds the text or the name, even for
    # whoever holds the key.
    for path, content in contents_in_the_clear(data).items():
        assert _COMMITMENT.encode() not in content, path
        assert _NAME.encode() not in content, path


@pytest.mark.usefixtures("closed_folders")
def test_a_person_reads_the_commitment_on_an_empty_computer_leaves_and_signs_up_later(
    world: _World, lias: _World, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies: list[str] = []
    with served_core(_LAUNCH, world.data, world.outside) as core:
        calls = _Calls(core, replies)
        _found(calls, world.place)
        founder = _founder(world.data)
        # The founding goes up first, so the text travels in the founder's second file.
        _synchronise(calls, founder)
        calls.act(
            "/synchronisation/write_confidentiality_commitment",
            {"coordinator": founder, "text": _COMMITMENT},
        )
        _synchronise(calls, founder)
    ((organisation,),) = _rows(world.data, Module.SYNCHRONISATION, "SELECT id FROM organisation")
    folder = {"drive_folder": world.organisation_folder.as_posix()}
    form = {"storage_account": None, "organisation": organisation}
    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        calls.act("/synchronisation/get_organisation_in_folder", folder)
        read = calls.act("/synchronisation/get_sign_up_prefill", form)
    # She leaves the form, and PACHA stops.
    _nothing_of_the_organisation(lias.data, lias.secure_store)
    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        calls.act("/synchronisation/get_organisation_in_folder", folder)
        read_again = calls.act("/synchronisation/get_sign_up_prefill", form)
        request = {"storage_account": None, "request": _sign_up_request(organisation)}
        calls.act("/synchronisation/sign_up", request)

    assert read == {
        "suggested_full_name": None,
        "recorded_by_coordinator": False,
        "commitment_text": _COMMITMENT,
    }
    assert read_again == read
    assert set(_languages(lias.data)) == {"Marta Q.", "Lia I."}


@dataclass(frozen=True)
class _Google:
    """Google on this computer, where a person who allows all signs in to each core of the test.

    Attributes:
        trial_rclone: An rclone that no core uses, which tries the page before each turn.
    """

    trial_rclone: RcloneCalls

    def sign_in(self, calls: _Calls, client: Mapping[str, object]) -> requests.Response:
        """Ask a core to sign the person in, with rclone's page kept for this test meanwhile."""
        request = {"storage": "GoogleDrive", "client": client}
        with alone_at_rclone_page(self.trial_rclone):
            return calls.post("/synchronisation/get_storage_account", request)


@pytest.fixture
def google(world: _World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Google]:
    """Serve Google on this computer to every core of the test."""
    rclone = world.outside.rclone
    assert rclone is not None, "the core signs in through rclone (D-263)"
    with google_on_this_computer(rclone, tmp_path / "trial.conf", monkeypatch) as trial_rclone:
        yield _Google(trial_rclone)


def _client_of(code: object) -> dict[str, object]:
    """Write the client of a join code as the window sends it at a sign-in."""
    content = read_join_code(str(code))
    return {
        "client_id": content.client_id,
        "secret": content.secret,
        "secret_expiry": None,
        "audience": None,
        "published_confirmed": True,
    }


@pytest.mark.usefixtures("closed_folders")
def test_a_coordinator_who_joined_by_a_code_gives_one_with_which_the_next_person_signs_in(
    world: _World,
    lias: _World,
    google: _Google,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    replies: list[str] = []
    _, lia, founders_code = _record_lia(world, replies)
    shared_folder = world.organisation_folder / SHARED_FOLDER
    drives = drives_with_a_lone_folder(shared_folder, lias.data.with_name("Lia's"), monkeypatch)
    lias = _stating_the_present(replace(lias, outside=replace(lias.outside, drives=drives)))
    with (
        _at_the_computer_of(lias, monkeypatch),
        served_core(_LAUNCH, lias.data, lias.outside) as core,
    ):
        calls = _Calls(core, replies)
        assert google.sign_in(calls, _client_of(founders_code)).status_code == 200
        _joined_by_code(calls, founders_code)
        lias_code = calls.act("/synchronisation/get_join_code", {"coordinator": lia})
    hugos = replace(lias, data=lias.data.with_name("Hugo's pacha"), secure_store=InMemoryKeyring())

    with (
        core_files_unlocked(hugos.data, hugos.secure_store),
        _at_the_computer_of(hugos, monkeypatch),
        served_core(_LAUNCH, hugos.data, hugos.outside) as core,
    ):
        account = google.sign_in(_Calls(core, replies), _client_of(lias_code))

    # The stand-in of Google refuses a client without its secret, so Lia's code carried it.
    assert account.json() == ACCOUNTS[StorageKind.GOOGLE_DRIVE]
    assert str(WEB_CLIENT.secret) not in "\n".join([caplog.text, *replies])


def test_a_code_without_its_secret_gets_the_refusal_s_name_and_one_line_in_the_log(
    world: _World, google: _Google, caplog: pytest.LogCaptureFixture
) -> None:
    client = WEB_CLIENT.model_copy(update={"secret": None}).model_dump(mode="json")

    with served_core(_LAUNCH, world.data, world.outside) as core:
        refused = google.sign_in(_Calls(core, []), client)

    assert (refused.status_code, refused.json()) == (503, {"exception": "ClientNotRecognised"})
    lines = [line for line in caplog.messages if "sign-in" in line]
    assert lines == ["GoogleDrive refused a sign-in with invalid_request"]
