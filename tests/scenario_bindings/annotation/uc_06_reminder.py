"""The steps of V11 of UC-06: the reminder of reopened count fields, and its shortcut.

The answers that Iker and the other annotators gave over weeks cannot be given here one by one,
so each complete batch holds rows seeded as they stand after its annotators finished: Final species
and count fields, with their counted answers. The discard, the judgement of each field again, the
reminder, the locks and the partition all run through the module. The shortcut is the window's: it
takes the deployment of the reminder's cards and locks it, narrows the request to the reminder's
sequences and asks the reminder's fields. Nobody answered a second card of the first deployment, so
only the narrowing keeps its sequences out.
"""

import re
import uuid
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import LevelLockedByAnotherCoordinator
from pacha.shared_kernel.enumerations import BatchKind, ReopenCause, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    CardId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_06_shared import land_written, run_step
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.annotation_founding import founding_record
from tests.support.answers import insert_row
from tests.support.partition_data import add_card, deployment, hold, named, request_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

_R1: Final = "KUY04_R1"
_R3: Final = "KUY04_R3"
_DEPLOYMENTS: Final = {_R1: "KUY04A", _R3: "KUY04B"}
# The counts that the other annotators of a field gave, beside Iker's count of 1. The default
# rule asks for a lead of three answers: three who agree keep it, two do not, and five who
# disagree send the field to the experts.
_AGREE: Final = (1, 1, 1)
_TOO_FEW: Final = (1, 1)
_DISAGREE: Final = (1, 1, 1, 2, 3)


