"""The steps of UC-06 V5: the coordinator cuts the review queue into review batches.

The coordinator sees 59 doubtful fields wait outside any review batch: ten of them for the
reason «Especie sensible» and two flags of the only active expert. The queue's rows, the species
groups and the answers that place each field are seeded as the computers that wrote them would
leave them (D-1056). The answers place 24 fields on birds, 21 on large mammals and 12 on small
mammals, and the two flags wait on the coordinators' list.
"""

import uuid
from collections import Counter
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import PartitionProposal, PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BatchKind,
    FieldKind,
    FieldReaders,
    FieldState,
    LeftOutReason,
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
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.answers import START
from tests.support.offer_scene import OfferScene
from tests.support.partition_data import field_id, named, person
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
# Which rows name a species of each group; the first ten are the sensitive fields of the bear and
# the tapir, and the last two the flags of Petra.
_LARGE_FLAGS: Final = slice(10, 21)
_BIRDS: Final = slice(21, 45)
_SMALL: Final = slice(45, 57)
_GROUPS: Final = ("birds", "large mammals", "small mammals")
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
        self.groups: dict[str, uuid.UUID] = {}
        self.lock: PartitionLockId | None = None
        self.proposal: PartitionProposal | None = None
        self.answers: list[tuple[object, ...]] = []
        self.nido: SequenceId | None = None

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
            ): self._ask_narrowed,
            (
                Keyword.THEN,
                f'PACHA proposes one review batch of the 10 "{_REASON_TEXT}" fields',
            ): self._proposes_the_sensitive_fields,
            (Keyword.WHEN, "Alma abandons that partition"): self._abandons,
            (
                Keyword.WHEN,
                (
                    "Alma asks for review batches of the survey by species group, of up to 30"
                    " doubtful fields, with every reason"
                ),
            ): self._ask_with_every_reason,
            (
                Keyword.THEN,
                "PACHA locks the doubtful fields of the survey for Alma",
            ): self._locks_for_alma,
            (
                Keyword.THEN,
                "PACHA leaves out the 2 flags of Petra and says why",
            ): self._leaves_out_the_flags,
            (
                Keyword.THEN,
                (
                    "PACHA proposes three review batches: birds, 24 fields; large mammals, 21"
                    f' fields, the 10 "{_REASON_TEXT}" among them; small mammals, 12 fields'
                ),
            ): self._proposes_three_batches,
            (Keyword.WHEN, "Alma accepts the partition"): self._accepts,
            (
                Keyword.THEN,
                (
                    "PACHA shows each review batch with its code, its species group, its doubtful"
                    " fields by field and by reason, and the sequences they belong to"
                ),
            ): self._shows_each_batch,
            (
                Keyword.THEN,
                "the three review batches are on the experts' offer",
            ): self._on_the_offer,
            (Keyword.THEN, "no answer changes"): self._answers_stay,
            (
                Keyword.THEN,
                (
                    "the species of the mountain tapir sequence stays Final until an expert"
                    " answers it"
                ),
            ): self._tapir_stays_final,
            (
                Keyword.GIVEN,
                (
                    'the answers on the field "Nido" of a sequence of the survey disagree, so that'
                    " field waits in the review queue"
                ),
            ): self._nido_waits,
            (
                Keyword.WHEN,
                (
                    "Alma asks again for review batches of the survey by species group, with every"
                    " reason"
                ),
            ): self._ask_with_every_reason,
            (
                Keyword.THEN,
                'PACHA proposes one review batch that holds only that "Nido" field',
            ): self._proposes_nido,
            (
                Keyword.THEN,
                (
                    "PACHA offers that review batch only to coordinators, and the experts' offer"
                    " does not show it"
                ),
            ): self._offers_nido_to_coordinators,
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
        with world.own.transaction() as connection:
            for name in _GROUPS:
                self.groups[name] = group = named("species group", name)
                connection.execute(
                    "INSERT INTO species_group (id, name, organisation) VALUES (?, ?, ?)",
                    (str(group), name, str(uuid.UUID(int=3))),
                )
        offers = self._offers
        for number in range(_WAITING):
            sequence = SequenceId(named("sequence", f"census {number}"))
            offers.queue(sequence, field, ReviewReason.FLAG, waiting=True)
            self.sequences.append(sequence)
            self.rows.append(self._row(sequence))
        offers.describe(self.sequences)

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

    def _value(self, name: str, group: str) -> FieldValueId:
        # A species of the census list, in one of the organisation's species groups.
        value = FieldValueId(uuid.uuid4())
        with self._scenario.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
                (str(value), f'{{"es": "{name}"}}', START.isoformat(), str(self.field)),
            )
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually, \"group\") VALUES (?, ?, 'species', 0, 0, ?)",
                (str(value), name, str(self.groups[group])),
            )
        return value

    def _andean_bear(self) -> None:
        bear = self._value("Tremarctos ornatus", "large mammals")
        for row in self.rows[:_SENSITIVE]:
            self._reason(row, ReviewReason.SENSITIVE_SPECIES)
            for name in ("Berta", "Kurt"):
                annotator = person(name)
                self._scenario.world.people.give(annotator, Role.ANNOTATOR)
                seed_vote(self._scenario.world, annotator, bear, role=Role.ANNOTATOR, row=row)

    def _mountain_tapir(self) -> None:
        tapir = self._value("Tapirus pinchaque", "large mammals")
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
            connection.execute(
                "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
                " VALUES (?, ?)",
                (str(row), str(tapir)),
            )

    def _flags(self, rows: list[FieldOfASequenceId], species: str, group: str) -> None:
        # An annotator named the species and flagged it, so the flag places the field.
        world = self._scenario.world
        value = self._value(species, group)
        for row in rows:
            seed_vote(world, person("Berta"), value, role=Role.ANNOTATOR, row=row, flagged=True)

    def _petra_flags(self) -> None:
        self._flags(self.rows[_LARGE_FLAGS], "Odocoileus ustus", "large mammals")
        self._flags(self.rows[_BIRDS], "Penelope montagnii", "birds")
        self._flags(self.rows[_SMALL], "Nasuella olivacea", "small mammals")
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

    def _scope(self) -> PartitionScope:
        return PartitionScope(
            kind=BatchKind.REVIEW,
            level=ScopeLevel.SURVEY,
            survey=SurveyId(named("survey", "Census 2025")),
            stations=frozenset(),
            deployments=frozenset(),
            prioritised_set=None,
            batches=frozenset(),
        )

    def _request(self, reasons: frozenset[ReviewReason]) -> PartitionRequest:
        return PartitionRequest(
            scope=self._scope(),
            period=None,
            filters=None,
            criterion=PartitionCriterion.BY_SPECIES_GROUP,
            fields=frozenset(),
            doubt_reasons=reasons,
            batch_size=30,
            blind=False,
        )

    def _ask(self, reasons: frozenset[ReviewReason]) -> None:
        scenario = self._scenario
        service = scenario.world.service
        nido = [] if self.nido is None else [self.nido]
        scenario.world.cover(self._scope(), *self.sequences, *nido)
        # The reads that open a request: the size offered, the fields and the locks on the scope.
        assert service.get_last_batch_size(scenario.alma, BatchKind.REVIEW) == 30
        service.list_askable_fields(scenario.alma, self._scope())
        assert service.list_scope_locks(scenario.alma, self._scope()) == []
        self.lock = PartitionLockId(new_record_id(scenario.world.clock.now()))
        service.lock_partition(scenario.alma, self.lock, self._scope())
        self.proposal = service.get_partition_proposal(
            scenario.alma, self.lock, self._request(reasons)
        )

    def _ask_narrowed(self) -> None:
        self._ask(frozenset({ReviewReason.SENSITIVE_SPECIES}))

    def _ask_with_every_reason(self) -> None:
        self._ask(frozenset(ReviewReason))

    def _abandons(self) -> None:
        assert self.lock is not None
        self._scenario.world.service.abandon_partition(self._scenario.alma, self.lock)

    def _answers(self) -> list[tuple[object, ...]]:
        return self._scenario.world.rows(
            "SELECT a.id, a.state, a.counted, v.field_value FROM answer a"
            " LEFT JOIN observation_values v ON v.observation = a.id ORDER BY a.id"
        )

    def _accepts(self) -> None:
        assert self.lock is not None
        assert self.proposal is not None
        self.answers = self._answers()
        self._scenario.world.service.accept_partition(
            self._scenario.alma, self.lock, list(self.proposal.batches), 30
        )

    # --- Then, the cut

    def _proposes_the_sensitive_fields(self) -> None:
        assert self.proposal is not None
        (batch,) = self.proposal.batches
        assert batch.species_group == "large mammals"
        assert [d.reason for d in batch.doubtful_fields] == [ReviewReason.SENSITIVE_SPECIES] * 10
        left = {group.reason: group.count for group in self.proposal.left_out}
        assert left == {LeftOutReason.FILTERS_LEAVE_OUT: _WAITING - 10}

    def _locks_for_alma(self) -> None:
        conflicts = self._scenario.world.service.list_scope_locks(
            self._scenario.bruna, self._scope()
        )
        assert [c.holder for c in conflicts] == [self._scenario.alma]

    def _leaves_out_the_flags(self) -> None:
        assert self.proposal is not None
        left = {group.reason: group.count for group in self.proposal.left_out}
        assert left == {LeftOutReason.ON_COORDINATORS_LIST: _FLAGS}
        entering = {d.sequence for batch in self.proposal.batches for d in batch.doubtful_fields}
        assert entering == set(self.sequences[:-_FLAGS])

    def _proposes_three_batches(self) -> None:
        assert self.proposal is not None
        assert [(b.species_group, len(b.doubtful_fields)) for b in self.proposal.batches] == [
            ("birds", 24),
            ("large mammals", 21),
            ("small mammals", 12),
        ]
        large = self.proposal.batches[1].doubtful_fields
        assert Counter(d.reason for d in large) == {
            ReviewReason.SENSITIVE_SPECIES: 10,
            ReviewReason.FLAG: 11,
        }

    def _created(self) -> list[tuple[str | None, Counter[ReviewReason], int, int]]:
        assert self.lock is not None
        service = self._scenario.world.service
        assert service.get_partition_result(self._scenario.alma, self.lock).counted
        created = service.list_created_batches(self._scenario.alma, self.lock)
        for batch in created:
            # The step also reads what waits for annotators, and a review batch asks them nothing.
            assert service.list_waiting_sequences(self._scenario.alma, batch.batch) == []
        assert all(batch.code and batch.kind is BatchKind.REVIEW for batch in created)
        assert all(batch.fields == {self.field} for batch in created)
        return sorted(
            (
                (
                    batch.species_group,
                    Counter(d.reason for d in batch.doubtful_fields),
                    len(batch.doubtful_fields),
                    batch.sequences,
                )
                for batch in created
            ),
            key=lambda each: str(each[0]),
        )

    def _shows_each_batch(self) -> None:
        flag, sensitive = ReviewReason.FLAG, ReviewReason.SENSITIVE_SPECIES
        assert self._created() == [
            ("birds", Counter({flag: 24}), 24, 24),
            ("large mammals", Counter({flag: 11, sensitive: 10}), 21, 21),
            ("small mammals", Counter({flag: 12}), 12, 12),
        ]

    def _offered_to(self, member: PersonId) -> set[uuid.UUID]:
        offers = self._scenario.world.service.list_offered_review_batches(
            member, local_media_only=False
        )
        return {offer.batch for offer in offers}

    def _batches_made(self) -> set[uuid.UUID]:
        assert self.lock is not None
        service = self._scenario.world.service
        return {b.batch for b in service.list_created_batches(self._scenario.alma, self.lock)}

    def _on_the_offer(self) -> None:
        assert self.petra is not None
        made = self._batches_made()
        assert len(made) == len(_GROUPS)
        assert made <= self._offered_to(self.petra)

    def _answers_stay(self) -> None:
        assert self._answers() == self.answers

    def _tapir_stays_final(self) -> None:
        found = self._scenario.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self.rows[_SENSITIVE])
        )
        assert found == [(FieldState.FINAL.value,)]

    def _nido_waits(self) -> None:
        self.nido = SequenceId(named("sequence", "census nido"))
        self._offers.describe([*self.sequences, self.nido])
        self._offers.queue(self.nido, field_id("Nido"), ReviewReason.ANSWERS_DISAGREE, waiting=True)

    def _proposes_nido(self) -> None:
        assert self.proposal is not None
        (batch,) = self.proposal.batches
        assert [(d.sequence, d.field) for d in batch.doubtful_fields] == [
            (self.nido, field_id("Nido"))
        ]
        left = {group.reason: group.count for group in self.proposal.left_out}
        assert left == {
            LeftOutReason.HELD_BY_OPEN_BATCH: _WAITING - _FLAGS,
            LeftOutReason.ON_COORDINATORS_LIST: _FLAGS,
        }

    def _offers_nido_to_coordinators(self) -> None:
        assert self.petra is not None
        (made,) = self._batches_made()
        # The offer of review batches also asks the expert's role of whoever takes one (D-413).
        self._scenario.world.people.give(self._scenario.alma, Role.COORDINATOR, Role.EXPERT)
        assert made in self._offered_to(self._scenario.alma)
        assert made not in self._offered_to(self.petra)
