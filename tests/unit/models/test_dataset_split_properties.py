"""Properties of the split of a dataset version, over scopes that Hypothesis generates.

No station, sequence or track crosses the split, whatever the scope (IFR-8, D-556, D-628), and
two computers that hold the same scope draw the same split whatever the order they list it in.
"""

import dataclasses
import itertools
import random

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.datasets import (
    GROUPS,
    DatasetSettings,
    HabitatNumber,
    KeptSplit,
    Placement,
    ScopeContent,
    StationContent,
    UnitKey,
    draft_of,
    draw_of,
    draw_split,
    extend_split,
    group_draw_of,
)
from tests.support.datasets import request, station, station_id
from tests.support.models import SPECIES

_FAST = DatasetSettings(draw_cap=60)

_shape = st.tuples(
    st.integers(min_value=1, max_value=60),  # The tracks of the station.
    st.sampled_from([None, HabitatNumber(1), HabitatNumber(2)]),  # Its habitat.
    st.sets(st.integers(min_value=1, max_value=4), max_size=3),  # Its categories.
    st.integers(min_value=0, max_value=6),  # Its media, two for each sequence.
    st.integers(min_value=0, max_value=5),  # The unit that it shares, when it shares one.
)
_stations = st.lists(_shape, min_size=1, max_size=14)
_test_share = st.floats(min_value=0.1, max_value=0.4)


def _build(
    shapes: list[tuple[int, HabitatNumber | None, set[int], int, int]],
) -> list[StationContent]:
    """Build the stations; two stations with the same unit number share one unit (UC-08 E5)."""
    return [
        station(
            n,
            tracks=tracks,
            habitat=habitat,
            categories=categories,
            media=media,
            unit=UnitKey(f"shared {unit}") if unit % 3 == 0 and unit else None,
        )
        for n, (tracks, habitat, categories, media, unit) in enumerate(shapes, start=1)
    ]


@settings(max_examples=60, deadline=None)
@given(shapes=_stations, share=_test_share, seed=st.integers(min_value=0, max_value=2**40))
def test_no_station_and_no_sequence_crosses_the_split(
    shapes: list[tuple[int, HabitatNumber | None, set[int], int, int]], share: float, seed: int
) -> None:
    stations = _build(shapes)
    chosen = dataclasses.replace(_FAST, test_share=share)
    content = ScopeContent(tuple(stations), SPECIES, frozenset(), (), {})

    draft = draft_of(request(), content, draw_split(stations, chosen, seed))

    groups = {p.station: p.group for p in draft.placements}
    assert len(groups) == len(draft.placements)  # A station has one place only.
    if not draft.fair_split:
        assert not draft.placements
        assert not draft.held_back
        return
    assert set(groups) == {s.station for s in stations}
    assert draft.held_back == {s for s, group in groups.items() if group == 1}
    assert set(groups.values()) <= set(range(1, GROUPS + 1))
    part = {s: "test" if group == 1 else "training" for s, group in groups.items()}
    # Each medium takes the side of the station it stood at, so a sequence, whose media stand at
    # one station, lies wholly on one side.
    sides = {m.medium: part[m.station] for m in draft.held_media}
    for found in stations:
        assert {sides[medium] for medium in found.media if medium in sides} <= {part[found.station]}
    # Stations that are one unit go to one side together.
    for unit in {s.unit for s in stations}:
        assert len({part[s.station] for s in stations if s.unit == unit}) == 1
    # A unit counts as one station in the minimum, however many stations it holds (UC-08 E5.1).
    held_units = {s.unit for s in stations if s.station in draft.held_back}
    assert len(held_units) >= chosen.minimum_held_back_stations


@settings(max_examples=60, deadline=None)
@given(shapes=_stations, seed=st.integers(min_value=0, max_value=2**40), shuffle=st.randoms())
def test_the_order_that_a_computer_lists_the_scope_in_never_changes_the_split(
    shapes: list[tuple[int, HabitatNumber | None, set[int], int, int]],
    seed: int,
    shuffle: random.Random,
) -> None:
    stations = _build(shapes)
    reordered = list(stations)
    shuffle.shuffle(reordered)

    assert draw_split(stations, _FAST, seed) == draw_split(reordered, _FAST, seed)


def _unit_named(number: int, station_number: int) -> UnitKey:
    """Name the unit that a generated number gives a station; a multiple of three is shared."""
    name = f"shared {number}" if number % 3 == 0 and number else f"alone {station_number}"
    return UnitKey(name)


