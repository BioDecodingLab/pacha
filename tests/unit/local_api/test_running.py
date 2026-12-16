"""The running core's folders follow the folder that this computer keeps (D-354, D-1057).

Before a founding or a sign-up no record has a folder and the exchange reaches none. Once the
folder is kept, a record of a type that only coordinators read goes to the coordinators' folder,
any other to the shared folder, and the exchange sends the shared folder.
"""

from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.core import FOLDER_TABLE
from pacha.local_api.no_record_file_read import OrganisationFolderUnknownError
from pacha.local_api.running import KeptFolderRule, running_parts
from pacha.shared_kernel.dtos import SharedFolder
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.exchange_sources import KeptFolders, ThisComputersKey
from pacha.synchronisation.tables import open_own_file
from tests.support.outside import NO_OUTSIDE
from tests.support.records import sample_record
from tests.support.synchronisation import FakeOrganisationFolders, InMemoryKeyring

_ROOT: Final = "mnt/office/Proyectos/PACHA · Invented Cloud Forest Group"
_SHARED: Final = SharedFolder(folder=f"{_ROOT}/shared", shared_by="")
_COORDINATORS: Final = SharedFolder(folder=f"{_ROOT}/coordinators", shared_by="")


def test_no_record_has_a_folder_before_this_computer_founds_or_joins() -> None:
    rule = KeptFolderRule(FakeOrganisationFolders())

    with pytest.raises(OrganisationFolderUnknownError, match="no folder"):
        rule.folder_of(sample_record())


def test_a_record_for_coordinators_goes_to_their_folder_and_any_other_to_the_shared() -> None:
    rule = KeptFolderRule(FakeOrganisationFolders(root=_ROOT))
    for_coordinators = min(FOLDER_TABLE)

    assert rule.folder_of(sample_record(record_type=for_coordinators)) == _COORDINATORS
    assert rule.folder_of(sample_record(record_type="Answer")) == _SHARED


def test_the_rule_reads_the_folder_that_a_founding_kept_while_the_core_ran() -> None:
    kept = FakeOrganisationFolders()
    rule = KeptFolderRule(kept)

    kept.keep(_ROOT)

    assert rule.folder_of(sample_record()) == _SHARED


def test_the_exchange_reaches_no_folder_before_a_founding_and_the_shared_one_after() -> None:
    kept = FakeOrganisationFolders()
    folders = KeptFolders(kept)
    before = (tuple(folders.written()), tuple(folders.readable()))

    kept.keep(_ROOT)

    assert before == ((), ())
    assert tuple(folders.written()) == (_SHARED,)
    assert tuple(folders.readable()) == (_SHARED,)


def test_a_computer_of_no_organisation_holds_no_key(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        key = ThisComputersKey(own, KeyringSecretStore(InMemoryKeyring())).key()

    assert key is None


def test_the_exchange_checks_uploaded_media_with_the_store_s_hashes_in_the_kept_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    with open_own_file(tmp_path) as own:
        exchange = running_parts(NO_OUTSIDE, None)(own).exchange

    # The one store answers both for the files and for their hashes, and the media go into the
    # organisation's folder that the founding or the joining kept (D-584, D-227).
    assert id(exchange.hashes) == id(exchange.cloud)
    assert isinstance(exchange.kept, KeptOrganisationFolder)
