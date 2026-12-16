"""The rules that draw the held-back stations of a dataset version, one test for each rule.

The scopes are invented: twenty stations of ten tracks give the four held-back stations of the
use case's main flow, and smaller scopes give each exception (UC-08 main.2, E2, E3, E5, E6, E7, V4;
D-556, D-627).
"""

import dataclasses
import itertools
from collections.abc import Callable, Mapping

import pytest

from pacha.models.datasets import (
    DatasetSettings,
    HabitatNumber,
    KeptSplit,
    LocalityNumber,
    Placement,
    Split,
    SplitCheck,
    StationContent,
    UnitKey,
    draw_of,
    draw_split,
    extend_split,
    group_draw_of,
    manifest_hash,
    next_number,
    scope_key,
    seed_of,
)
from pacha.shared_kernel.identifiers import StationId
from tests.support.datasets import SURVEY, request, station, station_id

_SETTINGS = DatasetSettings()
_STREAM = UnitKey("stream")


def _draw(
    stations: list[StationContent], settings: DatasetSettings = _SETTINGS, seed: int = 7
) -> tuple[frozenset[int], int, tuple[SplitCheck, ...]]:
    """Draw and give the numbers of the held-back stations, the draws made and the failed checks."""
    split = draw_split(stations, settings, seed)
    held = frozenset(n for n in range(1, 99) if station_id(n) in split.held_back)
    return held, split.draws_made, split.failed_checks


def _stations(count: int, tracks: int = 10) -> list[StationContent]:
    return [station(n, tracks=tracks) for n in range(1, count + 1)]


def test_a_fifth_of_the_tracks_goes_to_the_test_in_whole_stations() -> None:
    held, draws, failed = _draw(_stations(20))

    assert len(held) == 4  # 40 of 200 tracks, in whole stations of ten.
    assert draws >= 1
    assert not failed


def test_the_same_scope_gives_the_same_split_whoever_draws_it() -> None:
    stations = _stations(20)

    first = draw_split(stations, _SETTINGS, 7)
    again = draw_split(list(reversed(stations)), _SETTINGS, 7)

    assert first == again


def test_a_new_line_draws_afresh_from_an_order_of_its_own() -> None:
    scope = scope_key(request())

    first = seed_of(scope, _SETTINGS, 1)
    second = seed_of(scope, _SETTINGS, 2)

    assert first != second
    assert draw_split(_stations(20), _SETTINGS, first) != draw_split(
        _stations(20), _SETTINGS, second
    )


def test_the_scope_key_ignores_what_the_version_holds_and_keeps_what_it_draws_from() -> None:
    narrower = request(target_fields=frozenset())

    assert scope_key(narrower) == scope_key(request())
    assert scope_key(request()) != scope_key(
        request(scope=request().scope.model_copy(update={"surveys": frozenset()}))
    )


@pytest.mark.parametrize("stations", [0, 1, 2])
def test_a_scope_with_fewer_stations_than_the_minimum_has_no_fair_split(stations: int) -> None:
    split = draw_split(_stations(stations), _SETTINGS, 7)

    assert not split.fair_split
    assert split.held_back == frozenset()
    assert not split.placements
    assert split.draws_made == 0  # No draw can hold back stations that the scope lacks.


def test_four_stations_of_the_scenario_of_e3_have_no_fair_split_and_no_draw_is_made() -> None:
    # The pilot survey of UC-08 E3: 97 tracks, so about 19 are held back, and the two smallest
    # stations already hold 40 together, so no order reaches the three stations that are required.
    stations = [station(n, tracks=tracks) for n, tracks in enumerate([31, 26, 22, 18], start=1)]

    split = draw_split(stations, _SETTINGS, 7)

    assert not split.fair_split
    assert split.held_back == frozenset()
    assert not split.placements
    assert split.draws_made == 0  # PACHA finds before drawing that no draw can pass (E3.1).


