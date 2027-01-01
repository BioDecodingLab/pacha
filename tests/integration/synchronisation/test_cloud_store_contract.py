"""One set of contract tests for CloudStore, run on FakeCloudStore and on rclone.

rclone runs as PACHA runs it, a daemon behind its remote control, over a remote that is a local
folder of the test, so no test reaches the network (D-263, D-1119). One daemon serves each test
file, and each test writes into a store folder of its own.
"""

import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
import requests

from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreUnreachableError,
    StoredFile,
    StoredFileMissingError,
)
from tests.support.rclones import listening_at
from tests.support.synchronisation import FakeCloudStore

type StoreMaker = Callable[[Path], CloudStore]

RECORD_PATH = "shared/records/2030-01-07/093000Z-0123456789abcdef-0001.jsonl"

# Go places rclone's cache under the home folder on Linux and macOS, so the cache's place names
# the home that rclone received.
CACHE_IN_HOME = {"linux": Path(".cache", "rclone"), "darwin": Path("Library", "Caches", "rclone")}


@pytest.fixture(params=["fake", "rclone"])
def store(
    request: pytest.FixtureRequest, tmp_path: Path, rclone_control: RcloneControl
) -> CloudStore:
    if request.param == "fake":
        return FakeCloudStore()
    return RcloneStore(rclone_control, str(tmp_path / "store"))


def test_a_written_file_reads_back_byte_for_byte(store: CloudStore) -> None:
    content = b'{"format":1}\n\x00\xff record\n'

    store.write_file(RECORD_PATH, content)

    assert store.read_file(RECORD_PATH) == content


def test_a_name_with_a_space_and_a_hash_keeps_its_file(store: CloudStore) -> None:
    path = "shared/person files/version #4.json"

    store.write_file(path, b"{}")

    assert store.read_file(path) == b"{}"


def test_writing_a_path_again_replaces_its_file(store: CloudStore) -> None:
    store.write_file(RECORD_PATH, b"first")

    store.write_file(RECORD_PATH, b"second")

    assert store.read_file(RECORD_PATH) == b"second"


def test_a_listing_gives_every_file_under_the_folder_by_path_with_its_size(
    store: CloudStore,
) -> None:
    store.write_file("shared/records/2030-01-08/b.jsonl", b"12345")
    store.write_file("shared/records/2030-01-07/a.jsonl", b"123")
    store.write_file("coordinators/records/2030-01-07/c.jsonl", b"1")

    listed = store.list_files("shared/records")

    assert listed == [
        StoredFile(path="shared/records/2030-01-07/a.jsonl", size=3),
        StoredFile(path="shared/records/2030-01-08/b.jsonl", size=5),
    ]


def test_a_missing_folder_lists_no_file(store: CloudStore) -> None:
    store.write_file(RECORD_PATH, b"x")

    assert store.list_files("third/records") == []


def test_reading_a_missing_file_raises_stored_file_missing(store: CloudStore) -> None:
    with pytest.raises(StoredFileMissingError):
        store.read_file(RECORD_PATH)


def test_removing_a_file_leaves_the_other_files(store: CloudStore) -> None:
    other = "shared/records/2030-01-07/other.jsonl"
    store.write_file(RECORD_PATH, b"x")
    store.write_file(other, b"y")

    store.remove_file(RECORD_PATH)

    assert [stored.path for stored in store.list_files("shared")] == [other]
    with pytest.raises(StoredFileMissingError):
        store.read_file(RECORD_PATH)


def test_making_a_folder_that_exists_leaves_its_files(store: CloudStore) -> None:
    store.write_file("PACHA · Group/shared/people/a.json", b"{}")

    store.make_folder("PACHA · Group/shared")
    store.make_folder("PACHA · Group/shared")

    assert store.read_file("PACHA · Group/shared/people/a.json") == b"{}"


def test_making_folders_leaves_the_files_of_folders_that_exist(store: CloudStore) -> None:
    store.write_file("PACHA · Group/shared/people/a.json", b"{}")

    store.make_folders("PACHA · Group", ["shared", "coordinators"])

    assert store.read_file("PACHA · Group/shared/people/a.json") == b"{}"


def test_removing_a_folder_removes_every_file_under_it_and_spares_its_siblings(
    store: CloudStore,
) -> None:
    store.write_file("PACHA · Group/shared/people/a.json", b"1")
    store.write_file("PACHA · Group/coordinators/people/a.json", b"2")
    store.write_file("PACHA · Group B/shared/people/a.json", b"3")

    store.remove_folder("PACHA · Group")

    assert store.list_files("PACHA · Group") == []
    assert [f.path for f in store.list_files("PACHA · Group B")] == [
        "PACHA · Group B/shared/people/a.json"
    ]


def test_removing_a_folder_that_does_not_exist_changes_nothing(store: CloudStore) -> None:
    store.write_file("kept/a.json", b"1")

    store.remove_folder("never made")

    assert store.read_file("kept/a.json") == b"1"


def test_removing_a_missing_file_raises_stored_file_missing(store: CloudStore) -> None:
    with pytest.raises(StoredFileMissingError):
        store.remove_file(RECORD_PATH)


