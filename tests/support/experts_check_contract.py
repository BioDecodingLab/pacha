"""The contract bindings of set_calibration_schedule and set_experts_check (UC-47 V4, V6).

Each binding founds an organisation through the partition world, makes the coordinator and, for
the experts' check, three experts, and reads each postcondition once the setting's record lands,
since a setting counts only from its arrival (UC-47 V4.2, V6.2).
"""

import datetime as dt
import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import CalibrationSchedule, ExpertsCheckSetting
from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, Role, ScheduleFrequency
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.take import Scene

MONDAY_AT_SIX = CalibrationSchedule(frequency=ScheduleFrequency.EVERY_WEEK, day=1, hour=dt.time(6))
"""The schedule of UC-47 V4: every Monday at 06:00."""


@dataclass
class SettingBinding:
    """The world of both bindings: an organisation, its coordinator and three experts.

    Attributes:
        scene: The world, with the people it made.
        coordinator: The coordinator who changes the setting.
        experts: The organisation's three active experts.
    """

    scene: Scene
    coordinator: PersonId
    experts: frozenset[PersonId]

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world whose organisation keeps its starting settings.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = Scene(world)
            coordinator = scene.person("valeria", Role.COORDINATOR)
            experts = frozenset(scene.person(name, Role.EXPERT) for name in ("irene", "bea", "teo"))
            yield cls(scene, coordinator, experts)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds in the arranged state.

        Args:
            precondition: P1, the coordinator's role; P2, the schedule's day and hour or the
                setting's experts; P3, the number of experts chosen.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        readings = self.scene.world.people.readings
        if precondition.identifier == "P1":
            reading = readings.get(self.coordinator)
            return reading is not None and Role.COORDINATOR in reading.roles_in_force
        argument = call.arguments.get("schedule", call.arguments.get("setting"))
        if isinstance(argument, CalibrationSchedule):
            never = argument.frequency is ScheduleFrequency.NEVER
            return never or (argument.day is not None and argument.hour is not None)
        assert isinstance(argument, ExpertsCheckSetting)
        roles = [readings[person].roles_in_force for person in argument.experts]
        if precondition.identifier == "P2":
            return all(Role.EXPERT in held or Role.SPECIALIST in held for held in roles)
        return len(argument.experts) >= min(3, len(self.experts))

    def landed(self, column: str) -> object:
        """Land the setting's record, as the cloud store would, and read one column of its row.

        Args:
            column: The column of ``organisation_settings`` to read.

        Returns:
            The column's value.
        """
        world = self.scene.world
        world.arrive(*world.outbox.appended[-1])
        (row,) = world.rows(
            f"SELECT {column} FROM organisation_settings"  # noqa: S608  # Tests name the column.
            " WHERE organisation = ?",
            str(world.people.organisation),
        )
        return row[0]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()


class ScheduleBinding(SettingBinding):
    """The contract binding of set_calibration_schedule."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the schedule of UC-47 V4 for every clause, since the contract has no exception.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause
        arguments = {"coordinator": self.coordinator, "schedule": MONDAY_AT_SIX}
        return Call(self.scene.world.service, arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the organisation keeps the schedule once its record arrives (Q1).

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the organisation keeps Monday, 6 o'clock, every week.
        """
        assert result is None
        assert clause.identifier == "Q1", f"no binding reads {clause.identifier}"
        del call
        kept = json.loads(str(self.landed("calibration_schedule")))
        return bool(kept == {"frequency": "every week", "day": 1, "hour": 6})


class ExpertsCheckBinding(SettingBinding):
    """The contract binding of set_experts_check."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange a check of 200 sequences by the three experts, at every campaign too.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause
        setting = ExpertsCheckSetting(
            triggers=frozenset(ExpertsCheckTrigger),
            final_sequences_needed=150,
            experts=self.experts,
            sequences=200,
        )
        return Call(self.scene.world.service, {"coordinator": self.coordinator, "setting": setting})

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the organisation keeps the sequences of the setting once it arrives (Q1).

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the organisation keeps the setting's number of sequences.
        """
        assert result is None
        assert clause.identifier == "Q1", f"no binding reads {clause.identifier}"
        setting = call.arguments["setting"]
        assert isinstance(setting, ExpertsCheckSetting)
        return self.landed("experts_check_size") == setting.sequences
