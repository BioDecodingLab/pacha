"""The scenario binding of UC-48, Identify an individual, for the flow where the expert escalates.

Flow V4 calls ``escalate_fields``, ``give_back_field`` and ``list_notices``, which all have bodies,
so the harness runs it. The world wires the Desktop shell beside Annotation, so the step that
reads the expert's notice reads it through ``list_notices``. Flow V7 runs in
``uc_48_identifying``, and the harness reports pending the flows that keep a skeleton operation
(tests/acceptance/steps/scenario.py).
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import Final, NoReturn, Self

from pacha.annotation.escalation_records import held_fields
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import ShellBeside, digest_of, unknown_step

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
_TOLD: Final = "PACHA tells Beatriz Lozano"
_CANNOT_DECIDE: Final = re.compile(
    r"(?P<name>[\w ]+) cannot decide the bear filmed at EST13 on the same day"
)
_TO_NOBODY: Final = re.compile(r"(?P<name>[\w ]+) escalates the bear to nobody")
_BACK_IN_QUEUE: Final = re.compile(
    r"PACHA removes the bear from the review batch of (?P<name>[\w ]+) and returns it to the"
    r" review queue, since [\w ]+ is also an active expert"
)
_UNCHANGED: Final = "neither bear's earlier answers change"


@dataclass
class BearWorld:
    """A review batch of one doubtful field, the bear of the first station, that an expert took.

    Attributes:
        scene: The review batch, whose expert took it.
        shell: The Desktop shell beside the module, which lists the notices.
        people: The people that the steps name, by name.
        second: The review batch of the second bear, which the second expert took.
        answers: The answers as they stood before the second escalation.
    """

    scene: ReviewScene
    shell: ShellBeside
    people: dict[str, PersonId] = field(default_factory=dict)
    second: ReviewScene | None = None
    answers: list[tuple[object, ...]] = field(default_factory=list)

    @classmethod
    def on(cls, world: PartitionWorld, shell: ShellBeside) -> Self:
        """Take the review batch of one doubtful field in a world.

        Args:
            world: A fresh world.
            shell: The Desktop shell beside it.

        Returns:
            The world of flow V4.
        """
        return cls(ReviewScene.take(world, doubts=1), shell)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if (experts := _EXPERTS.fullmatch(text)) is not None:
            # The first expert took the review batch, and the second is another active expert.
            self.people[experts["first"]] = self.scene.expert
            self.people[experts["second"]] = self.scene.another_expert()
        elif (specialist := _SPECIALIST.fullmatch(text)) is not None:
            held = self.scene.another_expert(Role.SPECIALIST)
            self.world.time_limits.days[held] = 7
            self.people[specialist["name"]] = held
        elif (undecided := _CANNOT_DECIDE.fullmatch(text)) is not None:
            self.second = ReviewScene.take(
                self.world, doubts=1, holder=self.people[undecided["name"]]
            )
        elif _CANNOT_CHOOSE.fullmatch(text) is None:
            unknown_step("UC-48", step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        text = step.text
        if (escalates := _ESCALATES.fullmatch(text)) is not None:
            self.world.service.escalate_fields(
                self.people[escalates["sender"]],
                {self.scene.field},
                Doubt(reason=None, text=escalates["doubt"]),
                self.people[escalates["holder"]],
            )
            self.world.arrive(*self.world.outbox.appended[-1])
            ((escalation, *_),) = held_fields(
                self.world.own.connection, field=str(self.scene.field)
            )
            self.shell.issued_by(
                AssignmentId(uuid.UUID(escalation)), self.people[escalates["sender"]]
            )
            return
        if (nobody := _TO_NOBODY.fullmatch(text)) is not None:
            assert self.second is not None, "a Given takes the second batch"
            self.answers = self.scene.rows_of_answers()
            self.world.service.escalate_fields(
                self.people[nobody["name"]],
                {self.second.field},
                Doubt(reason=None, text="the flank shows poorly"),
                None,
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
        if text == _TOLD:
            return any(
                notice.kind is NoticeKind.HANDED_BACK_ELSEWHERE and notice.field == self.scene.field
                for notice in self.shell.notices_of(self.people["Beatriz Lozano"])
            )
        return self._then_of_the_second_bear(step)

    def _then_of_the_second_bear(self, step: Step) -> bool:
        if (back := _BACK_IN_QUEUE.fullmatch(step.text)) is not None:
            return self._back_in_queue(back["name"])
        if step.text == _UNCHANGED:
            return self.scene.rows_of_answers() == self.answers
        return self._unknown(step)

    def _back_in_queue(self, name: str) -> bool:
        # Her assignment no longer holds the field, no escalation does, and the field does not
        # wait on the coordinators' list, since another expert is active (UC-19 V4).
        assert self.second is not None, "a Given takes the second batch"
        row = str(self.second.field)
        held = self.world.rows("SELECT held FROM held_field WHERE field_of_a_sequence = ?", row)
        listed = self.world.rows(
            "SELECT needs_another_expert FROM field_of_a_sequence WHERE id = ?", row
        )
        return (
            all(each[0] == 0 for each in held)
            and not held_fields(self.world.own.connection, field=row)
            and listed == [(0,)]
            and self.people[name] == self.second.expert
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.world)

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-48", step)


__all__ = ["BearWorld"]
