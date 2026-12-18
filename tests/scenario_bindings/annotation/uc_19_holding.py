"""The steps of UC-19 E1 to E4: who may receive a field, and who holds it now.

E1 and E2 ask who can take an escalation. E1 sets an expert inactive through ``update_person`` of
Synchronisation and membership, which the world wires beside Annotation. E3 hands a field back to
the person who sent it, and E4 shows an expert that a coordinator replaced her on the review
batch, so she no longer holds the field (UC-19 E1.1, E2.1, E3.1, E3.2, E4.1).
"""

import datetime as dt
import re
import uuid
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.annotation.errors import RecipientCannotReceive
from pacha.annotation.escalation_records import held_fields
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    Doubt,
    EscalationCandidate,
    EscalationRecord,
    FieldHolding,
    RefusedField,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldReaders,
    HoldingLostReason,
    RefusalReason,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.support.answers import give_facts
from tests.support.founding import DETAILS, PLACE, access, founding_world
from tests.support.people import founder_of
from tests.support.people_beside import PeopleBeside
from tests.support.review_answers import ReviewScene
from tests.support.review_queries import ReviewQueue

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_19 import EscalationWorld

FLOWS: Final = frozenset({"E1", "E2", "E3", "E4"})
"""The flows of UC-19 that these steps run."""

_EXPERTS_ACTIVE: Final = re.compile(
    r'the experts "(?P<one>\w+)" and "(?P<two>\w+)" and the specialist in birds'
    r' "(?P<specialist>\w+)" are active'
)
_RESTRICTED: Final = re.compile(
    r'the restricted field "(?P<field>[\w ]+)" is kept to coordinators and is doubtful in the'
    r' review batch of "(?P<holder>\w+)"'
)
_SETS_INACTIVE: Final = re.compile(r'"(?P<coordinator>\w+)" sets "(?P<person>\w+)" inactive')
_ESCALATES: Final = re.compile(
    r'(?:a minute later )?"(?P<sender>\w+)" escalates (?:the guan field|"(?P<field>[\w ]+)")'
    r' to "(?P<holder>\w+)"'
)
_CANNOT_RECEIVE: Final = re.compile(r'PACHA says that "(?P<person>\w+)" can no longer receive it')
_CAN_RECEIVE: Final = re.compile(
    r'PACHA shows that "(?P<one>\w+)" and "(?P<two>\w+)" can receive it'
)
_MAY_NOT_SEE: Final = re.compile(
    r'PACHA says that "(?P<person>\w+)" may not see that field and that nobody else active can'
    r" receive it by name"
)
_ONLY_EXPERT: Final = '"Nadia" is the only active expert, and no specialist has been invited'
_DOUBTFUL_FIELD: Final = re.compile(r'a doubtful (?:guan )?field is in the review batch of "(\w+)"')
_ASKS: Final = '"Nadia" asks to escalate the field'
_NOBODY: Final = "PACHA says that nobody can receive it by name"
_TO_NOBODY: Final = re.compile(r'PACHA says that "Nadia" may escalate it to nobody')
_STAYS_WITH: Final = re.compile(r'the field stays in the review batch of "(?P<holder>\w+)"')
_NO_ASSIGNMENT: Final = "no assignment is issued"
_REPLACED: Final = re.compile(
    r'an hour ago "(?P<coordinator>\w+)" replaced the expert "(?P<old>\w+)" with the expert'
    r' "(?P<new>\w+)" on the review batch "[\w-]+"'
)
_ASKS_21ST: Final = re.compile(r'"(?P<expert>\w+)" asks to escalate the 21st field of')
_HELD_NOW: Final = re.compile(r'PACHA says that the batch is now held by "(?P<holder>\w+)"')
_SENT: Final = re.compile(
    r'the expert "(?P<sender>\w+)" escalated the species of the guan in the sequence'
    r' "[\w-]+" to the expert "(?P<holder>\w+)", with a doubt'
)
_ONLY_FIELD: Final = re.compile(
    r"that species is the only field of the assignment that the escalation issued to"
)
_HANDS_BACK: Final = re.compile(r'"(?P<holder>\w+)" names "(?P<sender>\w+)" to hand the field to')
_CONFIRMS: Final = '"Henrik" confirms'
_WARNS: Final = "PACHA warns that the field would go back to the person who sent it"
_SHOWS_HISTORY: Final = re.compile(r"PACHA shows the field's history: the escalation of")
_REMOVES: Final = re.compile(r"PACHA removes the field from the fields escalated to")
_CLOSES: Final = re.compile(r"PACHA closes as Complete the assignment that the escalation of")
_WAITING: Final = re.compile(r"PACHA shows the field waiting in the work of")
_NOTHING_REACHES: Final = re.compile(r'nothing of the field reaches "(?P<name>\w+)"')
_NO_ASSIGNMENT_FOR: Final = re.compile(r'no assignment is issued for "[\w ]+"')
DOUBT: Final = "the head is hidden by a branch"
"""The words of the doubt that the sender of E3 wrote."""
_NO_DOUBT: Final = Doubt(reason=None, text=None)
_MINUTE: Final = dt.timedelta(minutes=1)
_HOUR: Final = dt.timedelta(hours=1)


