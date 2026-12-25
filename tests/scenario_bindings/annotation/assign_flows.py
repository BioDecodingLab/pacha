"""The steps of the flows of UC-07 that read what a coordinator needs to assign batches.

Each flow arranges people, batches and answers through the commands of UC-01, UC-02 and UC-07,
calls the queries of task Q-A6, and reads what they give (tests/acceptance/steps/scenario.py).
Annotators answer through ``record_sequence_answers`` and their records land through the bus, so
the queries read what the module made of the answers. A person newly named reads her assignment
through ``get_open_assignment`` (UC-01 main.4), and a person whose assignment changed reads why
through ``get_assignment_notice`` (UC-02 E4.1, E9.1). A step that moves the media of a batch
reports the scenario pending, at that step, for Media's part of the core, which this world of
Annotation alone does not hold.
"""

import datetime as dt
import hashlib
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Final, NoReturn

import pytest

from pacha.shared_kernel.dtos import AssignablePerson, BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    HandBackReason,
    Role,
)
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
)
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answering import Answering, chose
from tests.support.assign_contract import hold_off
from tests.support.assign_queries import give_value
from tests.support.offer_scene import OfferScene
from tests.support.take import Offer, Scene

DAY: Final = dt.timedelta(days=1)
_NUMBERS: Final = {"one": 1, "two": 2, "three": 3, "four": 4}
THREE_SPECIES: Final = ("tapir", "deer", "fox")
"""The three species that the annotators of V8 and E7 name on one sequence."""
MEDIA_WAIT: Final = (
    "a world that joins Media to Annotation: Media's AssignmentMedia brings the files of an open"
    " assignment and removes those of an ended one, and the core runs it after each exchange"
    " (UC-01 main.4)"
)
"""What the steps that move the media of a batch wait for."""