def test_the_smallest_stations_that_hold_the_share_exactly_leave_no_draw_that_can_pass() -> None:
    # The share is 20 of 100 tracks, and the two smallest stations hold 10 and 10: a draw stops
    # at the second station at the latest, so it never holds back a third (UC-08 E3.1).
    stations = [station(n, tracks=tracks) for n, tracks in enumerate([10, 10, 30, 50], start=1)]

    split = draw_split(stations, _SETTINGS, 7)

    assert not split.fair_split
    assert split.draws_made == 0


def test_a_scope_whose_smallest_stations_hold_less_than_the_share_still_runs_the_search() -> None:
    # The two smallest stations hold 19 of the 20 tracks of the share, so an order exists that
    # holds back three stations, but each such draw holds more than half of the test at one
    # station, and the search runs through every draw (UC-08 E3).
    stations = [station(n, tracks=tracks) for n, tracks in enumerate([9, 10, 32, 49], start=1)]
    settings = dataclasses.replace(_SETTINGS, draw_cap=50)

    split = draw_split(stations, settings, 7)

    assert not split.fair_split
    assert split.draws_made == settings.draw_cap


def test_the_minimum_itself_is_enough_where_the_other_checks_pass() -> None:
    settings = dataclasses.replace(
        _SETTINGS, test_share=0.7
    )  # 21 of 30 tracks: all three stations.

    held, _, failed = _draw(_stations(3), settings)

    assert held == {1, 2, 3}
    assert not failed


def test_a_draw_that_holds_back_one_unit_fewer_than_the_minimum_is_drawn_again() -> None:
    # Two stations of 25 tracks and ten of 15 make a test of 40 of 200 tracks. Two stations of 25
    # tracks reach the target of 40 together, and each holds exactly half, so a draw that orders
    # them first fails only the minimum of three units (UC-08 main.2, D-556).
    stations = [station(n, tracks=25 if n <= 2 else 15) for n in range(1, 13)]

    splits = [draw_split(stations, _SETTINGS, seed) for seed in range(20)]

    assert all(split.fair_split and not split.failed_checks for split in splits)
    assert all(len(split.held_back) >= _SETTINGS.minimum_held_back_stations for split in splits)
    assert any(split.draws_made > 1 for split in splits)  # Some first draw stopped at two units.


def test_no_station_may_hold_more_than_half_of_the_test_tracks() -> None:
    stations = [station(1, tracks=100), *(station(n, tracks=1) for n in range(2, 11))]
    settings = dataclasses.replace(_SETTINGS, draw_cap=50)

    split = draw_split(stations, settings, 7)

    # The big station must go to the test to reach a fifth of the tracks, and then it holds nearly
    # all of them, so no draw passes the check and the scope has no fair split (UC-08 E3).
    assert not split.fair_split
    assert split.draws_made == settings.draw_cap


def _three_stations_all_held_back(tracks: tuple[int, int, int]) -> tuple[Split, DatasetSettings]:
    """Draw three stations at a share that holds all of them back, whatever the order.

    Four fifths of the tracks are more than the two largest stations hold together, so every
    order stops only after its third station, and the draw's only open question is the check
    that no station holds more than half of the test (UC-08 main.2, D-556).
    """
    settings = dataclasses.replace(_SETTINGS, test_share=0.8, draw_cap=20)
    stations = [station(n, tracks=held) for n, held in enumerate(tracks, start=1)]
    return draw_split(stations, settings, 7), settings


def test_a_station_that_holds_exactly_half_of_the_test_tracks_passes_the_check() -> None:
    # The first station holds 10 of the 20 tracks of the test, which is half and no more.
    split, _ = _three_stations_all_held_back((10, 5, 5))

    assert split.fair_split
    assert split.held_back == {station_id(n) for n in (1, 2, 3)}
    assert not split.failed_checks
    assert split.draws_made == 1


