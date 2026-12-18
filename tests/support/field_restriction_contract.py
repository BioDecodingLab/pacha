"""The contract bindings of the three acts on a restricted field, and the scenes they share.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded and its coordinator signs every act that only a coordinator may. The field
that a clause restricts holds invented values, and the answers that a clause blanks are real
answers of an annotator who took a batch (D-1082, UC-43 V5, V7, E8).
"""

import uuid
from dataclasses import dataclass
from typing import Final

from pacha.annotation.field_reads import FieldReads
from pacha.annotation.service import Annotation
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, ObservationId
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_binding import FieldBinding
from tests.support.field_delete_contract import annotate, use_field
from tests.support.fields import COORDINATOR, FieldScene, draft, value_row

_FIELD: Final = "Madriguera"
_VALUES: Final = ("Cerca del río", "Lejos del río")
_DEPENDENT: Final = "Con cría en la madriguera"
_AGREEING: Final = 2
_ADMITTED: Final = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


def create_burrow(scene: FieldScene) -> ObservationFieldId:
    """Create the field that the clauses restrict, a list of two values.

    Args:
        scene: The founded organisation.

    Returns:
        The field.
    """
    return scene.create(
        draft(_FIELD, values=tuple(value_row(each) for each in _VALUES)), member=COORDINATOR
    )


def create_dependent(scene: FieldScene, field: ObservationFieldId) -> ObservationFieldId:
    """Create a field that depends on the given one and has no restriction.

    Args:
        scene: The founded organisation.
        field: The field it depends on.

    Returns:
        The dependent field.
    """
    return scene.create(draft(_DEPENDENT, depends_on=frozenset({field})), member=COORDINATOR)


def restrict(
    service: Annotation,
    field: ObservationFieldId,
    readers: FieldReaders = FieldReaders.COORDINATORS_ONLY,
    *,
    blank: bool = False,
) -> None:
    """Restrict a field as the coordinator would, confirming the warning when she blanks.

    Args:
        service: The service of the founded organisation.
        field: The field.
        readers: Who may read and answer it afterwards.
        blank: Whether she blanks the earlier answers.
    """
    service.restrict_observation_field(
        COORDINATOR, field, readers, _AGREEING, blank_answers=blank, warning_confirmed=blank
    )


def answer_the_field(scene: FieldScene, field: ObservationFieldId) -> ObservationId:
    """Give the field a real answer, which an annotator wrote and the cloud store delivered.

    Args:
        scene: The founded organisation.
        field: The field that the batch asks.

    Returns:
        The answer's identifier.
    """
    batch = annotate(scene, field)
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    answer = batch.answer(scene, found.values[0].id, at=scene.world.clock.now())
    scene.world.arrive(answer)
    return ObservationId(uuid.UUID(str(answer.identifier)))


@dataclass
class RestrictedBinding(FieldBinding):
    """What the three bindings share: the field's rows and the preconditions on the person."""

    def readers_of(self, call: Call) -> FieldReaders:
        """Read the readers that the field shows now."""
        found = FieldReads(self.scene.world.own.connection).find(self.field_of(call))
        assert found is not None
        return found.readers

    def meets_the_screen(self, precondition: Clause, call: Call) -> bool:
        """Read the preconditions on the person and the field that the three acts share.

        Args:
            precondition: The clause.
            call: The arranged call.

        Returns:
            Whether the clause holds; the clauses about the new readers belong to each binding.
        """
        world = self.scene.world
        match precondition.identifier:
            case "P1":
                return Role.COORDINATOR in world.people.get_person(COORDINATOR).roles_in_force
            case "P2":
                return FieldReads(world.own.connection).find(self.field_of(call)) is not None
            case _:
                return True


