"""The shared contract binding of the queries of the observation fields (UC-43).

Each query reads one state: the expert's field «Madriguera» with its two values, and whatever the
clause under test needs beside it. A binding arranges that state through the module's commands and
reads the result back against what the scene did (tests/contracts/operations/contract.py).
"""

import dataclasses
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel.dtos import (
    AnswersToMove,
    FieldAsAsked,
    NameHolder,
    ObservationFieldChange,
    ObservationFieldView,
    RemovalSummary,
    RestrictionImpact,
    ValueAsAsked,
    ValueChangeResult,
    ValueImportResult,
    ValueRow,
    ValueTable,
)
from pacha.shared_kernel.enumerations import FieldReaders, InterfaceLanguage, Role, TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, ModelId, ObservationFieldId, SequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.answers import insert_proposal
from tests.support.field_binding import FieldBinding
from tests.support.field_restriction_contract import (
    answer_the_field,
    create_burrow,
    create_dependent,
    restrict,
)
from tests.support.field_update_contract import arrives_changed, change, text
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row
from tests.support.value_tables import species_row, species_table

BURROW: Final = "Madriguera"
DEPENDENT: Final = "Con cría en la madriguera"
NEAR: Final = "Cerca del río"
FAR: Final = "Lejos del río"
UNDER_LOG: Final = "Bajo un tronco"


