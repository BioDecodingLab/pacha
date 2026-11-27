"""The scenario binding of UC-07, Assign batch, for the flows that change the days of the notice.

Flows V7 and E9 call only ``set_assignment_idle_days``, so they run now. Two Then steps of V7
read the notice of a silent assignment and the warning of a replacement, which the queries
``list_silent_assignments`` and ``get_last_answer`` of task Q-A6 give, so V7 reports pending at
those steps until that task builds them and adds their arrangement here. The other flows also
call queries of task Q-A6, and the harness reports them pending until then.

The world wires the real service, outbox, bus and subscriber over a file of its own, and plays the
cloud store, which receives each record the coordinator signs (tests/acceptance/steps/scenario.py).
A typed value reaches the service through the local API's strict input, as the window sends it.
"""

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest
from pydantic import ValidationError

from pacha.annotation import errors
from pacha.annotation.domain import OrganisationSettings
from pacha.local_api.operations import catalog_operations
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.take import Scene

_DAYS: Final = re.compile(r"the days of the notice are (?P<days>\d+)(, the value at the start)?")
_TYPED: Final = re.compile(
    r"(?P<name>\w+) (changes the days of the notice in the settings of the organisation to"
    r"|types) (?P<value>\S+)( as the days of the notice in the settings of the organisation"
    r"| instead)?"
)
_TABLE: Final = re.compile(
    r"(?P<name>\w+) types each of the following values as the days of the notice:"
)
_INPUT: Final = next(
    operation.inputs
    for operation in catalog_operations()
    if operation.name == "set_assignment_idle_days"
)
"""The strict model of the operation's input, which checks the body of a request (S1 of D-1061)."""
_WAITING: Final = {
    "PACHA tells the coordinators only after 30 days": "list_silent_assignments",
    "PACHA warns a coordinator who replaces a person": "get_last_answer",
}
"""The Then steps that read the notice of V6 and the warning of V1, with the query each needs."""


@dataclass
class NoticeWorld:
    """A world for the flows of UC-07 that change the days of the notice.

    Attributes:
        scene: The wired module with the people it made.
        refusals: The refusal of each value typed by the last When step, in order.
        recorded: How many records the outbox held before the last When step.
    """

    scene: Scene
    refusals: list[Exception | None] = field(default_factory=list)
    recorded: int = 0

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(Scene(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def _days_in_force(self) -> int:
        rows = self.world.rows(
            "SELECT assignment_idle_days FROM organisation_settings WHERE organisation = ?",
            str(self.world.people.organisation),
        )
        if rows:
            return int(str(rows[0][0]))
        return OrganisationSettings.starting(self.world.people.organisation).assignment_idle_days

    def _last_record(self) -> Record:
        (record,) = self.world.outbox.appended[-1]
        return record

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if text == "an organisation with the default consensus rule":
            return  # The days of the notice read no rule, so the founding's rows add nothing.
        if (named := re.fullmatch(r'coordinator "(?P<name>\w+)" is identified', text)) is not None:
            self.scene.person(named["name"], Role.COORDINATOR)
        elif (days := _DAYS.fullmatch(text)) is not None:
            if self._days_in_force() != int(days["days"]):
                message = f"the days in force are {self._days_in_force()}, not {days['days']}"
                raise AssertionError(message)
        else:
            self._unknown(step)

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self.refusals = []
        self.recorded = len(self.world.outbox.appended)
        if (table := _TABLE.fullmatch(step.text)) is not None and step.parsed.datatable:
            for value, _ in step.parsed.datatable[1:]:
                self._type(table["name"], value)
        elif (typed := _TYPED.fullmatch(step.text)) is not None:
            self._type(typed["name"], typed["value"])
        else:
            self._unknown(step)

    def _type(self, name: str, value: str) -> None:
        coordinator = self.scene.people[name]
        body = f'{{"coordinator": "{coordinator}", "assignment_idle_days": {value}}}'
        try:
            checked = _INPUT.model_validate_json(body)
            self.world.service.set_assignment_idle_days(**dict(checked))
        except (ValidationError, errors.IdleDaysBelowOne) as refusal:
            self.refusals.append(refusal)
            return
        self.refusals.append(None)
        # The cloud store receives the signed setting, and the setting counts from its arrival
        # (UC-07 V7.2).
        self.world.arrive(self._last_record())

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        text = step.text
        waits = next((query for start, query in _WAITING.items() if text.startswith(start)), None)
        if waits is not None:
            pytest.skip(f"pending: UC-07 flow {step.flow} waits for {waits} of task Q-A6")
        if (
            signed := re.fullmatch(r"PACHA records the setting( \d+)?, signed by (\w+)", text)
        ) is not None:
            return self._signed(signed[2], None if signed[1] is None else int(signed[1]))
        if (
            kept := re.fullmatch(
                r"PACHA (refuses each value, keeps|keeps) (\d+) and records nothing", text
            )
        ) is not None:
            return self._kept(int(kept[2]))
        if text == (
            "PACHA refuses the value and says that the days of the notice must be a whole number"
            " of at least 1"
        ):
            [refusal] = self.refusals
            return isinstance(refusal, errors.IdleDaysBelowOne) and (
                "must be a whole number of at least 1" in str(refusal)
            )
        return self._unknown(step)

    def _signed(self, name: str, days: int | None) -> bool:
        record = self._last_record()
        new = len(self.world.outbox.appended) == self.recorded + 1
        written = record.body["assignment_idle_days"]
        return (
            new
            and self.refusals == [None]
            and record.type == OrganisationSettings.record_type
            and record.author == self.scene.people[name]
            and record.key == self.world.key
            and self._days_in_force() == written
            and (days is None or written == days)
        )

    def _kept(self, days: int) -> bool:
        return (
            bool(self.refusals)
            and all(refusal is not None for refusal in self.refusals)
            and len(self.world.outbox.appended) == self.recorded
            and self._days_in_force() == days
        )

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-07 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        world = self.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(f"{len(world.outbox.appended)}:{len(world.history.arrivals)}".encode())
        return digest.digest()


open_world = NoticeWorld.open
__all__ = ["NoticeWorld", "open_world"]
