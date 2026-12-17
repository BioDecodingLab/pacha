"""The steps of UC-06 V5 that the review queue and the reminder serve, up to the cut into batches.

The coordinator sees 59 doubtful fields wait outside any review batch: ten of them for the
reason «Especie sensible» and two flags of the only active expert. The reminder and the
coordinators' list read the queue's rows, which the steps seed as the commands of later tasks
will write them (D-1056). The cut of those fields into review batches by species group stays
pending, since the proposal of a review scope has no body on main (UC-06 V5.2).
"""

import uuid
from typing import TYPE_CHECKING, Final

import pytest

from pacha.shared_kernel.dtos import PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BatchKind,
    FieldKind,
    FieldReaders,
    PartitionCriterion,
    ReviewReason,
    Role,
    ScopeLevel,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.answers import START
from tests.support.offer_scene import OfferScene
from tests.support.partition_data import named, person
from tests.support.review_votes import seed_vote
from tests.support.take import Scene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

_WAITING: Final = 59
"""The doubtful fields that wait outside any review batch."""
_SENSITIVE: Final = 9
"""The species fields on which two annotators agreed on the Andean bear."""
_FLAGS: Final = 2
"""The flags of the only active expert."""
_PROPOSAL_WAIT: Final = (
    f"{PENDING} UC-06 flow V5: get_partition_proposal raises NotImplementedError for a review"
    " scope («review batches wait for the tasks that build the review queue»), and no open task"
    " names the cut of the queue into review batches by species group"
)
_SURVEY: Final = 'the survey "Census 2025"'
_REASON_TEXT: Final = "Especie sensible"


