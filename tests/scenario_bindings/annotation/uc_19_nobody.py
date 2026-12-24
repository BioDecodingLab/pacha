"""Steps of UC-19 V4, an escalation to nobody while no other active expert can answer (D-941).

The flow needs the experts on hand, so it opens a world of its own whose reader of the experts
honours a person set inactive. Greta's review batch holds two doubtful species, one for each part
of the flow.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import BatchNaming, Doubt, NamedPerson, PersonChanges, PersonData
from pacha.shared_kernel.enumerations import PersonStatus, ReviewHolding, ReviewReason, Role
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, give_facts
from tests.support.consensus import ActivityAwareExperts, queue_as_disagreeing
from tests.support.consult_scene import STATION, consult_scope
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import add_person, founded_world, no_changes, set_inactive
from tests.support.review_answers import ReviewScene
from tests.support.review_votes import seed_vote

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_19 import EscalationWorld

_DOUBT: Final = "only the back shows"


class NobodySteps:  # pylint: disable=too-many-instance-attributes  # Each fact of the flow.
    """Performs the steps of UC-19 V4 over a world with a reader of the experts."""

    def __init__(self, world: "EscalationWorld") -> None:
        """Keep the scenario's world, whose folder and stack hold this flow's own files.

        Args:
            world: The world of the scenario.
        """
        self._host = world
        self._experts = ActivityAwareExperts()
        self._people: dict[str, PersonId] = {}
        self._review: ReviewScene | None = None
        self._asked: FieldOfASequenceId | None = None
        self._assignments: list[tuple[object, ...]] = []
        self._office: tuple[FoundingWorld, PersonId] | None = None
        self._batch: BatchId | None = None

    def perform(self, step: Step) -> bool | None:
        """Perform one step of the flow.

        Args:
            step: The step.

        Returns:
            None for a Given or a When step that ran, the verdict of a Then step.
        """
        checks: dict[str, Callable[[], bool]] = {
            'PACHA takes the field out of the review batch of "Greta"': self._left_her_batch,
            'PACHA lists the field on the first screen of "Nadia" as "necesita otro experto o un'
            ' especialista"': self._on_the_list,
            "the field does not return to the review queue": self._on_the_list,
            'no review batch of "Greta" offers the field again': self._not_shown_to_greta,
            "no assignment is issued": self._nothing_issued,
            "PACHA takes the field off the list and returns it to the review queue": self._off,
            'the next review batch of "Nadia" carries the field to "Henrik", never to "Greta"': (
                self._carried_to_henrik
            ),
            'PACHA lists that field on the first screen of "Nadia" as "necesita otro experto o un'
            ' especialista"': self._on_the_list,
            "that field does not return to the review queue": self._on_the_list,
            'that review batch carries the field to "Wanda"': self._carried_to_wanda,
        }
        if step.text in checks:
            return self._nobody_holds(step) and checks[step.text]()
        acts: dict[str, Callable[[], None]] = {
            '"Nadia" holds only the coordinator role': self._nadia,
            '"Nadia" has set the expert "Henrik" inactive, so "Greta" is the only active'
            " expert": self._henrik_inactive,
            'the species of a small rodent from the station "ST09" is doubtful in the review'
            ' batch of "Greta"': self._doubtful,
            f'"Greta" escalates the field to nobody, with the doubt "{_DOUBT}"': self._escalate,
            '"Nadia" sets "Henrik" active again in March': self._reactivate,
            '"Henrik" is active but answered the species of another small rodent from "ST09" as'
            " an annotator": self._answered_as_annotator,
            'that field is doubtful in the review batch of "Greta"': self._second_field,
            f'"Greta" escalates that field to nobody, with the doubt "{_DOUBT}"': self._escalate,
            '"Wanda" is an invited specialist': self._wanda,
            '"Nadia" names "Wanda" on a review batch that holds that field': self._name_wanda,
        }
        acts[step.text]()
        return None

    # -- Shortcuts ------------------------------------------------------------------------------

    @property
    def _scene(self) -> ReviewScene:
        assert self._review is not None
        return self._review

    @property
    def _world(self) -> PartitionWorld:
        return self._scene.world

    @property
    def _field(self) -> FieldOfASequenceId:
        assert self._asked is not None
        return self._asked

    def _grant(self, name: str, role: Role) -> None:
        since = START - dt.timedelta(days=1)
        landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
        self._experts.grants.append((self._people[name], role, since, landed))

    def _sequence_of(self, row: FieldOfASequenceId) -> SequenceId:
        ((sequence,),) = self._world.rows(
            "SELECT sequence FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        return SequenceId(uuid.UUID(str(sequence)))

    def _shown(self, name: str) -> set[FieldOfASequenceId]:
        under = self._world.service.get_next_doubtful_field(
            self._people[name], None, local_media_only=False
        )
        return set() if under is None else {each.field for each in under.fields}

    def _holding(self) -> ReviewHolding | None:
        sequence = self._sequence_of(self._field)
        scope = consult_scope(STATION)
        self._world.consult.covered[scope] = frozenset({sequence})
        queue = self._world.service.get_review_queue(
            self._people["Nadia"], scope, None, self._scene.observation_field
        )
        (line,) = queue.lines
        return line.holding

    # -- Given and When -------------------------------------------------------------------------

    def _nadia(self) -> None:
        self._people["Nadia"] = PersonId(uuid.uuid4())

    def _henrik_inactive(self) -> None:
        # Henrik is a person of Synchronisation and membership, whose update_person sets him
        # active again.
        folder = Path(self._host.folder) / "office"
        folder.mkdir()
        office, founder = self._host.stack.enter_context(founded_world(folder))
        self._office = office, founder
        henrik = PersonData(
            full_name="Henrik Test",
            contact="henrik@correo.example",
            roles=frozenset({Role.EXPERT}),
            specialty=frozenset(),
        )
        self._people["Greta"] = PersonId(uuid.uuid4())
        self._people["Henrik"] = add_person(office, founder, henrik)
        set_inactive(office, founder, self._people["Henrik"])
        self._grant("Greta", Role.EXPERT)
        self._grant("Henrik", Role.EXPERT)
        self._experts.inactive.add(self._people["Henrik"])

    def _doubtful(self) -> None:
        world = self._host.stack.enter_context(
            PartitionWorld.open(Path(self._host.folder) / "nobody", experts=self._experts)
        )
        world.people.give(self._people["Greta"], Role.EXPERT)
        world.people.give(self._people["Nadia"], Role.COORDINATOR)
        world.people.give(self._people["Henrik"], Role.EXPERT)
        world.arrive(founding_record(world.clock))
        self._review = ReviewScene.take(world, holder=self._people["Greta"], doubts=2)
        give_facts(world, self._scene.offer.sequences)
        ((organisation,),) = world.rows(
            "SELECT organisation FROM observation_field WHERE id = ?",
            str(self._scene.observation_field),
        )
        self._experts.organisation = OrganisationId(uuid.UUID(str(organisation)))
        queue_as_disagreeing(world, self._scene.fields)
        self._asked = self._scene.fields[0]

    def _escalate(self) -> None:
        self._assignments = self._world.rows("SELECT id FROM assignment ORDER BY id")
        self._world.service.escalate_fields(
            self._people["Greta"], {self._field}, Doubt(reason=None, text=_DOUBT), None
        )
        # The records arrive, as the cloud store hands them back.
        self._world.arrive(*self._world.outbox.appended[-1])

    def _reactivate(self) -> None:
        assert self._office is not None
        office, founder = self._office
        active = PersonChanges.model_validate({**no_changes(), "status": PersonStatus.ACTIVE})
        office.service.update_person(founder, self._people["Henrik"], active)
        self._experts.inactive.discard(self._people["Henrik"])
        records = office.outbox.records_for(SHARED)
        self._world.arrive([each for each in records if each.type == "Person"][-1])

    def _answered_as_annotator(self) -> None:
        seed_vote(
            self._world,
            self._people["Henrik"],
            self._scene.values[0],
            role=Role.ANNOTATOR,
            row=self._scene.fields[1],
        )

    def _second_field(self) -> None:
        self._asked = self._scene.fields[1]
        assert self._field in self._shown("Greta")

    def _wanda(self) -> None:
        wanda = self._people["Wanda"] = PersonId(uuid.uuid4())
        self._world.people.give(wanda, Role.SPECIALIST)
        self._grant("Wanda", Role.SPECIALIST)

    def _name_on_a_batch(self, name: str) -> None:
        # A new review batch over the escalated field, which the coordinator gives to the person.
        offer = self._scene.scene.review_batch_over(
            ((self._sequence_of(self._field), self._scene.observation_field),),
            ReviewReason.ANSWERS_DISAGREE,
        )
        self._world.media.sizes[offer.batch] = 1_000
        self._batch = offer.batch
        self._world.service.assign_batch(
            self._people["Nadia"],
            {
                BatchNaming(
                    batch=offer.batch,
                    people=frozenset({NamedPerson(person=self._people[name], time_limit=None)}),
                )
            },
        )
        self._world.arrive(*self._world.outbox.appended[-1])

    def _name_wanda(self) -> None:
        self._name_on_a_batch("Wanda")

    # -- Then -----------------------------------------------------------------------------------

    def _nobody_holds(self, step: Step) -> bool:
        # The row of some steps names the query of the outcome, which must give no holder.
        if not any(each.name == "get_escalation_outcome" for each in step.operations):
            return True
        outcome = self._world.service.get_escalation_outcome(self._people["Greta"], {self._field})
        return outcome.holder is None

    def _left_her_batch(self) -> bool:
        return self._field not in self._shown("Greta")

    def _on_the_list(self) -> bool:
        return self._holding() is ReviewHolding.NEEDS_ANOTHER_EXPERT

    def _off(self) -> bool:
        return self._holding() is not ReviewHolding.NEEDS_ANOTHER_EXPERT

    def _not_shown_to_greta(self) -> bool:
        return self._field not in self._shown("Greta")

    def _nothing_issued(self) -> bool:
        return self._world.rows("SELECT id FROM assignment ORDER BY id") == self._assignments

    def _carried_to_henrik(self) -> bool:
        self._name_on_a_batch("Henrik")
        return self._field in self._shown("Henrik") and self._field not in self._shown("Greta")

    def _carried_to_wanda(self) -> bool:
        # The step names list_issued_assignments, which must give the batch to her.
        assert self._batch is not None
        issued = self._world.service.list_issued_assignments(self._people["Nadia"], {self._batch})
        return [line.holder for line in issued] == [
            self._people["Wanda"]
        ] and self._field in self._shown("Wanda")