class HoldingSteps:  # pylint: disable=too-many-instance-attributes  # Each fact that a step keeps.
    """Performs the steps of E1 to E4 over the world of one scenario."""

    def __init__(self, world: "EscalationWorld", folder: Path, stack: ExitStack) -> None:
        """Keep the world, and the means to open the computer of Synchronisation when E1 needs it.

        Args:
            world: The world of the scenario.
            folder: The scenario's folder, which holds the second computer beside the first.
            stack: Closes the second computer at the scenario's end.
        """
        self._world = world
        self._folder = folder
        self._stack = stack
        self._beside: PeopleBeside | None = None
        self._restricted: ReviewScene | None = None
        self._candidates: list[EscalationCandidate] = []
        self._refusal: RecipientCannotReceive | None = None
        self._holding: FieldHolding | None = None
        self._history: list[EscalationRecord] = []
        self._escalated: FieldOfASequenceId | None = None
        self._issued_before: list[AssignmentSummary] = []

    # -- Shortcuts ------------------------------------------------------------------------------

    @property
    def _scene(self) -> ReviewScene:
        return self._world.scene

    def _person(self, name: str) -> PersonId:
        return self._world.people[name]

    def _known(self, name: str, person: PersonId) -> PersonId:
        # The screen names a person by her display name, which the fake view keeps.
        self._world.people[name] = person
        self._world.world.people.names[person] = name
        return person

    def _computer(self) -> PeopleBeside:
        """Open the computer of Synchronisation and membership beside the world, once."""
        if self._beside is None:
            self._folder.mkdir()
            sync = self._stack.enter_context(founding_world(self._folder, locale="es_EC"))
            sync.service.found_organisation(access(), PLACE, DETAILS)
            self._beside = PeopleBeside.over(sync, self._world.world, founder_of(sync))
        return self._beside

    # -- Given ----------------------------------------------------------------------------------

    def given(self, step: Step) -> bool:
        """Build the state of a Given step of E1 to E4.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        text = step.text
        if (active := _EXPERTS_ACTIVE.fullmatch(text)) is not None:
            self._active_people(active)
        elif (restricted := _RESTRICTED.fullmatch(text)) is not None:
            holder = self._person(restricted["holder"])
            self._restricted = ReviewScene.take(
                self._world.world,
                doubts=1,
                readers=FieldReaders.COORDINATORS_ONLY,
                holder=holder,
            )
        elif text == _ONLY_EXPERT:
            self._known("Nadia", self._scene.expert)
        elif (doubtful := _DOUBTFUL_FIELD.fullmatch(text)) is not None:
            # The scene's review batch holds the doubtful field, and its expert is the one named.
            self._known(doubtful[1], self._scene.expert)
        elif (replaced := _REPLACED.fullmatch(text)) is not None:
            self._replace(replaced)
        elif (sent := _SENT.fullmatch(text)) is not None:
            self._send(sent["sender"], sent["holder"])
        elif _ONLY_FIELD.match(text) is None:
            return False
        return True

    def _active_people(self, active: re.Match[str]) -> None:
        # Henrik holds the review batch. Greta is admitted on the computer of Synchronisation, so
        # that update_person can set her inactive. The specialist exists in Annotation's view only.
        self._known(active["one"], self._scene.expert)
        self._known(active["two"], self._computer().admit(active["two"], Role.EXPERT))
        self._known(active["specialist"], self._scene.another_expert(Role.SPECIALIST))

    def _replace(self, replaced: re.Match[str]) -> None:
        # The coordinator replaced the expert an hour ago, so the new expert's take is later.
        world, scene = self._world.world, self._scene
        self._known(replaced["old"], scene.expert)
        self._known(replaced["new"], scene.another_expert())
        self._known(replaced["coordinator"], scene.another_expert(Role.COORDINATOR))
        scene.close(scene.assignment, "Reassigned")
        world.clock.advance(_MINUTE)
        world.service.take_batch(self._person(replaced["new"]), scene.offer.batch)
        world.arrive(*world.outbox.appended[-1])
        world.clock.advance(_HOUR)

    def _send(self, sender: str, holder: str) -> None:
        # The three doubtful fields wait in the review queue, the least certain first, and the
        # second one escalates, so that the screen can show it before the first.
        world, scene = self._world.world, self._scene
        give_facts(world, scene.offer.sequences)
        queue = ReviewQueue(scene=scene, flagger=scene.expert, entries={})
        for place, row in enumerate(scene.fields):
            queue.queue(row, ReviewReason.ANSWERS_DISAGREE)
            queue.set_lead(row, float(place + 1))
        self._known(sender, scene.expert)
        self._known(holder, scene.another_expert())
        self._escalated = scene.fields[1]
        world.service.escalate_fields(
            scene.expert, {self._escalated}, Doubt(reason=None, text=DOUBT), self._person(holder)
        )
        world.arrive(*world.outbox.appended[-1])
        world.clock.advance(_MINUTE)  # Her later act on the field comes after this escalation.

    # -- When -----------------------------------------------------------------------------------

    def when(self, step: Step) -> bool:
        """Carry out a When step of E1 to E4, through the service layer.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        text, scene = step.text, self._scene
        service, world = self._world.world.service, self._world.world
        if (inactive := _SETS_INACTIVE.fullmatch(text)) is not None:
            self._computer().set_inactive(self._person(inactive["person"]))
        elif (escalates := _ESCALATES.fullmatch(text)) is not None:
            world.clock.advance(_MINUTE)
            field = self._restricted_scene.field if escalates["field"] else scene.field
            self._try_escalating(self._person(escalates["sender"]), field, escalates["holder"])
        elif text == _ASKS:
            self._remember_assignments()
            self._candidates = service.list_escalation_candidates(scene.expert, {scene.field})
        elif (asks := _ASKS_21ST.match(text)) is not None:
            self._remember_assignments()
            self._holding = service.get_field_holding(self._person(asks["expert"]), scene.field)
        elif (hands := _HANDS_BACK.fullmatch(text)) is not None:
            self._history = service.list_escalation_history(
                self._person(hands["holder"]), self._escalated_field
            )
        elif text == _CONFIRMS:
            service.escalate_fields(
                self._person("Henrik"), {self._escalated_field}, _NO_DOUBT, self._person("Greta")
            )
            world.arrive(*world.outbox.appended[-1])
        else:
            return False
        return True

    def _remember_assignments(self) -> None:
        batch = self._scene.offer.batch
        self._issued_before = self._service.list_issued_assignments(self._scene.expert, {batch})

    @property
    def _restricted_scene(self) -> ReviewScene:
        assert self._restricted is not None, "a Given makes the restricted field first"
        return self._restricted

    @property
    def _escalated_field(self) -> FieldOfASequenceId:
        assert self._escalated is not None, "a Given escalates the field first"
        return self._escalated

    def _try_escalating(self, sender: PersonId, field: FieldOfASequenceId, holder: str) -> None:
        # A person who cannot receive the field refuses the act and writes nothing.
        world = self._world.world
        self._refusal = None
        try:
            world.service.escalate_fields(sender, {field}, _NO_DOUBT, self._person(holder))
        except RecipientCannotReceive as refusal:
            self._refusal = refusal
            return
        world.arrive(*world.outbox.appended[-1])
        self._world.escalations[holder] = self._escalation_to(holder)

    def _escalation_to(self, holder: str) -> AssignmentId:
        (row,) = self._world.world.rows(
            "SELECT id FROM assignment WHERE holder = ? ORDER BY issued_at DESC LIMIT 1",
            str(self._person(holder)),
        )
        return AssignmentId(uuid.UUID(str(row[0])))

    # -- Then -----------------------------------------------------------------------------------

    def then(self, step: Step) -> bool | None:
        """Read a Then step of E1 to E4 through queries and rows.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow not in FLOWS:
            return None
        text = step.text
        readings: list[tuple[re.Pattern[str] | str, Callable[[re.Match[str] | None], bool]]] = [
            (_CANNOT_RECEIVE, self._cannot_receive),
            (_CAN_RECEIVE, self._can_receive),
            (_MAY_NOT_SEE, self._may_not_see),
            (_NOBODY, lambda _: self._nobody_can_receive()),
            (_TO_NOBODY, lambda _: self._may_escalate_to_nobody()),
            (_STAYS_WITH, self._stays_with),
            (_NO_ASSIGNMENT, lambda _: self._no_assignment()),
            (_HELD_NOW, self._held_now),
            (_WARNS, lambda _: self._warns()),
            (_SHOWS_HISTORY, lambda _: self._shows_history()),
            (_REMOVES, lambda _: self._removed_from_henrik()),
            (_CLOSES, lambda _: self._closed_complete()),
            (_WAITING, lambda _: self._waits_first()),
            (_NOTHING_REACHES, lambda _: self._nothing_reaches_wanda()),
            (_NO_ASSIGNMENT_FOR, lambda _: self._nothing_reaches_wanda()),
        ]
        for pattern, reading in readings:
            found = pattern.match(text) if isinstance(pattern, re.Pattern) else None
            if found is not None or pattern == text:
                return reading(found)
        return None

    @property
    def _service(self) -> Annotation:
        return self._world.world.service

    def _names_of(self, candidates: list[EscalationCandidate]) -> set[str]:
        return {each.display_name for each in candidates}

    def _cannot_receive(self, found: re.Match[str] | None) -> bool:
        # The escalation refused her, and the list of people who may take the field leaves her out.
        assert found is not None
        scene = self._scene
        candidates = self._service.list_escalation_candidates(scene.expert, {scene.field})
        refused = self._service.list_refused_fields(
            scene.expert, {scene.field}, self._person(found["person"])
        )
        return (
            isinstance(self._refusal, RecipientCannotReceive)
            and found["person"] not in self._names_of(candidates)
            and refused == [RefusedField(field=scene.field, reason=RefusalReason.PERSON_INACTIVE)]
        )

    def _can_receive(self, found: re.Match[str] | None) -> bool:
        assert found is not None
        scene = self._scene
        candidates = self._service.list_escalation_candidates(scene.expert, {scene.field})
        return self._names_of(candidates) == {found["one"], found["two"]}

    def _may_not_see(self, found: re.Match[str] | None) -> bool:
        assert found is not None
        restricted = self._restricted_scene
        candidates = self._service.list_escalation_candidates(restricted.expert, {restricted.field})
        refused = self._service.list_refused_fields(
            restricted.expert, {restricted.field}, self._person(found["person"])
        )
        return (
            isinstance(self._refusal, RecipientCannotReceive)
            and candidates == []
            and refused
            == [RefusedField(field=restricted.field, reason=RefusalReason.FIELD_NOT_VISIBLE)]
        )

    def _nobody_can_receive(self) -> bool:
        scene = self._scene
        return self._service.list_escalation_candidates(scene.expert, {scene.field}) == []

    def _may_escalate_to_nobody(self) -> bool:
        # With nobody to name, she still holds a field that is not Final, so she may escalate it to
        # nobody or answer it herself.
        scene = self._scene
        no_candidate = self._service.list_escalation_candidates(scene.expert, {scene.field}) == []
        held = self._world.world.rows(
            "SELECT s.state FROM held_field h JOIN field_of_a_sequence s"
            " ON s.id = h.field_of_a_sequence WHERE h.field_of_a_sequence = ? AND h.held = 1",
            str(scene.field),
        )
        return no_candidate and held == [("Open",)]

    def _stays_with(self, found: re.Match[str] | None) -> bool:
        assert found is not None
        # The holding screen is for a person who no longer holds the field (P3 of
        # get_field_holding), so someone who never held it reads it. The open hold names the
        # holder that the screen must give.
        onlooker = self._world.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        holding = self._service.get_field_holding(onlooker, self._scene.field)
        held = self._world.world.rows(
            "SELECT a.holder FROM held_field h JOIN batch_assignment b ON b.batch = h.review_batch"
            " JOIN assignment a ON a.id = b.id WHERE h.field_of_a_sequence = ? AND h.held = 1"
            " AND a.state IN (?, ?)",
            str(self._scene.field),
            AssignmentState.ISSUED.value,
            AssignmentState.BEING_WORKED.value,
        )
        return holding.holder == found["holder"] and held == [(str(self._person(found["holder"])),)]

    def _held_now(self, found: re.Match[str] | None) -> bool:
        assert found is not None
        assert self._holding is not None, "the When step asks first"
        # The screen reads the holding again, which says the same as when she asked.
        holding = self._service.get_field_holding(self._person("Greta"), self._scene.field)
        return (
            holding == self._holding
            and holding.holder == found["holder"]
            and holding.reason is HoldingLostReason.REPLACED
        )

    def _no_assignment(self) -> bool:
        # Asking changes nothing: the assignments on the batch are those that existed before she
        # asked, and no escalation holds a field.
        scene = self._scene
        issued = self._service.list_issued_assignments(scene.expert, {scene.offer.batch})
        return issued == self._issued_before and not held_fields(self._world.world.own.connection)

    def _warns(self) -> bool:
        history = self._service.list_escalation_history(
            self._person("Henrik"), self._escalated_field
        )
        return [each.assigned_by for each in history][-1:] == ["Greta"]

    def _shows_history(self) -> bool:
        history = self._service.list_escalation_history(
            self._person("Henrik"), self._escalated_field
        )
        return [(each.assigned_by, each.holder, each.doubt) for each in history] == [
            ("Greta", "Henrik", Doubt(reason=None, text=DOUBT))
        ]

    def _removed_from_henrik(self) -> bool:
        outcome = self._service.get_escalation_outcome(
            self._person("Henrik"), {self._escalated_field}
        )
        holders = [
            holder
            for _, _, holder, _ in held_fields(
                self._world.world.own.connection, field=str(self._escalated_field)
            )
        ]
        return outcome.holder == "Greta" and holders == [str(self._person("Greta"))]

    def _closed_complete(self) -> bool:
        self._service.get_escalation_outcome(self._person("Henrik"), {self._escalated_field})
        states = self._world.world.rows(
            "SELECT state FROM assignment WHERE holder = ?", str(self._person("Henrik"))
        )
        return states == [("Complete",)]

    def _waits_first(self) -> bool:
        # The field that came back is the next of her work, before the doubtful fields that her
        # review batch still holds (UC-19 E3.2).
        greta = self._person("Greta")
        self._service.get_escalation_outcome(greta, {self._escalated_field})
        following = self._service.get_next_doubtful_field(greta, None, local_media_only=False)
        escalated_sequence = self._world.world.rows(
            "SELECT sequence FROM field_of_a_sequence WHERE id = ?", str(self._escalated_field)
        )
        return following is not None and [(str(following.sequence),)] == escalated_sequence

    def _nothing_reaches_wanda(self) -> bool:
        restricted = self._restricted_scene
        outcome = self._service.get_escalation_outcome(restricted.expert, {restricted.field})
        return outcome.escalated_count == 0 and not held_fields(
            self._world.world.own.connection, field=str(restricted.field)
        )
