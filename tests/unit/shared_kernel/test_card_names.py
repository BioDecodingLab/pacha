"""How a card folder names its card, by the one rule that Media and the Field register share."""

from pathlib import PurePath, PurePosixPath, PureWindowsPath

import pytest

from pacha.shared_kernel.records import card_named, folder_label


@pytest.mark.parametrize(
    ("folder", "label"),
    [("/cards/CAM03_R4", "CAM03_R4"), ("CAM03_R4", "CAM03_R4"), ("/cards/CAM03_R4/", "CAM03_R4")],
)
def test_the_folders_own_name_names_the_card(folder: str, label: str) -> None:
    assert folder_label(folder) == label


@pytest.mark.parametrize("folder", ["/", "", ".", ".."])
def test_a_folder_without_a_name_cannot_name_a_card(folder: str) -> None:
    with pytest.raises(ValueError, match="no name of its own"):
        folder_label(folder)


def test_a_path_and_its_folders_own_name_give_one_card() -> None:
    # Media names the card from the import's path and the register from the screen's folder.
    assert card_named("/cards/CAM03_R4/") == card_named("CAM03_R4")
    assert card_named("CAM03_R4") != card_named("CAM03_R5")


@pytest.mark.parametrize("folder", ["/", ""])
def test_a_folder_without_a_name_gives_no_card(folder: str) -> None:
    with pytest.raises(ValueError, match="no name of its own"):
        card_named(folder)


# Each system names the same card folder in its own form; the node runs Linux, so each case
# hands folder_label the pure path class of the system that gave the folder (UC-14 E16).
CARD_FOLDERS = [
    pytest.param("E:\\Survey 2026\\CAM03_R4", PureWindowsPath, id="a Windows drive"),
    pytest.param("\\\\files-server\\pacha\\CAM03_R4", PureWindowsPath, id="a Windows share"),
    pytest.param("E:\\Survey 2026\\CAM03_R4\\", PureWindowsPath, id="a Windows trailing «\\»"),
    pytest.param("/Volumes/CARD_A/CAM03_R4", PurePosixPath, id="a macOS volume"),
]


@pytest.mark.parametrize(("folder", "system_path"), CARD_FOLDERS)
def test_each_system_s_form_of_a_card_folder_names_the_card_by_its_own_name(
    folder: str, system_path: type[PurePath]
) -> None:
    label = folder_label(folder, system_path)

    assert label == "CAM03_R4"
    assert card_named(folder, system_path) == card_named("/cards/CAM03_R4")


@pytest.mark.parametrize(
    "folder",
    [
        pytest.param("E:\\", id="a drive root"),
        pytest.param("E:", id="a drive without its root"),
        pytest.param("\\\\files-server\\pacha", id="a share's root"),
    ],
)
def test_a_windows_root_without_a_name_cannot_name_a_card(folder: str) -> None:
    with pytest.raises(ValueError, match="no name of its own"):
        folder_label(folder, PureWindowsPath)
