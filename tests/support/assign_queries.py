"""The shared contract world of the fifteen queries that a coordinator reads to assign batches.

The world founds an organisation, so its first consensus rule is in force, and holds the following
(UC-07, UC-52 V8):

- an annotation batch of three sequences that Wanda, Iker and Greta hold, with the answers that
  the names of the people give, taken through the commands of UC-01 and seeded as the answers
  of task A6 will write them;
- a fresh annotation batch that only Iker holds and nobody answered;
- a review batch of two doubtful fields, one of them Final and waiting on the coordinators' list.

The queries read the module's own rows, so each clause is read from those rows and from the figures
of this scene (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self
from uuid import UUID

from pacha.annotation import errors
from pacha.annotation.domain import ROOM_FLOOR_BYTES
from pacha.shared_kernel.dtos import (
    AnswerSummary,
    BatchNaming,
    BatchNeed,
    BatchToDistribute,
    FinalityWarning,
    LastAnswer,
    NamedPerson,
    OpenFieldsNotice,
    RoomWarning,
    SilentAssignment,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchKind,
    DiscardSuggestion,
    ExclusionReason,
    PersonStatus,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import KEY, PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.offer_scene import MEDIA_BYTES, OfferScene
from tests.support.take import Offer, Scene

DAY: Final = dt.timedelta(days=1)
"""One day, in which the scene counts how long ago an assignment was issued or answered."""


def give_value(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A value has these parts.
    world: PartitionWorld,
    observation_field: ObservationFieldId,
    value: FieldValueId,
    name: str,
    position: int,
    *,
    term: str | None = None,
) -> None:
    """Add one value to a list field, as the founding or a coordinator's change writes it.

    Args:
        world: The wired module.
        observation_field: The field the value belongs to.
        value: The value's identifier.
        name: The value's name, in the original wording only.
        position: Where the value stands in the field's list.
        term: The Camtrap DP term of the value, such as «blank» for «Vacía» (D-083), or None.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
            " added_at, retired, field, position) VALUES (?, ?, NULL, 0, ?, ?, 0, ?, ?)",
            (
                str(value),
                to_column(wording_of(name)),
                term,
                world.clock.now().isoformat(),
                str(observation_field),
                position,
            ),
        )


def seed_vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A vote has these parts.
    scene: Scene,
    person: PersonId,
    sequence: SequenceId,
    observation_field: ObservationFieldId,
    value: FieldValueId | None,
    *,
    assignment: AssignmentId | None,
    role: Role = Role.ANNOTATOR,
) -> str:
    """Seed a person's answer that names one value, as the answers of task A6 write them.

    Args:
        scene: The wired module with its people.
        person: Who answered.
        sequence: The sequence.
        observation_field: The field.
        value: The value she gave; None for an answer that names none, such as a blank.
        assignment: The assignment she answers through, or None.
        role: The role her answer carries.

    Returns:
        The answer's identifier.
    """
    answer = scene.seed_answer(person, sequence, observation_field, assignment=assignment)
    with scene.world.own.transaction() as connection:
        if value is not None:
            connection.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (answer, str(value)),
            )
        connection.execute("UPDATE answer SET author_role = ? WHERE id = ?", (role.value, answer))
    return answer


