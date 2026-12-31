"""The names of the organisation's folders and their paths on this computer, in both forms.

Every part of the exchange works with names alone, so a name that turned into another folder's path
would send a restricted record into the wrong folder (D-581, D-354).
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    ORGANISATION_FOLDER,
    SHARED_FOLDER,
    THIRD_FOLDER,
)
from pacha.synchronisation.folder_paths import (
    FolderPaths,
    LoneFolders,
    WholeFolder,
    paths_through,
)

_DRIVE = "pacha-drive-0123456789abcdef"
_PART = st.text("abcñ· 01", min_size=1, max_size=8)
_FOLDER = st.sampled_from([SHARED_FOLDER, COORDINATORS_FOLDER, THIRD_FOLDER])
_INSIDE = st.lists(_PART, max_size=3)
# A storage gives each folder an identifier of its own, so no two lone folders share a path.
_LONE = st.lists(_PART, min_size=3, max_size=3, unique=True).map(
    lambda ids: LoneFolders(*(f"{_DRIVE}/{each}" for each in ids))
)
_PATHS = st.builds(WholeFolder, _PART.map(lambda part: f"mnt/{part}")) | _LONE


@given(paths=_PATHS, folder=_FOLDER, inside=_INSIDE)
def test_the_name_of_a_path_is_the_name_that_gave_the_path(
    paths: FolderPaths, folder: str, inside: list[str]
) -> None:
    name = "/".join([folder, *inside, "file"])

    path = paths.path_of(name)

    assert path is not None
    assert paths.name_of(path) == name


@given(paths=_LONE, inside=_INSIDE)
def test_each_lone_folder_opens_at_a_path_of_its_own(paths: LoneFolders, inside: list[str]) -> None:
    folders = (SHARED_FOLDER, COORDINATORS_FOLDER, THIRD_FOLDER)

    opened = {paths.path_of("/".join([folder, *inside])) for folder in folders}

    assert len(opened) == len(folders)


@pytest.mark.parametrize(
    "name", [ORGANISATION_FOLDER, COORDINATORS_FOLDER, f"{THIRD_FOLDER}/records", "shared2/records"]
)
def test_a_computer_that_reaches_shared_alone_knows_no_path_of_another_folder(name: str) -> None:
    assert LoneFolders(f"{_DRIVE}/1AbC").path_of(name) is None


@given(paths=_LONE)
def test_the_shared_folder_stands_for_an_organisation_of_lone_folders(paths: LoneFolders) -> None:
    # Every member reads this folder, so a question about the storage always has an answer.
    assert paths.path_in_storage == paths.shared


def test_a_path_outside_every_lone_folder_keeps_its_text() -> None:
    paths = LoneFolders("remote/1AbC")

    # «1AbCd» starts with the text of «1AbC», and it names another folder of the storage.
    assert paths.name_of("remote/1AbCd/records") == "remote/1AbCd/records"


@pytest.mark.parametrize(
    ("shared_folder", "paths"),
    [
        ("Z:/PACHA · Ridge/shared", WholeFolder("Z:/PACHA · Ridge")),
        (
            "pacha-drive-0123456789abcdef/1AbC/shared",
            WholeFolder("pacha-drive-0123456789abcdef/1AbC"),
        ),
        ("pacha-drive-0123456789abcdef/1AbC", LoneFolders(f"{_DRIVE}/1AbC")),
        ("mnt/office/not-shared", LoneFolders("mnt/office/not-shared")),
        ("shared", LoneFolders("shared")),
    ],
    ids=[
        "network drive",
        "whole web folder",
        "lone web folder",
        "name that ends alike",
        "no parent",
    ],
)
def test_only_a_path_that_ends_in_shared_has_the_whole_folder_around_it(
    shared_folder: str, paths: FolderPaths
) -> None:
    assert paths_through(shared_folder) == paths
    assert paths.path_of(SHARED_FOLDER) == shared_folder
