"""Exchanges repeated before and after an update apply each record once (UC-10 E6, C52 of D-1079).

Olga's computer runs version 1.1 throughout and writes format 2 of the record file. Iker's laptop
runs version 1.0 until its update, then version 1.1 over the same files. Hypothesis chooses who
sends and when the laptop exchanges, before and after the update. Every history must leave the
laptop with the records, the verdicts and the arrival order of Olga's computer (D-694). The people
are invented.
"""

import tempfile
from collections import Counter
from enum import Enum, auto
from pathlib import Path
from typing import Final

from hypothesis import example, given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.exchange_store import FileState
from tests.support.exchange_world import Computer, World, world_in
from tests.support.newer_format import READERS_OF_1_1, after_the_update, writing_format_2

REQUEST: Final = SynchronisationTrigger.REQUEST


class Turn(Enum):
    """One step of a history, whose exchange may find files of either format."""

    OLGA_SENDS = auto()
    THE_LAPTOP_SENDS = auto()
    THE_LAPTOP_LOOKS = auto()


_TURNS: Final = st.lists(st.sampled_from(Turn), max_size=6)


def _exchange(world: World, computer: Computer) -> None:
    """Exchange once under the computer's own version, which decides the format that it writes."""
    if computer.name == "iker":
        computer.synchronise(REQUEST)
    else:
        with writing_format_2():
            computer.synchronise(REQUEST)
    world.advance()


def _play(world: World, turns: list[Turn], olga: Computer, laptop: Computer) -> None:
    for turn in turns:
        match turn:
            case Turn.OLGA_SENDS:
                olga.append(2)
                _exchange(world, olga)
            case Turn.THE_LAPTOP_SENDS:
                laptop.append(1)
                _exchange(world, laptop)
            case Turn.THE_LAPTOP_LOOKS:
                _exchange(world, laptop)


def _arrivals(computer: Computer) -> list[tuple[ArrivalKey, Verdict | None]]:
    return [(arrival.key, arrival.record.verdict) for arrival in computer.arrived()]


def _handled(*laptops: Computer) -> Counter[RecordId]:
    """Count how often the laptop's bus handed each arrived record on, under both versions.

    A record that arrives behind a checkpoint makes the bus hand on again the records after it, so
    a count above one is no fault (C52 of D-1079).
    """
    return Counter(
        record.identifier
        for laptop in laptops
        for record, arrival in laptop.collector.handled
        if arrival is not None
    )


@settings(max_examples=25)
@example(
    before=[Turn.OLGA_SENDS, Turn.THE_LAPTOP_SENDS, Turn.OLGA_SENDS, Turn.THE_LAPTOP_LOOKS],
    after=[Turn.THE_LAPTOP_SENDS, Turn.OLGA_SENDS],
)
@given(before=_TURNS, after=_TURNS)
def test_repeated_exchanges_around_an_update_apply_each_record_once(
    before: list[Turn], after: list[Turn]
) -> None:
    with tempfile.TemporaryDirectory() as folder, world_in(Path(folder)) as world:
        olga = world.computer("olga", readers=READERS_OF_1_1)
        laptop = world.computer("iker")
        _play(world, before, olga, laptop)

        updated = after_the_update(world, laptop)
        _play(world, after, olga, updated)
        _exchange(world, updated)
        _exchange(world, olga)
        settled = _arrivals(updated)
        handed = _handled(laptop, updated)
        _exchange(world, updated)

        sent = 2 * (before + after).count(Turn.OLGA_SENDS)
        sent += (before + after).count(Turn.THE_LAPTOP_SENDS)
        assert len(settled) == sent
        assert settled == _arrivals(olga)
        assert handed.keys() == {key.record for key, _ in settled}
        assert _arrivals(updated) == settled
        assert _handled(laptop, updated) == handed
        assert not updated.store.files_in(FileState.LEFT_UNREAD)
