"""Which of the folders that a person can reach lets her join an organisation (UC-44 main.2, E12).

Each test gives the folders with their readings, so no store and no signature takes part here.
"""

from dataclasses import dataclass, field, replace
from typing import Final

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import OrganisationId, StorageAccountId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.joining import FoldersToJoin
from pacha.synchronisation.ports import (
    CloudStoreError,
    FoundingRecordReading,
    ListingOccasion,
    SharedFolderReading,
)
from tests.support.annotation import fresh_id
from tests.support.synchronisation import FakeCloudStore

_LIA: Final = StorageAccountId("lia@example.org")
_OMAR: Final = StorageAccountId("omar@example.org")
_ORGANISATION: Final = OrganisationId(fresh_id())
_FOUNDING: Final = Fingerprint("a" * 64)
_FORGED: Final = Fingerprint("b" * 64)


def _reading(
    path: str,
    *,
    held_by: str = "celia",
    founding: Fingerprint = _FOUNDING,
    organisation: OrganisationId = _ORGANISATION,
) -> SharedFolderReading:
    return SharedFolderReading(
        folder=SharedFolder(folder=path, shared_by="Celia Ibarra"),
        name="shared",
        held_by=held_by,
        storage=StorageKind.GOOGLE_DRIVE,
        founding_record=FoundingRecordReading(
            fingerprint=founding,
            organisation=organisation,
            organisation_name="Monte Sol",
            signature_valid=True,
            founder_key=b"k" * 32,
        ),
    )


@dataclass
class _Script:
    """What the storage shares with each account, whether it answers, and each question to it."""

    shared: dict[StorageAccountId, list[SharedFolderReading]]
    silent: bool = False
    listed: list[tuple[StorageAccountId, ListingOccasion]] = field(default_factory=list)


class _Storage(RcloneStorageProvider):  # pylint: disable=abstract-method  # A join lists alone.
    """The storage provider, whose listing comes from the script."""

    def __init__(self, script: _Script) -> None:
        super().__init__(FakeCloudStore(), ())
        self._script = script

    def folders_shared_with(
        self, storage_account: StorageAccountId, occasion: ListingOccasion
    ) -> list[SharedFolderReading]:
        self._script.listed.append((storage_account, occasion))
        if self._script.silent:
            message = "the storage does not answer"
            raise CloudStoreError(message)
        return self._script.shared.get(storage_account, [])


def _script(*readings: SharedFolderReading) -> _Script:
    return _Script({_LIA: list(readings)})


def _folders(*readings: SharedFolderReading) -> FoldersToJoin:
    return FoldersToJoin(_Storage(_script(*readings)))


@pytest.fixture
def original() -> SharedFolderReading:
    return _reading("a")


def test_one_listing_serves_every_step_of_a_sign_in(original: SharedFolderReading) -> None:
    script = _script(original)
    folders = FoldersToJoin(_Storage(script))

    listed = folders.list_again(_LIA)
    again = folders.listed_for(_LIA)
    folders.folder_of(_LIA, _ORGANISATION)

    assert listed == again == [original]
    assert script.listed == [(_LIA, ListingOccasion.SIGN_IN)]


def test_a_step_without_a_listing_before_it_asks_the_storage(original: SharedFolderReading) -> None:
    # A core that restarts between two screens has lost the listing of the first.
    script = _script(original)

    assert FoldersToJoin(_Storage(script)).folder_of(_LIA, _ORGANISATION).folder.folder == "a"
    assert script.listed == [(_LIA, ListingOccasion.SIGN_IN)]


def test_a_new_look_replaces_the_folders_of_the_one_before(original: SharedFolderReading) -> None:
    script = _script(original)
    folders = FoldersToJoin(_Storage(script))
    folders.list_again(_LIA)
    folders.show(_LIA, original)

    script.shared[_LIA] = [_reading("b")]
    folders.list_again(_LIA)

    assert folders.folder_of(_LIA, _ORGANISATION).folder.folder == "b"


def test_a_look_that_fails_leaves_no_folder_of_the_look_before(
    original: SharedFolderReading,
) -> None:
    script = _script(original)
    folders = FoldersToJoin(_Storage(script))
    folders.list_again(_LIA)
    folders.show(_LIA, original)
    script.silent = True

    with pytest.raises(CloudStoreError):
        folders.list_again(_LIA)
    with pytest.raises(CloudStoreError):
        folders.folder_of(_LIA, _ORGANISATION)


def test_a_new_look_of_one_account_keeps_the_folders_of_another(
    original: SharedFolderReading,
) -> None:
    folders = _folders()
    folders.show(_OMAR, original)

    folders.list_again(_LIA)

    assert folders.folder_of(_OMAR, _ORGANISATION).folder.folder == "a"


@pytest.mark.parametrize("shown", [True, False], ids=["shown both", "shown none"])
def test_nobody_joins_through_an_original_or_its_copy_in_another_person_s_folder(
    original: SharedFolderReading,
    shown: bool,  # noqa: FBT001  # Whether a query noted the folders, which pytest sets.
) -> None:
    # Any member can copy the founding record with its valid signature into a folder of her own.
    copy = _reading("b", held_by="a-stranger")
    folders = _folders(original, copy)
    for reading in folders.list_again(_LIA) if shown else []:
        folders.show(_LIA, reading)

    with pytest.raises(UnknownIdentifierError, match="2 folders name it"):
        folders.folder_of(_LIA, _ORGANISATION)


def test_two_folders_of_one_holder_with_one_founding_record_let_her_join(
    original: SharedFolderReading,
) -> None:
    folders = _folders(original, _reading("b"))

    assert folders.folder_of(_LIA, _ORGANISATION).folder.folder == "a"


def test_two_founding_records_of_one_holder_let_nobody_join_unless_a_query_showed_one(
    original: SharedFolderReading,
) -> None:
    folders = _folders(_reading("b", founding=_FORGED), original)

    with pytest.raises(UnknownIdentifierError):
        folders.folder_of(_LIA, _ORGANISATION)

    # Her join code matches one of the two, so the query shows her that folder alone (E12).
    folders.show(_LIA, original)
    assert folders.folder_of(_LIA, _ORGANISATION).folder.folder == "a"


def test_a_folder_of_another_organisation_does_not_count(original: SharedFolderReading) -> None:
    other = _reading("b", held_by="someone", organisation=OrganisationId(fresh_id()))
    folders = _folders(other, original)

    assert folders.folder_of(_LIA, _ORGANISATION).folder.folder == "a"


def test_on_a_network_drive_the_folder_that_she_opened_last_counts() -> None:
    folders = _folders()
    folders.show(None, _reading("first", held_by=""))
    folders.show(None, _reading("second", held_by="", founding=_FORGED))

    assert folders.folder_of(None, _ORGANISATION).folder.folder == "second"


@pytest.mark.parametrize("name", ["Monte Sol", None], ids=["named", "unnamed"])
def test_a_screen_reads_the_organisation_s_name_and_else_the_storage_s(
    original: SharedFolderReading, name: str | None
) -> None:
    assert original.founding_record is not None
    founding = replace(original.founding_record, organisation_name=name)

    shown = replace(original, founding_record=founding).shown()

    assert shown.folder == ("shared" if name is None else "PACHA · Monte Sol")
    assert shown.shared_by == "Celia Ibarra"
