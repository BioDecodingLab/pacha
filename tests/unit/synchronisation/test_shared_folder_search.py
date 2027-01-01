"""The search for the organisations that a person may join through her web storage (UC-44 main.2).

The world plays the storage with invented answers and a cloud store in memory, whose paths follow
the form of ``web_roots``. The founding files are the ones that the core writes, so each reading
passes through the Rust check of a record file.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.shared_folder_search import SharedFolderSearch
from pacha.synchronisation.adapters.store_changes import ApiReply
from pacha.synchronisation.adapters.web_accounts import WebAccounts, WebServices
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.folder_paths import FolderPaths, LoneFolders, WholeFolder
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    ListingOccasion,
    SharedFolderReading,
    StoredFile,
    StoreItemId,
)
from tests.support.network_drive import FoundingFile, founding_file, with_broken_signature
from tests.support.shared_folder_replies import (
    ReadingApi,
    ScriptedApi,
    drive_folder,
    graph_folder,
    hits,
    page,
)
from tests.support.synchronisation import FakeCloudStore, FakeOrganisationFolders
from tests.support.web_sign_in import SignInRclone, documented_replies

_ACCOUNT = StorageAccountId("lia@example.org")
_GOOGLE, _ONE_DRIVE = StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE
_G = WEB_STORAGES[_GOOGLE].remote_of(_ACCOUNT)
_O = WEB_STORAGES[_ONE_DRIVE].remote_of(_ACCOUNT)
_OWN_DRIVE = f"{_G}/0Aroot"
_OWN_ONE_DRIVE = f"{_O}/b!drive"
_CELIA = {"displayName": "Celia Ibarra", "permissionId": "p-celia"}
_NO_FOLDERS = page([])
_FIRST_FILE = "records/2030-01-07/093000-0123456789abcdef-0001.jsonl"


@dataclass
class _Store(FakeCloudStore):
    """A store in memory that names each folder by an identifier, as a web storage does.

    Attributes:
        identifiers: The identifier of a folder that two paths reach; the path itself stands for
            the identifier of any other folder.
        refused: The folders that the storage shows to the person and does not open.
        days_read: Each folder of an upload day whose files PACHA listed.
    """

    identifiers: dict[str, str] = field(default_factory=dict)
    refused: set[str] = field(default_factory=set)
    days_read: list[str] = field(default_factory=list)

    def identifier_of(self, folder: str) -> StoreItemId | None:
        self._open(folder)
        if folder not in self.folders:
            return None
        return StoreItemId(self.identifiers.get(folder, folder))

    def list_folders(self, folder: str) -> list[str]:
        self._open(folder)
        # No storage promises an order, so the store gives the reverse of the one that counts.
        return super().list_folders(folder)[::-1]

    def list_files(self, folder: str) -> list[StoredFile]:
        self.days_read.append(folder)
        return super().list_files(folder)

    def _open(self, folder: str) -> None:
        if folder in self.refused:
            message = "the storage refuses this folder"
            raise CloudStoreRefusedError(message)


@dataclass
class _World:
    """One person's web storages: rclone's remotes, the storages' answers and their folders.

    Attributes:
        google: The answers of Drive's listing of shared folders, in order.
        graph: The answers of Graph's search, in order.
        kept: The folders of the organisation that this computer keeps.
        store: The folders behind the paths.
        pauses: Each pause that the search made, in seconds.
    """

    google: list[ApiReply] = field(default_factory=lambda: [_NO_FOLDERS])
    graph: list[ApiReply] = field(default_factory=list)
    kept: FolderPaths | None = None
    store: _Store = field(default_factory=_Store)
    rclone: SignInRclone = field(default_factory=lambda: SignInRclone(remotes={_G: {}}))
    pauses: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.store.make_folder(_OWN_DRIVE)
        self.store.make_folder(_OWN_ONE_DRIVE)
        self.listings = {_G: ScriptedApi(self.google), _O: ScriptedApi(self.graph)}

    def get(self, remote: str, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer the question for the places from the documentation, and a listing by its turn."""
        documented = documented_replies()
        return documented[url] if url in documented else self.listings[remote].get(url, params)

    def found(self, path: str, name: str = "Fundación Monte Sol") -> FoundingFile:
        """Write an organisation's founding file under the path of its shared folder."""
        written = founding_file("shared", organisation_name=name)
        self.store.write_file(f"{path}/{_FIRST_FILE}", written.content)
        return written

    def look(
        self, occasion: ListingOccasion = ListingOccasion.SIGN_IN
    ) -> list[SharedFolderReading]:
        """Ask the storage provider for the folders shared with the person."""
        web = WebAccounts(
            self.rclone,
            WebServices(pause=self.pauses.append, api=lambda _, remote: _Api(self, remote)),
        )
        provider = RcloneStorageProvider(
            self.store,
            (),
            kept=FakeOrganisationFolders(self.kept),
            web=web,
            search=SharedFolderSearch(self.store, web),
        )
        return provider.folders_shared_with(_ACCOUNT, occasion)


@dataclass
class _Api(ReadingApi):
    world: _World
    remote: str

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        return self.world.get(self.remote, url, params)


