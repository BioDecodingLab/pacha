"""The steps of UC-19 for the flows main, V1, V2, V3 and E9, over the world of ``uc_19.py``.

The main flow asks two fields of one sequence, so its Given steps cut a review batch of their own.
The other flows use the three fields that the world's batch holds, one in each sequence.
"""

import re
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import Doubt, EscalationOutcome, RefusedField
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldReaders,
    RefusalReason,
    ReviewReason,
    Role,
    WaitsFor,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.consensus import land_waiting, queue_as_disagreeing
from tests.support.review_answers import ReviewScene
from tests.support.review_votes import seed_vote
from tests.support.store_connection import StoreConnection

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_19 import EscalationWorld

FLOWS: Final = frozenset({"main", "V1", "V2", "V3", "E9"})
"""The flows whose steps this module performs."""
_TAIL: Final = "the tail is hidden"
_BACK: Final = "only the back shows"
_ASSIGNMENTS: Final = "SELECT id, state, holder FROM assignment ORDER BY id"
_FIELDS_OF: Final = (
    "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?"
)
_ROW_OF: Final = "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
_SAID: Final = "SELECT text FROM message WHERE field_of_a_sequence = ? ORDER BY written_at"
_HELD: Final = "SELECT held FROM held_field WHERE field_of_a_sequence = ?"


