"""The steps of UC-07 V3, where a coordinator gives a review batch of sensitive species to experts.

The flow arranges its review batch the way the module does. A version of the consensus rule marks
the Andean bear and the mountain tapir sensitive, annotators answer 21 sequences through
``record_sequence_answers``, the consensus rule sends each field on which two annotators agree on a
sensitive species to the review queue with the reason «Especie sensible» (D-944), and
``lock_partition`` and ``accept_partition`` cut the review batch over those fields. The steps then
read what the queries of task Q-A6 give: the agreeing answers that each field needs and the people
that the batch takes. The step that warns about Petra reports pending, because the contract of
``list_finality_warnings`` and that step ask for different fields (D-1114).
"""

import re
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Final, NoReturn

from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson, SpeciesThreat
from pacha.shared_kernel.enumerations import (
    FieldKind,
    HandBackReason,
    ReviewReason,
    Role,
    TaxonRank,
    ThreatCategory,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    RuleVersionNumber,
    SequenceId,
    SpeciesId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.assign_flows import AssignFlows
from tests.support.annotation_founding import ORGANISATION
from tests.support.answering import chose
from tests.support.offer_scene import MEDIA_BYTES
from tests.support.rule_contract import bare_parameters
from tests.support.take import Offer

_CODE: Final = "large-mammals"
"""The code that the flow gives its annotation batch, which no step names."""
_FIELDS: Final = 21
"""How many doubtful fields the review batch holds, one on each sequence."""
_BEARS: Final = 13
"""On how many of the fields two annotators named the Andean bear."""
_ANNOTATORS: Final = ("Ana", "Bruno", "Cleo", "Dario")
"""The people who answer; Ana and Bruno answer every sequence, Cleo and Dario only the last 8."""
_BEAR: Final = "Andean bear"
_TAPIR: Final = "mountain tapir"
_DEER: Final = "white-tailed deer"
_SENSITIVE: Final = (_BEAR, _TAPIR)
"""The species that the version of the rule marks sensitive (D-696, D-948)."""
_EXPERTS_ON_A_TAPIR: Final = 2
"""How many agreeing experts the tapir fields need, since one expert's lead is short (D-741)."""
_WARNING_WAIT: Final = (
    "the planner's reading of list_finality_warnings: its contract lists the fields of the review"
    " batch that are Final, while this step asks for the 8 fields that still need two experts"
    " (D-1114)"
)
"""What the step that warns about Petra waits for."""


@dataclass
class ReviewFlows:
    """The world of the flow that gives a review batch of sensitive species to experts.

    Attributes:
        flows: The world of the flows that assign batches, whose people and batches it shares.
        review: The review batch, once the first Given cut it.
        fields: The field of each of its 21 sequences, in the order of the sequences.
        shown: What the last When step read, by what it read.
    """

    flows: AssignFlows
    review: Offer | None = None
    fields: list[FieldOfASequenceId] = field(default_factory=list)
    shown: dict[str, Any] = field(default_factory=dict)

    @property
    def _service(self) -> Annotation:
        return self.flows.world.service

    def _alma(self) -> PersonId:
        return self.flows.scene.people["Alma"]

    def _batch(self) -> Offer:
        assert self.review is not None, "no step has cut the review batch yet"
        return self.review

    def _dispatch(self, table: tuple[tuple[re.Pattern[str], str], ...], step: Step) -> bool:
        for pattern, handler in table:
            if (found := pattern.fullmatch(step.text)) is not None:
                return bool(getattr(self, handler)(found, step))
        message = f"the binding of {step.use_case} has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if step.text.startswith(("an organisation", "coordinator")):
            self.flows.given(step)
        else:
            self._dispatch(_GIVEN, step)

    def _review_batch(self, found: re.Match[str], step: Step) -> None:
        # The doubtful fields come from the answers that the next two steps state, so this step
        # arranges all three and checks that the module sent each field to the experts.
        del found, step
        flows, scene = self.flows, self.flows.scene
        # The fields of a scene belong to the organisation of the founding record, so the people
        # of the world join it, and the coordinator's new version replaces its first one.
        flows.world.people.organisation = ORGANISATION
        offer = flows.batch(_CODE, sequences=_FIELDS)
        for name in _ANNOTATORS:
            scene.person(name, Role.ANNOTATOR)
        scene.person("Petra", Role.EXPERT)
        scene.person("Selma", Role.EXPERT)
        with flows.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(offer.fields[0])),
            )
        species = {name: self._species(offer, name) for name in (_BEAR, _TAPIR, _DEER)}
        self._mark_sensitive(species)
        self._take_and_answer(offer, species)
        doubts = tuple((sequence, offer.fields[0]) for sequence in offer.sequences)
        self.review = scene.review_batch_over(doubts, ReviewReason.SENSITIVE_SPECIES)
        flows.world.media.sizes[self.review.batch] = MEDIA_BYTES
        self.fields = self._field_rows(offer)
        assert self._queued() == [(ReviewReason.SENSITIVE_SPECIES.value, 1)] * _FIELDS, (
            "the consensus rule did not send every field to the experts"
        )
        assert self._held() == _FIELDS, "the review batch does not hold the 21 fields"

    def _species(self, offer: Offer, name: str) -> FieldValueId:
        # A value of a species field is a species of the same identifier (D-696).
        value = self.flows.value(offer, name)
        with self.flows.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, ?, 0, 0)",
                (str(value), name, TaxonRank.SPECIES.value),
            )
        return value

    def _mark_sensitive(self, species: dict[str, FieldValueId]) -> None:
        # The coordinator signs a version of the rule that marks the bear and the tapir sensitive,
        # and the version rules from its arrival (D-696, D-1095).
        marked = tuple(SpeciesId(species[name]) for name in _SENSITIVE)
        threats = tuple(
            SpeciesThreat(
                species=each,
                iucn=ThreatCategory.VULNERABLE,
                national=ThreatCategory.VULNERABLE,
                sensitive=True,
            )
            for each in marked
        )
        world = self.flows.world
        parameters = bare_parameters(threat_categories=threats, sensitive_species=frozenset(marked))
        world.service.update_consensus_rule(self._alma(), RuleVersionNumber(1), parameters)
        world.arrive(world.outbox.appended[-1][-1])

    def _take_and_answer(self, offer: Offer, species: dict[str, FieldValueId]) -> None:
        # Two annotators name the bear on each of the first 13 sequences. On each of the last 8,
        # two name the tapir and two the deer. The batch has three places, so Dario takes the one
        # that Cleo gives back after her last answer (UC-07 step 4, D-905).
        ana, bruno, cleo, dario = _ANNOTATORS
        bears, tapirs = offer.sequences[:_BEARS], offer.sequences[_BEARS:]
        for name in (ana, bruno, cleo):
            self.flows.hold(name, _CODE)
        self._name_on(tapirs, {ana: species[_TAPIR], cleo: species[_DEER]})
        self._service.hand_back_assignment(
            self.flows.scene.people[cleo],
            self.flows.assignments[(cleo, _CODE)],
            HandBackReason.NO_TIME,
            None,
        )
        self.flows.hold(dario, _CODE)
        self._name_on(tapirs, {bruno: species[_TAPIR], dario: species[_DEER]})
        self._name_on(bears, {ana: species[_BEAR], bruno: species[_BEAR]})

    def _name_on(self, sequences: Iterable[SequenceId], named: dict[str, FieldValueId]) -> None:
        # Each person names her species on every sequence, and the records of all of them land.
        (asked,) = self.flows.batches[_CODE].fields
        for sequence in sequences:
            for name, value in named.items():
                self.flows.answering.answer(
                    self.flows.scene.people[name],
                    self.flows.assignments[(name, _CODE)],
                    sequence,
                    chose(asked, value),
                    land=False,
                )
        self.flows.answering.land_all()

    def _field_rows(self, offer: Offer) -> list[FieldOfASequenceId]:
        rows = self.flows.world.rows(
            "SELECT sequence, id FROM field_of_a_sequence WHERE field = ?", str(offer.fields[0])
        )
        by_sequence = {str(row[0]): FieldOfASequenceId(uuid.UUID(str(row[1]))) for row in rows}
        return [by_sequence[str(sequence)] for sequence in offer.sequences]

    def _queued(self) -> list[tuple[str, int]]:
        # The reason and the wait of the entry of each field that the review batch holds.
        ours = {str(each) for each in self.fields}
        rows = self.flows.world.rows(
            "SELECT field_of_a_sequence, reason, waiting FROM review_queue_entry ORDER BY id"
        )
        return [
            (str(reason), int(str(waiting))) for row, reason, waiting in rows if str(row) in ours
        ]

    def _held(self) -> int:
        (row,) = self.flows.world.rows(
            "SELECT COUNT(*) FROM held_field WHERE review_batch = ? AND held = 1",
            str(self._batch().batch),
        )
        return int(str(row[0]))

    def _names_by_field(self) -> dict[FieldOfASequenceId, Counter[str]]:
        # What each annotator named on each field, as the coordinator's list of answers reads it.
        names: dict[FieldOfASequenceId, Counter[str]] = {each: Counter() for each in self.fields}
        for name in _ANNOTATORS:
            person = self.flows.scene.people[name]
            held = self.flows.assignments[(name, _CODE)]
            for each in self._service.list_person_answers(self._alma(), person, held):
                names[each.sequence_field][each.answer_value] += 1
        return names

    def _two_name_the_bear(self, found: re.Match[str], step: Step) -> None:
        del found, step
        named = self._names_by_field()
        assert [named[each] for each in self.fields[:_BEARS]] == [Counter({_BEAR: 2})] * _BEARS

    def _two_and_two(self, found: re.Match[str], step: Step) -> None:
        del found, step
        named = self._names_by_field()
        expected = Counter({_TAPIR: 2, _DEER: 2})
        assert [named[each] for each in self.fields[_BEARS:]] == [expected] * (_FIELDS - _BEARS)

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._dispatch(_WHEN, step)

    def _naming(self, *names: str) -> BatchNaming:
        people = frozenset(
            NamedPerson(person=self.flows.scene.people[name], time_limit=None) for name in names
        )
        return BatchNaming(batch=self._batch().batch, people=people)

    def _selects(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        batch = self._batch().batch
        service, alma = self._service, self._alma()
        self.shown = {
            "people": service.list_assignable_people(alma, {batch}),
            "excluded": service.list_excluded_batches(alma, {batch}),
            "field needs": service.list_batch_field_needs(alma, batch),
            "warnings": service.list_finality_warnings(alma, self._naming()),
            "needs": service.list_batch_needs(alma, {batch}),
        }
        return True

    def _names_petra(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        self.shown["warnings"] = self._service.list_finality_warnings(
            self._alma(), self._naming("Petra")
        )
        return True

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._dispatch(_THEN, step)

    def _need_counts(self) -> Counter[int]:
        return Counter(each.agreeing_answers_needed for each in self.shown["field needs"])

    def _one_expert(self, found: re.Match[str], step: Step) -> bool:
        del step
        return self._need_counts()[1] == int(found[1])

    def _two_experts(self, found: re.Match[str], step: Step) -> bool:
        del step
        return self._need_counts()[_EXPERTS_ON_A_TAPIR] == int(found[1])

    def _two_people(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        (need,) = self.shown["needs"]
        return bool(need.batch == self._batch().batch and need.more_people_allowed == 2)

    def _warns(self, found: re.Match[str], step: Step) -> NoReturn:
        # Petra alone leaves the 8 tapir fields short of Final, but none of them is Final yet, so
        # the contract's query lists nothing. The step and the contract name different fields.
        del found
        assert self.shown["warnings"] == [], "the query lists Final fields that the scene lacks"
        self.flows.pend(step, _WARNING_WAIT)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.flows.snapshot()


def _table(*rows: tuple[str, str]) -> tuple[tuple[re.Pattern[str], str], ...]:
    return tuple((re.compile(pattern), handler) for pattern, handler in rows)


_GIVEN: Final = _table(
    (
        (
            r"the review batch of large mammals holds 21 doubtful fields, each with the reason"
            r' "Especie sensible"'
        ),
        "_review_batch",
    ),
    (
        (
            r"on 13 of the fields two annotators named the Andean bear and nobody named another"
            r" species"
        ),
        "_two_name_the_bear",
    ),
    (
        (
            r"on the other 8 fields two annotators named the mountain tapir and two others the"
            r" white-tailed deer"
        ),
        "_two_and_two",
    ),
)
_WHEN: Final = _table(
    ("Alma selects the review batch", "_selects"),
    (r'Alma names expert "Petra"', "_names_petra"),
)
_THEN: Final = _table(
    (r"PACHA shows that (\d+) of the fields need one agreeing expert", "_one_expert"),
    (
        (
            r"PACHA shows that the other (\d+) need two agreeing experts, since one expert agreeing"
            r" on the tapir brings its lead only to 3\.48 points, short of the 4\.18 a sensitive"
            r" species needs"
        ),
        "_two_experts",
    ),
    ("the batch takes two people at most", "_two_people"),
    (r"PACHA warns, without blocking, that Petra alone cannot make those 8 fields Final", "_warns"),
)
