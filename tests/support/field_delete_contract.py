"""The contract bindings of delete_observation_field and delete_field_value, and their scenes.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded, so it holds PACHA's six default fields and their values. The field and
the values that the clauses delete are created in the world, with invented names (D-1082). The
helpers below also arrange what the tests of the deletion's arrival need: the rows of an answer
that uses a field or a value, and an answer that arrives as a record (UC-43 E3, E3.1, E11).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import Answer, ObservationField
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.enumerations import AnswerKind, FieldReaders, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.fields import EXPERT, FieldScene, draft, value_row
from tests.support.take import Scene

_ROLES: Final = frozenset({Role.EXPERT, Role.COORDINATOR})
_CREATED: Final = "Largo de la cola"
_VALUES: Final = ("Corta", "Larga")
_DEPENDENT: Final = "Lleva cría"
_OBSERVATION: Final = (
    "INSERT INTO observation (id, classification_method, classification_timestamp, arrived_at,"
    " number_value, sequence, field_of_a_sequence, named_individual)"
    " VALUES (?, 'human', ?, NULL, NULL, ?, ?, NULL)"
)


def create_tail_length(scene: FieldScene) -> ObservationFieldId:
    """Create the field that the deletions delete, a list of two values.

    Args:
        scene: The founded organisation.

    Returns:
        The field.
    """
    return scene.create(
        draft(_CREATED, english="Tail length", values=tuple(value_row(each) for each in _VALUES))
    )


def value_ids(scene: FieldScene, field: ObservationFieldId) -> list[FieldValueId]:
    """Read the identifiers of a field's values, in the order of its list.

    Args:
        scene: The founded organisation.
        field: The field.

    Returns:
        The values, retired ones included.
    """
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return [each.id for each in found.values]


def use_field(
    scene: FieldScene,
    field: ObservationFieldId,
    value: FieldValueId | None = None,
    *,
    by_model: bool = False,
) -> None:
    """Give the field an answer, as the rows of an answer that waits on this computer show it.

    The rows are an observation of a sequence's field, and a chosen value when one is given.

    Args:
        scene: The founded organisation.
        field: The field that the answer was given to.
        value: The value that it chose, or None for an answer that chose none.
        by_model: Whether the observation is a model's proposal, which is no answer.
    """
    sequence = SequenceId(uuid.uuid4())
    observation = uuid.uuid4()
    scene.world.give_field_of_a_sequence(sequence, field)
    row = scene.world.rows("SELECT id FROM field_of_a_sequence WHERE field = ?", str(field))[0]
    with scene.world.own.transaction() as connection:
        connection.execute(
            _OBSERVATION,
            (str(observation), "2030-01-07T09:30:00+00:00", str(sequence), str(row[0])),
        )
        if value is not None:
            connection.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (str(observation), str(value)),
            )
        if by_model:
            connection.execute(
                "INSERT INTO proposal (id, classification_probability, model_category,"
                " proposed_by, inference_run) VALUES (?, 0.9, 'invented', ?, ?)",
                (str(observation), str(uuid.uuid4()), str(uuid.uuid4())),
            )


@dataclass(frozen=True)
class AnnotatedBatch:
    """An open batch that asks a field, taken by an annotator who may answer it.

    Attributes:
        batch: The batch.
        annotator: The person who took the batch.
        assignment: Her assignment.
        sequence: The batch's one sequence.
        field: The field it asks.
        records: The records that cut and took the batch, which a test lands in order.
    """

    batch: BatchId
    annotator: PersonId
    assignment: AssignmentId
    sequence: SequenceId
    field: ObservationFieldId
    records: list[Record]

    def answer(self, scene: FieldScene, value: FieldValueId, *, at: dt.datetime) -> Record:
        """Make the record of her answer that chooses a value, without landing it.

        Args:
            scene: The computer where she answers.
            value: The value she chooses.
            at: The trusted time of her answer.

        Returns:
            The record, without a verdict.
        """
        row = scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND sequence = ?",
            str(self.field),
            str(self.sequence),
        )
        answer = Answer(
            id=ObservationId(new_record_id(at)),
            sequence=self.sequence,
            field_of_a_sequence=FieldOfASequenceId(uuid.UUID(str(row[0][0]))),
            field=self.field,
            track=None,
            classified_by=self.annotator,
            assignment=self.assignment,
            classification_timestamp=at,
            answer_kind=AnswerKind.VALUE,
            values=frozenset({value}),
            number_value=None,
            comment=None,
            time_taken=dt.timedelta(seconds=3),
            accepted_from=frozenset(),
            holds_people=False,
        )
        return Record(
            identifier=RecordId(answer.id),
            type=Answer.record_type,
            version=1,
            author=self.annotator,
            key=scene.world.key,
            time=at,
            superseded_record=None,
            body=answer.body(),
        )


def annotate(scene: FieldScene, field: ObservationFieldId) -> AnnotatedBatch:
    """Cut an open batch that asks a field, let an annotator take it and land both records.

    Args:
        scene: The founded organisation, whose people view knows the annotator it makes.
        field: The field that the batch asks.

    Returns:
        The batch, ready for its annotator's answer.
    """
    batches = Scene(scene.world)
    annotator = batches.person("annotator", Role.ANNOTATOR)
    offer = batches.annotation_batch(sequences=1, founded=(field,))
    scene.world.media.sizes[offer.batch] = 1_000
    scene.world.service.take_batch(annotator, offer.batch)
    written = batches.written()
    scene.world.arrive(*written)
    sequence = offer.sequences[0]
    scene.world.give_field_of_a_sequence(sequence, field)
    return AnnotatedBatch(
        offer.batch, annotator, AssignmentId(written[-1].identifier), sequence, field, written
    )


@dataclass
class DeleteBinding:
    """What the two bindings share: a founded organisation, and a digest to compare.

    Attributes:
        scene: A founded organisation with its expert and its coordinator.
    """

    scene: FieldScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation in a folder of the test's own."""
        with FieldScene.open(folder) as scene:
            yield cls(scene)

    def snapshot(self) -> bytes:
        """Digest the module's file with the count of the acts that the outbox took."""
        world = self.scene.world
        return f"{database_digest(world.own.connection)}/{len(world.outbox.appended)}".encode()

    def found(self, call: Call) -> ObservationField | None:
        """Read the field that the call names, in the version in force."""
        return FieldReads(self.scene.world.own.connection).find(_field_of(call))

    def meets_the_screen(
        self, precondition: Clause, call: Call, *, fixed: str, hidden: str
    ) -> bool:
        """Read the preconditions that every deletion shares before the call is made.

        Args:
            precondition: The clause.
            call: The arranged call.
            fixed: The identifier of the clause «not a fixed field».
            hidden: The identifier of the clause «not hidden from her».

        Returns:
            Whether the clause holds; the clause about models in use holds, since none runs here.
        """
        field = self.found(call)
        assert field is not None
        match precondition.identifier:
            case "P1":
                member = self.scene.world.people.get_person(EXPERT)
                return not _ROLES.isdisjoint(member.roles_in_force)
            case clause if clause == fixed:
                return not field.fixed
            case clause if clause == hidden:
                return field.readers is FieldReaders.EVERY_MEMBER
            case _:
                return True


