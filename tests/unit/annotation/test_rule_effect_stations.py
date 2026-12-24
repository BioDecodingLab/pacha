"""The stations in the effect of a change of the rule, which the rule page shows (UC-37 main.2).

Version 2 of the rule marks the scene's species, and an invented deer has no mark. A fake station
view says where each one was named and which of those stations are protected already.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import StationPositionChange
from pacha.shared_kernel.identifiers import RuleVersionNumber, SpeciesId
from tests.support.annotation import PartitionWorld
from tests.support.rule_contract import RuleScene, bare_parameters
from tests.support.stations import FakeStations


class _Page:
    """The rule page of a coordinator over version 2, with a marked species and a deer."""

    def __init__(self, world: PartitionWorld) -> None:
        self.stations = FakeStations()
        world.stations = self.stations
        world.service = world.wired(world.media)
        self.scene = RuleScene.found(world)
        self.marked = self.scene.species
        self.deer, deer_record = self.scene.species_value("Mazama inventa")
        world.arrive(deer_record)
        world.service.update_consensus_rule(
            self.scene.coordinator,
            RuleVersionNumber(1),
            bare_parameters(sensitive_species=frozenset({self.marked})),
        )
        world.arrive(self.scene.written())

    def changing(self, *sensitive: SpeciesId) -> list[tuple[str, int, int]]:
        """Preview a set of sensitive species and give each station with its two precisions."""
        entered = bare_parameters(sensitive_species=frozenset(sensitive))
        preview = self.scene.world.service.get_rule_preview(self.scene.coordinator, entered)
        return [_parts(each) for each in preview.effect.stations_changing]


def _parts(change: StationPositionChange) -> tuple[str, int, int]:
    return change.station, change.from_km, change.to_km


@pytest.fixture(name="page")
def _page(tmp_path: Path) -> Iterator[_Page]:
    with PartitionWorld.open(tmp_path) as world:
        yield _Page(world)


def test_a_species_that_joins_lists_the_stations_that_nothing_protects_yet(page: _Page) -> None:
    page.stations.give(page.deer, protected=("CAM11",), open_to=("CAM25", "CAM06"))

    assert page.changing(page.marked, page.deer) == [("CAM06", 1, 11), ("CAM25", 1, 11)]


def test_a_species_that_leaves_lists_the_stations_that_stay_protected(page: _Page) -> None:
    page.stations.give(page.marked, protected=("CAM25", "CAM06"), open_to=("CAM07",))

    assert page.changing() == [("CAM06", 11, 11), ("CAM25", 11, 11)]


def test_a_species_that_joins_as_another_leaves_lists_each_station_once(page: _Page) -> None:
    page.stations.give(page.marked, protected=("CAM06", "CAM11"))
    page.stations.give(page.deer, protected=("CAM11",), open_to=("CAM08",))

    assert page.changing(page.deer) == [("CAM06", 11, 11), ("CAM08", 1, 11), ("CAM11", 11, 11)]


def test_a_species_whose_mark_does_not_change_lists_no_station(page: _Page) -> None:
    page.stations.give(page.marked, protected=("CAM06",), open_to=("CAM07",))
    page.stations.give(page.deer, open_to=("CAM08",))

    assert page.changing(page.marked) == []
