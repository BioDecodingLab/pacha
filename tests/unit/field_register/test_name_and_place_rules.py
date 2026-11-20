"""Unit and property tests of the rules that shape the survey queries and the close names."""

from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.rules import (
    UndoBlocker,
    UndoChange,
    close_names,
    edit_distance,
    extent_of,
    free_name_like,
    generalise_protected,
    keyed,
)
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.values import Extent

_NAMES = st.text(alphabet="abcxyz ", max_size=12)
_POSITIONS = st.builds(Position, latitude=st.floats(-90, 90), longitude=st.floats(-180, 180))


def test_a_replaced_letter_makes_reconix_close_to_reconyx() -> None:
    assert close_names("Reconix", {"Reconyx", "Bushnell", "Browning"}) == ["Reconyx"]


def test_case_and_spaces_alone_make_a_name_close() -> None:
    assert close_names("reconyx ", {"Reconyx"}) == ["Reconyx"]


def test_a_name_recorded_exactly_as_typed_is_no_other_name() -> None:
    assert close_names("Reconyx", {"Reconyx"}) == []


def test_two_edits_make_a_short_name_far_and_a_long_name_close() -> None:
    assert close_names("Bushnal", {"Bushnell"}) == []
    assert close_names("Owl Rige Trst", {"Owl Ridge Trust"}) == ["Owl Ridge Trust"]


def test_the_closest_name_comes_first_then_by_name() -> None:
    assert close_names("Hyperfire 3", {"HyperFire 3", "HyperFire 2", "HyperFire 4"}) == [
        "HyperFire 3",
        "HyperFire 2",
        "HyperFire 4",
    ]


def test_a_swap_of_two_neighbours_counts_as_one_edit() -> None:
    assert edit_distance("Recoynx", "Reconyx") == 1


@given(_NAMES, _NAMES)
def test_the_distance_is_symmetric_and_zero_only_between_equal_texts(a: str, b: str) -> None:
    assert edit_distance(a, b) == edit_distance(b, a)
    assert (edit_distance(a, b) == 0) == (a == b)
    assert edit_distance(a, b) <= max(len(a), len(b))


@given(_NAMES, _NAMES)
def test_closeness_holds_both_ways(a: str, b: str) -> None:
    assert (b in close_names(a, {b})) == (a in close_names(b, {a}))


@given(st.floats(-90, 90), st.floats(-180, 180))
def test_a_protected_position_has_one_decimal_and_moves_less_than_a_twentieth_degree(
    latitude: float, longitude: float
) -> None:
    shown = generalise_protected(Position(latitude=latitude, longitude=longitude))
    assert round(shown.latitude, 1) == shown.latitude
    assert abs(shown.latitude - latitude) <= 0.05 + 1e-9
    assert abs(shown.longitude - longitude) <= 0.05 + 1e-9


def test_two_stations_give_a_rectangle_whose_corners_mix_their_coordinates() -> None:
    ridge = Position(latitude=-0.60, longitude=-78.30)
    gully = Position(latitude=-0.62, longitude=-78.28)
    assert extent_of([ridge, gully]) == Extent(south=-0.62, west=-78.30, north=-0.60, east=-78.28)


def test_no_position_gives_no_area() -> None:
    assert extent_of([]) is None


@given(st.lists(_POSITIONS, min_size=1, max_size=8))
def test_the_rectangle_holds_every_position_and_each_side_touches_one(
    positions: list[Position],
) -> None:
    extent = extent_of(positions)
    assert extent is not None
    latitudes = {position.latitude for position in positions}
    longitudes = {position.longitude for position in positions}
    assert all(extent.south <= latitude <= extent.north for latitude in latitudes)
    assert all(extent.west <= longitude <= extent.east for longitude in longitudes)
    assert {extent.south, extent.north} <= latitudes
    assert {extent.west, extent.east} <= longitudes


def test_the_proposed_name_skips_the_names_already_taken() -> None:
    assert free_name_like("Piloto 2024", {"Piloto 2024"}) == "Piloto 2024 (restaurada)"
    taken = {"Piloto 2024", "Piloto 2024 (restaurada)", "Piloto 2024 (restaurada 2)"}
    assert free_name_like("Piloto 2024", taken) == "Piloto 2024 (restaurada 3)"


def test_a_key_carries_its_value_after_a_colon() -> None:
    assert keyed(UndoChange.DELETED_AGAIN) == "deleted_again"
    assert keyed(UndoBlocker.DEPLOYMENT_ADDED, "LOM05") == "deployment_added:LOM05"
