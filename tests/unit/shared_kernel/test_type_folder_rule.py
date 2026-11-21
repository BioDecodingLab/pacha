"""Tests of the rule that files each record type that a table lists in the folder its line names.

The shared folder must never hold what only coordinators may read (D-354), so the outbox asks
the rule for each record's folder.
"""

from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.services import TypeFolderRule
from tests.support.records import sample_record

SHARED: Final = SharedFolder(folder="shared", shared_by="Highland Nature Trust")
COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="Highland Nature Trust")
THIRD: Final = SharedFolder(folder="restricted", shared_by="Highland Nature Trust")
FOLDERS: Final = {
    FolderKind.SHARED_FOLDER: SHARED,
    FolderKind.COORDINATORS_FOLDER: COORDINATORS,
    FolderKind.THIRD_FOLDER: THIRD,
}
PRIVATE: Final = {"StationForCoordinators": FolderKind.COORDINATORS_FOLDER}


def test_a_listed_type_goes_to_the_folder_its_line_names() -> None:
    rule = TypeFolderRule(FOLDERS, PRIVATE)

    folder = rule.folder_of(sample_record(record_type="StationForCoordinators"))

    assert folder == COORDINATORS


def test_a_type_that_no_line_lists_goes_to_the_shared_folder() -> None:
    rule = TypeFolderRule(FOLDERS, PRIVATE)

    folder = rule.folder_of(sample_record(record_type="Station"))

    assert folder == SHARED


@given(
    table=st.dictionaries(
        st.sampled_from(["Station", "Deployment", "BackupPassword"]), st.sampled_from(FolderKind)
    ),
    record_type=st.sampled_from(["Station", "Deployment", "BackupPassword", "Answer"]),
)
def test_every_record_goes_to_its_listed_folder_or_else_to_the_shared_folder(
    table: dict[str, FolderKind], record_type: str
) -> None:
    rule = TypeFolderRule(FOLDERS, table)

    folder = rule.folder_of(sample_record(record_type=record_type))

    assert folder == FOLDERS[table.get(record_type, FolderKind.SHARED_FOLDER)]


@pytest.mark.parametrize(
    ("folders", "missing"),
    [
        ({FolderKind.SHARED_FOLDER: SHARED}, "CoordinatorsFolder"),
        ({FolderKind.COORDINATORS_FOLDER: COORDINATORS}, "SharedFolder"),
    ],
    ids=["a line names a folder not given", "no shared folder"],
)
def test_a_rule_without_a_folder_that_a_record_may_need_is_refused(
    folders: dict[FolderKind, SharedFolder], missing: str
) -> None:
    with pytest.raises(ValueError, match=f"lack {missing}$"):
        TypeFolderRule(folders, PRIVATE)


def test_a_later_change_of_the_given_table_leaves_the_rule_as_it_was() -> None:
    table = dict(PRIVATE)
    rule = TypeFolderRule(FOLDERS, table)

    table["Station"] = FolderKind.COORDINATORS_FOLDER

    assert rule.folder_of(sample_record(record_type="Station")) == SHARED


def test_a_later_change_of_the_given_folders_leaves_the_rule_as_it_was() -> None:
    folders = dict(FOLDERS)
    rule = TypeFolderRule(folders, PRIVATE)

    folders[FolderKind.COORDINATORS_FOLDER] = SHARED

    assert rule.folder_of(sample_record(record_type="StationForCoordinators")) == COORDINATORS
