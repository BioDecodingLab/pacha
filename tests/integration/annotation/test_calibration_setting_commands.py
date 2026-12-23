"""The two commands of UC-47 V4 and V6 over the real file, each followed by a later setting.

Every record of the settings carries the whole setting, so these tests make one change after
another and read what the second record says and what the file keeps once it lands.
"""

import datetime as dt
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import CalibrationSchedule, ExpertsCheckSetting
from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, Role, ScheduleFrequency
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts
from tests.support.take import Scene


@contextmanager
def _founded(folder: Path) -> Iterator[tuple[PartitionWorld, PersonId]]:
    with PartitionWorld.open(folder, experts=FakeExperts()) as world:
        coordinator = Scene(world).person("valeria", Role.COORDINATOR)
        world.arrive(founding_record(world.clock, organisation=world.people.organisation))
        yield world, coordinator


def _land(world: PartitionWorld) -> Record:
    (record,) = world.outbox.appended[-1]
    world.arrive(record)
    return record


def _check_of(experts: frozenset[PersonId]) -> ExpertsCheckSetting:
    return ExpertsCheckSetting(
        triggers=frozenset({ExpertsCheckTrigger.EVERY_CAMPAIGN}),
        final_sequences_needed=40,
        experts=experts,
        sequences=460,
    )


def test_never_turns_the_clock_off_and_keeps_no_schedule(tmp_path: Path) -> None:
    with _founded(tmp_path) as (world, coordinator):
        monthly = CalibrationSchedule(
            frequency=ScheduleFrequency.EVERY_MONTH, day=28, hour=dt.time(6)
        )
        world.service.set_calibration_schedule(coordinator, monthly)
        _land(world)
        columns = "SELECT calibration_schedule, calibration_clock_on FROM organisation_settings"
        ((schedule, on),) = world.rows(columns)
        assert world.service.get_calibration_schedule(coordinator) == monthly

        never = CalibrationSchedule(frequency=ScheduleFrequency.NEVER, day=None, hour=None)
        world.service.set_calibration_schedule(coordinator, never)
        _land(world)

        (off,) = world.rows(columns)

    assert (json.loads(str(schedule)), on) == (
        {"frequency": "every month", "day": 28, "hour": 6},
        1,
    )
    assert off == (None, 0)


def test_another_setting_carries_the_check_and_keeps_the_arrival_that_set_it(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as (world, coordinator):
        experts = frozenset({Scene(world).person("irene", Role.EXPERT)})
        world.service.set_experts_check(coordinator, _check_of(experts))
        check = _land(world)
        set_at = stamp_at(world.minutes)

        world.service.set_assignment_idle_days(coordinator, 20)
        idle_days = _land(world)

        ((kept_at, kept_record),) = world.rows(
            "SELECT check_arrived_at, check_arrived_record FROM organisation_settings"
        )

    for name in ("experts_check_size", "experts_check"):
        assert idle_days.body[name] == check.body[name]
    assert idle_days.body["experts_check"] == {
        "when": ["EveryCampaign"],
        "final_needed": 40,
        "experts": [str(person) for person in experts],
        "set_at": check.time.isoformat(),
    }
    assert (dt.datetime.fromisoformat(str(kept_at)), kept_record) == (
        set_at,
        str(check.identifier),
    )


def test_the_check_takes_every_expert_and_no_specialist_until_a_coordinator_chooses(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as (world, coordinator):
        scene = Scene(world)
        irene, beatriz = (scene.person(name, Role.EXPERT) for name in ("irene", "beatriz"))
        greta = scene.person("greta", Role.SPECIALIST)
        at_first = world.service.get_experts_check_setting(coordinator)

        chosen = _check_of(frozenset({beatriz, greta}))
        world.service.set_experts_check(coordinator, chosen)
        _land(world)

        assert at_first.experts == {irene, beatriz}
        assert world.service.get_experts_check_setting(coordinator) == chosen


def test_another_setting_leaves_the_starting_check_in_force_since_the_founding(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as (world, coordinator):
        world.service.set_assignment_idle_days(coordinator, 20)
        _land(world)

        rows = world.rows(
            "SELECT check_arrived_at, check_arrived_record FROM organisation_settings"
        )

    assert rows == [(None, None)]