@dataclass
class RestrictObservationFieldBinding(RestrictedBinding):
    """The contract binding of restrict_observation_field."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the field that the clause restricts, with every precondition holding.

        X1 gives the field an answer, X2 a dependent field that stays open, and Q3 real answers
        that she blanks after she confirms the warning.
        """
        scene = self.scene
        field = create_burrow(scene)
        blank = clause.identifier == "Q3"
        if clause.identifier == "X1":
            found = FieldReads(scene.world.own.connection).find(field)
            assert found is not None
            use_field(scene, field, found.values[0].id)
        if clause.identifier == "X2":
            create_dependent(scene, field)
        if blank:
            answer_the_field(scene, field)
        return Call(
            scene.world.service,
            {
                "coordinator": COORDINATOR,
                "field": field,
                "readers": FieldReaders.COORDINATORS_ONLY,
                "agreeing_answers": _AGREEING,
                "blank_answers": blank,
                "warning_confirmed": blank,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5 of the arranged call before it is made."""
        found = FieldReads(self.scene.world.own.connection).find(self.field_of(call))
        match precondition.identifier:
            case "P3":
                return (
                    found is not None
                    and not found.fixed
                    and found.readers is FieldReaders.EVERY_MEMBER
                )
            case "P4":
                return call.arguments["readers"] is not FieldReaders.EVERY_MEMBER
            case "P5":
                agreeing = call.arguments["agreeing_answers"]
                assert isinstance(agreeing, int)
                return 1 <= agreeing <= 10
            case _:
                return self.meets_the_screen(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q3 from the rows, once the acts arrived."""
        assert result is None
        self.land()
        world = self.scene.world
        field = str(self.field_of(call))
        checks = {
            "Q1": lambda: self.readers_of(call) is FieldReaders.COORDINATORS_ONLY,
            "Q2": lambda: (
                [
                    tuple(row)
                    for row in world.rows(
                        "SELECT consensus_rule, agreeing_answers FROM field_consensus_setting"
                        " WHERE observation_field = ?",
                        field,
                    )
                ]
                == [(str(self.scene.rule_in_force()), _AGREEING)]
            ),
            "Q3": lambda: _blanked(self.scene, field) == [1],
        }
        return checks[clause.identifier]()


@dataclass
class ChangeFieldReadersBinding(RestrictedBinding):
    """The contract binding of change_field_readers."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange a field that the coordinator restricted to herself, to open to the experts."""
        del clause
        scene = self.scene
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        return Call(
            scene.world.service,
            {"coordinator": COORDINATOR, "field": field, "readers": _ADMITTED},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 of the arranged call before it is made."""
        if precondition.identifier == "P3":
            return (
                self.readers_of(call) is not FieldReaders.EVERY_MEMBER
                and call.arguments["readers"] is not FieldReaders.EVERY_MEMBER
            )
        return self.meets_the_screen(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 from the rows, once the acts arrived."""
        assert result is None
        assert clause.identifier == "Q1"
        self.land()
        return self.readers_of(call) is _ADMITTED


@dataclass
class LiftFieldRestrictionBinding(RestrictedBinding):
    """The contract binding of lift_field_restriction."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange a field that the coordinator restricted, to lift."""
        del clause
        scene = self.scene
        field = create_burrow(scene)
        restrict(scene.world.service, field, _ADMITTED)
        return Call(scene.world.service, {"coordinator": COORDINATOR, "field": field})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 of the arranged call before it is made."""
        if precondition.identifier == "P3":
            return self.readers_of(call) is not FieldReaders.EVERY_MEMBER
        return self.meets_the_screen(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 from the rows, once the acts arrived."""
        assert result is None
        assert clause.identifier == "Q1"
        self.land()
        return self.readers_of(call) is FieldReaders.EVERY_MEMBER


def _blanked(scene: FieldScene, field: str) -> list[int]:
    rows = scene.world.rows(
        "SELECT DISTINCT a.blanked FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        field,
    )
    return sorted(int(str(row[0])) for row in rows)


def values_of(scene: FieldScene, field: ObservationFieldId) -> list[FieldValueId]:
    """Read the identifiers of a field's values, in the order of its list.

    Args:
        scene: The founded organisation.
        field: The field.

    Returns:
        The values.
    """
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return [each.id for each in found.values]
