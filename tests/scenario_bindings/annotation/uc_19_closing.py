"""Steps of UC-19 E7, an escalated field that settles before the specialist answers.

The first part ends the doubt by a discard, and the two others make a field Final by a new version
of the rule before the specialist's late answer arrives. The flow needs a rule, the experts on
hand and a batch that the doubt came from, so it opens a world of its own with the Desktop shell
beside it. The shell's audience is a fake, which each step tells what Annotation would say.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.audience import ClosedAssignment, ReopenedField
from pacha.shared_kernel.dtos import Answer, Doubt, FieldOutcome
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    FieldState,
    NoticeKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, give_facts
from tests.support.assignment_acts import AssignmentActScene
from tests.support.consensus import ActivityAwareExperts, draw_nothing, queue_as_disagreeing
from tests.support.exchange_world import world_in
from tests.support.review_answers import ReviewScene
from tests.support.review_votes import seed_vote
from tests.support.rule_contract import bare_parameters
from tests.support.scenario_worlds import ShellBeside

if TYPE_CHECKING:
    from collections.abc import Callable

    from pacha.shared_kernel.records import Record
    from tests.scenario_bindings.annotation.uc_19 import EscalationWorld

_DOUBT: Final = "only the back shows"


class ClosingSteps:  # pylint: disable=too-many-instance-attributes  # Each fact of the flow.
    """Performs the steps of UC-19 E7 over a world with a rule, a shell and experts."""

    def __init__(self, world: "EscalationWorld", experts: ActivityAwareExperts) -> None:
        """Keep the scenario's world, whose folder and stack hold this flow's own files.

        Args:
            world: The world of the scenario.
            experts: The reader of the experts, which honours a person set inactive.
        """
        self._host = world
        self._experts = experts
        self._people: dict[str, PersonId] = {}
        self._opened: tuple[PartitionWorld, ShellBeside] | None = None
        self._scene: ReviewScene | None = None
        self._field: FieldOfASequenceId | None = None
        self._escalation: AssignmentId | None = None
        self._source: AssignmentActScene | None = None
        self._other: PersonId | None = None
        self._value: FieldValueId | None = None
        self._late: tuple[Record, ...] = ()
        self._versions = 1
        self._parts = 0

    def perform(self, step: Step) -> bool | None:
        """Perform one step of the flow.

        Args:
            step: The step.

        Returns:
            None for a Given or a When step that ran, the verdict of a Then step.
        """
        checks: dict[str, Callable[[], bool]] = {
            "the field is no longer doubtful": self._not_doubtful,
            'PACHA closes the assignment of "Wanda" as Complete': self._complete,
            'PACHA tells "Wanda" and "Henrik"': self._told_of_the_completion,
            "PACHA keeps the answer and counts it as one more vote": self._counted,
            "PACHA sends the field to the other experts": self._back_in_the_queue,
            'PACHA tells "Nadia" and the authors of the field\'s answers': self._told_of_reopening,
            "PACHA lists the field on the coordinators' first screen as \"necesita otro experto o"
            ' un especialista"': self._listed,
        }
        if step.text in checks:
            return checks[step.text]()
        acts: dict[str, Callable[[], None]] = {
            'the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds': (
                self._escalated_from_a_batch
            ),
            '"Nadia" is a coordinator': lambda: None,
            '"Nadia" discards the answers of the batch the doubt came from, before "Wanda" opens'
            " the field": self._discard,
            'the answer of "Wanda" arrives two days later from a laptop that was offline': (
                self._late_arrives
            ),
            '"Henrik" escalated a second guan field to "Wanda", and that field became Final'
            ' before "Wanda" answered': self._second_part,
            'the expert "Greta" is active': self._greta_is_active,
            'the late answer of "Wanda", counted at an expert\'s weight, takes that field out of'
            " Final": self._late_arrives,
            '"Henrik" escalated a third guan field to "Wanda", that field became Final before'
            ' "Wanda" answered, and no other expert is active': self._third_part,
            'the late answer of "Wanda" takes that field out of Final': self._late_arrives,
        }
        acts[step.text]()
        return None

    # -- Shortcuts ------------------------------------------------------------------------------

    @property
    def _world(self) -> PartitionWorld:
        assert self._opened is not None
        return self._opened[0]

    @property
    def _shell(self) -> ShellBeside:
        assert self._opened is not None
        return self._opened[1]

    @property
    def _row(self) -> FieldOfASequenceId:
        assert self._field is not None
        return self._field

    def _grant(self, name: str, role: Role) -> None:
        self._people.setdefault(name, PersonId(uuid.uuid4()))
        self._world.people.give(self._people[name], role)
        self._world.people.names[self._people[name]] = name
        since = START - dt.timedelta(days=1)
        landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
        self._experts.grants.append((self._people[name], role, since, landed))

    def _outcome(self) -> FieldOutcome:
        return self._world.service.get_field_outcome(self._people["Wanda"], self._row)

    def _told(self, name: str, kind: NoticeKind) -> bool:
        return any(notice.kind is kind for notice in self._shell.notices_of(self._people[name]))

    def _escalate(self) -> None:
        # Henrik names Wanda, and the record lands as the cloud store hands it back.
        self._world.service.escalate_fields(
            self._people["Henrik"],
            {self._row},
            Doubt(reason=None, text=_DOUBT),
            self._people["Wanda"],
        )
        records = self._world.outbox.appended[-1]
        (escalation,) = [each for each in records if each.type == "Escalation"]
        self._escalation = AssignmentId(escalation.identifier)
        self._shell.issued_by(self._escalation, self._people["Henrik"])
        self._world.arrive(*records)

    def _answers_offline(self, value: FieldValueId) -> None:
        # Wanda answers on her laptop without a connection: the record waits there.
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(value),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        self._world.service.record_answer(self._people["Wanda"], self._row, answer)
        self._late = tuple(self._world.outbox.appended[-1])

    # -- Given and When -------------------------------------------------------------------------

    def _escalated_from_a_batch(self) -> None:
        folder = Path(self._host.folder) / "closing"
        stack = self._host.stack
        world = stack.enter_context(PartitionWorld.open(folder, experts=self._experts))
        shell = stack.enter_context(ShellBeside.beside(world, folder / "shell"))
        self._opened = world, shell
        self._grant("Henrik", Role.EXPERT)
        self._grant("Wanda", Role.SPECIALIST)
        self._grant("Nadia", Role.COORDINATOR)
        # The annotator of a batch answered the field, and the doubt came from that batch.
        self._source = AssignmentActScene.open(world, complete=True)
        self._found(world, self._source.listed)
        sequence = self._source.act.offer.sequences[0]
        offer = self._source.act.scene.review_batch_over(
            ((sequence, self._source.listed),), ReviewReason.ANSWERS_DISAGREE
        )
        world.media.sizes[offer.batch] = 1_000
        give_facts(world, (sequence,))
        world.service.take_batch(self._people["Henrik"], offer.batch)
        world.arrive(*world.outbox.appended[-1])
        ((row,),) = world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(sequence),
            str(self._source.listed),
        )
        self._field = FieldOfASequenceId(uuid.UUID(str(row)))
        # Another annotator named another value, which made the two answers disagree.
        self._other = self._source.act.scene.person("Oscar", Role.ANNOTATOR)
        ((value,),) = world.rows(
            "SELECT id FROM field_value WHERE field = ? ORDER BY position LIMIT 1",
            str(self._source.listed),
        )
        self._value = FieldValueId(uuid.UUID(str(value)))
        seed_vote(
            world,
            self._other,
            self._value,
            role=Role.ANNOTATOR,
            row=self._field,
        )
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
                " raised_by, field_of_a_sequence) VALUES (?, ?, ?, 1, NULL, ?)",
                (str(uuid.uuid4()), ReviewReason.ANSWERS_DISAGREE.value, START.isoformat(), row),
            )
        self._escalate()

    def _found(self, world: PartitionWorld, field: ObservationFieldId) -> None:
        # The scene's organisation gets its rule after the batch, with no random check.
        ((organisation,),) = world.rows(
            "SELECT organisation FROM observation_field WHERE id = ?", str(field)
        )
        self._experts.organisation = OrganisationId(uuid.UUID(str(organisation)))
        world.people.organisation = self._experts.organisation
        world.arrive(
            founding_record(world.clock, organisation=self._experts.organisation),
        )
        # A drawn field would wait for a person again and keep the escalation open.
        draw_nothing(world)

    def _discard(self) -> None:
        source = self._source
        assert source is not None
        assert self._escalation is not None
        self._world.service.discard_assignment_answers(
            self._people["Nadia"], source.assignment, "the wrong photos", {source.listed}
        )
        records = self._world.outbox.appended[-1]
        self._shell.audience.settled[records[-1].identifier] = (self._closed(),)
        self._world.arrive(*records)

    def _closed(self) -> ClosedAssignment:
        assert self._escalation is not None
        return ClosedAssignment(self._escalation, self._people["Wanda"], self._people["Henrik"])

    def _late_arrives(self) -> None:
        self._parts += 1
        if not self._late:
            # The first part: she answers on her laptop the value that Oscar chose.
            assert self._value is not None
            self._answers_offline(self._value)
        folder = Path(self._host.folder) / f"laptop{self._parts}"
        folder.mkdir()
        laptop = self._host.stack.enter_context(world_in(folder)).computer("wanda")
        laptop.synchronise()
        self._world.clock.advance(dt.timedelta(days=2))
        if self._parts > 1:
            # Annotation would name the field that left Final and the authors of its answers.
            authors = {
                PersonId(uuid.UUID(str(person)))
                for (person,) in self._world.rows(
                    "SELECT a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
                    " WHERE o.field_of_a_sequence = ?",
                    str(self._row),
                )
            }
            self._shell.audience.coordinator_set = frozenset({self._people["Nadia"]})
            (answer,) = [each for each in self._late if each.type == "Answer"]
            self._shell.audience.reopened[answer.identifier] = (
                ReopenedField(self._row, frozenset(authors)),
            )
        self._world.arrive(*self._late)
        self._late = ()

    def _final_before_she_answers(self, row: FieldOfASequenceId) -> None:
        # Wanda answers offline, then two annotators agree and a new version of the rule accepts
        # two of them, which makes the field Final and closes her escalation.
        scene = self._scene
        assert scene is not None
        self._field = row
        queue_as_disagreeing(self._world, (row,))
        self._escalate()
        self._answers_offline(scene.values[1])
        for name in ("Ana", "Bruno"):
            seed_vote(
                self._world,
                scene.scene.person(f"{name} {self._versions}", Role.ANNOTATOR),
                scene.values[0],
                role=Role.ANNOTATOR,
                row=row,
            )
        self._world.service.update_consensus_rule(
            self._people["Nadia"],
            RuleVersionNumber(self._versions),
            bare_parameters(
                minimum_agreeing_people=2,
                ordinary_target=0.9 - self._versions / 100,
                detector_blank_weight=0.5,
            ),
        )
        self._versions += 1
        self._world.arrive(self._world.outbox.appended[-1][-1])
        ((state,),) = self._world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        assert state == FieldState.FINAL.value, f"the field of the part is {state}"

    def _second_part(self) -> None:
        scene = self._scene
        if scene is None:
            scene = self._scene = ReviewScene.take(
                self._world, holder=self._people["Henrik"], doubts=3
            )
            give_facts(self._world, scene.offer.sequences)
        self._final_before_she_answers(scene.fields[0])

    def _greta_is_active(self) -> None:
        self._grant("Greta", Role.EXPERT)

    def _third_part(self) -> None:
        assert self._scene is not None
        self._experts.inactive.update({self._people["Henrik"], self._people["Greta"]})
        self._final_before_she_answers(self._scene.fields[1])

    # -- Then -----------------------------------------------------------------------------------

    def _not_doubtful(self) -> bool:
        assert self._other is not None
        outcome = self._world.service.get_field_outcome(self._other, self._row)
        return not outcome.in_review_queue

    def _complete(self) -> bool:
        # The step names get_escalation_outcome, which names the closed escalation.
        outcome = self._world.service.get_escalation_outcome(self._people["Henrik"], {self._row})
        ((state,),) = self._world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(self._escalation)
        )
        return outcome.assignment == self._escalation and state == AssignmentState.COMPLETE.value

    def _told_of_the_completion(self) -> bool:
        return self._told("Wanda", NoticeKind.COMPLETED) and self._told(
            "Henrik", NoticeKind.COMPLETED
        )

    def _counted(self) -> bool:
        answers = self._world.service.list_answers_on_field(self._people["Nadia"], self._row)
        return any(answer.author == "Wanda" and answer.counted_as_vote for answer in answers)

    def _back_in_the_queue(self) -> bool:
        outcome = self._outcome()
        return outcome.state is not FieldState.FINAL and outcome.in_review_queue

    def _told_of_reopening(self) -> bool:
        reopened = self._shell.audience.reopened.values()
        authors = {person for fields in reopened for field in fields for person in field.authors}
        return (
            self._told("Nadia", NoticeKind.FIELD_REOPENED)
            and bool(authors)
            and all(
                any(
                    notice.kind is NoticeKind.FIELD_REOPENED
                    for notice in self._shell.notices_of(person)
                )
                for person in authors
            )
        )

    def _listed(self) -> bool:
        return self._outcome().waits_for_another_expert