class ReviewSteps:  # pylint: disable=too-many-instance-attributes  # One scene of the flow.
    """Performs the steps of V5 over the world of one scenario."""

    def __init__(self, scenario: "PartitionScenario") -> None:
        """Keep the scenario whose world the steps arrange.

        Args:
            scenario: The coordinator's session of partitioning.
        """
        self._scenario = scenario
        self.rows: list[FieldOfASequenceId] = []
        self.sequences: list[SequenceId] = []
        self.field: ObservationFieldId | None = None
        self.petra: PersonId | None = None

    @property
    def _offers(self) -> OfferScene:
        return OfferScene(Scene(self._scenario.world))

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform one step of V5 that reads or arranges the review queue.

        Args:
            keyword: Whether the step arranges, acts or reads.
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the steps that every flow of
            UC-06 shares, such as the founding of the organisation.
        """
        table: dict[tuple[Keyword, str], Callable[[], None]] = {
            (
                Keyword.GIVEN,
                f"59 doubtful fields of {_SURVEY} wait outside any review batch",
            ): self._fields_wait,
            (
                Keyword.GIVEN,
                (
                    "9 of them are species fields on which two annotators agreed on the Andean"
                    f' bear, with the reason "{_REASON_TEXT}"'
                ),
            ): self._andean_bear,
            (
                Keyword.GIVEN,
                (
                    "1 of them is the species of a mountain tapir sequence that four agreeing"
                    " annotators made Final while the organisation had no active expert, with"
                    f' the reason "{_REASON_TEXT}"'
                ),
            ): self._mountain_tapir,
            (
                Keyword.GIVEN,
                (
                    'expert "Petra" is the only active expert, and 2 of the 59 are flags of Petra'
                    " on small mammals"
                ),
            ): self._petra_flags,
            (
                Keyword.THEN,
                "PACHA reminds Alma, since more than 50 doubtful fields wait",
            ): self._reminds,
            (
                Keyword.THEN,
                (
                    "the 2 flags of Petra wait on the coordinators' list "
                    '"necesita otro experto o un especialista"'
                ),
            ): self._on_the_coordinators_list,
            (
                Keyword.WHEN,
                (
                    "Alma asks for review batches of the survey by species group, of up to 30"
                    f' doubtful fields, narrowed to the reason "{_REASON_TEXT}"'
                ),
            ): self._ask_for_the_batches,
        }
        arranged = table.get((keyword, step.text))
        if arranged is None:
            return False
        arranged()
        return True

    # --- Given

    def _fields_wait(self) -> None:
        # One species field in each of 59 sequences, each waiting in the review queue for the
        # reason of a flag until a step names another reason for it.
        world = self._scenario.world
        self.field = field = ObservationFieldId(named("field", "species of the census"))
        world.give_field(field, FieldReaders.EVERY_MEMBER)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(field)),
            )
        offers = self._offers
        for number in range(_WAITING):
            sequence = SequenceId(named("sequence", f"census {number}"))
            offers.queue(sequence, field, ReviewReason.FLAG, waiting=True)
            self.sequences.append(sequence)
            self.rows.append(self._row(sequence))

    def _row(self, sequence: SequenceId) -> FieldOfASequenceId:
        found = self._scenario.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(sequence),
            str(self.field),
        )
        return FieldOfASequenceId(uuid.UUID(str(found[0][0])))

    def _reason(self, row: FieldOfASequenceId, reason: ReviewReason) -> None:
        with self._scenario.world.own.transaction() as connection:
            connection.execute(
                "UPDATE review_queue_entry SET reason = ? WHERE field_of_a_sequence = ?",
                (reason.value, str(row)),
            )

    def _value(self, name: str) -> FieldValueId:
        # A species of the census list, whose scientific name the step gives and which the
        # organisation's sensitive list holds.
        value = FieldValueId(uuid.uuid4())
        with self._scenario.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
                (str(value), f'{{"es": "{name}"}}', START.isoformat(), str(self.field)),
            )
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, 'species', 1, 0)",
                (str(value), name),
            )
        return value

    def _andean_bear(self) -> None:
        bear = self._value("Tremarctos ornatus")
        for row in self.rows[:_SENSITIVE]:
            self._reason(row, ReviewReason.SENSITIVE_SPECIES)
            for name in ("Berta", "Kurt"):
                annotator = person(name)
                self._scenario.world.people.give(annotator, Role.ANNOTATOR)
                seed_vote(self._scenario.world, annotator, bear, role=Role.ANNOTATOR, row=row)

    def _mountain_tapir(self) -> None:
        tapir = self._value("Tapirus pinchaque")
        row = self.rows[_SENSITIVE]
        self._reason(row, ReviewReason.SENSITIVE_SPECIES)
        for number in range(4):
            annotator = person(f"agreeing {number}")
            self._scenario.world.people.give(annotator, Role.ANNOTATOR)
            seed_vote(self._scenario.world, annotator, tapir, role=Role.ANNOTATOR, row=row)
        # It became Final while nobody was an active expert, so it stays Final and waits (D-273).
        with self._scenario.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final', final_under_waiver = 1,"
                " names_sensitive_species = 1 WHERE id = ?",
                (str(row),),
            )

    def _petra_flags(self) -> None:
        self.petra = petra = person("Petra")
        world = self._scenario.world
        world.people.give(petra, Role.EXPERT)
        for row in self.rows[-_FLAGS:]:
            seed_vote(
                world,
                petra,
                None,
                role=Role.ANNOTATOR,
                row=row,
                kind=AnswerKind.UNKNOWN,
                flagged=True,
                doubt="a small mammal in the dark",
            )
            with world.own.transaction() as connection:
                connection.execute(
                    "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?",
                    (str(row),),
                )
                connection.execute(
                    "UPDATE review_queue_entry SET raised_by = ? WHERE field_of_a_sequence = ?",
                    (str(petra), str(row)),
                )

    # --- Then

    def _reminds(self) -> None:
        reminder = self._scenario.world.service.get_review_reminder(self._scenario.alma)
        assert reminder is not None, "the reminder is due once more than 50 fields wait"
        assert reminder.fields_waiting == _WAITING

    def _on_the_coordinators_list(self) -> None:
        marked = self._scenario.world.rows(
            "SELECT f.id FROM field_of_a_sequence f JOIN review_queue_entry q"
            " ON q.field_of_a_sequence = f.id WHERE f.needs_another_expert = 1 AND q.waiting = 1"
            " AND q.raised_by = ? ORDER BY f.id",
            str(self.petra),
        )
        assert sorted(str(row[0]) for row in marked) == sorted(
            str(row) for row in self.rows[-_FLAGS:]
        )

    # --- When

    def _ask_for_the_batches(self) -> None:
        scenario = self._scenario
        scope = PartitionScope(
            kind=BatchKind.REVIEW,
            level=ScopeLevel.SURVEY,
            survey=SurveyId(named("survey", "Census 2025")),
            stations=frozenset(),
            deployments=frozenset(),
            prioritised_set=None,
            batches=frozenset(),
        )
        request = PartitionRequest(
            scope=scope,
            period=None,
            filters=None,
            criterion=PartitionCriterion.BY_SPECIES_GROUP,
            fields=frozenset({self.field}) if self.field is not None else frozenset(),
            doubt_reasons=frozenset({ReviewReason.SENSITIVE_SPECIES}),
            batch_size=30,
            blind=False,
        )
        scenario.world.cover(scope, *self.sequences)
        lock = PartitionLockId(new_record_id(scenario.world.clock.now()))
        scenario.world.service.lock_partition(scenario.alma, lock, scope)
        try:
            scenario.world.service.get_partition_proposal(scenario.alma, lock, request)
        except NotImplementedError:
            pytest.skip(_PROPOSAL_WAIT)
