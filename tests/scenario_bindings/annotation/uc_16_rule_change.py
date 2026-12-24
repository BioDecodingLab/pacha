"""The steps of UC-16 V14, where a new version of the rule meets a review batch with work left.

Two fields are left in the expert's batch, each with two agreeing annotators, which the first
version does not accept. The new version asks for two agreeing people and a lower certainty, so
both become Final (D-731). The batch of the second example also holds a sensitive species that
became Final while no expert was active, which still waits for her. No version of either example
draws a random check or a blank, since a drawn field would wait for her too.
"""

import datetime as dt
import re
import uuid
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldState,
    NoticeKind,
    ReviewReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SpeciesId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, give_facts
from tests.support.consensus import FakeExperts, draw_nothing
from tests.support.review_votes import seed_vote
from tests.support.rule_contract import bare_parameters

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"V14"})
"""The flows whose steps this module performs."""
# Her answers, each with its role and whether it counts as a vote.
_HER_ANSWERS: Final = (
    "SELECT id, author_role, counted FROM answer WHERE classified_by = ? ORDER BY id"
)


class RuleChangeSteps(TabledSteps):  # pylint: disable=too-many-instance-attributes  # Each fact of the flow.
    """Performs the steps of UC-16 V14 over one scenario's world."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._experts = FakeExperts()
        self._greta: PersonId = PersonId(uuid.uuid4())
        self._left: tuple[FieldOfASequenceId, ...] = ()
        self._sensitive: FieldOfASequenceId | None = None
        self._bear = FieldValueId(uuid.uuid4())
        self._assignment: AssignmentId | None = None
        self._answered: list[tuple[object, ...]] = []

    def _two_fields_left(self) -> None:
        # The new version judges the fields of the organisation, so the world has its first
        # version, and the experts are read, since a waiver depends on who was active.
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None
        assert stack is not None, "the world opens with a folder and a stack"
        (folder / "rule").mkdir()
        self._world.world = stack.enter_context(
            PartitionWorld.open(folder / "rule", experts=self._experts)
        )
        world = self._world.world
        self._experts.organisation = world.people.organisation
        world.arrive(founding_record(world.clock, organisation=world.people.organisation))
        draw_nothing(world)
        queue = self._world.take_batch(4)
        scene = queue.scene
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET organisation = ?", (str(world.people.organisation),)
            )
        give_facts(world, scene.offer.sequences)
        # Olga's role arrives after the annotators' answers, so no expert was active for them.
        since = START + dt.timedelta(days=1)
        self._experts.grants += [
            (scene.expert, Role.EXPERT, since, ArrivalKey(since, RecordId(uuid.UUID(int=0))))
        ]
        self._left = scene.fields[1:3]
        for row in self._left:
            for name in ("Iker", "Wilma"):
                annotator = scene.scene.person(name, Role.ANNOTATOR)
                seed_vote(world, annotator, scene.values[0], role=Role.ANNOTATOR, row=row)
        world.clock.advance(dt.timedelta(days=2))

    def _olga_answers(self, rows: tuple[FieldOfASequenceId, ...]) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        for row in rows:
            world.service.record_answer(scene.expert, row, scene.value_answer())
            world.arrive(*world.outbox.appended[-1])
        self._answered = world.rows(_HER_ANSWERS, str(scene.expert))
        ((assignment,),) = world.rows(
            "SELECT id FROM assignment WHERE holder = ?", str(scene.expert)
        )
        self._assignment = AssignmentId(uuid.UUID(str(assignment)))

    def _no_other_field(self) -> None:
        # She answered the two other fields of the batch before the change.
        fields = self._world.queue_now.scene.fields
        self._olga_answers((fields[0], fields[3]))

    def _also_a_sensitive_species(self) -> None:
        # Four annotators named the bear before any expert was active, so its wait was waived.
        world, scene = self._world.world, self._world.queue_now.scene
        self._sensitive = scene.fields[3]
        self._bear = scene.values[1]
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, 'Tremarctos ornatus', ?, 0, 0)",
                (str(self._bear), TaxonRank.SPECIES.value),
            )
            connection.execute("UPDATE observation_field SET kind = 'species'")
        for name in ("Ana", "Bruno", "Celia", "Dario"):
            annotator = scene.scene.person(name, Role.ANNOTATOR)
            seed_vote(world, annotator, self._bear, role=Role.ANNOTATOR, row=self._sensitive)
        self._olga_answers((scene.fields[0],))

    def _changes_rule(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        self._greta = scene.another_expert(Role.COORDINATOR)
        world.service.update_consensus_rule(
            self._greta,
            RuleVersionNumber(1),
            bare_parameters(
                minimum_agreeing_people=2,
                ordinary_target=0.9,
                detector_blank_weight=1.0,
                sensitive_species=frozenset(
                    () if self._sensitive is None else (SpeciesId(self._bear),)
                ),
            ),
        )
        world.arrive(world.outbox.appended[-1][-1])

    def _state(self, row: FieldOfASequenceId) -> str:
        # She has no answer on these fields, so no query gives her their state.
        ((state,),) = self._world.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        return str(state)

    def _both_final(self) -> bool:
        return all(self._state(row) == FieldState.FINAL.value for row in self._left)

    def _stays_open(self) -> bool:
        scene = self._world.queue_now.scene
        assert self._assignment is not None
        assert self._sensitive is not None
        service = self._world.world.service
        summary = service.get_assignment(scene.expert, self._assignment)
        under = service.get_next_doubtful_field(
            scene.expert, self._assignment, local_media_only=False
        )
        reasons = (
            () if under is None else {(each.field, tuple(each.reasons)) for each in under.fields}
        )
        return (
            self._both_final()
            and summary.state is not AssignmentState.COMPLETE
            and self._state(self._sensitive) == FieldState.FINAL.value
            and reasons == {(self._sensitive, (ReviewReason.SENSITIVE_SPECIES,))}
        )

    def _complete_and_told(self) -> bool:
        scene = self._world.queue_now.scene
        assert self._assignment is not None
        service = self._world.world.service
        summary = service.get_assignment(scene.expert, self._assignment)
        notice = service.get_assignment_notice(scene.expert, self._assignment)
        return (
            self._both_final()
            and summary.state is AssignmentState.COMPLETE
            and notice.kind is NoticeKind.COMPLETED
            and notice.sequences_left == 0
        )

    def _answers_stay(self) -> bool:
        scene = self._world.queue_now.scene
        rows = self._world.world.rows(_HER_ANSWERS, str(scene.expert))
        discarded = self._world.world.rows("SELECT answer FROM discard_discarded_answers")
        counted = all(row[2] == 1 for row in rows)
        return rows == self._answered != [] and counted and discarded == []

    # The tables stand after the methods that they name.
    _GIVEN = (
        (
            re.compile(r"Olga, an expert, has two doubtful fields left in her review batch"),
            _two_fields_left,
        ),
        (re.compile(r"Olga's review batch holds no other field"), _no_other_field),
        (
            re.compile(
                r"Olga's review batch also holds the species of a sequence from CAM07 that four"
                r" annotators made Final as Andean bear, a sensitive species, while no expert was"
                r" active"
            ),
            _also_a_sensitive_species,
        ),
    )
    _WHEN = (
        (
            re.compile(
                r"Greta, a coordinator, changes the consensus rule and both fields become Final"
            ),
            _changes_rule,
        ),
    )
    _THEN = (
        (
            re.compile(
                r"Olga's review assignment stays open, and that field stays in her batch, still"
                r" Final, with the reason «Especie sensible»"
            ),
            _stays_open,
        ),
        (
            re.compile(
                r"Olga's review assignment is Complete, and PACHA tells Olga that nothing was left"
                r" for her to answer"
            ),
            _complete_and_told,
        ),
        (re.compile(r"every answer Olga gave stays recorded and counts"), _answers_stay),
    )