def test_a_station_that_holds_one_track_over_half_of_the_test_tracks_fails_every_draw() -> None:
    # The first station holds 11 of the 21 tracks of the test, half a track over half. Every
    # order holds back the same three stations, so every draw fails and no fair split remains.
    split, settings = _three_stations_all_held_back((11, 5, 5))

    assert not split.fair_split
    assert split.held_back == frozenset()
    assert split.draws_made == settings.draw_cap


def _one_category_at_one_station(tracks: int) -> list[StationContent]:
    """Build a scope of 200 tracks where the first station alone records category 9.

    The other stations record category 1 and hold 5 tracks each, the last of them what remains.
    At a share of a quarter the test takes 50 tracks, and half of the test is 25 tracks.
    """
    others = 200 - tracks
    fives, rest = divmod(others, 5)
    return [
        station(1, tracks=tracks, categories=[9]),
        *(station(n, tracks=5, categories=[1]) for n in range(2, fives + 2)),
        *([station(fives + 2, tracks=rest, categories=[1])] if rest else []),
    ]


_A_QUARTER = dataclasses.replace(_SETTINGS, test_share=0.25)


def test_a_station_that_holds_exactly_half_of_the_test_is_placeable() -> None:
    # A draw may hold back the first station with others that bring the test to 50 tracks or
    # more, so the station holds half of it or less, and its category must be tested there.
    stations = _one_category_at_one_station(25)

    for seed in range(10):
        held, _, failed = _draw(stations, _A_QUARTER, seed)
        assert 1 in held
        assert not failed


def test_a_station_that_holds_one_track_over_half_of_the_test_cannot_be_placed() -> None:
    # The first station holds 26 tracks, so it holds more than half of a test of 50 tracks in any
    # draw that stops there. Its category leaves the check, and the draw need not hold it back
    # (UC-08 E2). A category kept in the check would force every passing split to hold it back.
    stations = _one_category_at_one_station(26)

    results = [_draw(stations, _A_QUARTER, seed) for seed in range(10)]

    assert all(not failed for _, _, failed in results)
    assert any(1 not in held for held, _, _ in results)


def test_a_category_recorded_only_at_large_stations_leaves_the_check() -> None:
    # The guan lives only at stations 1 and 2, of 30 tracks each; the test takes about 30 tracks
    # of 150, so either would hold more than half of it (UC-08 E2).
    stations = [
        station(1, tracks=30, categories=[9]),
        station(2, tracks=30, categories=[9]),
        *(station(n, tracks=10, categories=[1]) for n in range(3, 10)),
    ]

    held, _, failed = _draw(stations)

    assert not held & {1, 2}
    assert not failed


def test_a_category_that_a_small_station_records_is_tested_at_a_held_back_station() -> None:
    stations = [station(n, categories=[n] if n == 5 else [1]) for n in range(1, 13)]

    for seed in range(30):
        held, _, failed = _draw(stations, seed=seed)
        assert 5 in held or failed == (SplitCheck.CATEGORIES,)


def test_the_held_back_stations_stand_in_every_habitat_where_they_can() -> None:
    stations = [station(n, habitat=HabitatNumber(1 if n % 2 else 2)) for n in range(1, 13)]

    for seed in range(30):
        held, _, failed = _draw(stations, seed=seed)
        assert {n % 2 for n in held} == {0, 1} or SplitCheck.HABITATS in failed


def test_stations_of_one_unit_go_to_one_side_of_the_split_together() -> None:
    stations = [
        *(station(n, unit=_STREAM) for n in (1, 2)),
        *(station(n) for n in range(3, 13)),
    ]

    for seed in range(40):
        split = draw_split(stations, _SETTINGS, seed)
        assert (station_id(1) in split.held_back) == (station_id(2) in split.held_back)
        groups = {p.station: p.group for p in split.placements}
        assert groups[station_id(1)] == groups[station_id(2)]


def _habitat(number: int, place: int) -> StationContent:
    """Build a station of ten tracks that stands in the habitat with that number."""
    return station(number, habitat=HabitatNumber(place))


