"""The scenario binding of UC-19, Escalate a sequence, for the flow of a specialist who gives back.

Flow E8 starts from an escalation that an expert issued to a specialist, so its Given steps land
that escalation and its When steps call ``give_back_field`` and ``record_answer``. The world wires
the Desktop shell beside Annotation, so the step that tells the expert reads her notice through
``list_notices``. The Then steps that read an escalation's state call ``get_escalation_outcome``,
as their rows require, and read the state from the rows of the module's file.

Every other flow reports pending, with its reason, until a later task binds its steps, so a flow
whose operations have bodies does not fail for a step that no task has written yet.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.escalation_records import held_fields
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld
from tests.support.give_backs import LIMIT
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import ShellBeside, digest_of, unknown_step

_ESCALATED_ONE: Final = re.compile(
    r'the expert "(?P<sender>\w+)" escalated the species of the guan in the sequence'
    r' "(?P<sequence>[\w-]+)" to "(?P<holder>\w+)", a specialist in birds'
)
_ESCALATED_TWO: Final = re.compile(
    r'"(?P<sender>\w+)" escalated two other guan fields to "(?P<holder>\w+)" in one assignment'
)
_GIVES_BACK: Final = re.compile(
    r'"(?P<holder>\w+)" gives (?:the field|the first of them) back, with (?:the|her) reason'
    r'(?: "(?P<reason>[^"]+)")?'
)
_ANSWERS: Final = re.compile(r'"(?P<holder>\w+)" answers the second field')
_MINE: Final = frozenset({"E8"})
"""The flows whose steps this binding performs; binding another flow's steps adds it here."""
_STEPS_WAIT: Final = "its steps wait for the task that binds the other flows of UC-19"
_ONLY_FIELD: Final = 'that species is the only field of the assignment of "Wanda"'
_READS: Final = {
    "PACHA returns the field to the review queue at once, for the coordinators' next review batch",
    'PACHA closes the assignment of "Wanda" as Handed back, with that reason',
    'PACHA closes the assignment of "Wanda" as Complete, not as Handed back',
    'PACHA counts no vote of "Wanda" on the field',
    "PACHA returns that field to the review queue",
    'the assignment of "Wanda" stays open for the second field',
}


@dataclass
class EscalationWorld:
    """A review batch of three doubtful fields, and the escalations that an expert issues from it.

    Attributes:
        scene: The review batch, whose expert took it.
        shell: The Desktop shell beside the module, which lists the notices.
        people: The people that the steps name, by name.
        escalations: The escalation of each person who holds one.
        given_back: The field that the last give-back returned, for the Then steps.
        reason: The reason of the last give-back.
    """

    scene: ReviewScene
    shell: ShellBeside
    people: dict[str, PersonId] = field(default_factory=dict)
    escalations: dict[str, AssignmentId] = field(default_factory=dict)
    given_back: FieldOfASequenceId | None = None
    reason: str = ""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the review batch, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with (
            PartitionWorld.open(folder) as world,
            ShellBeside.beside(world, folder / "shell") as shell,
        ):
            yield cls(ReviewScene.take(world, doubts=3), shell)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        _refuse_other_flows(step)
        text = step.text
        if (one := _ESCALATED_ONE.fullmatch(text)) is not None:
            self._escalate(one["sender"], one["holder"], self.scene.fields[:1])
        elif text == _ONLY_FIELD:
            return  # The escalation of the step before holds that field alone.
        elif (two := _ESCALATED_TWO.fullmatch(text)) is not None:
            self._escalate(two["sender"], two["holder"], self.scene.fields[1:])
        else:
            self._unknown(step)

    def _person(self, name: str, *roles: Role) -> PersonId:
        if name not in self.people:
            self.people[name] = self.scene.another_expert(*roles)
        return self.people[name]

    def _escalate(self, sender: str, holder: str, fields: tuple[FieldOfASequenceId, ...]) -> None:
        # The expert wrote the escalation on her computer, and the cloud store lands it here.
        record = self.scene.escalation_record(
            self._person(holder, Role.SPECIALIST),
            *fields,
            time_limit=LIMIT,
            sender=self._person(sender),
        )
        self.world.arrive(record)
        self.escalations[holder] = AssignmentId(record.identifier)
        self.shell.issued_by(self.escalations[holder], self.people[sender])

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        _refuse_other_flows(step)
        text = step.text
        if (gives := _GIVES_BACK.fullmatch(text)) is not None:
            field_given = self.scene.fields[0 if self.escalations_fields() == 1 else 1]
            self.reason = gives["reason"] or "sigue sin verse"
            self.world.service.give_back_field(
                self.people[gives["holder"]], field_given, self.reason
            )
            self.given_back = field_given
            self.world.arrive(*self.world.outbox.appended[-1])
        elif (answers := _ANSWERS.fullmatch(text)) is not None:
            self.world.service.record_answer(
                self.people[answers["holder"]], self.scene.fields[2], self.scene.value_answer()
            )
            self.world.arrive(*self.world.outbox.appended[-1])
        else:
            self._unknown(step)

    def escalations_fields(self) -> int:
        """Count the fields that the first escalation holds, which tells the scenario's part."""
        first = min(self.escalations.values(), key=str)
        return len(
            self.world.rows(
                "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
                str(first),
            )
        )

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries and rows.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        _refuse_other_flows(step)
        text = step.text
        if text == 'PACHA tells "Henrik"':
            return self._told_henrik()
        if text not in _READS or self.given_back is None:
            self._unknown(step)
        # The step names get_escalation_outcome, so the scenario calls it before it reads the rows
        # that hold the answer; the harness reports it pending while that query is a skeleton.
        sender = next(iter(self.people.values()))
        self.world.service.get_escalation_outcome(sender, {self.given_back})
        return self._holds(text)

    def _told_henrik(self) -> bool:
        # The notice names the field, the escalation and her reason, as GiveBackNotice writes it.
        return any(
            notice.kind is NoticeKind.HANDED_BACK_ELSEWHERE
            and (notice.text, notice.field, notice.assignment)
            == (self.reason, self.given_back, self.escalations["Wanda"])
            for notice in self.shell.notices_of(self.people["Henrik"])
        )

    def _holds(self, text: str) -> bool:
        wanda, field_given = self.people["Wanda"], self.given_back
        assert field_given is not None
        escalation = str(self.escalations["Wanda"])
        state = self.world.rows("SELECT state FROM assignment WHERE id = ?", escalation)[0][0]
        if text.endswith("with that reason"):
            kept = self.world.rows("SELECT reason FROM give_back WHERE escalation = ?", escalation)
            return state == "Handed back" and kept == [(self.reason,)]
        if text.startswith("PACHA counts no vote"):
            return not self.world.rows(
                "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.field_of_a_sequence = ? AND a.counted = 1",
                str(wanda),
                str(field_given),
            )
        if text.startswith("the assignment"):
            return state in {"Issued", "Being worked"}
        if "as Complete" in text:
            return state == "Complete"
        # The field is hers no more: no escalation holds it for her (UC-19 E8).
        return not held_fields(self.world.own.connection, field=str(field_given))

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.world)

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-19", step)


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        pytest.skip(f"{PENDING} UC-19 flow {step.flow}: {_STEPS_WAIT}")


open_world = EscalationWorld.open
__all__ = ["EscalationWorld", "open_world"]