def _paths(readings: list[SharedFolderReading]) -> list[str]:
    return [reading.folder.folder for reading in readings]


def test_a_lone_folder_comes_with_its_sharer_its_holder_and_its_founding_record() -> None:
    world = _World([page([drive_folder("1AbC", "shared", sharer=_CELIA, owner=_CELIA)])])
    written = world.found(f"{_G}/1AbC")

    (reading,) = world.look()

    assert (reading.folder.folder, reading.folder.shared_by) == (f"{_G}/1AbC", "Celia Ibarra")
    assert (reading.held_by, reading.storage) == ("p-celia", _GOOGLE)
    founding = reading.founding_record
    assert founding is not None
    assert founding.signature_valid
    assert str(founding.organisation) == written.records[0].body["organisation"]


@pytest.mark.parametrize("name", ["shared", "PACHA · Otro nombre"], ids=["lone", "renamed"])
def test_a_screen_shows_the_name_of_the_founding_record_and_no_path(name: str) -> None:
    world = _World([page([drive_folder("1AbC", name, sharer=_CELIA)])])
    world.found(f"{_G}/1AbC" if name == "shared" else f"{_G}/1AbC/shared")

    (reading,) = world.look()

    assert reading.shown().folder == "PACHA · Fundación Monte Sol"
    assert reading.shown().shared_by == "Celia Ibarra"


def test_a_folder_without_a_founding_record_keeps_the_name_of_the_storage() -> None:
    world = _World([page([drive_folder("1AbC", "shared")])])
    world.store.make_folder(f"{_G}/1AbC")

    (reading,) = world.look()

    assert reading.founding_record is None
    assert reading.shown().folder == "shared"


def test_her_own_drive_and_a_shared_drive_are_searched_for_pacha_folders_at_their_top() -> None:
    world = _World()
    world.rclone.shared_drives = [{"id": "0Afauna", "name": "Fauna", "kind": "drive#drive"}]
    world.found(f"{_OWN_DRIVE}/PACHA · Monte/shared")
    world.found(f"{_G}/0Afauna/PACHA · Fauna/shared")
    for other in (
        "shared/records",
        "PACHA fotos/shared",
        "PACHA · Vacía",
        "Notas/PACHA · X/shared",
    ):
        world.store.make_folder(f"{_OWN_DRIVE}/{other}")

    readings = world.look()

    assert _paths(readings) == [
        f"{_OWN_DRIVE}/PACHA · Monte/shared",
        f"{_G}/0Afauna/PACHA · Fauna/shared",
    ]
    assert [reading.held_by for reading in readings] == ["0Aroot", "0Afauna"]
    assert {reading.folder.shared_by for reading in readings} == {""}


@pytest.mark.parametrize("lone_first", [True, False])
def test_a_folder_that_the_storage_gives_in_two_ways_counts_once_as_the_whole_folder(
    lone_first: bool,  # noqa: FBT001  # The order of the storage's answer, which pytest sets.
) -> None:
    lone, whole = drive_folder("S", "shared"), drive_folder("W", "PACHA · Ridge", sharer=_CELIA)
    world = _World([page([lone, whole] if lone_first else [whole, lone])])
    world.store.identifiers = {f"{_G}/W/shared": "S", f"{_G}/S": "S"}
    world.found(f"{_G}/W/shared")
    world.found(f"{_G}/S")

    assert _paths(world.look()) == [f"{_G}/W/shared"]


def test_two_lone_folders_of_two_people_stay_two_folders() -> None:
    world = _World([page([drive_folder("A", "shared"), drive_folder("B", "shared")])])
    world.found(f"{_G}/A")
    world.found(f"{_G}/B")

    assert _paths(world.look()) == [f"{_G}/A", f"{_G}/B"]


@pytest.mark.parametrize(
    "kept",
    [WholeFolder(f"{_OWN_DRIVE}/PACHA · Monte"), LoneFolders(f"{_G}/S")],
    ids=["whole", "lone"],
)
def test_a_start_leaves_out_the_folder_that_this_computer_keeps(kept: FolderPaths) -> None:
    listed = page([drive_folder("S", "shared"), drive_folder("B", "shared")])
    world = _World([listed, listed], kept=kept)
    # The storage gives the kept folder by its own identifier, whatever path this computer keeps.
    world.store.identifiers = {f"{_OWN_DRIVE}/PACHA · Monte/shared": "S", f"{_G}/S": "S"}
    for path in (f"{_OWN_DRIVE}/PACHA · Monte/shared", f"{_G}/S", f"{_G}/B"):
        world.found(path)

    at_a_start = world.look(ListingOccasion.START)
    at_a_sign_in = world.look()

    assert _paths(at_a_start) == [f"{_G}/B"]
    assert _paths(at_a_sign_in) == [f"{_OWN_DRIVE}/PACHA · Monte/shared", f"{_G}/B"]


def test_a_kept_folder_that_refuses_her_hides_no_offer() -> None:
    world = _World([page([drive_folder("B", "shared")])], kept=LoneFolders(f"{_G}/S"))
    world.found(f"{_G}/B")
    world.store.refused = {f"{_G}/S"}

    assert _paths(world.look(ListingOccasion.START)) == [f"{_G}/B"]