class ReminderSteps:  # pylint: disable=too-many-instance-attributes  # One scene of V11.
    """Performs the steps of V11 over the world of one scenario."""

    def __init__(self, scenario: "PartitionScenario") -> None:
        """Keep the scenario whose world the steps arrange.

        Args:
            scenario: The coordinator's session of partitioning.
        """
        self._s = scenario
        self._sequences: dict[str, list[SequenceId]] = {}
        self._assignments: dict[str, AssignmentId] = {}
        self._iker = PersonId(named("person", "Iker"))
        self._batches_before: list[tuple[object, ...]] = []
        self._steps: list[tuple[Keyword, re.Pattern[str], Callable[[re.Match[str]], None]]] = [
            (keyword, re.compile(pattern), method)
            for keyword, pattern, method in (
                (Keyword.GIVEN, r'annotator "Iker" completed .* of card "KUY04_R1"', self._first),
                (Keyword.GIVEN, r"the batch size Alma used last is (\d+)", self._last_size),
                (Keyword.GIVEN, r'annotator "Iker" also completed .*', self._second),
                (Keyword.GIVEN, r"120 count fields of card .* are Final .*", self._finals),
                (Keyword.GIVEN, r"8 of those fields keep .*", self._others),
                (Keyword.GIVEN, r'coordinator "Bruna" locked .* at 10:00.*', self._bruna_locks),
                (Keyword.WHEN, r"Alma discards the 300 count answers .*", self._discard_first),
                (Keyword.WHEN, r"Alma uses the shortcut of the reminder", self._shortcut),
                (Keyword.WHEN, r"Alma accepts the partition", self._accept),
                (Keyword.WHEN, r"Alma discards the count answers of Iker .*", self._discard_second),
                (Keyword.WHEN, r"Alma uses the shortcut .* about card .*", self._shortcut_locked),
                (Keyword.THEN, r"120 count fields .* stop being Final, on .*", self._reopened),
                (Keyword.THEN, r"the species answers of Iker still count", self._species_count),
                (Keyword.THEN, r"no species field changes", self._species_unchanged),
                (Keyword.THEN, r"PACHA reminds Alma and the other .*", self._reminds_both),
                (Keyword.THEN, r"the reminder says that the 120 fields .*", self._says_why),
                (Keyword.THEN, r"the scope is the deployment .*", self._narrowed),
                (Keyword.THEN, r"PACHA checks the locks, finds none, .*", self._locked_for_her),
                (Keyword.THEN, r"PACHA proposes two batches that ask only .*", self._two_counts),
                (Keyword.THEN, r"PACHA creates the two batches", self._two_created),
                (Keyword.THEN, r"the 120 count fields .* stop being Final", self._all_reopened),
                (Keyword.THEN, r"the 8 count fields .* wait in the review queue .*", self._queued),
                (Keyword.THEN, r"PACHA reminds the coordinators that 112 .*", self._reminds_112),
                (Keyword.THEN, r"PACHA tells Alma that the deployment .*", self._told_of_bruna),
                (Keyword.THEN, r"PACHA locks nothing for Alma and creates no batch", self._nothing),
            )
        ]

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of V11, if it is one of them.

        Args:
            keyword: Whether the step arranges, acts or reads.
            step: The step.

        Returns:
            True when this class performed it, False for a step of the background.
        """
        return run_step(self._steps, keyword, step)

    # --- Given

    def _field(self, name: str) -> ObservationFieldId:
        ((identifier,),) = self._s.world.rows(
            "SELECT id FROM observation_field WHERE json_extract(name, '$.original') = ?", name
        )
        return ObservationFieldId(uuid.UUID(str(identifier)))

    def _complete_batch(self, card: str, count: int) -> None:
        world = self._s.world
        sequences = self._s.card(card, "KUY04", count, per_day=20)
        self._sequences[card] = sequences
        asked = frozenset({self._field("Especie"), self._field("Cuántos")})
        batch: BatchId = hold(world, self._s.alma, tuple(sequences), asked, name=card)
        world.media.sizes[batch] = 1_000
        world.service.take_batch(self._iker, batch)
        (taken,) = world.outbox.appended[-1]
        land_written(self._s.world)
        self._assignments[card] = AssignmentId(taken.identifier)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Complete' WHERE id = ?", (str(taken.identifier),)
            )
            connection.execute("UPDATE batch SET state = 'Complete' WHERE id = ?", (str(batch),))

    def _first(self, found: re.Match[str]) -> None:
        del found
        world = self._s.world
        world.arrive(founding_record(world.clock))
        world.people.give(self._iker, Role.ANNOTATOR)
        self._complete_batch(_R1, 300)
        place = _DEPLOYMENTS[_R1]
        add_card(world, card="KUY04_R2", station_code="KUY04", deployment_code=place, count=60)
        self._answer_as_iker(_R1)
        sequences = self._sequences[_R1]
        self._answer_as_others(sequences[:120], _TOO_FEW)
        self._answer_as_others(sequences[120:], _AGREE)

    def _last_size(self, found: re.Match[str]) -> None:
        # She cut another station's sequences with that size since.
        world = self._s.world
        size = int(found[1])
        sequences = self._s.card("KUY09_R1", "KUY09", size, per_day=20)
        scope = self._s.deployment_scope("KUY09A")
        world.cover(scope, *sequences)
        lock = self._s.new_lock()
        world.service.lock_partition(self._s.alma, lock, scope)
        request = request_of(scope, self._s.species(), size=size)
        proposal = world.service.get_partition_proposal(self._s.alma, lock, request)
        world.service.accept_partition(self._s.alma, lock, list(proposal.batches), size)
        land_written(self._s.world)

    def _second(self, found: re.Match[str]) -> None:
        del found
        self._complete_batch(_R3, 120)

    def _finals(self, found: re.Match[str]) -> None:
        del found
        self._answer_as_iker(_R3)

    def _others(self, found: re.Match[str]) -> None:
        del found
        sequences = self._sequences[_R3]
        self._answer_as_others(sequences[:8], _DISAGREE)
        self._answer_as_others(sequences[8:], _TOO_FEW)

    def _answer_as_iker(self, card: str) -> None:
        # A Final species and a Final count row for each sequence, with his answer to each.
        world = self._s.world
        species, count = self._field("Especie"), self._field("Cuántos")
        for sequence in self._sequences[card]:
            for observation_field, number in ((species, None), (count, 1)):
                row = insert_row(world, sequence, observation_field, None, state="Final", needed=0)
                self._seed_answer(sequence, str(row), self._iker, number, self._assignments[card])

    def _answer_as_others(self, sequences: list[SequenceId], counts: tuple[int, ...]) -> None:
        people = [PersonId(named("person", f"other {n}")) for n in range(len(counts))]
        for person in people:
            self._s.world.people.give(person, Role.ANNOTATOR)
        for sequence in sequences:
            ((row,),) = self._s.world.rows(
                "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
                str(sequence),
                str(self._field("Cuántos")),
            )
            for person, number in zip(people, counts, strict=True):
                self._seed_answer(sequence, str(row), person, number, None)

    def _seed_answer(
        self,
        sequence: SequenceId,
        row: str,
        person: PersonId,
        number: int | None,
        assignment: AssignmentId | None,
    ) -> None:
        answer = str(uuid.uuid4())
        with self._s.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', ?, ?, ?, ?, ?, NULL)",
                (answer, SEEDED_ARRIVAL, SEEDED_ARRIVAL, number, str(sequence), row),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
                " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
                " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
                " assignment, accepted_from) VALUES (?, 'value', 0, NULL, NULL, 0, 'annotator',"
                " NULL, NULL, 1, 0, NULL, 0, 0, 0, 'Current', ?, '[]', ?, '[]')",
                (answer, str(person), None if assignment is None else str(assignment)),
            )

    def _bruna_locks(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.advance_to_ten()
        s.scope = s.deployment_scope(_DEPLOYMENTS[_R3])
        s.world.service.lock_partition(s.bruna, s.new_lock(), s.scope)
        self._batches_before = s.world.rows("SELECT count(*) FROM batch")

    # --- When

    def _discard(self, card: str) -> None:
        self._s.world.service.discard_assignment_answers(
            self._s.alma,
            self._assignments[card],
            "Iker counted from the wrong photos",
            {self._field("Cuántos")},
        )
        land_written(self._s.world)

    def _discard_first(self, found: re.Match[str]) -> None:
        del found
        self._discard(_R1)

    def _discard_second(self, found: re.Match[str]) -> None:
        del found
        self._discard(_R3)

    def _shortcut(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        service = s.world.service
        reminder = service.get_reopened_fields_reminder(s.alma)
        assert reminder is not None
        (card,) = [name for name in _DEPLOYMENTS if CardId(named("card", name)) in reminder.cards]
        s.scope = s.deployment_scope(_DEPLOYMENTS[card])
        s.size = service.get_last_batch_size(s.alma, BatchKind.ANNOTATION)
        s.fields = reminder.fields
        assert service.list_scope_locks(s.alma, s.scope) == []
        s.lock = s.new_lock()
        service.lock_partition(s.alma, s.lock, s.scope)
        request = request_of(s.scope, s.fields, size=s.size)
        s.proposal = service.get_partition_proposal(
            s.alma, s.lock, request.model_copy(update={"narrowed_to": reminder.sequences})
        )

    def _accept(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.world.service.accept_partition(s.alma, s.lock, list(s.proposal.batches), s.size)
        land_written(self._s.world)

    def _shortcut_locked(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        (conflict,) = s.world.service.list_scope_locks(s.alma, s.scope)
        assert conflict.holder == s.bruna
        with pytest.raises(LevelLockedByAnotherCoordinator):
            s.world.service.lock_partition(s.alma, s.new_lock(), s.scope)

    # --- Then

    def _count_states(self, card: str) -> dict[SequenceId, str]:
        rows = self._s.world.rows(
            "SELECT sequence, state FROM field_of_a_sequence WHERE field = ?",
            str(self._field("Cuántos")),
        )
        states = {SequenceId(uuid.UUID(str(s))): str(state) for s, state in rows}
        return {sequence: states[sequence] for sequence in self._sequences[card]}

    def _not_final(self, card: str) -> set[SequenceId]:
        return {s for s, state in self._count_states(card).items() if state != "Final"}

    def _reopened(self, found: re.Match[str]) -> None:
        del found
        assert self._not_final(_R1) == set(self._sequences[_R1][:120])
        assert not self._s.world.rows("SELECT 1 FROM batch WHERE state = 'Open'")

    def _species_count(self, found: re.Match[str]) -> None:
        del found
        ((counted,),) = self._s.world.rows(
            "SELECT count(*) FROM answer a JOIN observation o ON o.id = a.id WHERE a.counted = 1"
            " AND a.classified_by = ? AND o.number_value IS NULL",
            str(self._iker),
        )
        assert counted == 300

    def _species_unchanged(self, found: re.Match[str]) -> None:
        del found
        rows = self._s.world.rows(
            "SELECT state, count(*) FROM field_of_a_sequence WHERE field = ? GROUP BY state",
            str(self._field("Especie")),
        )
        assert rows == [("Final", 300)]

    def _reminds_both(self, found: re.Match[str]) -> None:
        del found
        for coordinator in (self._s.alma, self._s.bruna):
            reminder = self._s.world.service.get_reopened_fields_reminder(coordinator)
            assert reminder is not None
            assert reminder.fields_waiting == 120

    def _says_why(self, found: re.Match[str]) -> None:
        del found
        reminder = self._s.world.service.get_reopened_fields_reminder(self._s.alma)
        assert reminder is not None
        assert reminder.fields_waiting == 120
        assert reminder.cards == {CardId(named("card", _R1))}
        assert reminder.cause is ReopenCause.ANSWERS_DISCARDED

    def _narrowed(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        assert s.scope.deployments == {deployment(_DEPLOYMENTS[_R1])}
        assert s.fields == {self._field("Cuántos")}
        held = {sequence for batch in s.proposal.batches for sequence in batch.sequences}
        assert held == set(self._sequences[_R1][:120])

    def _locked_for_her(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        (conflict,) = s.world.service.list_scope_locks(s.bruna, s.scope)
        assert conflict.holder == s.alma

    def _two_counts(self, found: re.Match[str]) -> None:
        del found
        batches = self._s.proposal.batches
        assert [len(batch.sequences) for batch in batches] == [60, 60]
        # The count depends on the species, so PACHA marks the species with it (D-692).
        species = self._field("Especie")
        assert all(batch.fields - {species} == {self._field("Cuántos")} for batch in batches)

    def _two_created(self, found: re.Match[str]) -> None:
        del found
        rows = self._s.world.rows(
            "SELECT m.batch, m.sequence FROM batch_membership m JOIN batch b ON b.id = m.batch"
            " WHERE b.state = 'Open'"
        )
        reopened = {str(sequence) for sequence in self._sequences[_R1][:120]}
        assert len({batch for batch, sequence in rows if sequence in reopened}) == 2

    def _all_reopened(self, found: re.Match[str]) -> None:
        del found
        assert self._not_final(_R3) == set(self._sequences[_R3])

    def _queued(self, found: re.Match[str]) -> None:
        del found
        rows = self._s.world.rows(
            "SELECT f.sequence FROM review_queue_entry q JOIN field_of_a_sequence f"
            " ON f.id = q.field_of_a_sequence WHERE q.waiting = 1"
        )
        assert sorted(str(s) for (s,) in rows) == sorted(str(s) for s in self._sequences[_R3][:8])

    def _reminds_112(self, found: re.Match[str]) -> None:
        del found
        reminder = self._s.world.service.get_reopened_fields_reminder(self._s.alma)
        assert reminder is not None
        assert reminder.fields_waiting == 112
        assert reminder.cards == {CardId(named("card", _R3))}
        assert reminder.cause is ReopenCause.ANSWERS_DISCARDED

    def _told_of_bruna(self, found: re.Match[str]) -> None:
        del found
        self._s.conflict_is_bruna_since_ten()

    def _nothing(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        holders = s.world.rows(
            "SELECT holder FROM partition_lock WHERE id NOT IN (SELECT removed FROM removal_record)"
        )
        assert holders == [(str(s.bruna),)]
        assert s.world.rows("SELECT count(*) FROM batch") == self._batches_before