@dataclass
class AssignScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The coordinator's world, with the people and batches that the queries read.

    Attributes:
        scene: The wired module with the people it made.
        offers: The scene that lands takes and describes sequences.
        coordinator: The coordinator who asks.
        wanda: An annotator who answered two of the three sequences.
        iker: An annotator who answered every sequence and holds the fresh batch too.
        greta: An annotator who answered every sequence.
        petra: An expert.
        answered: The batch whose three sequences the three annotators answered.
        fresh: A batch that nobody answered, which Iker holds.
        review: The review batch of two doubtful fields.
        assignments: The assignment of each annotator on the answered batch, by name.
        values: The two values of the answered batch's field, a tapir and a deer.
    """

    scene: Scene
    offers: OfferScene
    coordinator: PersonId
    wanda: PersonId
    iker: PersonId
    greta: PersonId
    petra: PersonId
    answered: Offer
    fresh: Offer
    review: Offer
    assignments: dict[str, AssignmentId] = field(default_factory=dict)
    values: tuple[FieldValueId, FieldValueId] = field(
        default_factory=lambda: (FieldValueId(uuid.uuid4()), FieldValueId(uuid.uuid4()))
    )
    fresh_assignment: AssignmentId = field(default_factory=lambda: AssignmentId(uuid.uuid4()))

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the world in a folder and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.

        Yields:
            The scene.
        """
        with PartitionWorld.open(folder) as world:
            world.arrive(founding_record(world.clock))
            yield cls._build(world)

    @classmethod
    def _build(cls, world: PartitionWorld) -> Self:
        scene = Scene(world)
        offers = OfferScene(scene)
        people = {
            name: scene.person(name, role)
            for name, role in (
                ("coordinator", Role.COORDINATOR),
                ("wanda", Role.ANNOTATOR),
                ("iker", Role.ANNOTATOR),
                ("greta", Role.ANNOTATOR),
                ("petra", Role.EXPERT),
                ("zoe", Role.ANNOTATOR),
            )
        }
        nora = scene.person("nora", Role.ANNOTATOR)
        world.people.give(nora, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
        made = cls(
            scene,
            offers,
            people["coordinator"],
            people["wanda"],
            people["iker"],
            people["greta"],
            people["petra"],
            answered=offers.batch(sequences=3),
            fresh=offers.batch(sequences=3),
            review=offers.review(doubts=2),
        )
        made._give_values()
        made._take_and_answer()
        return made

    def _take_and_answer(self) -> None:
        for name in ("wanda", "iker", "greta"):
            taken = self.offers.take(self.scene.people[name], self.answered)
            self.assignments[name] = AssignmentId(taken.identifier)
        self.fresh_assignment = AssignmentId(self.offers.take(self.iker, self.fresh).identifier)
        first, second, third = self.answered.sequences
        self.answer(self.wanda, first, 0)
        self.answer(self.wanda, second, 0)
        for person in (self.iker, self.greta):
            self.answer(person, first, 0)
            self.answer(person, second, 1)
            self.answer(person, third, 0)
        # Each person last answered a different number of days ago, and the fresh assignment never.
        for name, issued, answered_ago in (("wanda", 30, 3), ("iker", 30, 1), ("greta", 30, 15)):
            self.age(self.assignments[name], issued_days_ago=issued, answered_days_ago=answered_ago)
        self.age(self.fresh_assignment, issued_days_ago=20)

    def _give_values(self) -> None:
        for position, (value, name) in enumerate(zip(self.values, ("tapir", "deer"), strict=True)):
            give_value(self.world, self.answered.fields[0], value, name, position)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    @property
    def zoe(self) -> PersonId:
        """An annotator who holds nothing yet."""
        return self.scene.people["zoe"]

    def answer(
        self,
        person: PersonId,
        sequence: SequenceId,
        value: int,
        *,
        assignment: AssignmentId | None = None,
        role: Role = Role.ANNOTATOR,
    ) -> str:
        """Seed a person's answer of one of the two values on the answered batch's field.

        Args:
            person: Who answered.
            sequence: The sequence.
            value: 0 for the tapir, 1 for the deer.
            assignment: The assignment she answers through; None finds her own on the batch.
            role: The role her answer carries.

        Returns:
            The answer's identifier.
        """
        held = assignment or next(
            held for name, held in self.assignments.items() if self.scene.people[name] == person
        )
        return seed_vote(
            self.scene,
            person,
            sequence,
            self.answered.fields[0],
            self.values[value],
            assignment=held,
            role=role,
        )

    def age(
        self,
        assignment: AssignmentId,
        *,
        issued_days_ago: int,
        answered_days_ago: int | None = None,
    ) -> None:
        """Move the issue and the last answer of an assignment back in time.

        Args:
            assignment: The assignment.
            issued_days_ago: How many days ago it was issued.
            answered_days_ago: How many days ago its person last answered; None for never.
        """
        now = self.world.clock.now()
        last = None if answered_days_ago is None else to_column(now - answered_days_ago * DAY)
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET issued_at = ?, last_answer_at = ? WHERE id = ?",
                (to_column(now - issued_days_ago * DAY), last, str(assignment)),
            )

    def cover_only(self, assignment: AssignmentId, *sequences: SequenceId) -> None:
        """Make an assignment cover only some sequences, as a coordinator's freeing of one does.

        Args:
            assignment: The assignment.
            *sequences: The sequences that it covers from now on.
        """
        (row,) = self.world.rows(
            "SELECT covered_sequences FROM batch_assignment WHERE id = ?", str(assignment)
        )
        kept = json.loads(str(row[0]))
        kept["sequences"] = [str(sequence) for sequence in sequences]
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
                (json.dumps(kept), str(assignment)),
            )

    def discard_answers_of(self, person: PersonId) -> None:
        """Discard every answer of a person, as a coordinator's discard does (UC-07 V1.2).

        Args:
            person: The person whose answers stop counting.
        """
        for (answer,) in self.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(person)
        ):
            self.scene.seed_discard(str(answer))

    def expert_answers_the_review(self, expert: PersonId) -> AssignmentId:
        """Let an expert take the review batch and answer each of its doubtful fields.

        Args:
            expert: The expert, who holds the expert role.

        Returns:
            Her review assignment.
        """
        held = AssignmentId(self.offers.take(expert, self.review).identifier)
        for sequence in self.review.sequences:
            seed_vote(
                self.scene,
                expert,
                sequence,
                self.review.fields[0],
                None,
                assignment=held,
                role=Role.EXPERT,
            )
        return held

    def row_of(self, sequence: SequenceId) -> str:
        """Give the identifier of the field row of a sequence of the answered batch."""
        found = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(sequence),
            str(self.answered.fields[0]),
        )
        return str(found[0][0])

    def review_rows(self) -> list[str]:
        """Give the identifiers of the review batch's two doubtful fields, in the order of rows."""
        rows = self.world.rows(
            "SELECT f.id FROM held_field h JOIN field_of_a_sequence f"
            " ON f.id = h.field_of_a_sequence WHERE h.review_batch = ? ORDER BY f.id",
            str(self.review.batch),
        )
        return [str(row[0]) for row in rows]

    def make_final(self, row: str, *, waits_on_coordinators: bool) -> None:
        """Make a field Final, as the consensus rule will, and mark whether it waits for an expert.

        Args:
            row: The field's row.
            waits_on_coordinators: Whether it waits on the coordinators' list.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final', answers_still_needed = 0,"
                " needs_another_expert = ? WHERE id = ?",
                (int(waits_on_coordinators), row),
            )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.history.arrivals)}".encode()
        )
        return digest.digest()

    def naming(self, offer: Offer, *people: PersonId) -> BatchNaming:
        """Name people on a batch, without a time limit.

        Args:
            offer: The batch.
            *people: The people named.

        Returns:
            The naming.
        """
        return BatchNaming(
            batch=offer.batch,
            people=frozenset(NamedPerson(person=person, time_limit=None) for person in people),
        )

    def everybody_is_inactive(self) -> None:
        """Make every person of the scene inactive, so nobody may be named (UC-07 E1)."""
        for person, reading in list(self.world.people.readings.items()):
            self.world.people.give(person, *reading.roles_in_force, status=PersonStatus.INACTIVE)


@dataclass
class AssignBinding:
    """The contract binding of one of the fifteen queries.

    Attributes:
        operation: The query under test.
        scene: The world.
    """

    operation: str
    scene: AssignScene

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with AssignScene.open(folder) as scene:
                yield cls(operation, scene)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks its condition and any other clause breaks none.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        if clause.error is errors.NobodyCanTakeBatches:
            scene.everybody_is_inactive()
        if clause.error is errors.ReviewBatchNothingLeft:
            for row in scene.review_rows():
                scene.make_final(row, waits_on_coordinators=False)
        arrange, _ = QUERIES[self.operation]
        return Call(scene.world.service, {"coordinator": scene.coordinator, **arrange(scene)})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        scene = self.scene
        found = precondition.identifier
        if found == "P1":
            return call.arguments["coordinator"] in scene.world.people.readings
        known = {scene.answered.batch, scene.fresh.batch, scene.review.batch}
        asked = {
            batch
            for key, value in call.arguments.items()
            if key in {"batch", "batches"}
            for batch in (value if isinstance(value, set) else {value})
        }
        return found in {"P2", "P3"} and asked <= known

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result follows the contract's definition in this scene.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the call returned.

        Returns:
            True when the result is what the scene's rows give.
        """
        del call
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        _, read = QUERIES[self.operation]
        return read(self.scene, result)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the outbox received."""
        return self.scene.snapshot()


# --- What each query is asked in the scene, and what the scene's rows say it answers.


def _wanda_summary(scene: AssignScene) -> dict[str, object]:
    return {"assignment": scene.assignments["wanda"]}


def _summary_is_read(scene: AssignScene, result: object) -> bool:
    # Wanda answered the first two sequences with the tapir. Iker and Greta answered the tapir,
    # the deer and the tapir, so she matches the others once in two answers, and the others match
    # each other in all four comparisons.
    assert isinstance(result, AnswerSummary)
    (agreement,) = result.fields
    return (
        result.answer_count == 2
        and agreement.field == scene.answered.fields[0]
        and agreement.person_match == 0.5
        and agreement.others_match == 1.0
        and agreement.suggestion is DiscardSuggestion.KEEP
    )


def _last_answer_is_read(scene: AssignScene, result: object) -> bool:
    assert isinstance(result, LastAnswer)
    now = scene.world.clock.now()
    return result.answered_at == now - 3 * DAY and result.within_notice_days


def _silent_is_read(scene: AssignScene, result: object) -> bool:
    # Iker's fresh assignment never had an answer and was issued 20 days ago; Greta answered 15
    # days ago; the days of the notice are 14, so Wanda and Iker's answered batch stay quiet.
    now = scene.world.clock.now()
    assert isinstance(result, list)
    return result == [
        SilentAssignment(
            assignment=scene.fresh_assignment,
            batch=scene.fresh.batch,
            person=scene.iker,
            since=(now - 20 * DAY).date(),
        ),
        SilentAssignment(
            assignment=scene.assignments["greta"],
            batch=scene.answered.batch,
            person=scene.greta,
            since=(now - 15 * DAY).date(),
        ),
    ]


def _wanda_answers(scene: AssignScene) -> dict[str, object]:
    return {"person": scene.wanda, "assignment": None}


def _answers_are_read(scene: AssignScene, result: object) -> bool:
    # Wanda's tapir on the second sequence differs from the deer that the others lead with, so it
    # comes first.
    assert isinstance(result, list)
    first, second, third = scene.answered.sequences
    del third
    rows = {sequence: str(scene.row_of(sequence)) for sequence in scene.answered.sequences}
    return [
        (str(each.sequence_field), each.answer_value, each.leading_answer, each.differs)
        for each in result
    ] == [
        (rows[second], "tapir", "deer", True),
        (rows[first], "tapir", "tapir", False),
    ] and all(each.final_value is None for each in result)


def _both_batches(scene: AssignScene) -> dict[str, object]:
    return {"batches": {scene.answered.batch, scene.fresh.batch}}


def _issued_are_read(scene: AssignScene, result: object) -> bool:
    assert isinstance(result, list)
    return {each.assignment for each in result} == {
        *scene.assignments.values(),
        scene.fresh_assignment,
    } and all(each.state is AssignmentState.ISSUED and each.sequence_count == 3 for each in result)


def _no_arguments(scene: AssignScene) -> dict[str, object]:
    del scene
    return {}


def _to_distribute_is_read(scene: AssignScene, result: object) -> bool:
    assert isinstance(result, list)
    found = {each.batch: each for each in result}
    answered = found[scene.answered.batch]
    now = scene.world.clock.now()
    return (
        set(found) == {scene.answered.batch, scene.fresh.batch, scene.review.batch}
        and answered.holders == {scene.wanda, scene.iker, scene.greta}
        and answered.answers_needed == 3
        and found[scene.fresh.batch].answers_needed == 9
        and found[scene.review.batch].answers_needed == 2
        and [each.person for each in answered.silent_assignments] == [scene.greta]
        and answered.silent_assignments[0].since == (now - 15 * DAY).date()
        and answered.open_fields == frozenset()
        and not answered.was_handed_back
        and answered.held_off is None
    )


def _review_batch(scene: AssignScene) -> dict[str, object]:
    return {"batch": scene.review.batch}


def _one_is_read(scene: AssignScene, result: object) -> bool:
    assert isinstance(result, BatchToDistribute)
    return (
        result.batch == scene.review.batch
        and result.kind is BatchKind.REVIEW
        and (result.sequence_count == 2 and result.answers_needed == 2)
    )


def _everyone_answered(scene: AssignScene) -> dict[str, object]:
    scene.answer(scene.wanda, scene.answered.sequences[2], 0)
    return {}


def _open_fields_are_read(scene: AssignScene, result: object) -> bool:
    assert isinstance(result, list)
    rows = {FieldOfASequenceId(UUID(scene.row_of(each))) for each in scene.answered.sequences}
    return result == [
        OpenFieldsNotice(
            batch=scene.answered.batch,
            open_fields=frozenset(rows),
            people=frozenset({scene.wanda, scene.iker, scene.greta}),
        )
    ]


def _fresh_batch(scene: AssignScene) -> dict[str, object]:
    return {"batches": {scene.fresh.batch}}


def _needs_are_read(scene: AssignScene, result: object) -> bool:
    # Three sequences of an ordinary species need three annotators each, and with Iker holding
    # the batch, the rule allows two more people.
    return result == [BatchNeed(batch=scene.fresh.batch, answers_needed=9, more_people_allowed=2)]


def _field_needs_are_arranged(scene: AssignScene) -> dict[str, object]:
    first, second = scene.review_rows()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET answers_still_needed = 2 WHERE id = ?", (second,)
        )
    del first
    return {"batch": scene.review.batch}


def _field_needs_are_read(scene: AssignScene, result: object) -> bool:
    first, second = scene.review_rows()
    assert isinstance(result, list)
    return {str(each.sequence_field): each.agreeing_answers_needed for each in result} == {
        first: 1,
        second: 2,
    }


def _a_final_field(scene: AssignScene) -> dict[str, object]:
    first, _ = scene.review_rows()
    scene.make_final(first, waits_on_coordinators=True)
    return {"naming": scene.naming(scene.review, scene.petra)}


def _finality_is_read(scene: AssignScene, result: object) -> bool:
    first, _ = scene.review_rows()
    return result == [
        FinalityWarning(
            sequence_field=FieldOfASequenceId(UUID(first)), waits_on_coordinators_list=True
        )
    ]


def _two_batches_ended(scene: AssignScene) -> dict[str, object]:
    now = scene.world.clock.now()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = 'Cancelled', cancel_reason = 'a coordinator cancelled it'"
            " WHERE id = ?",
            (str(scene.fresh.batch),),
        )
        connection.execute(
            "UPDATE batch SET state = 'Deleted', deleted_at = ? WHERE id = ?",
            (to_column(now), str(scene.answered.batch)),
        )
    return {"batches": {scene.answered.batch, scene.fresh.batch, scene.review.batch}}


def _exclusions_are_read(scene: AssignScene, result: object) -> bool:
    now = scene.world.clock.now()
    assert isinstance(result, list)
    return {each.batch: (each.reason, each.since) for each in result} == {
        scene.answered.batch: (ExclusionReason.BATCH_DELETED, now),
        scene.fresh.batch: (ExclusionReason.BATCH_CANCELLED, None),
    }


def _four_people_named(scene: AssignScene) -> dict[str, object]:
    people = scene.scene.people
    return {
        "namings": {
            scene.naming(
                scene.answered, people["wanda"], people["petra"], people["nora"], people["zoe"]
            )
        },
        "replaced_assignment": None,
    }


def _refusals_are_read(scene: AssignScene, result: object) -> bool:
    people = scene.scene.people
    assert isinstance(result, list)
    return {(each.person, each.reason) for each in result} == {
        (people["wanda"], RefusalReason.ALREADY_HOLDS_BATCH),
        (people["petra"], RefusalReason.ROLE_MISSING),
        (people["nora"], RefusalReason.PERSON_INACTIVE),
    }


def _a_full_disk(scene: AssignScene) -> dict[str, object]:
    # This computer is Iker's, and it keeps only 100 bytes above the 2 GB floor.
    scene.world.people.keys[KEY] = scene.iker
    scene.world.store.free = ROOM_FLOOR_BYTES + 100
    return {"namings": {scene.naming(scene.fresh, scene.iker, scene.wanda)}}


def _room_is_read(scene: AssignScene, result: object) -> bool:
    # Wanda works on another computer, whose disk PACHA cannot read, so only Iker is warned.
    return result == [
        RoomWarning(
            person=scene.iker,
            batch=scene.fresh.batch,
            media_size=MEDIA_BYTES,
            free_room=ROOM_FLOOR_BYTES + 100,
            room_above_floor=100,
        )
    ]


def _annotation_batch_only(scene: AssignScene) -> dict[str, object]:
    return {"batches": {scene.answered.batch}}


def _people_are_read(scene: AssignScene, result: object) -> bool:
    people = scene.scene.people
    assert isinstance(result, list)
    return {each.person: each.open_load for each in result} == {
        people["wanda"]: 1,
        people["iker"]: 2,
        people["greta"]: 1,
        people["zoe"]: 0,
    } and all(each.roles == {Role.ANNOTATOR} for each in result)


QUERIES: Final[
    dict[
        str,
        tuple[Callable[[AssignScene], dict[str, object]], Callable[[AssignScene, object], bool]],
    ]
] = {
    "get_answer_summary": (_wanda_summary, _summary_is_read),
    "get_last_answer": (_wanda_summary, _last_answer_is_read),
    "list_silent_assignments": (_no_arguments, _silent_is_read),
    "list_person_answers": (_wanda_answers, _answers_are_read),
    "list_issued_assignments": (_both_batches, _issued_are_read),
    "list_batches_to_distribute": (_no_arguments, _to_distribute_is_read),
    "get_batch_to_distribute": (_review_batch, _one_is_read),
    "list_batches_with_open_fields": (_everyone_answered, _open_fields_are_read),
    "list_batch_needs": (_fresh_batch, _needs_are_read),
    "list_batch_field_needs": (_field_needs_are_arranged, _field_needs_are_read),
    "list_finality_warnings": (_a_final_field, _finality_is_read),
    "list_excluded_batches": (_two_batches_ended, _exclusions_are_read),
    "list_refused_people": (_four_people_named, _refusals_are_read),
    "list_room_warnings": (_a_full_disk, _room_is_read),
    "list_assignable_people": (_annotation_batch_only, _people_are_read),
}
"""For each query, what it is asked in the scene and how its result is read from the scene."""