def _locality(number: int, place: int) -> StationContent:
    """Build a station of ten tracks that stands in the locality with that number."""
    return station(number, locality=LocalityNumber(place))


_PLACES = [pytest.param(_habitat, id="habitat"), pytest.param(_locality, id="locality")]
_Standing = Callable[[int, int], StationContent]


def _units_held(stations: list[StationContent], held: frozenset[StationId]) -> int:
    """Count the units that a draw holds back, which UC-08 E5.1 counts as one station each."""
    return len({found.unit for found in stations if found.station in held})


@pytest.mark.parametrize("singles", [5, 8])
def test_two_cameras_of_one_unit_never_count_as_two_places(singles: int) -> None:
    # The unit of two cameras holds 10 tracks, like each single station, so the two smallest units
    # hold 20 tracks and reach the share at once. Counted as cameras, the two smallest would hold
    # 10 and not reach it (UC-08 E5.1, E3.1).
    stations = [
        *(station(n, tracks=5, unit=_STREAM) for n in (1, 2)),
        *(station(n) for n in range(3, 3 + singles)),
    ]

    split = draw_split(stations, _SETTINGS, 7)

    assert not split.fair_split
    assert split.draws_made == 0


def test_a_draw_that_holds_back_the_minimum_of_units_passes_with_a_unit_among_them() -> None:
    # A share of 0.3 asks for 27 of 90 tracks, which three units reach and two do not.
    stations = [
        *(station(n, tracks=5, unit=_STREAM) for n in (1, 2)),
        *(station(n) for n in range(3, 11)),
    ]
    settings = dataclasses.replace(_SETTINGS, test_share=0.3)

    for seed in range(20):
        split = draw_split(stations, settings, seed)
        assert split.fair_split
        assert not split.failed_checks
        assert _units_held(stations, split.held_back) == 3


def test_a_scope_of_two_units_has_no_fair_split_however_many_stations_it_holds() -> None:
    stations = [
        *(station(n, unit=UnitKey("north")) for n in range(1, 5)),
        *(station(n, unit=UnitKey("south")) for n in range(5, 9)),
    ]

    split = draw_split(stations, _SETTINGS, 7)

    assert not split.fair_split
    assert split.draws_made == 0  # The scope lacks the units, so no draw is made (UC-08 E3).


@pytest.mark.parametrize("standing_in", _PLACES)
def test_the_held_back_stations_reach_a_place_that_only_one_station_stands_in(
    standing_in: _Standing,
) -> None:
    # Eleven stations stand in place 1 and one in place 2, so a draw of three stations passes
    # only where it holds back that one (UC-08 main.2, D-627).
    stations = [
        *(standing_in(n, 1) for n in range(1, 12)),
        standing_in(12, 2),
    ]

    for seed in range(30):
        held, _, failed = _draw(stations, seed=seed)
        assert 12 in held
        assert not failed


@pytest.mark.parametrize(
    ("standing_in", "check"),
    [(_habitat, SplitCheck.HABITATS), (_locality, SplitCheck.LOCALITIES)],
    ids=["habitat", "locality"],
)
def test_a_draw_fails_the_check_of_a_place_that_it_does_not_reach(
    standing_in: _Standing, check: SplitCheck
) -> None:
    # Station 12 is the only one of its place and the draw cap is one, so the first draw fails
    # unless it holds station 12 back; seeds whose first draw misses it list the check.
    stations = [
        *(standing_in(n, 1) for n in range(1, 12)),
        standing_in(12, 2),
    ]
    settings = dataclasses.replace(_SETTINGS, draw_cap=1)

    results = [_draw(stations, settings, seed) for seed in range(40)]

    assert any(12 in held and not failed for held, _, failed in results)
    assert any(12 not in held and failed == (check,) for held, _, failed in results)


