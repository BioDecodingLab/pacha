"""Unit tests of the plain files of the coordinators' folder, over the fake cloud store.

The files lie beside the shared folder that the computer writes (D-779), and every failure of
the store reaches the caller as a CloudStoreError that is also a ConnectionError, so the local
API answers 503 and a module that may not import Synchronisation still catches it (C14 of
D-1066).
"""

from typing import TYPE_CHECKING, Final

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.synchronisation.adapters.coordinator_files import (
    CoordinatorFiles,
    CoordinatorFilesUnreachableError,
)
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import CloudStoreError
from tests.support.synchronisation import FakeCloudStore

if TYPE_CHECKING:
    from collections.abc import Callable

SHARED: Final = SharedFolder(folder="Drive/Invented Group/shared", shared_by="the founder")


def test_a_file_lies_in_the_coordinators_folder_beside_the_shared_one() -> None:
    cloud = FakeCloudStore()
    files = CoordinatorFiles(cloud, FolderList((SHARED,)))

    files.write("app.json", b"{}")
    read = files.read("app.json")
    files.remove("app.json")
    files.remove("app.json")

    assert (read, files.read("app.json"), sorted(cloud.folders)) == (
        b"{}",
        None,
        ["Drive", "Drive/Invented Group", "Drive/Invented Group/coordinators"],
    )


@pytest.mark.parametrize("act", ["read", "write", "remove"])
def test_a_store_that_does_not_answer_fails_as_both_errors(act: str) -> None:
    files = CoordinatorFiles(FakeCloudStore(unreachable=True), FolderList((SHARED,)))
    call: Callable[[], object] = {
        "read": lambda: files.read("app.json"),
        "write": lambda: files.write("app.json", b"{}"),
        "remove": lambda: files.remove("app.json"),
    }[act]

    with pytest.raises(CoordinatorFilesUnreachableError) as raised:
        call()

    assert isinstance(raised.value, CloudStoreError)
    assert isinstance(raised.value, ConnectionError)


def test_a_computer_of_no_organisation_reaches_no_coordinators_folder() -> None:
    files = CoordinatorFiles(FakeCloudStore(), FolderList(()))

    with pytest.raises(CoordinatorFilesUnreachableError, match="no folder of an organisation"):
        files.read("app.json")
