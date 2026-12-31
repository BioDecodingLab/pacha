"""The steps of the flows of UC-07 where Alma assigns nobody or PACHA refuses somebody.

V4 and E1 to E7 run over the world of the other flows: each arranges people, batches and answers
through the commands of UC-06, UC-01 and UC-02, and reads the refusals through the queries of
UC-07 (tests/acceptance/steps/scenario.py). Two steps of E4 and E6 write rows where no command
of this world reaches the state the step states.
"""

import datetime as dt
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Final, NoReturn

import pytest

from pacha.annotation import errors
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson, PartitionScope
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchKind,
    ExclusionReason,
    FieldReaders,
    RefusalReason,
    Role,
    ScopeLevel,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.assign_flows import THREE_SPECIES, AssignFlows
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.offer_scene import OfferScene
from tests.support.partition_data import request_of
from tests.support.take import Offer

_TIME_LIMIT: Final = dt.timedelta(days=5)
_SEQUENCES: Final = 3


@dataclass
class RefusalFlows:  # pylint: disable=too-many-instance-attributes  # One scene of eight flows.
    """The world of the flows that end with nothing assigned or with a refusal.

    Attributes:
        flows: The world of the flows that assign batches, whose people and batches it shares.
        offers: The batches that the steps name, by a name of the scenario's own.
        shown: What the last When step read, by what it read.
        written: How many acts the outbox held before the last When step.
    """

    flows: AssignFlows
    offers: dict[str, Offer] = field(default_factory=dict)
    shown: dict[str, Any] = field(default_factory=dict)
    written: int = 0

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if step.text.startswith("an organisation") or step.text.endswith("is identified"):
            self.flows.given(step)
        else:
            self._dispatch(_GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self.written = len(self.flows.world.outbox.appended)
        self._dispatch(_WHEN, step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._dispatch(_THEN, step)

    def _dispatch(self, table: tuple[tuple[re.Pattern[str], str], ...], step: Step) -> bool:
        for pattern, handler in table:
            if (found := pattern.fullmatch(step.text)) is not None:
                return bool(getattr(self, handler)(found, step))
        return self._unknown(step)

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of {step.use_case} has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def _alma(self) -> PersonId:
        return self.flows.scene.people["Alma"]

    def _person(self, name: str, *roles: Role) -> PersonId:
        return self.flows.scene.people.get(name) or self.flows.scene.person(name, *roles)

    def _naming(self, offer: Offer, *people: PersonId) -> BatchNaming:
        named = (NamedPerson(person=each, time_limit=None) for each in people)
        return BatchNaming(batch=offer.batch, people=frozenset(named))

    def _refused(self, naming: BatchNaming) -> list[tuple[PersonId, RefusalReason]]:
        service = self.flows.world.service
        refused = service.list_refused_people(self._alma(), {naming}, None)
        self.shown["refused_rows"] = refused
        return [(each.person, each.reason) for each in refused]

    def _distribution(self, *batches: BatchId) -> None:
        # The four reads of the list when she selects batches (UC-07 main.1).
        service = self.flows.world.service
        try:
            self.shown["people"] = service.list_assignable_people(self._alma(), set(batches))
        except errors.NobodyCanTakeBatches as nobody:
            self.shown["nobody"] = nobody
        self.shown["needs"] = service.list_batch_needs(self._alma(), set(batches))
        self.shown["listed"] = service.list_batches_to_distribute(self._alma())
        self.shown["waiting"] = [
            service.list_waiting_sequences(self._alma(), batch) for batch in batches
        ]

    def _issued_to(self, person: PersonId) -> list[tuple[object, ...]]:
        return self.flows.world.rows("SELECT state FROM assignment WHERE holder = ?", str(person))

    def _everything(self) -> tuple[int, list[tuple[object, ...]], list[tuple[object, ...]]]:
        world = self.flows.world
        return (
            len(world.outbox.appended),
            world.rows("SELECT id, holder, state FROM assignment ORDER BY id"),
            world.rows("SELECT id, assignment_idle_days FROM organisation_settings ORDER BY id"),
        )

    # --- V4, E1: nobody is named

    def _all_full(self, found: re.Match[str], step: Step) -> None:
        del found, step
        for code, name in (("first", "Wanda"), ("second", "Iker")):
            self.flows.batch(code, sequences=_SEQUENCES)
            self.flows.hold(name, code)
        for code in ("third", "fourth"):
            self.offers[code] = self.flows.batch(code, sequences=_SEQUENCES)

    def _selects_two(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.shown["before"] = self._everything()
        self._distribution(*(offer.batch for offer in self.offers.values()))

    def _leaves(self, found: re.Match[str], step: Step) -> None:
        del found, step  # She leaves the screen, which records nothing (UC-07 V4).

    def _nothing_issued(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return bool(self._everything()[:2] == self.shown["before"][:2])

    def _nothing_discarded(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        answers = self.flows.world.rows("SELECT 1 FROM answer WHERE counted = 0")
        return not answers and self._everything() == self.shown["before"]

    def _no_annotators(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.offers["only"] = self.flows.batch("only", sequences=_SEQUENCES)

    def _selects_one(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self._distribution(self.offers["only"].batch)

    def _nobody_to_assign(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return "nobody" in self.shown and "people" not in self.shown

    # --- E2: a specialist whose access ended, and a restricted field

    def _access_ended(self, found: re.Match[str], step: Step) -> None:
        del step
        ilse = self._person(found[1])
        self.flows.world.people.lost_access.add(ilse)
        self.offers["birds"] = self.flows.scene.review_batch(doubts=2)

    def _names_one(self, found: re.Match[str], step: Step) -> None:
        del step
        name = found[1]
        roles = () if name in self.flows.scene.people else (Role.EXPERT,)
        self.shown["asked"] = name
        batch = self.offers.get("nest") or self.offers["birds"]
        self.shown["naming"] = self._naming(batch, self._person(name, *roles))

    def _cannot_take(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        ilse = self.flows.scene.people[self.shown["asked"]]
        return self._refused(self.shown["naming"]) == [(ilse, RefusalReason.ACCESS_ENDED)]

    def _accepted(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return self._refused(self.shown["naming"]) == []

    def _both_roles(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.flows.world.people.give(self._alma(), Role.COORDINATOR, Role.EXPERT)

    def _restricted_review(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.offers["nest"] = self.flows.scene.review_batch(
            doubts=2, readers=FieldReaders.COORDINATORS_ONLY
        )

    def _refused_field(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        petra = self.flows.scene.people["Petra"]
        (nest_field,) = self.offers["nest"].fields
        refused = self._refused(self.shown["naming"])
        (row,) = self.shown["refused_rows"]
        return (
            refused == [(petra, RefusalReason.FIELD_NOT_VISIBLE)]
            and row.restricted_field == nest_field
        )

    def _nothing_reaches(self, found: re.Match[str], step: Step) -> bool:
        # Petra is offered the birds batch alone, and holds nothing.
        del found, step
        petra = self.flows.scene.people["Petra"]
        start = self.flows.world.service.get_what_to_start(petra)
        return start.batches_on_offer == 1 and not self._issued_to(petra)

    def _partitions_nest(self, found: re.Match[str], step: Step) -> None:
        del found, step
        world = self.flows.world
        held = tuple(SequenceId(uuid.uuid4()) for _ in range(_SEQUENCES))
        OfferScene(self.flows.scene).describe(held)
        scope = station_scope(StationId(uuid.uuid4()))
        world.cover(scope, *held)
        lock = PartitionLockId(new_record_id(world.clock.now()))
        world.service.lock_partition(self._alma(), lock, scope)
        request = request_of(scope, frozenset(self.offers["nest"].fields), size=10)
        proposal = world.service.get_partition_proposal(self._alma(), lock, request)
        world.service.accept_partition(self._alma(), lock, list(proposal.batches), 10)
        self.flows.answering.land_all()

    def _coordinators_batch(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        rows = self.flows.world.rows(
            "SELECT b.coordinators_only FROM batch b JOIN annotation_batch a ON a.id = b.id"
        )
        annotator = self._person("Tobias", Role.ANNOTATOR)
        offered = self.flows.world.service.get_what_to_start(annotator).batches_on_offer
        return rows == [(1,)] and offered == 0

    # --- E3, E6, E7: the person or the rule refuses

    def _holds(self, found: re.Match[str], step: Step) -> None:
        del step
        self.offers["batch"] = self.flows.batch(found[2], sequences=_SEQUENCES)
        self.flows.hold(found[1], found[2])

    def _names_her(self, found: re.Match[str], step: Step) -> None:
        del step
        self.shown["naming"] = self._naming(
            self.offers["batch"], self._person(found[1], Role.ANNOTATOR)
        )

    def _already_holds(self, found: re.Match[str], step: Step) -> bool:
        del step
        wanda = self.flows.scene.people[found[1]]
        return self._refused(self.shown["naming"]) == [(wanda, RefusalReason.ALREADY_HOLDS_BATCH)]

    def _names_and_confirms(self, found: re.Match[str], step: Step) -> None:
        del step
        naming = self._naming(self.offers["batch"], self._person(found[1], Role.ANNOTATOR))
        service = self.flows.world.service
        assert not self._refused(naming), "the rules refuse the person she names"
        assert not service.list_excluded_batches(self._alma(), {naming.batch})
        assert not service.list_room_warnings(self._alma(), {naming})
        service.assign_batch(self._alma(), {naming})
        self.flows.answering.land_all()

    def _issued_one(self, found: re.Match[str], step: Step) -> bool:
        del step
        return self._issued_to(self.flows.scene.people[found[1]]) == [
            (AssignmentState.ISSUED.value,)
        ]

    def _answered_everything(self, found: re.Match[str], step: Step) -> None:
        del step
        offer = self.offers["batch"] = self.flows.batch(found[2], sequences=_SEQUENCES)
        self.flows.hold(found[1], found[2])
        for index in range(len(offer.sequences)):
            self.flows.answer(found[1], found[2], index, "tapir", land=False)
        self.flows.answering.land_all()
        self.flows.world.service.end_batch(
            self.flows.scene.people[found[1]], self.flows.assignments[(found[1], found[2])]
        )
        self.flows.answering.land_all()

    def _nothing_left(self, found: re.Match[str], step: Step) -> bool:
        del step
        greta = self.flows.scene.people[found[1]]
        return self._refused(self.shown["naming"]) == [
            (greta, RefusalReason.NOTHING_LEFT_TO_ANSWER)
        ]

    def _issues_nothing(self, found: re.Match[str], step: Step) -> bool:
        # Her one assignment is the completed one of the Given step.
        del step
        return self._issued_to(self.flows.scene.people[found[1]]) == [
            (AssignmentState.COMPLETE.value,)
        ]

    def _names_three(self, found: re.Match[str], step: Step) -> None:
        del step
        # A naming is a set of people, so PACHA meets them in the order of their identifiers.
        # Each of the three gets an identifier in the order that the step names them.
        people = [PersonId(uuid.UUID(int=order)) for order in (1, 2, 3)]
        for order, person in enumerate(people, start=1):
            self.flows.world.people.give(person, Role.ANNOTATOR)
            self.flows.scene.people[found[order]] = person
        self.shown["naming"] = self._naming(self.offers["batch"], *people)

    def _third_refused(self, found: re.Match[str], step: Step) -> bool:
        del step
        greta = self.flows.scene.people[found[1]]
        refused = self._refused(self.shown["naming"])
        return refused == [(greta, RefusalReason.RULE_NEEDS_NO_MORE_PEOPLE)]

    def _confirms_two(self, found: re.Match[str], step: Step) -> None:
        del step
        people = [self.flows.scene.people[found[n]] for n in (1, 2)]
        naming = self._naming(self.offers["batch"], *people)
        service = self.flows.world.service
        assert not self._refused(naming), "the rules refuse one of the two"
        assert not service.list_excluded_batches(self._alma(), {naming.batch})
        assert not service.list_room_warnings(self._alma(), {naming})
        service.assign_batch(self._alma(), {naming})
        self.flows.answering.land_all()

    def _two_issued(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        batch = self.offers["batch"].batch
        issued = self.flows.world.service.list_issued_assignments(self._alma(), {batch})
        states = {each.holder: each.state for each in issued}
        return all(
            states.get(self.flows.scene.people[name]) is AssignmentState.ISSUED
            for name in ("Wanda", "Iker")
        )

    def _off_offer(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        newcomer = self._person("Tobias", Role.ANNOTATOR)
        return self.flows.world.service.get_what_to_start(newcomer).batches_on_offer == 0

    def _three_species(self, found: re.Match[str], step: Step) -> None:
        del step
        batch = self.offers["batch"].batch
        code = next(key for key, offer in self.flows.batches.items() if offer.batch == batch)
        issued = self.flows.world.service.list_issued_assignments(self._alma(), {batch})
        held = {each.holder: each.assignment for each in issued}
        for name, species in zip(found.groups(), THREE_SPECIES, strict=True):
            self.flows.assignments[(name, code)] = held[self.flows.scene.people[name]]
            self.flows.answer(name, code, 0, species, land=False, checked=True)
        self.flows.answering.land_all()

    def _on_offer_again(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        newcomer = self._person("Tobias", Role.ANNOTATOR)
        return self.flows.world.service.get_what_to_start(newcomer).batches_on_offer == 1

    # --- E4, E5: the batch leaves the distribution

    def _doubts_final(self, found: re.Match[str], step: Step) -> None:
        del step
        self._person(found[1], Role.EXPERT)
        offer = self.offers["mammals"] = self.flows.scene.review_batch(doubts=2)
        # No command of this world answers as the expert does on her screen, so the rows stand
        # as her last answers leave them: each field Final and no entry waiting (UC-16).
        with self.flows.world.own.transaction() as connection:
            for sequence in offer.sequences:
                connection.execute(
                    "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence IN"
                    " (SELECT id FROM field_of_a_sequence WHERE sequence = ?)",
                    (str(sequence),),
                )
                connection.execute(
                    "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ?",
                    (str(sequence),),
                )

    def _fields_became_final(self, found: re.Match[str], step: Step) -> None:
        del found, step
        states = self.flows.world.rows("SELECT DISTINCT state FROM field_of_a_sequence")
        assert states == [("Final",)], "a field of the review batch is not Final"

    def _selects_review(self, found: re.Match[str], step: Step) -> None:
        del found, step
        batch = self.offers["mammals"].batch
        service = self.flows.world.service
        self.shown["people"] = service.list_assignable_people(self._alma(), {batch})
        self.shown["excluded"] = service.list_excluded_batches(self._alma(), {batch})
        with pytest.raises(errors.ReviewBatchNothingLeft) as nothing:
            service.list_batch_field_needs(self._alma(), batch)
        self.shown["nothing"] = nothing.value

    def _nothing_to_review(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return "holds nothing left to review" in str(self.shown["nothing"]) and [
            (each.batch, each.reason) for each in self.shown["excluded"]
        ] == [(self.offers["mammals"].batch, ExclusionReason.NOTHING_LEFT_TO_REVIEW)]

    def _back_at_selection(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        return len(self.flows.world.outbox.appended) == self.written

    def _bruna_changes(self, found: re.Match[str], step: Step) -> None:
        del step
        world = self.flows.world
        offer = self.offers["batch"] = self.flows.batch(found[2], sequences=_SEQUENCES)
        bruna = self._person(found[1], Role.COORDINATOR)
        world.people.names[bruna] = found[1]
        world.clock.advance(dt.timedelta(hours=int(found[3]), minutes=int(found[4])) - _time(world))
        scope = PartitionScope(
            kind=BatchKind.ANNOTATION,
            level=ScopeLevel.BATCHES,
            survey=None,
            stations=frozenset(),
            deployments=frozenset(),
            prioritised_set=None,
            batches=frozenset({offer.batch}),
        )
        world.cover(scope, *offer.sequences)
        world.service.lock_partition(
            bruna, PartitionLockId(new_record_id(world.clock.now())), scope
        )
        self.flows.answering.land_all()

    def _selects_batch(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self._distribution(self.offers["batch"].batch)

    def _left_out(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        batch = self.offers["batch"].batch
        excluded = self.flows.world.service.list_excluded_batches(self._alma(), {batch})
        self.shown["excluded"] = excluded
        return [(each.batch, each.reason) for each in excluded] == [
            (batch, ExclusionReason.BATCH_BEING_CHANGED)
        ]

    def _says_who(self, found: re.Match[str], step: Step) -> bool:
        del step
        (excluded,) = self.shown["excluded"]
        return (
            excluded.changed_by == self.flows.scene.people[found[1]]
            and excluded.since is not None
            and (excluded.since.hour, excluded.since.minute) == (int(found[2]), int(found[3]))
        )


def _time(world: PartitionWorld) -> dt.timedelta:
    now = world.clock.now()
    return dt.timedelta(hours=now.hour, minutes=now.minute, seconds=now.second)


def _table(*rows: tuple[str, str]) -> tuple[tuple[re.Pattern[str], str], ...]:
    return tuple((re.compile(pattern), handler) for pattern, handler in rows)


_GIVEN: Final = _table(
    ("every annotator already holds as much as each can", "_all_full"),
    ("a new organisation where nobody holds the annotator role yet", "_no_annotators"),
    (r'the access of specialist "(\w+)" ended yesterday', "_access_ended"),
    ("Alma holds the coordinator and the expert roles", "_both_roles"),
    (r'a review batch asks "nido activo", .*', "_restricted_review"),
    (r'annotator "(\w+)" holds batch "([\w-]+)"', "_holds"),
    (r'expert "(\w+)" answered the last doubtful fields of .*', "_doubts_final"),
    ("those fields became Final", "_fields_became_final"),
    (r'coordinator "(\w+)" started changing batch "([\w-]+)" at (\d+):(\d+)', "_bruna_changes"),
    (r'annotator "(\w+)" has a counted answer .* of batch "([\w-]+)" .*', "_answered_everything"),
)

_WHEN: Final = _table(
    ("Alma selects two batches", "_selects_two"),
    ("Alma leaves without naming anyone", "_leaves"),
    ("Alma selects a batch of that organisation", "_selects_one"),
    (r"Alma names (\w+) on the birds review batch", "_names_one"),
    (r'Alma names expert "(\w+)" instead', "_names_one"),
    (r"Alma names (\w+) on that review batch", "_names_one"),
    (r'Alma partitions "nido activo" into a batch of its own, .*', "_partitions_nest"),
    (r"Alma names (\w+) on the batch", "_names_her"),
    (r'Alma names annotator "(\w+)" instead and confirms', "_names_and_confirms"),
    ("Alma selects the review batch of small mammals", "_selects_review"),
    ("Alma selects the batch", "_selects_batch"),
    (r'Alma names annotators "(\w+)", "(\w+)" and "(\w+)" on the batch', "_names_three"),
    (r"Alma confirms (\w+) and (\w+)", "_confirms_two"),
    (r"(\w+), (\w+) and (\w+) name three different species .*", "_three_species"),
)

_THEN: Final = _table(
    ("no assignment is issued, replaced or cancelled", "_nothing_issued"),
    ("no answer is discarded and no setting changes", "_nothing_discarded"),
    ("PACHA says that nobody can be assigned", "_nobody_to_assign"),
    (r"PACHA says that \w+ cannot take the batch, and why", "_cannot_take"),
    ("PACHA accepts Petra", "_accepted"),
    (r'PACHA refuses Petra and names the field "nido activo"', "_refused_field"),
    (r"nothing of the field reaches Petra, .*", "_nothing_reaches"),
    (r"PACHA creates that batch, which only the coordinators are offered", "_coordinators_batch"),
    (r'nothing of "nido activo" reaches Petra', "_nothing_reaches"),
    (r"PACHA says that (\w+) already holds it", "_already_holds"),
    (r"PACHA issues an assignment, Issued, to (\w+)", "_issued_one"),
    (r"PACHA says that (\w+) has already answered everything left in the batch", "_nothing_left"),
    (r"PACHA issues no assignment for (\w+)", "_issues_nothing"),
    (r"PACHA refuses (\w+) and says why: .*", "_third_refused"),
    ("PACHA issues the two assignments, Issued", "_two_issued"),
    ("the batch leaves the annotators' offer", "_off_offer"),
    ("the batch returns to the annotators' offer", "_on_offer_again"),
    ("PACHA says that the batch holds nothing left to review", "_nothing_to_review"),
    ("Alma is back at the selection of a review batch", "_back_at_selection"),
    ("PACHA leaves the batch out of the distribution", "_left_out"),
    (r"PACHA says that (\w+) has been changing it since (\d+):(\d+)", "_says_who"),
)