@dataclass
class AssignFlows:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One scene of the flows.
    """The world of the flows that assign batches, built over the wired module.

    Attributes:
        scene: The wired module with the people it made.
        batches: The batches that the steps name, by their codes.
        assignments: The assignment of each person on each batch, by her name and the code.
        values: The values that the steps gave to the field of each batch, by field and name.
        shown: What the last When step read, by what it read.
        written: How many acts the outbox held before the last When step.
        answering: The helper that records the annotators' answers through the service.
    """

    scene: Scene
    batches: dict[str, Offer] = field(default_factory=dict)
    assignments: dict[tuple[str, str], AssignmentId] = field(default_factory=dict)
    values: dict[tuple[ObservationFieldId, str], FieldValueId] = field(default_factory=dict)
    shown: dict[str, Any] = field(default_factory=dict)
    written: int = 0
    answering: Answering = field(init=False)

    def __post_init__(self) -> None:
        """Make the helper that records the answers."""
        self.answering = Answering(self.scene)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def _offers(self) -> OfferScene:
        return OfferScene(self.scene)

    def _person(self, name: str, *roles: Role) -> PersonId:
        return self.scene.people.get(name) or self.scene.person(name, *roles)

    def pend(self, step: Step, waits: str) -> NoReturn:
        """Report the scenario pending at a step, for an operation that no merged task built.

        Args:
            step: The step that waits.
            waits: The operation that the step needs, in words.
        """
        pytest.skip(f"{PENDING} {step.use_case} flow {step.flow} waits for {waits}")

    def wanted(self, name: str, code: str) -> bool:
        """Tell whether Media would bring the media of a batch to a person's computer.

        Media reads Annotation's view before it sends a medium, so the step reads that view
        (UC-01 main.4, D-1038).

        Args:
            name: The person's name.
            code: The batch's code in the scenario.

        Returns:
            True while her assignment on the batch is Issued or Being worked and counts.
        """
        view = AssignmentView(OwnerFile.of(self.world.folder, Module.ANNOTATION))
        return view.is_open(self.scene.people[name], self.batches[code].batch)

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of {step.use_case} has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def hold(self, name: str, code: str) -> AssignmentId:
        """Let a person take a batch, and land the take as counted (UC-01 main.3).

        Args:
            name: The person's name.
            code: The batch's code in the scenario.

        Returns:
            Her assignment.
        """
        taken = self._offers().take(self._person(name, Role.ANNOTATOR), self.batches[code])
        self.assignments[(name, code)] = AssignmentId(taken.identifier)
        return self.assignments[(name, code)]

    def batch(self, code: str, *, sequences: int) -> Offer:
        """Cut an annotation batch of one field that the scenario calls by its code.

        Args:
            code: The batch's code in the scenario.
            sequences: How many sequences it holds.

        Returns:
            The batch.
        """
        offer = self._offers().batch(sequences=sequences)
        self.batches[code] = offer
        return offer

    def value(self, offer: Offer, name: str, *, term: str | None = None) -> FieldValueId:
        """Give the value of a batch's field that has this name, adding it on first use.

        Args:
            offer: The batch.
            name: The value's name.
            term: The Camtrap DP term of the value, such as «blank».

        Returns:
            The value.
        """
        key = (offer.fields[0], name)
        if key not in self.values:
            made = FieldValueId(uuid.uuid4())
            position = sum(1 for each in self.values if each[0] == offer.fields[0])
            give_value(self.world, offer.fields[0], made, name, position, term=term)
            self.values[key] = made
        return self.values[key]

    def answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An answer has these parts.
        self,
        name: str,
        code: str,
        index: int,
        species: str,
        *,
        land: bool = True,
        checked: bool = False,
    ) -> None:
        """Let a person answer the one field of one sequence of a batch she holds.

        Args:
            name: The person's name.
            code: The batch's code in the scenario.
            index: The position of the sequence in the batch.
            species: The name of the value she chooses.
            land: Whether the records arrive now.
            checked: Whether her screen first asks which rules the answer breaks.
        """
        offer = self.batches[code]
        term = "blank" if species == "blank" else None
        self.answering.answer(
            self.scene.people[name],
            self.assignments[(name, code)],
            offer.sequences[index],
            chose(offer.fields[0], self.value(offer, species, term=term)),
            land=land,
            check_rules=checked,
        )

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._dispatch(_GIVEN, step)

    def _dispatch(self, table: tuple[tuple[re.Pattern[str], str], ...], step: Step) -> bool:
        for pattern, handler in table:
            if (found := pattern.fullmatch(step.text)) is not None:
                return bool(getattr(self, handler)(found, step))
        return self._unknown(step)

    def _found(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.world.arrive(founding_record(self.world.clock))

    def _identified(self, found: re.Match[str], step: Step) -> None:
        del step
        self.scene.person(found[1], Role.COORDINATOR)

    def _nobody_holds(self, found: re.Match[str], step: Step) -> None:
        del step
        self.batch(found[1], sequences=24)
        for name in ("Wanda", "Iker"):
            self._person(name, Role.ANNOTATOR)

    def _no_answer_yet(self, found: re.Match[str], step: Step) -> None:
        del found, step
        assert not self.world.rows("SELECT 1 FROM answer"), "an answer exists"

    def _holds(self, found: re.Match[str], step: Step) -> None:
        del step
        self.batch(found[2], sequences=3)
        self.hold(found[1], found[2])

    def _never_answered(self, found: re.Match[str], step: Step) -> None:
        del step
        held = self.assignments[next(key for key in self.assignments if key[0] == found[1])]
        assert not self.world.rows("SELECT 1 FROM answer WHERE assignment = ?", str(held))

    def _three_hold(self, found: re.Match[str], step: Step) -> None:
        del step
        self.batch(found[4], sequences=3)
        for name in found.groups()[:3]:
            self.hold(name, found[4])

    def _blank_batch(self, found: re.Match[str], step: Step) -> None:
        # The batch of the blank has four sequences: three where the three agree and a fourth
        # where they answer blank, which the next step arranges.
        del step
        self.batch(found[4], sequences=4)
        for name in found.groups()[:3]:
            self.hold(name, found[4])

    def _they_answered(self, found: re.Match[str], step: Step) -> None:
        del found, step  # The next step gives their answers, which are all they can give.

    def _answered_on_the_day(self, found: re.Match[str], step: Step) -> None:
        del step
        # The day that the scene calls 28 September is the instant the clock stands at, so the
        # answer and the issue of every assignment carry it (UC-07 V6).
        self.answer_first_sequence(found[1])

    def answer_first_sequence(self, name: str) -> None:
        """Let a person answer the first sequence of the batch she holds, now.

        Args:
            name: The person's name.
        """
        code = next(key[1] for key in self.assignments if key[0] == name)
        self.answer(name, code, 0, "tapir")

    def _three_species(self, found: re.Match[str], step: Step) -> None:
        del found, step
        code, offer = next(iter(self.batches.items()))
        for index in range(len(offer.sequences)):
            for name, species in zip(("Greta", "Oscar", "Tobias"), THREE_SPECIES, strict=True):
                self.answer(name, code, index, species, land=False)
        self.answering.land_all()

    def _blank_answers(self, found: re.Match[str], step: Step) -> None:
        del found, step
        code = next(reversed(self.batches))
        for index in range(len(self.batches[code].sequences)):
            for name in ("Greta", "Oscar", "Tobias"):
                self.answer(name, code, index, "blank" if index == 3 else "tapir", land=False)
        self.answering.land_all()

    def _handed_back(self, found: re.Match[str], step: Step) -> None:
        del step
        self.batch(found[2], sequences=3)
        held = self.hold(found[1], found[2])
        self.world.service.hand_back_assignment(
            self.scene.people[found[1]],
            held,
            HandBackReason.A_PROBLEM_WITH_THE_MEDIA,
            "the photos of a whole card show the wrong time",
        )
        self.answering.land_all()
        # No merged task writes the record that holds a batch off the offer after a hand-back
        # for a problem with the media (UC-05), so the scene leaves the hold as that record will.
        hold_off(self.world, self.batches[found[2]])

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self.written = len(self.world.outbox.appended)
        self._dispatch(_WHEN, step)

    def _alma(self) -> PersonId:
        return self.scene.people["Alma"]

    def _selects(self, found: re.Match[str], step: Step) -> None:
        del found, step
        service = self.world.service
        batch = next(iter(self.batches.values())).batch
        self.shown = {
            "people": service.list_assignable_people(self._alma(), {batch}),
            "needs": service.list_batch_needs(self._alma(), {batch}),
            "listed": service.list_batches_to_distribute(self._alma()),
            "waiting": service.list_waiting_sequences(self._alma(), batch),
        }

    def _naming(self, *names: str) -> BatchNaming:
        offer = next(iter(self.batches.values()))
        people = (
            NamedPerson(person=self._person(name, Role.ANNOTATOR), time_limit=None)
            for name in names
        )
        return BatchNaming(batch=offer.batch, people=frozenset(people))

    def _checks(self, naming: BatchNaming) -> dict[str, Any]:
        # The checks of step 3 of the use case: the people the rules refuse, the disks without
        # room and the batches that leave the distribution (UC-07 main.3).
        service = self.world.service
        return {
            "refused": service.list_refused_people(self._alma(), {naming}, None),
            "room": service.list_room_warnings(self._alma(), {naming}),
            "excluded": service.list_excluded_batches(self._alma(), {naming.batch}),
        }

    def _names(self, found: re.Match[str], step: Step) -> None:
        del found, step
        naming = self._naming("Wanda", "Iker")
        self.shown = {"naming": naming, **self._checks(naming)}

    def _confirms(self, found: re.Match[str], step: Step) -> None:
        del found, step
        naming: BatchNaming = self.shown["naming"]
        self.shown.update(self._checks(naming))
        self.world.service.assign_batch(self._alma(), {naming})
        self.answering.land_all()

    def _fortnight(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.world.clock.advance(14 * DAY)

    def _replaces(self, found: re.Match[str], step: Step) -> None:
        del step
        self.world.clock.advance(2 * DAY)
        held = self.assignments[next(k for k in self.assignments if k[0] == found[1])]
        self.world.service.reassign_assignment(
            self._alma(), held, self._person(found[2], Role.ANNOTATOR), "does not answer", set()
        )
        self.answering.land_all()

    def _names_and_confirms(self, found: re.Match[str], step: Step) -> None:
        del step
        offer = next(iter(self.batches.values()))
        named = NamedPerson(person=self._person(found[1], Role.ANNOTATOR), time_limit=None)
        self.world.service.assign_batch(
            self._alma(), {BatchNaming(batch=offer.batch, people=frozenset({named}))}
        )
        self.answering.land_all()

    def _sees_the_hold(self, found: re.Match[str], step: Step) -> None:
        del found, step
        listed = self.world.service.list_batches_to_distribute(self._alma())
        (item,) = listed
        assert item.held_off is not None, "the batch carries no hold"
        assert item.held_off.person == self.scene.people["Greta"], "another person handed it back"
        assert "wrong time" in item.held_off.note, "the note is not hers"

    def _releases(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.world.service.release_batch(self._alma(), next(iter(self.batches.values())).batch)
        self.answering.land_all()

    def _takes_from_offer(self, found: re.Match[str], step: Step) -> None:
        del step
        self.hold(found[1], next(iter(self.batches)))

    def _answers_the_sequences(self, found: re.Match[str], step: Step) -> None:
        del step
        code = next(iter(self.batches))
        for index in range(len(self.batches[code].sequences)):
            self.answer(found[1], code, index, "tapir", land=False, checked=True)
        self.answering.land_all()

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._dispatch(_THEN, step)

    def _ordinary_species(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        (item,) = self.shown["listed"]
        return bool(item.answers_needed == 3 * item.sequence_count)

    def _still_needs(self, found: re.Match[str], step: Step) -> bool:
        del step
        (need,) = self.shown["needs"]
        return (need.answers_needed, need.more_people_allowed) == (
            int(found[1]),
            _NUMBERS[found[2]],
        )

    def _roles_and_load(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        people: list[AssignablePerson] = self.shown["people"]
        named = {self.scene.people["Wanda"], self.scene.people["Iker"]}
        return {each.person for each in people} == named and all(
            each.roles == {Role.ANNOTATOR} and each.open_load == 0 for each in people
        )

    def _no_proposal(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        # The list of people carries no batch, so no operation proposes who takes which batch.
        return "batch" not in AssignablePerson.model_json_schema()["properties"]

    def _confirmation_shown(self, found: re.Match[str], step: Step) -> bool:
        # The screen of step 4 asks for the confirmation, and the checks of step 3 find nothing
        # that blocks it: the rules refuse nobody, every disk has room and no batch leaves the
        # distribution. The notice that tells each person comes with the confirmation itself.
        del found, step
        return not (self.shown["refused"] or self.shown["room"] or self.shown["excluded"])

    def _issued_and_told(self, found: re.Match[str], step: Step) -> bool:
        # Each person newly named finds her assignment on her own computer through
        # get_open_assignment (UC-01 main.4).
        del found, step
        batch = next(iter(self.batches.values())).batch
        issued = self.world.service.list_issued_assignments(self._alma(), {batch})
        assert {each.holder for each in issued} == {
            self.scene.people["Wanda"],
            self.scene.people["Iker"],
        }, "the batch has other assignments than those of the two people named"
        assert {each.state for each in issued} == {AssignmentState.ISSUED}
        return all(self.finds_issued(name, batch) for name in ("Wanda", "Iker"))

    def finds_issued(self, name: str, batch: BatchId) -> bool:
        """Tell whether a person finds her Issued assignment on a batch, as her screen reads it.

        Args:
            name: The person's name.
            batch: The batch.

        Returns:
            True when her open annotation assignment is the batch's and is Issued.
        """
        person = self.scene.people[name]
        found = self.world.service.get_open_assignment(person, AssignmentKind.ANNOTATION)
        return (
            found is not None
            and found.holder == person
            and found.batch == batch
            and found.state is AssignmentState.ISSUED
        )

    def _media_arrive(self, found: re.Match[str], step: Step) -> NoReturn:
        code = next(iter(self.batches))
        for name in found.groups():
            assert self.wanted(name, code), f"the module does not want the media for {name}"
        self.pend(step, MEDIA_WAIT)

    def _both_silent(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        silent = self.world.service.list_silent_assignments(self.scene.people["Alma"])
        return {each.assignment for each in silent} == set(self.assignments.values())

    def _marked(self, found: re.Match[str], step: Step) -> bool:
        del step
        listed = self.world.service.list_batches_to_distribute(self.scene.people["Alma"])
        item = next(each for each in listed if each.batch == self.batches[found[1]].batch)
        held = self.assignments[(found[2], found[1])]
        ((answered, issued),) = self.world.rows(
            "SELECT last_answer_at, issued_at FROM assignment WHERE id = ?", str(held)
        )
        day = dt.datetime.fromisoformat(str(answered or issued)).date()
        return [(each.assignment, each.person, each.since) for each in item.silent_assignments] == [
            (held, self.scene.people[found[2]], day)
        ]

    def _nothing_by_itself(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return len(self.world.outbox.appended) == self.written

    def _reassigned(self, found: re.Match[str], step: Step) -> bool:
        del step
        (_, code) = next(key for key in self.assignments if key[0] == found[1])
        return self.reassigned(self.assignments[(found[1], code)], found[2], code)

    def reassigned(self, held: AssignmentId, replacement: str, code: str) -> bool:
        """Tell whether an assignment closed as Reassigned and the replacement holds a new one.

        Args:
            held: The assignment that closed.
            replacement: The replacement's name.
            code: The batch's code in the scenario.

        Returns:
            True when the first is Reassigned and the second is Issued.
        """
        state = self.world.rows("SELECT state FROM assignment WHERE id = ?", str(held))[0][0]
        new = self.world.rows(
            "SELECT a.state FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ? AND b.batch = ?",
            str(self.scene.people[replacement]),
            str(self.batches[code].batch),
        )
        return state == AssignmentState.REASSIGNED.value and new == [
            (AssignmentState.ISSUED.value,)
        ]

    def _open_fields(self, found: re.Match[str], step: Step) -> bool:
        del step
        code = found[1] or next(iter(self.batches))
        notices = self.world.service.list_batches_with_open_fields(self._alma())
        return [(each.batch, len(each.open_fields), each.people) for each in notices] == [
            (
                self.batches[code].batch,
                int(found[2]),
                frozenset(self.scene.people[name] for name in ("Greta", "Oscar", "Tobias")),
            )
        ]

    def _blank_stays_open(self, found: re.Match[str], step: Step) -> bool:
        # The open field is the blank's, and the rule still takes a fourth person on it: four
        # annotators answer a blank, whether the three agreed or not.
        del found, step
        code = next(reversed(self.batches))
        offer = self.batches[code]
        (notice,) = self.world.service.list_batches_with_open_fields(self._alma())
        (need,) = self.world.service.list_batch_needs(self._alma(), {offer.batch})
        row = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(offer.sequences[3])
        )[0][0]
        return notice.open_fields == {uuid.UUID(str(row))} and need.more_people_allowed >= 1

    def _on_offer(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        offer = next(iter(self.batches.values()))
        rows = self.world.rows("SELECT state, on_offer FROM batch WHERE id = ?", str(offer.batch))
        return rows == [("Open", 1)]

    def _issued_to(self, found: re.Match[str], step: Step) -> bool:
        del step
        offer = next(iter(self.batches.values()))
        rows = self.world.rows(
            "SELECT a.state FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ? AND b.batch = ?",
            str(self.scene.people[found[1]]),
            str(offer.batch),
        )
        return rows == [(AssignmentState.ISSUED.value,)]

    def _released(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        shown = self.world.service.get_batch_to_distribute(
            self._alma(), next(iter(self.batches.values())).batch
        )
        return shown.held_off is None

    def _holds_batch(self, found: re.Match[str], step: Step) -> bool:
        del step
        code = next(iter(self.batches))
        return (found[1], code) in self.assignments and self.state_of(found[1], code) in {
            AssignmentState.ISSUED.value,
            AssignmentState.BEING_WORKED.value,
        }

    def state_of(self, name: str, code: str) -> str:
        """Read the state of a person's assignment on a batch.

        Args:
            name: The person's name.
            code: The batch's code in the scenario.

        Returns:
            The state's text.
        """
        return str(
            self.world.rows(
                "SELECT state FROM assignment WHERE id = ?", str(self.assignments[(name, code)])
            )[0][0]
        )

    def _answers_count(self, found: re.Match[str], step: Step) -> bool:
        del step
        code = next(iter(self.batches))
        summary = self.world.service.get_answer_summary(
            self._alma(), self.assignments[(found[1], code)]
        )
        return summary.answer_count == len(self.batches[code].sequences)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        arrived = len(self.world.history.arrivals)
        digest.update(f"{len(self.world.outbox.appended)}:{arrived}".encode())
        return digest.digest()


def _table(*rows: tuple[str, str]) -> tuple[tuple[re.Pattern[str], str], ...]:
    return tuple((re.compile(pattern), handler) for pattern, handler in rows)


_OPEN_FIELDS: Final = (
    r'PACHA tells Alma and marks (?:the batch|batch "([\w-]+)") in the list with'
    r" (?:its )?(\d+) fields? open"
)
_GIVEN: Final = _table(
    ("an organisation with the default consensus rule", "_found"),
    (r'coordinator "(\w+)" is identified', "_identified"),
    (r'nobody holds batch "([\w-]+)"', "_nobody_holds"),
    ("none of its sequences has an answer yet", "_no_answer_yet"),
    (r'annotator "(\w+)" holds batch "([\w-]+)"', "_holds"),
    (
        r'annotator "(\w+)" holds batch "([\w-]+)" through an assignment issued on 28 September',
        "_holds",
    ),
    (r"(\w+) has not answered since 28 September", "_answered_on_the_day"),
    (r"(\w+) has never answered in that assignment", "_never_answered"),
    (r'annotators "(\w+)", "(\w+)" and "(\w+)" hold batch "([\w-]+)"', "_three_hold"),
    ("they have answered every sequence they can", "_they_answered"),
    (
        r'annotators "(\w+)", "(\w+)" and "(\w+)" also hold batch "([\w-]+)" and have answered .*',
        "_blank_batch",
    ),
    (r'on three sequences of station "KUY07" they named three different.*', "_three_species"),
    (
        r'every field of that batch is Final except at a fourth sequence of station "KUY07".*',
        "_blank_answers",
    ),
    (
        r'annotator "(\w+)" handed back batch "([\w-]+)" because the photos of a whole card.*',
        "_handed_back",
    ),
)
"""The Given steps of the flows, each with the method that arranges it."""

_WHEN: Final = _table(
    ("Alma selects the batch", "_selects"),
    ('Alma names annotators "Wanda" and "Iker"', "_names"),
    ("Alma confirms", "_confirms"),
    ("12 October comes, 14 days later", "_fortnight"),
    (r'Alma replaces (\w+) with annotator "(\w+)" two days later, on 14 October', "_replaces"),
    (r'Alma names annotator "(\w+)" for the batch and confirms', "_names_and_confirms"),
    (
        "Alma sees the batch marked in the list with the name of Greta and the note",
        "_sees_the_hold",
    ),
    ("Alma has the time of the card corrected and releases the batch", "_releases"),
    (r'annotator "(\w+)" takes the batch from the offer', "_takes_from_offer"),
    (r"(\w+) answers the sequences of the batch", "_answers_the_sequences"),
)
"""The When steps of the flows, each with the method that performs it."""

_THEN: Final = _table(
    ("PACHA counts each sequence as an ordinary species.*", "_ordinary_species"),
    (
        (
            r"PACHA shows that the batch still needs (\d+) answers and that its consensus rule"
            r" allows (\w+) more people"
        ),
        "_still_needs",
    ),
    ("PACHA shows, for each annotator, the roles and the open load", "_roles_and_load"),
    ("PACHA proposes no distribution", "_no_proposal"),
    ("PACHA shows that each of them is told at once.*", "_confirmation_shown"),
    ("PACHA issues the two assignments, Issued, and tells Wanda and Iker", "_issued_and_told"),
    (
        r"the media of the batch start arriving on the computers of (\w+) and (\w+)",
        "_media_arrive",
    ),
    ("PACHA tells the coordinators of both assignments", "_both_silent"),
    (
        (
            r'PACHA marks batch "([\w-]+)" in the list with the name of (\w+) and the '
            r"(?:date of the last answer of \w+|day the assignment was issued, 28 September)"
        ),
        "_marked",
    ),
    ("nothing happens by itself", "_nothing_by_itself"),
    (
        (
            r"the assignment of (\w+) closes as Reassigned, and (\w+) receives a new assignment,"
            r" Issued"
        ),
        "_reassigned",
    ),
    (_OPEN_FIELDS, "_open_fields"),
    (
        "the field of the blank stays open, since a blank needs four annotators.*",
        "_blank_stays_open",
    ),
    ("PACHA changes nothing by itself, and the batch is on the annotators' offer", "_on_offer"),
    (r"PACHA issues an assignment, Issued, to (\w+)", "_issued_to"),
    ("PACHA shows the batch released", "_released"),
    ("the batch is on offer again", "_on_offer"),
    (r"(\w+) holds the batch", "_holds_batch"),
    (r"the answers of (\w+) count on the batch", "_answers_count"),
)
"""The Then steps of the flows, each with the method that reads it."""
