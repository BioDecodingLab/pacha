"""The scenario binding of UC-48, Identify an individual, for the flow where the expert escalates.

Flow V4 calls ``escalate_fields``, ``give_back_field`` and ``list_notices``, which all have bodies,
so the harness runs it. The world wires Annotation alone, so the step that reads the Desktop
shell's notice reports pending, and the steps after it do not run until a task wires the shell
into a scenario world. Flow V7 calls ``record_individual_answer``, ``escalate_fields`` and
``get_pending_work``, which have bodies too, but its steps need a coordinator who sets an expert
inactive and an expert who passes an animal to nobody, so this world reports it pending. The
other flows of UC-48 call operations that keep their skeleton bodies, and the harness reports
them pending (tests/acceptance/steps/scenario.py).
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.escalation_records import held_fields
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import digest_of, unknown_step

_EXPERTS: Final = re.compile(r"(?P<first>[\w ]+) and (?P<second>[\w ]+) are active experts")
_SPECIALIST: Final = re.compile(r"(?P<name>[\w ]+) is a specialist in mammals")
_CANNOT_CHOOSE: Final = re.compile(
    r"(?P<name>[\w ]+) cannot choose between «[^»]+» and «[^»]+» for the bear filmed at EST07"
)
_ESCALATES: Final = re.compile(
    r"(?P<sender>[\w ]+) escalates the bear to (?P<holder>[\w ]+) before answering,"
    r" with the doubt that (?P<doubt>.+)"
)
_GIVES_BACK: Final = re.compile(
    r"(?P<holder>[\w ]+) gives the bear back with the reason that (?P<reason>.+)"
)
_GONE: Final = (
    "PACHA shows the bear gone from the review batch of Beatriz Lozano"
    " and waiting in the work of Daniela Cevallos"
)
_NO_VOTE: Final = "PACHA counts no vote of Daniela Cevallos"
_RETURNS: Final = re.compile(
    r"the bear returns to the review queue for the coordinator's next review batch,"
    r" not to the coordinators' list «[^»]+»"
)
_NO_NOTICE_WORLD: Final = (
    "this world wires Annotation alone, so the Desktop shell's notice has no reader"
)
_BOUND_FLOW: Final = "V4"
_UNBOUND_WORLD: Final = (
    "this world arranges the escalation of flow V4 only, and no task wrote the steps of this flow"
)


@dataclass
class BearWorld:
    """A review batch of one doubtful field, the bear of the first station, that an expert took.

    Attributes:
        scene: The review batch, whose expert took it.
        people: The people that the steps name, by name.
    """

    scene: ReviewScene
    people: dict[str, PersonId] = field(default_factory=dict)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the review batch, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(ReviewScene.take(world, doubts=1))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._wait_unless_bound(step)
        text = step.text
        if (experts := _EXPERTS.fullmatch(text)) is not None:
            # The first expert took the review batch, and the second is another active expert.
            self.people[experts["first"]] = self.scene.expert
            self.people[experts["second"]] = self.scene.another_expert()
        elif (specialist := _SPECIALIST.fullmatch(text)) is not None:
            held = self.scene.another_expert(Role.SPECIALIST)
            self.world.time_limits.days[held] = 7
            self.people[specialist["name"]] = held
        elif _CANNOT_CHOOSE.fullmatch(text) is None:
            unknown_step("UC-48", step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._wait_unless_bound(step)
        text = step.text
        if (escalates := _ESCALATES.fullmatch(text)) is not None:
            self.world.service.escalate_fields(
                self.people[escalates["sender"]],
                {self.scene.field},
                Doubt(reason=None, text=escalates["doubt"]),
                self.people[escalates["holder"]],
            )
        elif (gives := _GIVES_BACK.fullmatch(text)) is not None:
            self.world.service.give_back_field(
                self.people[gives["holder"]], self.scene.field, gives["reason"]
            )
        else:
            unknown_step("UC-48", step)
        self.world.arrive(*self.world.outbox.appended[-1])

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        self._wait_unless_bound(step)
        text = step.text
        field_row = str(self.scene.field)
        if text == _GONE:
            holding = self.world.rows(
                "SELECT held FROM held_field WHERE field_of_a_sequence = ?", field_row
            )
            kept = held_fields(self.world.own.connection, field=field_row)
            daniela = str(self.people["Daniela Cevallos"])
            who = [(each[2], each[3]) for each in kept]
            return all(row[0] == 0 for row in holding) and who == [(daniela, "Issued")]
        if text == _NO_VOTE:
            return not self.world.rows(
                "SELECT 1 FROM answer WHERE classified_by = ?",
                str(self.people["Daniela Cevallos"]),
            )
        if _RETURNS.fullmatch(text) is not None:
            # No escalation holds the field, and the other expert is active, so the field waits
            # in the queue and not on the coordinators' list (UC-19 V1, V4).
            return not held_fields(self.world.own.connection, field=field_row)
        if text == "PACHA tells Beatriz Lozano":
            pytest.skip(f"{PENDING} UC-48 flow {step.flow}: {_NO_NOTICE_WORLD}")
        return self._unknown(step)

    def _wait_unless_bound(self, step: Step) -> None:
        if step.flow != _BOUND_FLOW:
            pytest.skip(f"{PENDING} UC-48 flow {step.flow}: {_UNBOUND_WORLD}")

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.world)

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-48", step)


open_world = BearWorld.open
__all__ = ["BearWorld", "open_world"]