@settings(max_examples=60, deadline=None)
@given(
    shapes=st.lists(_shape, min_size=8, max_size=14),  # Enough stations for a fair split.
    now=st.lists(st.sampled_from([0, 3, 6]), min_size=14, max_size=14),  # Two units to share.
    joins=st.lists(  # The number of each new station, which fixes its draw, and its unit.
        st.tuples(st.integers(min_value=100, max_value=100_000), st.sampled_from([0, 3, 6])),
        min_size=1,
        max_size=5,
        unique_by=lambda join: join[0],
    ),
    seed=st.integers(min_value=0, max_value=2**40),
)
def test_a_version_that_extends_another_keeps_the_places_it_inherits(
    shapes: list[tuple[int, HabitatNumber | None, set[int], int, int]],
    now: list[int],
    joins: list[tuple[int, int]],
    seed: int,
) -> None:
    older = _build(shapes)
    parent = draw_split(older, _FAST, seed)
    # The kept stations may stand in other units than when the older draw placed them, as when a
    # medium moves to another station, and each new station joins the unit that its number names.
    regrouped = [
        dataclasses.replace(found, unit=_unit_named(now[n], n)) for n, found in enumerate(older)
    ]
    new = [station(number, unit=_unit_named(unit, number)) for number, unit in joins]

    split = extend_split([*regrouped, *new], _FAST, KeptSplit(parent.seed, parent.placements))

    if not parent.fair_split:
        assert not split.placements
        return
    kept = {p.station: p for p in parent.placements}
    given_now = {p.station: p for p in split.placements}
    assert all(given_now[s] == p for s, p in kept.items())
    assert parent.held_back <= split.held_back
    # The held-back stations are exactly those of group 1, whatever units they stand in now.
    assert split.held_back == {s for s, p in given_now.items() if p.group == 1}
    units = {s.station: s.unit for s in [*regrouped, *new]}
    for placed in given_now.values():
        if placed.station in kept:
            continue
        assert placed.draw == draw_of(parent.seed, placed.station)
        if placed.follows is None:
            assert (placed.group == 1) == (placed.draw < _FAST.test_share)
            assert placed.group == 1 or placed.group == group_draw_of(parent.seed, placed.station)
        else:
            # A new station that shares a unit follows a station of that unit to its group, so
            # the unit never gains a new station on the other side (UC-08 V4.2).
            assert units[placed.follows] == units[placed.station]
            assert given_now[placed.follows].group == placed.group
    kept_units = {units[s] for s in kept}
    for placed in given_now.values():
        if placed.station not in kept and units[placed.station] in kept_units:
            assert placed.follows is not None
    for unit in set(units.values()) - kept_units:
        assert len({p.group for s, p in given_now.items() if units[s] == unit}) == 1


_tracks_of_units = st.lists(st.integers(min_value=1, max_value=40), min_size=1, max_size=7)


@settings(max_examples=80, deadline=None)
@given(
    tracks=_tracks_of_units,
    share=_test_share,
    minimum=st.integers(min_value=1, max_value=5),
)
def test_a_scope_is_found_to_have_no_fair_split_before_drawing_exactly_when_no_order_can_pass(
    tracks: list[int], share: float, minimum: int
) -> None:
    stations = [station(n, tracks=count) for n, count in enumerate(tracks, start=1)]
    chosen = dataclasses.replace(_FAST, test_share=share, minimum_held_back_stations=minimum)
    target = share * sum(tracks)

    split = draw_split(stations, chosen, 7)

    def held_by(order: tuple[int, ...]) -> int:
        """Count the units that a draw in this order holds back before it reaches the target."""
        held, reached = 0, 0
        for count in order:
            if reached >= target:
                break
            held, reached = held + 1, reached + count
        return held

    reachable = any(held_by(order) >= minimum for order in itertools.permutations(tracks))
    assert (split.draws_made == 0 and not split.fair_split) == (not reachable)


def _kept_of_twenty(seed: int) -> KeptSplit:
    """Give the split that stations 1 to 20 kept: 1 to 4 held back, then four to each group."""
    return KeptSplit(
        seed,
        tuple(Placement(station_id(n), 1 if n <= 4 else 2 + (n - 5) // 4, n) for n in range(1, 21)),
    )


@settings(max_examples=100, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**40),
    numbers=st.lists(
        st.integers(min_value=100, max_value=100_000), min_size=1, max_size=6, unique=True
    ),
    share=_test_share,
)
def test_a_lone_new_station_goes_to_the_test_exactly_when_its_draw_falls_below_the_share(
    seed: int, numbers: list[int], share: float
) -> None:
    # The generated seeds and numbers give draws on both sides of the share, so the rule of
    # UC-08 V4.2 holds on each side and not only for the five stations of one run (D-660).
    stations = [*(station(n) for n in range(1, 21)), *(station(n) for n in numbers)]
    chosen = dataclasses.replace(_FAST, test_share=share)

    split = extend_split(stations, chosen, _kept_of_twenty(seed))

    placed = {p.station: p for p in split.placements}
    for number in numbers:
        found = placed[station_id(number)]
        below = draw_of(seed, station_id(number)) < share
        assert found.group == (1 if below else group_draw_of(seed, station_id(number)))
        assert (found.station in split.held_back) == below
        assert found.follows is None
