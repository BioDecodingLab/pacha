"""Integration tests of get_folder_station against Media's real SQLite file (UC-14 main.1).

The query tells which station a card folder's name stands for, and under which name a mapping of
the folder is saved. The answer comes from the pattern and the mappings that Media keeps in its
own file and from the Field register's stations (D-1057). tests/unit/media/test_archive.py checks
the rule itself, name by name.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import FolderStation
from pacha.shared_kernel.errors import InvalidInputError
from tests.support.media_world import STATION, MediaWorld

PATTERN: Final = "{station}_R{revision}"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[MediaWorld]:
    with MediaWorld.open(tmp_path) as opened:
        yield opened


def test_a_saved_pattern_reads_the_code_of_a_registered_station(world: MediaWorld) -> None:
    world.service.save_folder_name_pattern(world.coordinator, PATTERN)

    found = world.service.get_folder_station(world.coordinator, "/cards/CAM03_R4")

    # The fake register holds the station CAM03, which the folder's own name gives.
    assert found == FolderStation(station=STATION, folder_name="CAM03")


def test_a_mapping_under_the_name_it_gives_serves_the_camera_s_later_cards(
    world: MediaWorld,
) -> None:
    world.service.save_folder_name_pattern(world.coordinator, PATTERN)
    first = world.service.get_folder_station(world.coordinator, "/cards/CAM22_R1")

    # She picks the station once, for the camera's first card (UC-14 main.1, V11.1).
    world.service.save_folder_mapping(world.coordinator, first.folder_name, STATION)

    later = [
        world.service.get_folder_station(world.coordinator, f"/cards/{name}").station
        for name in ("CAM22_R1", "CAM22_R2")
    ]
    assert first == FolderStation(station=None, folder_name="CAM22")
    assert later == [STATION, STATION]


def test_a_folder_copied_before_any_pattern_is_mapped_by_its_whole_name(world: MediaWorld) -> None:
    copied = world.service.get_folder_station(world.coordinator, "/cards/Copia de ODD_7")
    world.service.save_folder_mapping(world.coordinator, copied.folder_name, STATION)

    original = world.service.get_folder_station(world.coordinator, "/cards/ODD_7")

    assert copied == FolderStation(station=None, folder_name="ODD_7")
    assert original == FolderStation(station=STATION, folder_name="ODD_7")


def test_a_folder_without_a_name_of_its_own_is_refused(world: MediaWorld) -> None:
    with pytest.raises(InvalidInputError, match="no name of its own") as refused:
        world.service.get_folder_station(world.coordinator, "/")

    # The local API answers 422 at this field, so the import page can ask for the card's folder.
    assert refused.value.location == "card_folder"
