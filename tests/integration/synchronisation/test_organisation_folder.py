"""Contract tests for the kept place of the organisation's folder, on the fake and in the file.

The module's own file keeps the path of «PACHA · name» across restarts (D-1057), so a person keeps
her session without a new sign-in (D-361). The storage adapter keeps the path when a person file
reaches the folder and forgets it when a failed founding removes the folder (UC-46 E4).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import PersonId, StoragePlaceId
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.exchange_sources import JoinedFounderKey, NoExtraKeys
from pacha.synchronisation.folder_paths import FolderPaths, LoneFolders, WholeFolder
from pacha.synchronisation.ports import CloudStoreError, OrganisationFolderStore, PersonFiles
from pacha.synchronisation.tables import open_own_file
from tests.support.annotation import fresh_id
from tests.support.network_drive import FakeNetworkDrives
from tests.support.records import signer_for_test
from tests.support.synchronisation import FakeCloudStore, FakeOrganisationFolders

_PLACE: Final = StoragePlaceId("mnt/office/Proyectos")
_STORAGE: Final = StorageKind.NETWORK_DRIVE
_NAME: Final = "Invented Cloud Forest Group"
_ROOT: Final = "mnt/office/Proyectos/PACHA · Invented Cloud Forest Group"
_WHOLE: Final = WholeFolder(_ROOT)
_SHARED: Final = SharedFolder(folder=f"{_ROOT}/shared", shared_by="Marta Q.")
_FOUNDER: Final = signer_for_test()
_OTHER: Final = signer_for_test()


@pytest.fixture(params=["fake", "file"])
def kept(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[OrganisationFolderStore]:
    if request.param == "fake":
        yield FakeOrganisationFolders()
        return
    with open_own_file(tmp_path) as own:
        yield KeptOrganisationFolder(own)


def test_nothing_is_kept_before_a_founding_or_a_sign_up(kept: OrganisationFolderStore) -> None:
    assert kept.last() is None


def test_a_kept_path_replaces_the_one_before(kept: OrganisationFolderStore) -> None:
    kept.keep(LoneFolders("a/1", "a/2", "a/3"), StorageKind.GOOGLE_DRIVE)
    kept.keep(_WHOLE, _STORAGE)

    assert kept.last() == _WHOLE


def test_a_forgotten_path_leaves_nothing_kept(kept: OrganisationFolderStore) -> None:
    kept.keep(_WHOLE, _STORAGE)
    kept.forget()

    assert kept.last() is None


def test_the_file_keeps_the_path_across_a_restart(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        KeptOrganisationFolder(own).keep(_WHOLE, _STORAGE)

    with open_own_file(tmp_path) as own:
        assert KeptOrganisationFolder(own).last() == _WHOLE


_PATHS: Final = st.text(min_size=1)


@given(
    paths=st.builds(WholeFolder, _PATHS)
    | st.builds(LoneFolders, _PATHS, st.none() | _PATHS, st.none() | _PATHS)
)
def test_any_paths_come_back_as_they_were_kept(
    tmp_path_factory: pytest.TempPathFactory, paths: FolderPaths
) -> None:
    with open_own_file(tmp_path_factory.mktemp("kept")) as own:
        kept = KeptOrganisationFolder(own)
        kept.keep(paths, _STORAGE)

        assert kept.last() == paths


def _files(person: PersonId) -> PersonFiles:
    return PersonFiles(
        person=person, full_name="Marta Invented", display_name="Marta Q.", contact="m@example.org"
    )


def _provider(
    store: FakeCloudStore, kept: FakeOrganisationFolders, paths: FolderPaths | None = None
) -> RcloneStorageProvider:
    return RcloneStorageProvider(
        store, (), organisation=paths, drives=FakeNetworkDrives(), kept=kept
    )


def test_a_founding_keeps_its_folder_once_the_person_files_reach_it() -> None:
    kept = FakeOrganisationFolders()
    provider = _provider(FakeCloudStore(), kept)

    provider.create_folders(_PLACE, _NAME)
    made_only = kept.last()
    provider.write_person_files(_PLACE, _NAME, _files(PersonId(fresh_id())), _STORAGE)

    assert made_only is None
    assert kept.last() == _WHOLE
    assert kept.storage is _STORAGE


def test_a_founding_that_the_store_cuts_between_its_person_files_keeps_no_folder() -> None:
    kept = FakeOrganisationFolders()
    store = FakeCloudStore()
    provider = _provider(store, kept)
    provider.create_folders(_PLACE, _NAME)
    store.writes_allowed = 1

    with pytest.raises(CloudStoreError):
        provider.write_person_files(_PLACE, _NAME, _files(PersonId(fresh_id())), _STORAGE)

    assert kept.last() is None


def test_a_founding_over_the_kept_path_keeps_its_own_storage() -> None:
    # A founding that a crash cut short leaves its row, and the next one at the same path may lie
    # on another storage.
    kept = FakeOrganisationFolders(_WHOLE, storage=StorageKind.ONE_DRIVE)
    provider = _provider(FakeCloudStore(), kept, paths=kept.last())

    provider.create_folders(_PLACE, _NAME)
    provider.write_person_files(_PLACE, _NAME, _files(PersonId(fresh_id())), _STORAGE)

    assert kept.last() == _WHOLE
    assert kept.storage is _STORAGE


def test_a_founding_after_a_refused_sign_up_keeps_its_own_folder_and_storage() -> None:
    kept = FakeOrganisationFolders()
    provider = _provider(FakeCloudStore(), kept)
    provider.enter_shared_folder(_SHARED, StorageKind.ONE_DRIVE, _OTHER.public_key())

    provider.create_folders(_PLACE, "Another Invented Group")
    provider.write_person_files(
        _PLACE, "Another Invented Group", _files(PersonId(fresh_id())), _STORAGE
    )
    provider.write_person_file(_files(PersonId(fresh_id())))

    assert kept.last() == WholeFolder("mnt/office/Proyectos/PACHA · Another Invented Group")
    assert kept.storage is _STORAGE
    assert kept.founder_key is None


def test_a_sign_up_keeps_what_it_read_of_its_folder_once_its_person_file_is_there() -> None:
    kept = FakeOrganisationFolders()
    store = FakeCloudStore()
    provider = _provider(store, kept)
    person = PersonId(fresh_id())

    provider.enter_shared_folder(_SHARED, _STORAGE, _FOUNDER.public_key())
    entered_only = kept.last()
    provider.write_person_file(_files(person))

    assert entered_only is None
    assert kept.last() == _WHOLE
    assert kept.storage is _STORAGE
    assert kept.founder_key == _FOUNDER.public_key()
    assert f"{_ROOT}/shared/people/{person}.json" in store.files


def test_a_sign_up_whose_person_file_the_store_refuses_keeps_no_folder() -> None:
    kept = FakeOrganisationFolders()
    store = FakeCloudStore()
    provider = _provider(store, kept)
    provider.enter_shared_folder(_SHARED, _STORAGE, _FOUNDER.public_key())
    store.unreachable = True

    with pytest.raises(CloudStoreError):
        provider.write_person_file(_files(PersonId(fresh_id())))

    assert kept.last() is None


def test_a_second_sign_up_through_the_same_folder_keeps_the_key_that_it_read() -> None:
    kept = FakeOrganisationFolders(_WHOLE, founder_key=_OTHER.public_key())
    provider = _provider(FakeCloudStore(), kept, paths=kept.last())

    provider.enter_shared_folder(_SHARED, _STORAGE, _FOUNDER.public_key())
    provider.write_person_file(_files(PersonId(fresh_id())))

    assert kept.founder_key == _FOUNDER.public_key()


def test_a_computer_that_joined_trusts_the_founder_s_key_and_no_other(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        KeptOrganisationFolder(own).keep(_WHOLE, _STORAGE, _FOUNDER.public_key())
        keys = JoinedFounderKey(own, NoExtraKeys())

        assert keys.public_key_of(_FOUNDER.key) == _FOUNDER.public_key()
        assert keys.public_key_of(_OTHER.key) is None


def test_a_person_file_to_the_kept_folder_writes_the_file_of_the_module_no_more() -> None:
    kept = FakeOrganisationFolders(_WHOLE)
    provider = _provider(FakeCloudStore(), kept, paths=kept.last())

    provider.write_person_file(_files(PersonId(fresh_id())))
    provider.write_contact_file(PersonId(fresh_id()), "lia@example.org")

    assert kept.writes == 0


def test_a_restarted_adapter_writes_person_files_into_the_kept_folder() -> None:
    kept = FakeOrganisationFolders(_WHOLE)
    store = FakeCloudStore()
    person = PersonId(fresh_id())

    _provider(store, kept, paths=kept.last()).write_contact_file(person, "lia@example.org")

    assert f"{_ROOT}/coordinators/people/{person}.json" in store.files


def test_person_files_reach_the_lone_folders_that_the_storage_shares() -> None:
    kept = FakeOrganisationFolders(LoneFolders("drive/1", "drive/2"))
    store = FakeCloudStore()
    person = PersonId(fresh_id())
    provider = _provider(store, kept, paths=kept.last())

    provider.write_person_file(_files(person))
    provider.write_contact_file(person, "lia@example.org")

    assert set(store.files) == {
        f"drive/1/people/{person}.json",
        f"drive/2/people/{person}.json",
    }


def test_a_member_who_reaches_the_shared_folder_alone_writes_no_contact_file() -> None:
    kept = FakeOrganisationFolders(LoneFolders("drive/1"))
    store = FakeCloudStore()

    with pytest.raises(CloudStoreError, match="shares no folder"):
        _provider(store, kept, paths=kept.last()).write_contact_file(
            PersonId(fresh_id()), "lia@example.org"
        )

    assert not store.files


def test_a_sign_up_through_a_lone_folder_keeps_that_folder_alone() -> None:
    kept = FakeOrganisationFolders()
    provider = _provider(FakeCloudStore(), kept)

    provider.enter_shared_folder(
        SharedFolder(folder="pacha-drive-1/1AbC", shared_by=""), _STORAGE, _FOUNDER.public_key()
    )
    provider.write_person_file(_files(PersonId(fresh_id())))

    assert kept.last() == LoneFolders("pacha-drive-1/1AbC")


def test_a_failed_founding_forgets_its_folder_even_when_the_store_cannot_remove_it() -> None:
    kept = FakeOrganisationFolders()
    store = FakeCloudStore()
    provider = _provider(store, kept)
    provider.create_folders(_PLACE, _NAME)
    provider.write_person_files(_PLACE, _NAME, _files(PersonId(fresh_id())), _STORAGE)
    store.unreachable = True

    with pytest.raises(CloudStoreError):
        provider.remove_folders(_PLACE, _NAME)

    assert kept.last() is None


def test_removing_another_folder_keeps_the_organisation_s_folder() -> None:
    kept = FakeOrganisationFolders(_WHOLE)
    provider = _provider(FakeCloudStore(), kept, paths=_WHOLE)

    provider.remove_folders(_PLACE, "Another Invented Group")

    assert kept.last() == _WHOLE