@pytest.mark.parametrize("standing_in", _PLACES)
def test_a_draw_needs_only_as_many_places_as_it_holds_back_stations(
    standing_in: _Standing,
) -> None:
    # Twenty stations stand in five places, and a draw holds back four stations, so no draw can
    # reach the fifth place and the use case asks for the places «where they can be».
    stations = [standing_in(n, n % 5) for n in range(1, 21)]

    held, draws, failed = _draw(stations)

    assert len(held) == 4
    assert len({n % 5 for n in held}) == 4
    assert not failed
    assert draws < 100  # The search stops at the first pass, never at the cap of 100,000.


def test_a_place_that_only_a_station_too_large_to_hold_back_stands_in_is_not_a_place_to_reach() -> (
    None
):
    # Station 10 holds more than half of a test of 26 tracks, so no draw may count on it, and its
    # locality 3 is no place that a draw must reach; station 9 is the only one in locality 2.
    stations = [
        *(station(n, locality=LocalityNumber(1)) for n in range(1, 9)),
        station(9, locality=LocalityNumber(2)),
        station(10, tracks=15, locality=LocalityNumber(3)),
    ]
    settings = dataclasses.replace(_SETTINGS, test_share=0.25)

    for seed in range(30):
        held, _, failed = _draw(stations, settings, seed)
        assert 9 in held
        assert not failed


def test_the_first_draw_that_fails_only_the_categories_wins_over_one_that_fails_more() -> None:
    # Four categories stand at one station each and a draw holds back three stations, so every
    # draw fails the categories; a draw that also misses a habitat must not win (UC-08 E7.3).
    stations = [
        station(n, habitat=HabitatNumber(1 if n % 2 else 2), categories=[n] if n <= 4 else ())
        for n in range(1, 13)
    ]
    settings = dataclasses.replace(_SETTINGS, draw_cap=200)

    for seed in range(20):
        held, draws, failed = _draw(stations, settings, seed)
        assert failed == (SplitCheck.CATEGORIES,)
        assert {n % 2 for n in held} == {0, 1}
        assert draws == settings.draw_cap  # The search made every draw before it settled.


def test_every_station_gets_one_place_and_the_held_back_ones_are_group_one() -> None:
    split = draw_split(_stations(20), _SETTINGS, 7)

    placed = [p.station for p in split.placements]
    assert sorted(placed, key=str) == sorted((station_id(n) for n in range(1, 21)), key=str)
    assert {p.station for p in split.placements if p.group == 1} == split.held_back
    assert sorted(p.draw_order for p in split.placements) == list(range(1, 21))
    assert all(p.draw is None for p in split.placements)


def test_the_other_stations_are_dealt_into_four_groups_of_four() -> None:
    split = draw_split(_stations(20), _SETTINGS, 7)

    sizes = [sum(p.group == group for p in split.placements) for group in range(1, 6)]

    assert sizes == [4, 4, 4, 4, 4]


def test_a_category_at_two_stations_stands_in_two_groups() -> None:
    stations = [station(n, categories=[7] if n in (5, 6) else [1]) for n in range(1, 13)]

    for seed in range(20):
        split = draw_split(stations, _SETTINGS, seed)
        groups = {p.station: p.group for p in split.placements}
        # Two held-back stations both stand in group 1, which no deal can change (D-658).
        assert groups[station_id(5)] != groups[station_id(6)] or groups[station_id(5)] == 1


def test_a_kept_split_keeps_its_places_and_gives_a_new_station_its_own_draw() -> None:
    parent = draw_split(_stations(12), _SETTINGS, 7)
    kept = KeptSplit(parent.seed, parent.placements)
    new = station(13)

    split = extend_split([*_stations(12), new], _SETTINGS, kept)

    by_station = {p.station: p for p in split.placements}
    assert all(by_station[p.station] == p for p in parent.placements)
    placed = by_station[station_id(13)]
    assert placed.draw == draw_of(parent.seed, station_id(13))
    assert placed.draw >= _SETTINGS.test_share  # Station 13 draws above the share, so it trains.
    assert placed.group == group_draw_of(parent.seed, station_id(13))
    assert placed.draw_order == len(parent.placements) + 1
    assert split.seed == parent.seed
    assert split.draws_made == 0
    assert parent.held_back <= split.held_back