class EscalationFlowSteps:  # pylint: disable=too-many-instance-attributes  # Each fact of a flow.
    """Performs the steps of the flows main, V1, V2, V3 and E9 over one scenario's world."""

    def __init__(self, world: "EscalationWorld") -> None:
        """Keep the world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._sequence: SequenceId | None = None
        self._species: FieldOfASequenceId | None = None
        self._count: FieldOfASequenceId | None = None
        self._asked: tuple[FieldOfASequenceId, ...] = ()
        self._assignments_before: list[tuple[object, ...]] = []
        self._connected = True
        self._saved_before: tuple[bytes, int] = (b"", 0)
        self._dropped: StoreConnection | None = None
        self._needs_cloud = False
        self._escalated_online = False

    # -- Shortcuts ------------------------------------------------------------------------------

    def _person(self, name: str) -> PersonId:
        return self._world.people[name]

    def _known(self, name: str, person: PersonId) -> PersonId:
        self._world.people[name] = person
        self._world.world.people.names[person] = name
        return person

    @property
    def _field(self) -> FieldOfASequenceId:
        """The field that the flow escalates."""
        return self._species or self._world.scene.field

    def _row(
        self, sequence: SequenceId, observation_field: ObservationFieldId
    ) -> FieldOfASequenceId:
        found = self._world.world.rows(_ROW_OF, str(sequence), str(observation_field))
        return FieldOfASequenceId(uuid.UUID(str(found[0][0])))

    def _shown_to(self, name: str) -> set[FieldOfASequenceId]:
        # What the person's review screen shows next, which the take and the escalations decide.
        under = self._world.world.service.get_next_doubtful_field(
            self._person(name), None, local_media_only=False
        )
        return set() if under is None else {each.field for each in under.fields}

    def _held(self, field_of_a_sequence: FieldOfASequenceId) -> bool:
        # The holding of the row in its review batch, which the screen shows as her work there.
        found = self._world.world.rows(_HELD, str(field_of_a_sequence))
        return [tuple(row) for row in found] == [(1,)]

    def _issued(self) -> list[tuple[str, str]]:
        """Give the state and the holder of each assignment that did not exist before the act."""
        before = {row[0] for row in self._assignments_before}
        return [
            (str(state), str(holder))
            for each, state, holder in self._world.world.rows(_ASSIGNMENTS)
            if each not in before
        ]

    # -- Given ----------------------------------------------------------------------------------

    def given(self, step: Step) -> bool:
        """Build the state of a Given step.

        Args:
            step: The step.

        Returns:
            True when this module arranged it.
        """
        return step.flow in FLOWS and self._run(self._GIVEN, step)

    def when(self, step: Step) -> bool:
        """Carry out a When step through the service layer.

        Args:
            step: The step.

        Returns:
            True when this module performed it.
        """
        if step.flow not in FLOWS or not self._run(self._WHEN, step):
            return False
        if step.operations and step.operations[0].name != "escalate_fields":
            self._call(step)
        return True

    def _call(self, step: Step) -> None:
        # The step's row names the operations that PACHA's screen calls for it, so the step calls
        # each of them, whatever else it reads, and the harness checks that it did.
        for operation in step.operations:
            if operation.name in self._ROW_CALLS:
                self._ROW_CALLS[operation.name](self)

    def _sender(self) -> PersonId:
        return self._world.people.get("Greta") or self._world.scene.expert

    def _calls_outcome(self) -> None:
        self._world.world.service.get_escalation_outcome(self._sender(), {self._field})

    def _calls_history(self) -> None:
        self._world.world.service.list_escalation_history(self._sender(), self._field)

    def _calls_holding(self) -> None:
        self._world.world.service.get_field_holding(self._sender(), self._field)

    def _calls_issued(self) -> None:
        batch = self._world.scene.offer.batch
        self._world.world.service.list_issued_assignments(self._sender(), {batch})

    def _calls_candidates(self) -> None:
        self._world.world.service.list_escalation_candidates(self._sender(), {self._field})

    def _calls_connection(self) -> None:
        media = self._world.open_media()
        media.cloud.answers = self._dropped is None
        self._connected = media.service.get_cloud_connection(self._sender())

    def _calls_outbox_summary(self) -> None:
        computer = self._world.holding.computer()
        computer.sync.service.get_outbox_summary(computer.coordinator)

    _ROW_CALLS: Final = {
        "get_escalation_outcome": _calls_outcome,
        "list_escalation_history": _calls_history,
        "get_field_holding": _calls_holding,
        "list_issued_assignments": _calls_issued,
        "list_escalation_candidates": _calls_candidates,
        "get_cloud_connection": _calls_connection,
        "get_outbox_summary": _calls_outbox_summary,
    }

    def _run(
        self,
        steps: tuple[
            tuple[re.Pattern[str], Callable[["EscalationFlowSteps", re.Match[str]], None]], ...
        ],
        step: Step,
    ) -> bool:
        for pattern, act in steps:
            if (found := pattern.fullmatch(step.text)) is not None:
                act(self, found)
                return True
        return False

    def _experts_active(self, found: re.Match[str]) -> None:
        self._known(found["one"], self._world.scene.expert)
        self._known(found["two"], self._world.scene.another_expert())

    def _coordinator(self, found: re.Match[str]) -> None:
        self._known(found["name"], self._world.scene.another_expert(Role.COORDINATOR))

    def _two_fields_of_one_sequence(self, found: re.Match[str]) -> None:
        # The species and the count of one sequence are both doubtful, so the batch asks both.
        world, scene = self._world.world, self._world.scene.scene
        expert = self._known(found["name"], scene.person(found["name"], Role.EXPERT))
        sequence = SequenceId(uuid.uuid4())
        species, count = (ObservationFieldId(uuid.uuid4()) for _ in range(2))
        for observation_field in (species, count):
            world.give_field(observation_field, FieldReaders.EVERY_MEMBER)
            world.give_field_of_a_sequence(sequence, observation_field)
        offer = scene.review_batch_over(
            ((sequence, species), (sequence, count)), ReviewReason.ANSWERS_DISAGREE
        )
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(expert, offer.batch)
        land_waiting(world)
        give_facts(world, (sequence,))
        self._sequence = sequence
        self._species = self._row(sequence, species)
        self._count = self._row(sequence, count)
        queue_as_disagreeing(self._world.world, (self._species, self._count))

    def _holds_his_own_batch(self, found: re.Match[str]) -> None:
        # The last steps compare the escalated field with other doubtful fields, so he holds some.
        self._not_answered(found)
        world, scene = self._world.world, self._world.scene.scene
        offer = scene.review_batch(doubts=1)
        world.media.sizes[offer.batch] = 1_000
        give_facts(world, offer.sequences)
        world.service.take_batch(self._person("Henrik"), offer.batch)
        land_waiting(world)
        rows = world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(offer.sequences[0])
        )
        queue_as_disagreeing(
            self._world.world, (FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows)
        )

    def _not_answered(self, _found: re.Match[str]) -> None:
        # The named person is new to the field, which no seeded answer of hers touches.
        assert not self._world.world.rows(
            "SELECT 1 FROM answer WHERE classified_by = ?", str(self._person("Henrik"))
        )

    def _species_doubtful(self, found: re.Match[str]) -> None:
        self._known(found["name"], self._world.scene.expert)
        give_facts(self._world.world, self._world.scene.offer.sequences)

    def _three_guans(self, found: re.Match[str]) -> None:
        self._known(found["name"], self._world.scene.expert)
        self._asked = self._world.scene.fields
        give_facts(self._world.world, self._world.scene.offer.sequences)

    def _answered_third(self, found: re.Match[str]) -> None:
        seed_vote(
            self._world.world,
            self._person(found["name"]),
            self._world.scene.values[0],
            role=Role.ANNOTATOR,
            row=self._asked[2],
        )

    def _specialist(self, found: re.Match[str]) -> None:
        self._known(found["name"], self._world.scene.another_expert(Role.SPECIALIST))

    def _sequence_doubtful(self, found: re.Match[str]) -> None:
        self._known(found["name"], self._world.scene.expert)
        self._known("Henrik", self._world.scene.another_expert())
        give_facts(self._world.world, self._world.scene.offer.sequences)

    def _no_connection(self, _found: re.Match[str]) -> None:
        world = self._world.world
        self._dropped = StoreConnection(world.folder, world.people)
        self._dropped.drop()

    # -- When -----------------------------------------------------------------------------------

    def _escalate(
        self, sender: str, fields: set[FieldOfASequenceId], doubt: str, holder: str | None
    ) -> None:
        world = self._world.world
        self._assignments_before = world.rows(_ASSIGNMENTS)
        self._saved_before = (self._world.snapshot(), len(world.outbox.appended))
        world.service.escalate_fields(
            self._person(sender),
            fields,
            Doubt(reason=None, text=doubt),
            None if holder is None else self._person(holder),
        )
        world.arrive(*world.outbox.appended[-1])

    def _escalates_species(self, found: re.Match[str]) -> None:
        self._escalate(found["sender"], {self._field}, _TAIL, found["holder"])

    def _escalates_to_nobody(self, found: re.Match[str]) -> None:
        self._escalate(found["sender"], {self._field}, _BACK, None)

    def _selects_three(self, found: re.Match[str]) -> None:
        self._escalate(found["sender"], set(self._asked), _BACK, found["holder"])

    def _names_and_writes(self, found: re.Match[str]) -> None:
        # The person is picked and the doubt typed on the screen, which saves nothing yet.
        self._saved_before = (self._world.snapshot(), len(self._world.world.outbox.appended))
        assert found["holder"] in self._world.people

    def _withdraws(self, _found: re.Match[str]) -> None:
        """Withdraw before the record: the screen closes, and no operation runs."""

    def _names_offline(self, found: re.Match[str]) -> None:
        # The enforcement point refuses the act before it reaches Annotation's service (CE-4). The
        # harness asks the step to call the operation that its row names, so a second computer
        # whose store answers makes the same escalation, which shows that the silent store alone
        # stops the expert's (tests/acceptance/steps/scenario.py).
        assert self._dropped is not None
        self._saved_before = (self._world.snapshot(), len(self._world.world.outbox.appended))
        self._needs_cloud = self._dropped.refuses("escalate_fields", self._person(found["sender"]))
        self._escalated_online = self._escalates_online()

    def _escalates_online(self) -> bool:
        """Escalate a doubtful field on a second computer, and tell whether it was saved."""
        with PartitionWorld.open(self._world.folder / "online") as online:
            scene = ReviewScene.take(online, doubts=1)
            holder = scene.another_expert()
            saved = len(online.outbox.appended)
            online.service.escalate_fields(
                scene.expert, {scene.field}, Doubt(reason=None, text=_TAIL), holder
            )
            return len(online.outbox.appended) > saved

    # -- Then -----------------------------------------------------------------------------------

    def then(self, step: Step) -> bool | None:
        """Tell whether what a Then step states holds.

        Args:
            step: The step.

        Returns:
            True or False for a step of this module's flows, else None.
        """
        if step.flow not in FLOWS:
            return None
        for pattern, check in self._THEN:
            if (found := pattern.fullmatch(step.text)) is not None:
                self._call(step)
                return check(self, found)
        return None

    def _outcome(
        self, sender: str = "Greta", fields: set[FieldOfASequenceId] | None = None
    ) -> EscalationOutcome:
        return self._world.world.service.get_escalation_outcome(
            self._person(sender), fields or {self._field}
        )

    def _species_leaves_batch(self, found: re.Match[str]) -> bool:
        self._outcome(found["name"])
        return self._field not in self._shown_to(found["name"])

    def _issued_species(self, found: re.Match[str]) -> bool:
        holder = str(self._person(found["name"]))
        held = self._world.world.rows("SELECT id FROM assignment WHERE holder = ?", holder)
        fields = self._world.world.rows(_FIELDS_OF, str(held[-1][0]))
        return self._issued() == [(AssignmentState.ISSUED.value, holder)] and fields == [
            (str(self._field),)
        ]

    def _said_on(self, field_of_a_sequence: FieldOfASequenceId) -> list[str]:
        # The messages of the field's conversation, oldest first, read from the rows that
        # get_conversation serves.
        found = self._world.world.rows(_SAID, str(field_of_a_sequence))
        return [str(row[0]) for row in found]

    def _doubt_message(self, _found: re.Match[str]) -> bool:
        return self._said_on(self._field) == [_TAIL]

    def _shown_first(self, found: re.Match[str]) -> bool:
        holder = self._person(found["name"])
        reviews = self._world.world.rows(
            "SELECT id FROM assignment WHERE holder = ? AND kind = 'review'", str(holder)
        )
        other = self._world.world.service.get_next_doubtful_field(
            holder, AssignmentId(uuid.UUID(str(reviews[0][0]))), local_media_only=False
        )
        return other is not None and self._shown_to(found["name"]) == {self._field}

    def _count_stays(self, found: re.Match[str]) -> bool:
        return self._shown_to(found["name"]) == {self._count}

    def _no_other_assignment_changes(self, _found: re.Match[str]) -> bool:
        after = self._world.world.rows(_ASSIGNMENTS)
        kept = [row for row in after if row[0] in {r[0] for r in self._assignments_before}]
        return kept == self._assignments_before

    def _returns_to_queue(self, found: re.Match[str]) -> bool:
        (escalated,) = self._outcome().escalated
        return escalated.waits_for is WaitsFor.NEXT_REVIEW_BATCH and found["name"] in (
            self._world.people
        )

    def _nothing_issued(self, _found: re.Match[str]) -> bool:
        return self._issued() == []

    def _not_listed(self, _found: re.Match[str]) -> bool:
        return all(
            each.waits_for is not WaitsFor.COORDINATORS_LIST for each in self._outcome().escalated
        )

    def _names_third(self, found: re.Match[str]) -> bool:
        refused = self._outcome("Henrik", set(self._asked)).refused
        return (
            refused == (RefusedField(field=self._asked[2], reason=RefusalReason.ALREADY_ANSWERED),)
            and found["name"] in self._world.people
        )

    def _third_stays(self, found: re.Match[str]) -> bool:
        return found["name"] in self._world.people and self._held(self._asked[2])

    def _one_assignment_over_two(self, found: re.Match[str]) -> bool:
        holder = str(self._person(found["name"]))
        issued = self._issued()
        if issued != [(AssignmentState.ISSUED.value, holder)]:
            return False
        ((identifier,),) = self._world.world.rows(
            "SELECT id FROM assignment WHERE holder = ?", holder
        )
        held = {str(row[0]) for row in self._world.world.rows(_FIELDS_OF, str(identifier))}
        return held == {str(each) for each in self._asked[:2]}

    def _doubt_on_each(self, _found: re.Match[str]) -> bool:
        return [self._said_on(each) for each in self._asked[:2]] == [[_BACK], [_BACK]]

    def _two_leave(self, found: re.Match[str]) -> bool:
        return found["name"] in self._world.people and [self._held(f) for f in self._asked] == [
            False,
            False,
            True,
        ]

    def _nothing_recorded(self, _found: re.Match[str]) -> bool:
        saved = (self._world.snapshot(), len(self._world.world.outbox.appended))
        history = self._world.world.service.list_escalation_history(self._sender(), self._field)
        return history == [] and self._saved_before == saved

    def _stays(self, found: re.Match[str]) -> bool:
        holding = self._world.world.service.get_field_holding(self._sender(), self._field)
        return holding.holder == found["name"] and self._held(self._field)

    def _says_needs_cloud(self, _found: re.Match[str]) -> bool:
        return self._needs_cloud and self._escalated_online and not self._connected

    def _no_doubt_waits(self, _found: re.Match[str]) -> bool:
        return len(self._world.world.outbox.appended) == self._saved_before[1]

    def _none_to(self, found: re.Match[str]) -> bool:
        batch = self._world.scene.offer.batch
        issued = self._world.world.service.list_issued_assignments(self._sender(), {batch})
        return self._person(found["name"]) not in {line.holder for line in issued}

    # The tables stand after the methods that they name.
    _GIVEN: Final = (
        (re.compile(r'the experts "(?P<one>\w+)" and "(?P<two>\w+)" are active'), _experts_active),
        (re.compile(r'"(?P<name>\w+)" is a coordinator'), _coordinator),
        (
            re.compile(
                r'the species and the count of the guan in the sequence "[\w-]+" are doubtful,'
                r' both in the review batch of "(?P<name>\w+)"'
            ),
            _two_fields_of_one_sequence,
        ),
        (re.compile(r'"Henrik" has not answered or flagged the species'), _holds_his_own_batch),
        (re.compile(r'"Henrik" has not answered or flagged that field'), _not_answered),
        (
            re.compile(
                r'the species of a small rodent from the station "ST09" is doubtful in the review'
                r' batch of "(?P<name>\w+)"'
            ),
            _species_doubtful,
        ),
        (
            re.compile(
                r'three sequences in the review batch of "(?P<name>\w+)" show guans from the'
                r' station "ST13" with the same doubt'
            ),
            _three_guans,
        ),
        (
            re.compile(
                r'"(?P<name>\w+)" answered the third field as an annotator in an earlier batch'
            ),
            _answered_third,
        ),
        (
            re.compile(
                r'the guan field is doubtful in the review batch of the expert "(?P<name>\w+)"'
            ),
            _species_doubtful,
        ),
        (re.compile(r'"(?P<name>\w+)" is a specialist in birds'), _specialist),
        (
            re.compile(
                r'the species of the guan in the sequence "[\w-]+" is doubtful in the review batch'
                r' of the expert "(?P<name>\w+)"'
            ),
            _sequence_doubtful,
        ),
        (re.compile(r'the laptop of "\w+" has no connection'), _no_connection),
    )
    _WHEN: Final = (
        (
            re.compile(
                r'"(?P<sender>\w+)" escalates the species to "(?P<holder>\w+)" with the doubt'
                r' "the tail is hidden"'
            ),
            _escalates_species,
        ),
        (
            re.compile(
                r'"(?P<sender>\w+)" escalates the field to nobody, with the doubt'
                r' "only the back shows"'
            ),
            _escalates_to_nobody,
        ),
        (
            re.compile(
                r'"(?P<sender>\w+)" selects the three fields, names "(?P<holder>\w+)" and writes'
                r" the doubt once"
            ),
            _selects_three,
        ),
        (
            re.compile(r'"(?P<sender>\w+)" names "(?P<holder>\w+)" and writes a doubt'),
            _names_and_writes,
        ),
        (
            re.compile(r'"(?P<name>\w+)" withdraws the escalation before it is recorded'),
            _withdraws,
        ),
        (
            re.compile(
                r'"(?P<sender>\w+)" names "(?P<holder>\w+)" for that field and writes a doubt'
            ),
            _names_offline,
        ),
    )
    _THEN: Final = (
        (
            re.compile(
                r'PACHA takes the (?:species|field) out of the review batch of "(?P<name>\w+)"'
            ),
            _species_leaves_batch,
        ),
        (
            re.compile(
                r'PACHA issues "(?P<name>\w+)" an assignment of that field, in the state Issued'
            ),
            _issued_species,
        ),
        (
            re.compile(r"PACHA adds the doubt as a message of the field's conversation"),
            _doubt_message,
        ),
        (
            re.compile(
                r'PACHA shows the field in the work of "(?P<name>\w+)" before the other doubtful'
                r' fields of "\w+"'
            ),
            _shown_first,
        ),
        (
            re.compile(
                r'the count of the same sequence stays in the review batch of "(?P<name>\w+)"'
            ),
            _count_stays,
        ),
        (re.compile(r"no other assignment changes"), _no_other_assignment_changes),
        (
            re.compile(
                r"PACHA returns the field to the review queue, where it waits for the next review"
                r' batch of "(?P<name>\w+)"'
            ),
            _returns_to_queue,
        ),
        (re.compile(r"no assignment is issued"), _nothing_issued),
        (
            re.compile(
                r"the coordinators' list \"necesita otro experto o un especialista\" does not show"
                r" the field"
            ),
            _not_listed,
        ),
        (
            re.compile(
                r'PACHA names the third field, with the reason that "(?P<name>\w+)" has already'
                r" answered it"
            ),
            _names_third,
        ),
        (
            re.compile(r'the third field stays in the review batch of "(?P<name>\w+)"'),
            _third_stays,
        ),
        (
            re.compile(r'PACHA issues one assignment to "(?P<name>\w+)" over the other two fields'),
            _one_assignment_over_two,
        ),
        (
            re.compile(
                r"PACHA adds the doubt as a new message of each of the two fields' conversations,"
                r" after any flag's doubt already there"
            ),
            _doubt_on_each,
        ),
        (
            re.compile(r'PACHA takes the two fields out of the review batch of "(?P<name>\w+)"'),
            _two_leave,
        ),
        (re.compile(r"nothing is recorded"), _nothing_recorded),
        (re.compile(r'the field stays in the review batch of "(?P<name>\w+)"'), _stays),
        (re.compile(r"PACHA says that escalating needs the cloud store"), _says_needs_cloud),
        (re.compile(r"PACHA saves nothing"), _nothing_recorded),
        (re.compile(r"the doubt does not wait in the outbox"), _no_doubt_waits),
        (re.compile(r'no assignment is issued to "(?P<name>\w+)"'), _none_to),
    )
