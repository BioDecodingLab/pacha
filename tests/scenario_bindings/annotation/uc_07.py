"""The scenario binding of UC-07, Assign batch.

The world wires the real service, outbox, bus and subscriber over a file of its own, and plays the
cloud store, which receives each record the coordinator signs (tests/acceptance/steps/scenario.py).
Each flow has the steps of one of five worlds, or reports pending:

- V7 and E9 change the days of the notice, in ``NoticeWorld``. Two Then steps of V7 read the
  notice of a silent assignment and the warning of a replacement, which task #460 binds.
- main, V6, V8 and V9 read what a coordinator needs to assign batches, in ``AssignFlows``. V6, V8
  and V9 pass whole. Main runs through «PACHA issues the two assignments, Issued, and tells Wanda
  and Iker», where each person reads her assignment through ``get_open_assignment``, and reports
  pending at the step that moves the media of the batch.
- V1, V2 and V5 replace, cancel or discard an assignment, in ``HandOverFlows``. The person whose
  assignment changed reads why through ``get_assignment_notice``. V1 and V2 report pending at the
  step that moves the media. V5 passes whole: the Desktop shell stands beside the world and tells
  the other authors of a reopened count.
- V3 gives a review batch of sensitive species to experts, in ``ReviewFlows``. It runs through the
  needs of the batch and reports pending at the finality warning, where the contract of
  ``list_finality_warnings`` and the step ask for different fields.
- The steps that move the media wait for Media's part of the core, which moves the files after each
  exchange and which this world of Annotation alone does not hold.
- V4 and E1 to E7 leave the coordinator with nothing assigned or refuse a person, in
  ``RefusalFlows``.
- E8 runs Annotation's world beside Media's laptop of the person, whose computer lacks room, and
  the shell that lists the notice, in ``ShortfallFlows``.

A typed value reaches the service through the local API's strict input, as the window sends it.
"""

import hashlib
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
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
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.assign_flows import AssignFlows
from tests.scenario_bindings.annotation.hand_over_flows import HandOverFlows
from tests.scenario_bindings.annotation.review_flows import ReviewFlows
from tests.scenario_bindings.annotation.uc_07_refusals import RefusalFlows
from tests.scenario_bindings.annotation.uc_07_shortfall import ShortfallFlows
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
            pytest.skip(
                f"{PENDING} UC-07 flow {step.flow}: task #460 binds the step that reads {waits}"
            )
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


_NOTICE_FLOWS: Final = frozenset({"V7", "E9"})
_ASSIGN_FLOWS: Final = frozenset({"main", "V6", "V8", "V9"})
_HAND_OVER_FLOWS: Final = frozenset({"V1", "V2", "V5"})
_REVIEW_FLOW: Final = "V3"
_REFUSAL_FLOWS: Final = frozenset({"V4", "E1", "E2", "E3", "E4", "E5", "E6", "E7"})
_SHORTFALL_FLOW: Final = "E8"


class UC07World:
    """The world of every flow of UC-07, which hands each step to the world of its flow.

    A flow that no world binds reports pending.
    """

    def __init__(
        self, notice: NoticeWorld, flows: AssignFlows, stack: ExitStack, folder: Path
    ) -> None:
        """Keep the worlds, which share one wired module.

        Args:
            notice: The world of the flows that change the days of the notice.
            flows: The world of the flows that assign batches.
            stack: Closes at the scenario's end what a flow opens beside the module.
            folder: A folder of the scenario's own, for the files beside the module.
        """
        self._notice = notice
        self._flows = flows
        self._hand_over = HandOverFlows(flows, stack)
        self._review = ReviewFlows(flows)
        self._refusals = RefusalFlows(flows)
        self._shortfall = ShortfallFlows(flows, stack, folder)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the shared module in a folder, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        # The consensus rule limits the people of each batch, as in the running core (UC-07 E7).
        with (
            PartitionWorld.open(folder, counts_places=True) as world,
            ExitStack() as stack,
        ):
            scene = Scene(world)
            yield cls(NoticeWorld(scene), AssignFlows(scene), stack, folder)

    def _world_of(
        self, step: Step
    ) -> "NoticeWorld | AssignFlows | HandOverFlows | ReviewFlows | RefusalFlows | ShortfallFlows":
        if step.flow in _NOTICE_FLOWS:
            return self._notice
        if step.flow in _ASSIGN_FLOWS:
            return self._flows
        if step.flow in _HAND_OVER_FLOWS:
            return self._hand_over
        if step.flow == _REVIEW_FLOW:
            return self._review
        if step.flow in _REFUSAL_FLOWS | {_SHORTFALL_FLOW}:
            # E8 refuses too, and needs Media's laptop beside Annotation's world.
            return self._shortfall if step.flow == _SHORTFALL_FLOW else self._refusals
        return pytest.skip(f"{PENDING} UC-07 flow {step.flow} is bound by no world")

    def given(self, step: Step) -> None:
        """Build the state that a Given step states, in the world of its flow.

        Args:
            step: The step to arrange.
        """
        self._world_of(step).given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, in the world of its flow.

        Args:
            step: The step to perform.
        """
        self._world_of(step).when(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, in the world of its flow.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._world_of(step).then(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return self._notice.snapshot()


open_world = UC07World.open
__all__ = ["NoticeWorld", "UC07World", "open_world"]
