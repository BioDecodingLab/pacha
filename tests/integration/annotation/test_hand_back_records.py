"""The hand-back's records over the real SQLite file, the outbox file and a replay (UC-05, D-370).

Each test writes its records through the real outbox and lands them through the bus, so the rows
come from the subscriber, as on a computer that receives the record files (D-1056).
"""

import datetime as dt
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import HandBackReason
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.closings import NOTE, ClosingScene

_PERSONS_REASONS = [
    reason for reason in HandBackReason if reason is not HandBackReason.HER_TIME_RAN_OUT
]


def _closing(scene: ClosingScene, reason: HandBackReason) -> list[Record]:
    """Write one closing off this computer: hers for her reason, or PACHA's at the limit."""
    if reason is HandBackReason.HER_TIME_RAN_OUT:
        moment = scene.world.clock.now()
        return scene.elsewhere(lambda: scene.world.service.hand_back_overdue_assignments(moment))
    return scene.elsewhere(lambda: scene.hand_back(reason, NOTE))


def test_a_later_hand_back_stays_out_of_the_rows_and_a_replay_gives_the_same_rows(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        scene.overdue_at(dt.timedelta(seconds=1))
        [hers] = _closing(scene, HandBackReason.NO_TIME)
        [pachas] = _closing(scene, HandBackReason.HER_TIME_RAN_OUT)
        # Her hand-back counts whatever its stamp, and the replay stamps each record one minute
        # after the one before, so the live world lands them at those stamps too.
        world.arrive(hers, pachas)
        written = [record for act in world.outbox.appended for record in act] + [hers, pachas]

        replayed = replayed_digest(tmp_path / "replay", written, live=world)

        [(closing, _, reason, note)] = scene.closings()
        assert (closing, reason, note) == (str(hers.identifier), "no time", NOTE)
        assert scene.state() == "Handed back"
        assert replayed == database_digest(world.own.connection)


@settings(
    max_examples=16, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    first=st.sampled_from([*_PERSONS_REASONS, HandBackReason.HER_TIME_RAN_OUT]),
    second=st.sampled_from([*_PERSONS_REASONS, HandBackReason.HER_TIME_RAN_OUT]),
    swapped=st.booleans(),
    later_first=st.booleans(),
)
def test_of_two_closings_the_earlier_stamp_counts_whichever_this_computer_receives_first(
    tmp_path_factory: pytest.TempPathFactory,
    first: HandBackReason,
    second: HandBackReason,
    *,
    swapped: bool,
    later_first: bool,
) -> None:
    with PartitionWorld.open(tmp_path_factory.mktemp("closings")) as world:
        scene = ClosingScene.open(world)
        scene.this_computer_belongs_to(scene.coordinator)
        scene.overdue_at(dt.timedelta(seconds=1))
        closings = [*_closing(scene, first), *_closing(scene, second)]
        by_stamp = closings[::-1] if swapped else closings

        # The later-stamped closing may reach this computer first; the earlier one then lands
        # before the checkpoint, and the subscriber replays both in stamp order (D-1091).
        scene.receive(by_stamp, [1, 0] if later_first else [0, 1])
        scene.arrive(*by_stamp)  # A second handing of each record changes nothing (C52 of D-1079).

        counted = [str(by_stamp[0].identifier)]
        assert scene.closing_rows() == (counted, counted)
        assert scene.state() == "Handed back"