def test_a_folder_listing_gives_the_names_one_level_deep_without_files(
    store: CloudStore,
) -> None:
    store.make_folder("drive/Proyectos/2026")
    store.make_folder("drive/Archivo #2")
    store.write_file("drive/notes.txt", b"not a folder")
    store.write_file("drive/PACHA · Group/shared/people/a.json", b"{}")

    listed = store.list_folders("drive")

    assert listed == ["Archivo #2", "PACHA · Group", "Proyectos"]


def test_an_empty_folder_lists_no_folder(store: CloudStore) -> None:
    store.make_folder("drive")

    assert store.list_folders("drive") == []


def test_listing_the_folders_of_a_missing_folder_raises_stored_file_missing(
    store: CloudStore,
) -> None:
    store.make_folder("drive")

    with pytest.raises(StoredFileMissingError):
        store.list_folders("drive/gone")


def _silent_fake() -> CloudStore:
    return FakeCloudStore(unreachable=True)


def _silent_rclone() -> CloudStore:
    # A port that nobody listens on: rclone has stopped, as after a crash.
    stopped = RcloneControl(listening_at("http://127.0.0.1:9/"), timeout=5.0)
    return RcloneStore(stopped, "/nowhere")


@pytest.mark.parametrize("silent", [_silent_fake, _silent_rclone])
def test_a_store_that_does_not_answer_raises_unreachable(silent: Callable[[], CloudStore]) -> None:
    store = silent()

    with pytest.raises(CloudStoreUnreachableError):
        store.list_files("shared")
    with pytest.raises(CloudStoreUnreachableError):
        store.write_file(RECORD_PATH, b"x")
    with pytest.raises(CloudStoreUnreachableError):
        store.read_file(RECORD_PATH)
    with pytest.raises(CloudStoreUnreachableError):
        store.remove_file(RECORD_PATH)


def test_the_daemon_refuses_a_caller_without_its_password(rclone_control: RcloneControl) -> None:
    impostor = RcloneControl(listening_at(rclone_control.address), timeout=5.0)

    with pytest.raises(CloudStoreError, match="401"):
        impostor.call("core/version", {})
    assert requests.post(rclone_control.address + "core/version", timeout=5.0).status_code == 401


def test_the_daemon_stops_when_its_block_ends(tmp_path: Path) -> None:
    binary = shutil.which("rclone")
    assert binary is not None

    with RcloneDaemon(Path(binary), tmp_path / "rclone.conf") as control:
        assert "version" in control.call("core/version", {})

    with pytest.raises(CloudStoreUnreachableError):
        control.call("core/version", {})


def test_the_daemon_keeps_rclone_out_of_the_persons_home_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # rclone takes its cache folder from the home that it receives, so the cache's place shows
    # which home rclone used; on Windows the cache follows another variable and stays outside.
    binary = shutil.which("rclone")
    assert binary is not None
    person = tmp_path / "person"
    person.mkdir()
    pacha = tmp_path / "pacha"
    pacha.mkdir()
    monkeypatch.setenv("HOME", str(person))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(person / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(person / "cache"))

    with RcloneDaemon(Path(binary), pacha / "rclone.conf") as control:
        paths = control.call("config/paths", {})

    assert paths["config"] == str(pacha / "rclone.conf")
    assert not Path(str(paths["cache"])).is_relative_to(person)
    assert not list(person.iterdir())


@pytest.mark.skipif(
    sys.platform not in CACHE_IN_HOME,
    reason="On Windows, rclone's cache follows LOCALAPPDATA instead of the home folder",
)
def test_the_daemon_gives_rclone_the_folder_of_pachas_file_as_its_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # rclone's own variable would name the cache in place of the home, so the test removes it.
    binary = shutil.which("rclone")
    assert binary is not None
    pacha = tmp_path / "pacha"
    pacha.mkdir()
    monkeypatch.delenv("RCLONE_CACHE_DIR", raising=False)

    with RcloneDaemon(Path(binary), pacha / "rclone.conf") as control:
        paths = control.call("config/paths", {})

    assert paths["cache"] == str(pacha / CACHE_IN_HOME[sys.platform])


def test_the_daemon_hands_rclone_the_variables_of_pachas_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # rclone reports the temporary folder that Go reads from TMPDIR, or from TMP on Windows, so
    # that folder shows whether a variable of PACHA's process reached rclone.
    binary = shutil.which("rclone")
    assert binary is not None
    temp = tmp_path / "temp"
    temp.mkdir()
    for name in ("TMPDIR", "TMP", "TEMP"):
        monkeypatch.setenv(name, str(temp))
    monkeypatch.delenv("RCLONE_TEMP_DIR", raising=False)

    with RcloneDaemon(Path(binary), tmp_path / "rclone.conf") as control:
        paths = control.call("config/paths", {})

    assert Path(str(paths["temp"])) == temp


def test_a_program_that_never_listens_fails_the_start(tmp_path: Path) -> None:
    program = shutil.which("true")
    assert program is not None

    with (
        pytest.raises(CloudStoreUnreachableError),
        RcloneDaemon(Path(program), tmp_path / "rclone.conf", start_timeout=5.0),
    ):
        pytest.fail("a program that ends at once has no remote control")