@pytest.mark.parametrize("refused", ["A", "A/records"])
def test_a_folder_that_refuses_her_hides_no_other(refused: str) -> None:
    world = _World([page([drive_folder("A", "shared"), drive_folder("B", "shared")])])
    world.found(f"{_G}/A")
    world.found(f"{_G}/B")
    world.store.refused = {f"{_G}/{refused}"}

    assert _paths(world.look()) == [f"{_G}/B"]


def test_the_days_are_opened_from_the_earliest_until_a_valid_founding_record() -> None:
    world = _World([page([drive_folder("A", "shared")])])
    records = f"{_G}/A/records"
    forged = with_broken_signature(founding_file("shared").content)
    founding = founding_file("shared")
    for day, content in (
        ("2030-01-06", forged),
        ("2030-01-07", founding.content),
        ("2030-02-01", b""),
    ):
        world.store.write_file(f"{records}/{day}/093000-0123456789abcdef-0001.jsonl", content)

    (reading,) = world.look()

    assert reading.founding_record is not None
    assert reading.founding_record.signature_valid
    assert world.store.days_read == [f"{records}/2030-01-06", f"{records}/2030-01-07"]


def test_no_other_file_of_a_stranger_s_folder_is_downloaded() -> None:
    world = _World([page([drive_folder("A", "shared")])])
    records = f"{_G}/A/records"
    # Each file would give the organisation, so a reading of it would show in the answer.
    content = founding_file("shared").content
    for other in ("2030/1.jsonl", "2030-01-07-old/1.jsonl", "Viaje/1.jsonl", "2030-01-07/1.mp4"):
        world.store.write_file(f"{records}/{other}", content)

    (reading,) = world.look()

    assert reading.founding_record is None


# The storages of an account ---------------------------------------------------------------------


def test_an_account_of_both_storages_is_searched_on_each() -> None:
    world = _World(
        [page([drive_folder("A", "shared")])],
        [hits([graph_folder("01J7", "shared")]), hits([])],
        rclone=SignInRclone(remotes={_G: {}, _O: {}}),
    )
    world.found(f"{_G}/A")
    world.found(f"{_O}/b!celia,01J7")

    readings = world.look()

    assert [(reading.storage, reading.folder.folder) for reading in readings] == [
        (_GOOGLE, f"{_G}/A"),
        (_ONE_DRIVE, f"{_O}/b!celia,01J7"),
    ]


@pytest.mark.parametrize(
    "remotes", [{}, {"pacha-drive-0123456789abcdef": {}}], ids=["none", "other"]
)
def test_an_account_that_never_signed_in_here_is_no_empty_listing(
    remotes: dict[str, dict[str, object]],
) -> None:
    world = _World(rclone=SignInRclone(remotes=remotes))

    with pytest.raises(CloudStoreError, match="nobody signed in") as caught:
        world.look()

    assert _ACCOUNT not in str(caught.value)


def test_a_computer_without_rclone_lists_no_folder() -> None:
    provider = RcloneStorageProvider(FakeCloudStore(), ())

    with pytest.raises(CloudStoreError, match="no rclone"):
        provider.folders_shared_with(_ACCOUNT, ListingOccasion.SIGN_IN)


# How often a storage is asked -------------------------------------------------------------------


_NOTHING_YET = [hits([]), hits([])]
_THERE = [hits([graph_folder("01J7", "shared")]), hits([])]


@pytest.mark.parametrize(
    ("answers", "occasion", "found", "waited"),
    [
        (_THERE, ListingOccasion.SIGN_IN, 1, 0),
        (_NOTHING_YET + _THERE, ListingOccasion.SIGN_IN, 1, 1),
        (_NOTHING_YET * 2 + _THERE, ListingOccasion.SIGN_IN, 1, 2),
        (_NOTHING_YET * 3, ListingOccasion.SIGN_IN, 0, 2),
        (_NOTHING_YET, ListingOccasion.START, 0, 0),
    ],
    ids=["at once", "empty once", "empty twice", "stays empty", "at a start"],
)
def test_onedrive_is_asked_three_times_at_a_sign_in_and_once_at_a_start(
    answers: list[ApiReply], occasion: ListingOccasion, found: int, waited: int
) -> None:
    world = _World(graph=answers, rclone=SignInRclone(remotes={_O: {}}))
    world.found(f"{_O}/b!celia,01J7")

    readings = world.look(occasion)

    assert len(readings) == found
    assert world.pauses == [5] * waited
    # The script holds the answers of these looks alone, so another look would have failed.
    assert len(world.listings[_O].asked) == len(answers)


def test_google_lists_a_new_folder_at_once_so_an_empty_listing_is_not_asked_again() -> None:
    world = _World()

    assert world.look() == []
    assert not world.pauses


def test_a_storage_that_falls_silent_is_no_empty_listing() -> None:
    world = _World([page([drive_folder("A", "shared")])])
    world.store.unreachable = True

    with pytest.raises(CloudStoreUnreachableError):
        world.look()
