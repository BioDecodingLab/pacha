"""How a card folder names its card, by the one rule that Media and the Field register share."""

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
