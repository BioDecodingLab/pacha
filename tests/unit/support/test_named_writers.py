"""The fake storage that names the writer of each file answers as Google Drive does (D-954)."""

from pathlib import Path

import pytest

from pacha.synchronisation.ports import (
    CloudStoreUnreachableError,
    FileCopy,
    StorageTellsNothingError,
)
from tests.support.named_writers import KeyOffice, account_of, key_office


def _first_file_of_mia(office: KeyOffice) -> FileCopy:
    office.mia.append()
    office.synchronise(office.mia)
    path = office.paths_of(office.mia)[0]
    return FileCopy(path, office.world.store.files[path])


def test_the_account_of_the_computer_wrote_its_file_until_another_account_uploads_it(
    tmp_path: Path,
) -> None:
    with key_office(tmp_path) as office:
        file = _first_file_of_mia(office)
        first = office.storage.account_that_wrote(file)

        office.storage.copies[file.path] = account_of("olga")

        assert first == account_of("mia")
        assert office.storage.account_that_wrote(file) == account_of("olga")
        assert office.storage.asked[-2:] == [file.path] * 2


def test_other_bytes_than_the_store_holds_have_no_writer(tmp_path: Path) -> None:
    with key_office(tmp_path) as office:
        file = _first_file_of_mia(office)

        office.world.cloud.write_file(file.path, file.content + b"more")

        assert office.storage.account_that_wrote(file) is None


def test_a_silence_and_an_answer_without_a_description_raise_their_own_errors(
    tmp_path: Path,
) -> None:
    with key_office(tmp_path) as office:
        file = _first_file_of_mia(office)
        office.storage.untold.add(file.path)
        with pytest.raises(StorageTellsNothingError):
            office.storage.account_that_wrote(file)

        office.storage.failure = CloudStoreUnreachableError("an invented silence")

        with pytest.raises(CloudStoreUnreachableError):
            office.storage.account_that_wrote(file)
