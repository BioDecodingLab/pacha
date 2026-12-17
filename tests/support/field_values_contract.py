"""The contract bindings of add_field_values and mark_values_shown_first.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded, so it holds PACHA's six default fields and their values; the expert and
the coordinator are invented (D-1082). A table of a list field names a value in Spanish and in
English, with a definition and a Camtrap DP term, and a table of the species field names two
species: a binomial with its family, its order, its class, two categories and a guild, and a genus
that names nothing above it (UC-43 V2).
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import ValueTable
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation_founding import ORGANISATION
from tests.support.fields import EXPERT, FieldScene
from tests.support.value_tables import list_table, species_row, species_table

_ROLES: Final = frozenset({Role.EXPERT, Role.COORDINATOR})
_BEHAVIOUR: Final = "Qué hace"
_SPECIES: Final = "Especie"
_ADDED: Final = "Se revuelca"
_TERM: Final = "wallowing"
_FOX: Final = "Zorro andino"
_FOX_SCIENTIFIC: Final = "Lycalopex culpaeus"
_GENUS: Final = "Venado"
_GENUS_SCIENTIFIC: Final = "Mazama"
_FAMILY: Final = "Canidae"
_SPECIES_CLAUSES: Final = frozenset(f"Q{number}" for number in (2, *range(8, 21)))


@dataclass
class AddFieldValuesBinding:
    """The contract binding of add_field_values.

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

    def arrange(self, clause: Clause) -> Call:
        """Arrange the table that the clause needs, with every precondition holding.

        X1 gives the species field a table without its scientific names. The clauses of the species
        field, Q2 and Q8 to Q20, give it a table of two species, and every other clause gives a
        list field a table of one value.
        """
        scene = self.scene
        if clause.identifier == "X1":
            given = species_table().model_copy(
                update={"column_names": ("Nombre común", "Clase", "Orden", "Familia")}
            )
            return self._call(scene.field_named(_SPECIES), given)
        if clause.identifier in _SPECIES_CLAUSES:
            return self._call(scene.field_named(_SPECIES), self._species_table())
        return self._call(scene.field_named(_BEHAVIOUR), self._list_table())

    def _call(self, field: ObservationFieldId, given: ValueTable) -> Call:
        return Call(self.scene.world.service, {"member": EXPERT, "field": field, "table": given})

    def _list_table(self) -> ValueTable:
        return list_table((_ADDED, "Wallows", "Se tumba en el barro", _TERM))

    def _species_table(self) -> ValueTable:
        return species_table(
            species_row(
                _FOX,
                _FOX_SCIENTIFIC,
                taxon_class="Mammalia",
                order="Carnivora",
                family=_FAMILY,
                iucn="Vulnerable",
                national="Endangered",
                guild="carnivore",
            ),
            species_row(_GENUS, _GENUS_SCIENTIFIC),
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5 of the arranged call before it is made."""
        member = self.scene.world.people.get_person(EXPERT)
        found = self._field(call)
        match precondition.identifier:
            case "P1":
                return not _ROLES.isdisjoint(member.roles_in_force)
            case "P2":
                return found is not None
            case "P3":
                return found is not None and found[0] in {"list of values", "species"}
            case "P4":
                return found is not None and not found[1]
            case "P5":
                return found is not None and found[2] == FieldReaders.EVERY_MEMBER.value
            case _:
                return True

    def _field(self, call: Call) -> tuple[str, bool, str] | None:
        rows = self.scene.world.rows(
            "SELECT kind, fixed, readers FROM observation_field WHERE id = ?",
            str(call.arguments["field"]),
        )
        return None if not rows else (str(rows[0][0]), bool(rows[0][1]), str(rows[0][2]))

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts that the outbox took."""
        world = self.scene.world
        return hashlib.sha256(
            repr((database_digest(world.own.connection), len(world.outbox.appended))).encode()
        ).digest()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows of the field's values, groups and proposals."""
        assert result is None
        field = str(call.arguments["field"])
        world = self.scene.world
        values = {
            json.loads(str(row[1]))["original"]: row
            for row in world.rows(
                "SELECT id, name, definition, camtrap_term, added_at, field FROM field_value"
                " WHERE field = ?",
                field,
            )
        }
        fox = values.get(_FOX)
        groups = world.rows("SELECT id, name, rank, organisation FROM taxonomic_group")
        proposals = self._proposals()
        species_rows = world.rows(
            "SELECT id, scientific_name, rank, feeding_guild, taxonomic_group FROM species"
        )
        by_species = {str(row[0]): row for row in species_rows}
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: (
                _ADDED in values
                and not world.rows("SELECT 1 FROM species WHERE id = ?", str(values[_ADDED][0]))
            ),
            "Q2": lambda: fox is not None and str(fox[0]) in by_species and _GENUS in values,
            "Q3": lambda: (
                json.loads(str(values[_ADDED][1]))
                == {
                    "original": _ADDED,
                    "original_language": "Spanish",
                    "translations": {"English": "Wallows"},
                }
            ),
            "Q4": lambda: json.loads(str(values[_ADDED][2]))["original"] == "Se tumba en el barro",
            "Q5": lambda: values[_ADDED][4] == str(to_column(world.clock.current)),
            "Q6": lambda: values[_ADDED][5] == field,
            "Q7": lambda: values[_ADDED][3] == _TERM,
            "Q8": lambda: fox is not None and by_species[str(fox[0])][1] == _FOX_SCIENTIFIC,
            "Q9": lambda: (
                fox is not None
                and by_species[str(fox[0])][2] == "species"
                and by_species[str(values[_GENUS][0])][2] == "genus"
            ),
            "Q10": lambda: fox is not None and by_species[str(fox[0])][3] == "carnivore",
            "Q11": lambda: (
                {(row[1], row[2]) for row in groups}
                == {("Mammalia", "class"), ("Carnivora", "order"), (_FAMILY, "family")}
            ),
            "Q12": lambda: _FAMILY in {row[1] for row in groups},
            "Q13": lambda: {row[1]: row[2] for row in groups}[_FAMILY] == "family",
            "Q14": lambda: {row[3] for row in groups} == {str(ORGANISATION)},
            "Q15": lambda: (
                fox is not None
                and by_species[str(fox[0])][4]
                == next(str(row[0]) for row in groups if row[1] == _FAMILY)
                and by_species[str(values[_GENUS][0])][4] is None
            ),
            "Q16": lambda: len(proposals) == 2 and fox is not None,
            "Q17": lambda: {row[1] for row in proposals} == {"IUCN", "national"},
            "Q18": lambda: (
                {(row[1], row[2]) for row in proposals}
                == {("IUCN", "Vulnerable"), ("national", "Endangered")}
            ),
            "Q19": lambda: fox is not None and {row[3] for row in proposals} == {str(fox[0])},
            "Q20": lambda: {row[4] for row in proposals} == {str(EXPERT)},
        }
        return checks[clause.identifier]()

    def _proposals(self) -> list[tuple[object, ...]]:
        return self.scene.world.rows(
            "SELECT id, threat_list, category, species, proposed_by FROM threat_category_proposal"
        )


