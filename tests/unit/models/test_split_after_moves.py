"""No station and no sequence crosses the split after media move (D-681, IFR-8).

Media moves whole sequences between stations, and a version that extends the version before the
move keeps the older placements (D-630). The property holds for every set of moves and every
random order.
"""

import dataclasses

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.datasets import (
    DatasetSettings,
    KeptSplit,
    ScopeContent,
    draft_of,
    draw_split,
    extend_split,
)
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from tests.support.datasets import medium_id, request, scope

_STATIONS = 12
# A sequence moves from a station, by its position there, to another station.
_MOVES = st.lists(
    st.tuples(st.integers(0, _STATIONS - 1), st.integers(0, 1), st.integers(0, _STATIONS - 1)),
    max_size=12,
)


def _media_of(station_number: int, position: int) -> tuple[MediaId, MediaId]:
    """Give the two media of one of the two sequences that a station starts with."""
    return medium_id(station_number, 2 * position), medium_id(station_number, 2 * position + 1)


def _moved(content: ScopeContent, moves: list[tuple[int, int, int]]) -> ScopeContent:
    """Move whole sequences between stations; a station left without media leaves the scope."""
    stations = list(content.stations)
    held: dict[int, set[SequenceId]] = {
        index: set(found.sequences) for index, found in enumerate(stations)
    }
    media = [dict(found.media) for found in stations]
    facts = [list(found.facts) for found in stations]
    for source, position, target in moves:
        fact = content.stations[source].facts[position]
        if fact.sequence not in held[source]:
            continue
        held[source].remove(fact.sequence)
        held[target].add(fact.sequence)
        facts[source].remove(fact)
        facts[target].append(fact)
        for medium in _media_of(source + 1, position):
            media[target][medium] = media[source].pop(medium)
    return dataclasses.replace(
        content,
        stations=tuple(
            dataclasses.replace(
                found,
                sequences=frozenset(held[index]),
                media=media[index],
                facts=tuple(facts[index]),
            )
            for index, found in enumerate(stations)
            if media[index]
        ),
    )


@given(moves=_MOVES, seed=st.integers(0, 2**31))
@settings(deadline=None)
def test_no_station_and_no_sequence_crosses_the_split_after_media_move(
    moves: list[tuple[int, int, int]], seed: int
) -> None:
    before = scope(_STATIONS, media=4)
    first = draw_split(before.stations, DatasetSettings(), seed)
    after = _moved(before, moves)

    kept = KeptSplit(first.seed, first.placements)
    again = extend_split(after.stations, DatasetSettings(), kept)
    draft = draft_of(request(), after, again)

    groups = {placement.station: placement.group for placement in first.placements}
    assert all(groups[placed.station] == placed.group for placed in again.placements)
    assert again.held_back == {found.station for found in after.stations} & first.held_back
    stands_at = {held.medium: held.station for held in draft.held_media}
    for number in range(1, _STATIONS + 1):
        for position in range(2):
            stations = {stands_at[medium] for medium in _media_of(number, position)}
            assert len(stations) == 1