@dataclass
class FieldQueryBinding(FieldBinding):
    """The contract binding of one query of the observation fields.

    Attributes:
        operation: The query's name.
        burrow: The field «Madriguera», which every clause reads.
        models: The model in use for the field and a model that was replaced.
    """

    operation: str = ""
    burrow: ObservationFieldId = field(init=False)
    models: tuple[ModelId, ModelId] = field(init=False)

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the opener of one query's binding.

        Args:
            operation: The query's name.

        Returns:
            The function that opens the binding in a folder of the test's own.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with FieldScene.open(folder) as scene:
                binding = cls(scene, operation=operation)
                binding.burrow = create_burrow(scene)
                binding.models = (ModelId(uuid.uuid4()), ModelId(uuid.uuid4()))
                yield binding

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query and the clause need, and give the call.

        Args:
            clause: The clause under test.

        Returns:
            The service and the arguments of the call.
        """
        arranged: Callable[[Clause], dict[str, object]] = getattr(self, f"_call_{self.operation}")
        return Call(self.scene.world.service, arranged(clause))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        arguments = call.arguments
        world = self.scene.world
        if precondition.identifier == "P1":
            actor = arguments.get("member", arguments.get("coordinator"))
            person = COORDINATOR if actor == COORDINATOR else EXPERT
            needed = (
                {Role.COORDINATOR}
                if "coordinator" in arguments
                else {Role.COORDINATOR, Role.EXPERT}
            )
            return actor == person and bool(world.people.get_person(person).roles_in_force & needed)
        if precondition.identifier == "P2" and "field" in arguments:
            named = arguments["field"]
            return named is None or bool(
                world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(named))
            )
        return self._meets_the_rest(precondition, call)

    def _meets_the_rest(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition on a value, a name, a change or a reader."""
        arguments = call.arguments
        read: dict[tuple[str, str], Callable[[], bool]] = {
            ("get_observation_field_by_name", "P2"): lambda: str(arguments["name"]).strip() != "",
            ("get_name_holder", "P3"): lambda: str(arguments["name"]) != "",
            ("count_proposals_naming", "P3"): lambda: arguments["value"] in self._values(),
            ("get_removal_summary", "P3"): lambda: arguments["value"] is not None,
            ("get_field_as_asked", "P3"): lambda: self._retires_its_own(arguments["changes"]),
            # The burrow is open to every member, so every reader may see it.
            ("get_field_as_asked", "P4"): lambda: self._readers() is FieldReaders.EVERY_MEMBER,
            ("get_field_as_asked", "P5"): lambda: (
                self.scene.world.service.count_proposals_naming(EXPERT, self.burrow, None) == 0
            ),
            ("get_answers_to_move", "P3"): lambda: self._readers() is not FieldReaders.EVERY_MEMBER,
            ("get_value_change_result", "P3"): lambda: len(self._values()) > len((NEAR, FAR)),
            ("get_value_import_result", "P3"): lambda: len(self._values()) > len((NEAR, FAR)),
            ("list_dependency_circle", "P3"): lambda: bool(arguments["depends_on"]),
        }
        return read[(self.operation, precondition.identifier)]()

    def _retires_its_own(self, changes: object) -> bool:
        assert isinstance(changes, ObservationFieldChange)
        return changes.retired_values <= set(self._values())

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result holds what the scene arranged.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when every field of the result matches the scene.
        """
        del clause, call  # Each query has one result clause, which the operation decides.
        read: Callable[[object], bool] = getattr(self, f"_read_{self.operation}")
        return read(result)

    def _values(self) -> list[FieldValueId]:
        return [
            FieldValueId(uuid.UUID(str(row[0])))
            for row in self.scene.world.rows(
                "SELECT id FROM field_value WHERE field = ? ORDER BY position, id",
                str(self.burrow),
            )
        ]

    def _readers(self) -> FieldReaders:
        rows = self.scene.world.rows(
            "SELECT readers FROM observation_field WHERE id = ?", str(self.burrow)
        )
        return FieldReaders(str(rows[0][0]))

    def _call_list_observation_fields(self, clause: Clause) -> dict[str, object]:
        del clause
        restrict(self.scene.world.service, self.burrow)
        return {"member": EXPERT}

    def _read_list_observation_fields(self, result: object) -> bool:
        assert isinstance(result, list)
        held = self.scene.world.rows("SELECT COUNT(*) FROM observation_field")[0][0]
        burrow = next(each for each in result if each.field == self.burrow)
        hidden = [each.field for each in result if each.hidden]
        return (
            len(result) == held
            and [each.name.lower() for each in result] == sorted(e.name.lower() for e in result)
            and hidden == [self.burrow]
            and (burrow.name, burrow.current_values, burrow.retired_values) == (BURROW, None, None)
        )

    def _call_list_taxonomic_groups(self, clause: Clause) -> dict[str, object]:
        del clause
        puma = species_row(
            "Puma", "Puma concolor", taxon_class="Mammalia", order="Carnivora", family="Felidae"
        )
        species = self.scene.field_named("Especie")
        self.scene.world.service.add_field_values(EXPERT, species, species_table(puma))
        return {"member": EXPERT}

    def _read_list_taxonomic_groups(self, result: object) -> bool:
        assert isinstance(result, list)
        rows = self.scene.world.rows("SELECT name, id FROM taxonomic_group")
        stored = {str(name): str(identifier) for name, identifier in rows}
        return [(each.name, each.rank, str(each.group)) for each in result] == [
            ("Mammalia", TaxonRank.CLASS, stored["Mammalia"]),
            ("Carnivora", TaxonRank.ORDER, stored["Carnivora"]),
            ("Felidae", TaxonRank.FAMILY, stored["Felidae"]),
        ]

    def _call_get_observation_field(self, clause: Clause) -> dict[str, object]:
        del clause
        return {"member": EXPERT, "field": create_dependent(self.scene, self.burrow)}

    def _read_get_observation_field(self, result: object) -> bool:
        assert isinstance(result, ObservationFieldView)
        return (
            (result.name, result.hidden, result.retired) == (DEPENDENT, False, False)
            and result.depends_on == (BURROW,)
            and result.range is None
            and result.tolerance is None
        )

    def _call_get_observation_field_by_name(self, clause: Clause) -> dict[str, object]:
        del clause
        return {"member": EXPERT, "name": "  madriguera "}

    def _read_get_observation_field_by_name(self, result: object) -> bool:
        assert isinstance(result, ObservationFieldView)
        return (
            (result.field, result.name, result.hidden) == (self.burrow, BURROW, False)
            and [each.name for each in result.values] == [NEAR, FAR]
            and [each.value for each in result.values] == self._values()
            and all(each.answers == 0 and not each.earlier_names for each in result.values)
        )

    def _call_get_field_as_asked(self, clause: Clause) -> dict[str, object]:
        service = self.scene.world.service
        values = self._values()
        added = draft("x", values=(value_row(UNDER_LOG),)).values
        changes = change(
            added=added,
            texts=(text("name", "A la orilla", value=values[1]),),
            retired_values=frozenset({values[0]}),
        )
        match clause.identifier:
            case "X1":
                changes = change(texts=(text("name", "sexo"),))
            case "X2":
                dependent = create_dependent(self.scene, self.burrow)
                changes = change(depends_on=frozenset({dependent}))
            case "X3":
                create_dependent(self.scene, self.burrow)
                changes = change(retired=True)
        service.get_observation_field(EXPERT, self.burrow)
        if clause.identifier == "X4":
            # Her computer's acts reach the cloud before the other computer's version does.
            self.land()
            described = wording_of("Dónde descansa", InterfaceLanguage.SPANISH, ())
            arrives_changed(
                self.scene,
                self.burrow,
                lambda found: dataclasses.replace(found, description=described),
                at=self.scene.world.clock.now(),
            )
        return {"member": EXPERT, "field": self.burrow, "changes": changes}

    def _read_get_field_as_asked(self, result: object) -> bool:
        return result == FieldAsAsked(
            name=BURROW,
            values=(
                ValueAsAsked(name="A la orilla", definition=None),
                ValueAsAsked(name=UNDER_LOG, definition=None),
            ),
        )

    def _call_get_name_holder(self, clause: Clause) -> dict[str, object]:
        del clause
        return {"member": EXPERT, "name": "cerca del RÍO", "field": None}

    def _read_get_name_holder(self, result: object) -> bool:
        return result == NameHolder(field=BURROW, value=NEAR, retired=False)

    def _call_count_proposals_naming(self, clause: Clause) -> dict[str, object]:
        del clause
        current, replaced = self.models
        near, far = self._values()
        sequence = SequenceId(uuid.uuid4())
        world = self.scene.world
        world.give_field_of_a_sequence(sequence, self.burrow)
        row = str(world.rows("SELECT id FROM field_of_a_sequence")[0][0])
        for value, model in ((near, current), (far, current), (near, replaced)):
            insert_proposal(world, sequence, row, (value, 0.9, model))
        world.field_uses.current_models[current] = {self.burrow}
        return {"member": EXPERT, "field": self.burrow, "value": near}

    def _read_count_proposals_naming(self, result: object) -> bool:
        # The model in use proposed «Cerca del río» once; the replaced model's proposal is not
        # counted (D-852).
        near = self._values()[0]
        service = self.scene.world.service
        return (
            result == 1
            and service.count_proposals_naming(EXPERT, self.burrow, None) == 2
            and service.count_proposals_naming(EXPERT, self.burrow, near) == 1
        )

    def _call_get_removal_summary(self, clause: Clause) -> dict[str, object]:
        del clause
        near = self._values()[0]
        self.scene.world.service.delete_field_value(EXPERT, self.burrow, near)
        return {"member": EXPERT, "field": self.burrow, "value": near}

    def _read_get_removal_summary(self, result: object) -> bool:
        return result == RemovalSummary(
            removed_field=None,
            removed_value=NEAR,
            open_batches_left=(),
            sequences_judged_again=0,
        )

    def _call_get_restriction_impact(self, clause: Clause) -> dict[str, object]:
        del clause
        answer_the_field(self.scene, self.burrow)
        uses = self.scene.world.field_uses
        uses.versions[self.burrow] = ("sierra-2026-v1",)
        uses.packages[self.burrow] = ("Monitoreo 1.0",)
        return {"coordinator": COORDINATOR, "field": self.burrow}

    def _read_get_restriction_impact(self, result: object) -> bool:
        return result == RestrictionImpact(
            answers=1, dataset_versions=("sierra-2026-v1",), packages=("Monitoreo 1.0",)
        )

    def _call_get_answers_to_move(self, clause: Clause) -> dict[str, object]:
        del clause
        answer_the_field(self.scene, self.burrow)
        self.scene.world.service.restrict_observation_field(
            COORDINATOR,
            self.burrow,
            FieldReaders.COORDINATORS_ONLY,
            2,
            blank_answers=False,
            warning_confirmed=True,
        )
        return {
            "coordinator": COORDINATOR,
            "field": self.burrow,
            "readers": FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
        }

    def _read_get_answers_to_move(self, result: object) -> bool:
        service = self.scene.world.service
        same = service.get_answers_to_move(COORDINATOR, self.burrow, FieldReaders.COORDINATORS_ONLY)
        lifted = service.get_answers_to_move(COORDINATOR, self.burrow, None)
        return (
            result == AnswersToMove(answers=1, to=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
            and same == AnswersToMove(answers=0, to=FieldReaders.COORDINATORS_ONLY)
            and lifted == AnswersToMove(answers=1, to=FieldReaders.EVERY_MEMBER)
        )

    def _call_get_value_change_result(self, clause: Clause) -> dict[str, object]:
        del clause
        near = self._values()[0]
        halves = draft("x", values=(value_row("Arriba"), value_row("Abajo"))).values
        self.scene.world.service.split_value(EXPERT, self.burrow, near, list(halves))
        return {"member": EXPERT, "field": self.burrow}

    def _read_get_value_change_result(self, result: object) -> bool:
        assert isinstance(result, ValueChangeResult)
        return [each.name for each in result.old_values] == [NEAR] and sorted(
            each.name for each in result.new_values
        ) == ["Abajo", "Arriba"]

    def _call_get_value_import_result(self, clause: Clause) -> dict[str, object]:
        del clause
        table = ValueTable(
            column_names=("nombre",),
            rows=(ValueRow(cells=(UNDER_LOG,)), ValueRow(cells=(NEAR,))),
        )
        self.scene.world.service.add_field_values(EXPERT, self.burrow, table)
        return {"member": EXPERT, "field": self.burrow}

    def _read_get_value_import_result(self, result: object) -> bool:
        return result == ValueImportResult(added=(UNDER_LOG,), refused=(NEAR,), threat_proposals=())

    def _call_list_dependency_circle(self, clause: Clause) -> dict[str, object]:
        del clause
        dependent = create_dependent(self.scene, self.burrow)
        return {"member": EXPERT, "field": self.burrow, "depends_on": {dependent}}

    def _read_list_dependency_circle(self, result: object) -> bool:
        return result == [BURROW, DEPENDENT, BURROW]

    def _call_list_dependent_fields(self, clause: Clause) -> dict[str, object]:
        del clause
        create_dependent(self.scene, self.burrow)
        return {"member": EXPERT, "field": self.burrow}

    def _read_list_dependent_fields(self, result: object) -> bool:
        return result == [DEPENDENT]