def _kept_of_twenty() -> KeptSplit:
    """Give the split that stations 1 to 20 kept: 1 to 4 held back, then four to each group."""
    return KeptSplit(
        7,
        tuple(Placement(station_id(n), 1 if n <= 4 else 2 + (n - 5) // 4, n) for n in range(1, 21)),
    )


def _new_stations(*, drawn_to_test: bool, count: int, above: int = 100) -> list[int]:
    """Give the numbers of new stations whose own draw falls below the share, or does not."""
    numbers = (
        n
        for n in range(above + 1, above + 200)
        if (draw_of(7, station_id(n)) < _SETTINGS.test_share) == drawn_to_test
    )
    return list(itertools.islice(numbers, count))


def _grown(units: Mapping[int, UnitKey], new: Mapping[int, UnitKey | None]) -> list[StationContent]:
    """Give the twenty kept stations and the new ones, each in the unit that a mapping names.

    Args:
        units: The unit of each kept station that shares one, by the station's number.
        new: The new stations by number, each in its unit, or alone when its unit is None.

    Returns:
        The stations of the scope.
    """
    return [
        *(station(n, unit=units.get(n, UnitKey(f"kept {n}"))) for n in range(1, 21)),
        *(station(n, unit=unit) for n, unit in new.items()),
    ]


def _placed(split: Split, number: int) -> Placement:
    """Give the placement of the station that a test names by its number."""
    return {p.station: p for p in split.placements}[station_id(number)]


def test_a_new_station_of_a_kept_unit_follows_its_unit_mate_to_the_test() -> None:
    (number,) = _new_stations(drawn_to_test=False, count=1)  # Its own draw says training.
    stations = _grown({1: _STREAM}, {number: _STREAM})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    placed = _placed(split, number)
    assert placed.group == 1  # Station 1 stands in the test.
    assert placed.follows == station_id(1)
    assert placed.draw == draw_of(7, station_id(number))  # The reason sits beside the draw.
    assert station_id(number) in split.held_back


def test_a_new_station_of_a_kept_unit_follows_its_unit_mate_to_training() -> None:
    (number,) = _new_stations(drawn_to_test=True, count=1)  # Its own draw says the test.
    stations = _grown({9: _STREAM}, {number: _STREAM})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    placed = _placed(split, number)
    assert placed.group == 3  # Station 9 stands in the third group of the kept split.
    assert placed.follows == station_id(9)
    assert station_id(number) not in split.held_back


def test_a_new_station_follows_the_unit_mate_that_the_older_draw_placed_first() -> None:
    (number,) = _new_stations(drawn_to_test=False, count=1)
    stations = _grown({3: _STREAM, 6: _STREAM}, {number: _STREAM})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    placed = _placed(split, number)
    assert placed.follows == station_id(3)  # The older draw placed station 3 before station 6.
    assert placed.group == 1


def test_a_lone_new_station_whose_draw_falls_below_the_share_joins_the_test() -> None:
    # The scene of UC-08 V4.2: a station set up since draws below one in five and goes to the test,
    # with no unit-mate to follow (D-630, D-660).
    (number,) = _new_stations(drawn_to_test=True, count=1)
    stations = _grown({}, {number: None})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    placed = _placed(split, number)
    assert placed.group == 1
    assert placed.follows is None
    assert placed.draw == draw_of(7, station_id(number))
    assert station_id(number) in split.held_back
    assert split.held_back == {station_id(n) for n in [*range(1, 5), number]}


def _closest_to_the_share(*, below: bool) -> int:
    """Give the number of the new station whose draw lies closest to the share on one side of it."""
    drawn = {n: draw_of(7, station_id(n)) for n in range(101, 1_101)}
    on_side = {n: draw for n, draw in drawn.items() if (draw < _SETTINGS.test_share) == below}
    pick = max if below else min
    return pick(on_side, key=lambda n: on_side[n])


@pytest.mark.parametrize("side", ["below", "above"])
def test_a_lone_new_station_goes_to_the_test_exactly_when_its_draw_falls_below_the_share(
    side: str,
) -> None:
    below = side == "below"
    number = _closest_to_the_share(below=below)
    stations = _grown({}, {number: None})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    placed = _placed(split, number)
    assert placed.group == (1 if below else group_draw_of(7, station_id(number)))
    assert (station_id(number) in split.held_back) == below
    assert placed.follows is None


def test_the_share_of_the_settings_decides_where_a_new_station_goes() -> None:
    number = next(n for n in range(101, 1_101) if 0.25 < draw_of(7, station_id(n)) < 0.35)
    stations = _grown({}, {number: None})
    wider = dataclasses.replace(_SETTINGS, test_share=0.4)

    on_the_usual_share = extend_split(stations, _SETTINGS, _kept_of_twenty())
    on_a_wider_share = extend_split(stations, wider, _kept_of_twenty())

    assert _placed(on_the_usual_share, number).group > 1
    assert _placed(on_a_wider_share, number).group == 1


def test_a_group_draw_lies_in_two_to_five_repeats_and_reaches_every_group() -> None:
    drawn = [group_draw_of(7, station_id(n)) for n in range(1, 201)]

    assert drawn == [group_draw_of(7, station_id(n)) for n in range(1, 201)]
    assert set(drawn) == {2, 3, 4, 5}
    assert all(drawn.count(group) >= 25 for group in (2, 3, 4, 5))  # 50 expected from 200 draws.


def test_a_new_station_that_trains_joins_the_group_that_its_own_draw_picks() -> None:
    numbers = _new_stations(drawn_to_test=False, count=8)
    stations = _grown({}, dict.fromkeys(numbers))

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    drawn = [_placed(split, n).group for n in numbers]
    assert drawn == [group_draw_of(7, station_id(n)) for n in numbers]
    # Taking the lightest group in turn would give 2, 3, 4, 5, 2, 3, 4, 5 (UC-08 V4.2).
    assert drawn != [2, 3, 4, 5, 2, 3, 4, 5]
    assert all(_placed(split, n).follows is None for n in numbers)
    # The same stations listed the other way give the same groups, whoever draws (D-556).
    again = extend_split(list(reversed(stations)), _SETTINGS, _kept_of_twenty())
    assert [_placed(again, n).group for n in numbers] == drawn


def test_a_station_that_follows_takes_its_unit_mates_group_and_not_the_group_of_its_own_draw() -> (
    None
):
    own_draw_is_not_the_second_group = (
        n
        for n in _new_stations(drawn_to_test=False, count=40)
        if group_draw_of(7, station_id(n)) != 2
    )
    follower = next(own_draw_is_not_the_second_group)
    stations = _grown({5: _STREAM}, {follower: _STREAM})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    assert _placed(split, follower).group == 2  # Station 5 stands in the second group.
    assert _placed(split, follower).follows == station_id(5)


def test_new_stations_of_one_unit_draw_once_and_the_others_follow_the_first() -> None:
    (first,) = _new_stations(drawn_to_test=False, count=1)
    others = _new_stations(drawn_to_test=True, count=2, above=first)  # Each would go to the test.
    stations = _grown({}, dict.fromkeys([first, *others], UnitKey("fresh")))

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    leader = _placed(split, first)
    assert leader.follows is None
    assert leader.group == group_draw_of(7, station_id(first))  # Its own draw says training.
    for number in others:
        assert _placed(split, number).group == leader.group
        assert _placed(split, number).follows == leader.station


def test_a_unit_that_now_crosses_the_kept_split_holds_back_only_its_station_of_group_one() -> None:
    # The older draw put station 1 in the test and station 9 in the third group. New media made
    # them one unit, so the unit crosses the split. Each keeps its place, and only station 1 is
    # held back, never station 9 that trains (UC-08 V4.2, D-631).
    stations = _grown({1: _STREAM, 9: _STREAM}, {})

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    assert split.held_back == {station_id(n) for n in range(1, 5)}
    assert _placed(split, 9).group == 3
    assert _placed(split, 1).group == 1
    assert not split.failed_checks


def test_a_unit_that_crosses_the_kept_split_counts_in_the_checks_by_its_held_back_stations() -> (
    None
):
    # Station 9 holds 200 tracks and station 1 only 10. Held back, the test holds 40 tracks and
    # station 1 holds a quarter of them. Had the whole unit counted, its 210 tracks would hold
    # nearly all of the test (UC-08 main.2, D-631).
    stations = [
        station(n, tracks=200 if n == 9 else 10, unit=_STREAM if n in {1, 9} else None)
        for n in range(1, 21)
    ]

    split = extend_split(stations, _SETTINGS, _kept_of_twenty())

    assert SplitCheck.HALF_OF_THE_TEST not in split.failed_checks
    assert station_id(9) not in split.held_back


def test_a_kept_split_that_fails_a_check_is_kept_with_its_warning() -> None:
    # Station 1 was one of four test stations, and new visits made it hold 60% of the test tracks
    # (UC-08 E6, D-631).
    parent = draw_split(_stations(20), _SETTINGS, 7)
    held = min(parent.held_back, key=str)
    number = next(n for n in range(1, 21) if station_id(n) == held)
    grown = [station(n, tracks=60 if n == number else 10) for n in range(1, 21)]

    split = extend_split(grown, _SETTINGS, KeptSplit(parent.seed, parent.placements))

    assert split.held_back >= parent.held_back
    assert SplitCheck.HALF_OF_THE_TEST in split.failed_checks


def test_a_version_extending_one_without_a_fair_split_draws_nothing_for_its_new_stations() -> None:
    # A line starts under E3 with four stations and grows by sixteen. Three of the new stations
    # draw below the share, and a draw for them would hold them back, but the parent held back no
    # station and has no groups, so the extension keeps every station in training (UC-08 E3, D-659).
    four = [station(n, tracks=tracks) for n, tracks in enumerate([31, 26, 22, 18], start=1)]
    new = [station(n) for n in [*_new_stations(drawn_to_test=True, count=3), *range(5, 18)]]

    split = extend_split([*four, *new], _SETTINGS, KeptSplit(7, ()))

    assert not split.fair_split
    assert not split.placements
    assert not split.held_back
    assert split.draws_made == 0
    assert not split.failed_checks


@pytest.mark.parametrize(
    ("numbers", "expected"), [([], 1), ([1], 2), ([1, 2, 3], 4), ([1, 3], 4), ([2, 5, 4], 6)]
)
def test_the_next_number_counts_up_from_v1(numbers: list[int], expected: int) -> None:
    assert next_number(numbers) == expected


def test_a_draw_of_a_station_lies_in_zero_to_one_and_repeats() -> None:
    draws = [draw_of(7, station_id(n)) for n in range(1, 50)]

    assert all(0 <= draw < 1 for draw in draws)
    assert draws == [draw_of(7, station_id(n)) for n in range(1, 50)]
    assert len(set(draws)) == len(draws)


def test_the_hash_of_a_manifest_ignores_the_order_of_its_keys_and_follows_its_content() -> None:
    first = manifest_hash({"a": [1, 2], "b": "x"})

    assert first == manifest_hash({"b": "x", "a": [1, 2]})
    assert first != manifest_hash({"a": [2, 1], "b": "x"})
    assert len(first) == 64  # The length of a SHA-256 digest in hexadecimal.


def test_a_survey_stays_a_survey() -> None:
    assert set(station(1).media.values()) == {SURVEY}