@dataclass
class MarkValuesShownFirstBinding:
    """The contract binding of mark_values_shown_first.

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

    def arrange(self, clause: Clause) -> Call:
        """Arrange a field whose first value is marked already, and mark the second one instead.

        The call must clear the mark of the first value and set the mark of the second, so Q1 reads
        both halves of its sentence.
        """
        del clause  # Every clause needs the same arrangement.
        field = self.scene.field_named(_BEHAVIOUR)
        first, second = self._values(field)[:2]
        self.scene.world.service.mark_values_shown_first(EXPERT, field, {first})
        return Call(
            self.scene.world.service,
            {"member": EXPERT, "field": field, "values": {second}},
        )

    def _values(self, field: ObservationFieldId) -> list[FieldValueId]:
        return [
            FieldValueId(uuid.UUID(str(row[0])))
            for row in self.scene.world.rows(
                "SELECT id FROM field_value WHERE field = ? ORDER BY position", str(field)
            )
        ]

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 of the arranged call before it is made."""
        member = self.scene.world.people.get_person(EXPERT)
        field = ObservationFieldId(uuid.UUID(str(call.arguments["field"])))
        rows = self.scene.world.rows(
            "SELECT readers FROM observation_field WHERE id = ?", str(field)
        )
        match precondition.identifier:
            case "P1":
                return not _ROLES.isdisjoint(member.roles_in_force)
            case "P2":
                return bool(rows)
            case "P3":
                values = call.arguments["values"]
                assert isinstance(values, set)
                return values <= set(self._values(field))
            case "P4":
                return bool(rows) and rows[0][0] == FieldReaders.EVERY_MEMBER.value
            case _:
                return True

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts that the outbox took."""
        world = self.scene.world
        return hashlib.sha256(
            repr((database_digest(world.own.connection), len(world.outbox.appended))).encode()
        ).digest()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the marked values show first, and no other value of the field does."""
        assert result is None
        assert clause.identifier == "Q1"
        marked = call.arguments["values"]
        assert isinstance(marked, set)
        rows = self.scene.world.rows(
            "SELECT id, shown_first FROM field_value WHERE field = ?", str(call.arguments["field"])
        )
        return bool(rows) and all(
            bool(shown) is (FieldValueId(uuid.UUID(str(identifier))) in marked)
            for identifier, shown in rows
        )