@dataclass
class DeleteObservationFieldBinding(DeleteBinding):
    """The contract binding of delete_observation_field."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the field that the clause deletes, with every precondition holding."""
        scene = self.scene
        field = create_tail_length(scene)
        if clause.identifier == "X1":
            use_field(scene, field, value_ids(scene, field)[0])
        if clause.identifier == "X2":
            scene.create(draft(_DEPENDENT, depends_on=frozenset({field})))
        return Call(scene.world.service, {"member": EXPERT, "field": field})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5 of the arranged call before it is made."""
        match precondition.identifier:
            case "P2":
                return self.found(call) is not None
            case _:
                return self.meets_the_screen(precondition, call, fixed="P3", hidden="P4")

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2 from the rows, once the acts of the field and its deletion arrived."""
        assert result is None
        field = str(_field_of(call))
        world = self.scene.world
        world.arrive(*self.scene.acts_from())
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: not world.rows("SELECT 1 FROM observation_field WHERE id = ?", field),
            "Q2": lambda: not world.rows("SELECT 1 FROM field_value WHERE field = ?", field),
        }
        return checks[clause.identifier]()


@dataclass
class DeleteFieldValueBinding(DeleteBinding):
    """The contract binding of delete_field_value."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the field and the value that the clause deletes."""
        scene = self.scene
        field = create_tail_length(scene)
        value = value_ids(scene, field)[0]
        if clause.identifier == "X1":
            use_field(scene, field, value)
        return Call(scene.world.service, {"member": EXPERT, "field": field, "value": value})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P6 of the arranged call before it is made."""
        match precondition.identifier:
            case "P2":
                return self.found(call) is not None
            case "P3":
                field = self.found(call)
                assert field is not None
                return _value_of(call) in {each.id for each in field.values}
            case _:
                return self.meets_the_screen(precondition, call, fixed="P4", hidden="P5")

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 from the rows, once the acts arrived: the value is gone and its sibling stays."""
        assert result is None
        assert clause.identifier == "Q1"
        world = self.scene.world
        world.arrive(*self.scene.acts_from())
        left = world.rows("SELECT id FROM field_value WHERE field = ?", str(_field_of(call)))
        return {str(each[0]) for each in left}.isdisjoint({str(_value_of(call))}) and len(left) == (
            len(_VALUES) - 1
        )


def _field_of(call: Call) -> ObservationFieldId:
    found = call.arguments["field"]
    assert isinstance(found, uuid.UUID)  # A NewType is no class, so the check reads the base type.
    return ObservationFieldId(found)


def _value_of(call: Call) -> FieldValueId:
    found = call.arguments["value"]
    assert isinstance(found, uuid.UUID)
    return FieldValueId(found)
