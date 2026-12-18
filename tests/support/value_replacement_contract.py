"""The contract bindings of merge_values and split_value, and the scenes they share.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The
organisation is founded, so it holds PACHA's default fields. A list field and the species field
hold invented values, and an invented species carries a threat setting of the rule in force where
a clause reads the settings that a new species takes (D-1082, UC-43 V3).
"""

import uuid
from dataclasses import dataclass
from typing import Final, Self

from pacha.annotation.domain import FieldValue
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import ValueDraft
from pacha.shared_kernel.enumerations import FieldKind, FieldReaders, Role, ThreatCategory
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_binding import FieldBinding
from tests.support.fields import EXPERT, FieldScene, draft, value_row
from tests.support.value_tables import species_row, species_table

_ROLES: Final = frozenset({Role.EXPERT, Role.COORDINATOR})
_LIST: Final = "Pelaje"
_OLD_NAMES: Final = ("Claro", "Oscuro", "Manchado")
_SPECIES_FIELD: Final = "Especie"
_OLD_SPECIES: Final = (("Venado colorado", "Mazama exampla"), ("Venado rojo", "Mazama rubra"))
_NEW_SPECIES: Final = (
    ("Venado andino", "Mazama andina"),
    ("Venado del norte", "Mazama borealis"),
)
_SPECIES_CLAUSES: Final = frozenset({"Q2", "Q8", "Q9", "Q10", "Q13"})
_TERM: Final = "animal"
_GUILD: Final = "herbivore"


def species_draft(name: str, scientific: str, *, guild: str | None = None) -> ValueDraft:
    """Make the draft of one species, with an optional feeding guild.

    Args:
        name: Its common name in Spanish.
        scientific: Its scientific name.
        guild: Its feeding guild, or None.

    Returns:
        The draft.
    """
    return value_row(name).model_copy(
        update={"scientific_name": scientific, "feeding_guild": guild}
    )


@dataclass
class ReplacementScene:
    """A founded organisation whose list field and species field hold invented values.

    Attributes:
        scene: The founded organisation with its expert and its coordinator.
        field: The field whose values the clause replaces.
        old: The values that the act retires or splits, in the order of the field's list.
    """

    scene: FieldScene
    field: ObservationFieldId
    old: list[FieldValueId]

    @classmethod
    def list_field(cls, scene: FieldScene) -> Self:
        """Create a list field of three values, which a clause merges or splits.

        Args:
            scene: The founded organisation.

        Returns:
            The scene.
        """
        field = scene.create(
            draft(_LIST, values=tuple(value_row(each, camtrap_term=_TERM) for each in _OLD_NAMES))
        )
        return cls(scene, field, _values_of(scene, field))

    @classmethod
    def species_field(cls, scene: FieldScene) -> Self:
        """Give the species field two species, each with a threat setting of the rule in force.

        The first is Vulnerable, on the IUCN list only, and sensitive. The second is Endangered on
        the IUCN list, Near Threatened on the national list, and not sensitive, so it is the more
        threatened of the two (UC-43 V3, D-946).

        Args:
            scene: The founded organisation.

        Returns:
            The scene.
        """
        field = scene.field_named(_SPECIES_FIELD)
        rows = species_table(*(species_row(name, scientific) for name, scientific in _OLD_SPECIES))
        scene.world.service.add_field_values(EXPERT, field, rows)
        old = [each for each in _values_of(scene, field) if _is_old_species(scene, each)]
        thresholds = (
            (ThreatCategory.VULNERABLE, None, True),
            (ThreatCategory.ENDANGERED, ThreatCategory.NEAR_THREATENED, False),
        )
        for species, (iucn, national, sensitive) in zip(old, thresholds, strict=True):
            threaten(scene, species, iucn, national, sensitive=sensitive)
        return cls(scene, field, old)

    def drafts(self, *, count: int) -> list[ValueDraft]:
        """Make the drafts of the new values: species for the species field, else plain values.

        Args:
            count: How many drafts.

        Returns:
            The drafts, each with a definition, a term and, for a species, a guild.
        """
        if self.is_species:
            return [
                species_draft(name, scientific, guild=_GUILD)
                for name, scientific in _NEW_SPECIES[:count]
            ]
        return [
            value_row(
                f"Pelaje nuevo {number}",
                english=f"New coat {number}",
                definition="Descripción corta",
                camtrap_term=_TERM,
            )
            for number in range(1, count + 1)
        ]

    @property
    def is_species(self) -> bool:
        """Whether the field is the species field."""
        found = FieldReads(self.scene.world.own.connection).find(self.field)
        assert found is not None
        return found.kind is FieldKind.SPECIES

    def added(self, names: set[str]) -> list[FieldValue]:
        """Read the values of the field that carry the given names.

        Args:
            names: The Spanish names.

        Returns:
            The values, in the order of the field's list.
        """
        found = FieldReads(self.scene.world.own.connection).find(self.field)
        assert found is not None
        return [each for each in found.values if each.name.original in names]


def threaten(
    scene: FieldScene,
    species: FieldValueId,
    iucn: ThreatCategory | None,
    national: ThreatCategory | None,
    *,
    sensitive: bool,
) -> None:
    """Give a species a setting in the rule version in force, as an earlier version would hold it.

    Args:
        scene: The founded organisation.
        species: The species.
        iucn: Its category on the IUCN list.
        national: Its category on the national list.
        sensitive: Whether the rule marks it sensitive.
    """
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO species_consensus_setting (id, iucn_category, national_category,"
            " sensitive, consensus_rule, species) VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(uuid.uuid4()),
                None if iucn is None else iucn.value,
                None if national is None else national.value,
                int(sensitive),
                str(scene.rule_in_force()),
                str(species),
            ),
        )


def _values_of(scene: FieldScene, field: ObservationFieldId) -> list[FieldValueId]:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return [each.id for each in found.values]


def _is_old_species(scene: FieldScene, value: FieldValueId) -> bool:
    named = scene.world.rows(
        "SELECT json_extract(name, '$.original') FROM field_value WHERE id = ?", str(value)
    )
    return str(named[0][0]) in {name for name, _ in _OLD_SPECIES}


@dataclass
class ReplacementBinding(FieldBinding):
    """What the two bindings share: the clauses and the rows they read."""

    def arranged(self, clause: Clause) -> ReplacementScene:
        """Give the species field to the clauses that need a species, and a list field to the rest.

        Args:
            clause: The clause to arrange.

        Returns:
            The scene, whose field holds the values that the clause replaces.
        """
        if clause.identifier in _SPECIES_CLAUSES:
            return ReplacementScene.species_field(self.scene)
        return ReplacementScene.list_field(self.scene)

    def meets_the_screen(
        self, precondition: Clause, call: Call, replaced: set[FieldValueId]
    ) -> bool:
        """Read the preconditions that a merge and a split share before the call is made.

        Args:
            precondition: The clause.
            call: The arranged call.
            replaced: The values that the call retires.

        Returns:
            Whether the clause holds.
        """
        world = self.scene.world
        found = FieldReads(world.own.connection).find(self.field_of(call))
        match precondition.identifier:
            case "P1":
                return not _ROLES.isdisjoint(world.people.get_person(EXPERT).roles_in_force)
            case "P2":
                return found is not None
            case "P3":
                return found is not None and replaced <= {each.id for each in found.values}
            case "P4":
                return (
                    found is not None
                    and found.kind in {FieldKind.LIST_OF_VALUES, FieldKind.SPECIES}
                    and not found.fixed
                    and found.readers is FieldReaders.EVERY_MEMBER
                )
            case _:
                return True


@dataclass
class MergeValuesBinding(ReplacementBinding):
    """The contract binding of merge_values."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the values that the clause merges, with every precondition holding.

        X1 names the new value after a value that she does not merge.
        """
        scene = self.arranged(clause)
        merged = set(scene.old[:2])
        new_value = scene.drafts(count=1)[0]
        if clause.identifier == "X1":
            kept = FieldReads(self.scene.world.own.connection).find(scene.field)
            assert kept is not None
            spare = next(each for each in kept.values if each.id not in merged)
            new_value = new_value.model_copy(update={"name": spare.name.original})
        return Call(
            self.scene.world.service,
            {
                "member": EXPERT,
                "field": scene.field,
                "replaced_values": merged,
                "new_value": new_value,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 of the arranged call before it is made."""
        replaced = call.arguments["replaced_values"]
        assert isinstance(replaced, set)
        return self.meets_the_screen(precondition, call, replaced)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q13 from the rows, once the acts arrived."""
        assert result is None
        self.land()
        new_value = call.arguments["new_value"]
        replaced = call.arguments["replaced_values"]
        assert isinstance(new_value, ValueDraft)
        assert isinstance(replaced, set)
        return ReplacementReader(self.scene, self.field_of(call)).holds(
            clause.identifier, [new_value], set(replaced), expected=_MOST_THREATENED
        )


@dataclass
class SplitValueBinding(ReplacementBinding):
    """The contract binding of split_value."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the value that the clause splits, with every precondition holding.

        X1 names the first new value after a value that the field holds.
        """
        scene = self.arranged(clause)
        new_values = scene.drafts(count=2)
        if clause.identifier == "X1":
            kept = FieldReads(self.scene.world.own.connection).find(scene.field)
            assert kept is not None
            new_values[0] = new_values[0].model_copy(update={"name": kept.values[-1].name.original})
        return Call(
            self.scene.world.service,
            {
                "member": EXPERT,
                "field": scene.field,
                "replaced_value": scene.old[0],
                "new_values": new_values,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 of the arranged call before it is made."""
        replaced = call.arguments["replaced_value"]
        assert isinstance(replaced, uuid.UUID)
        return self.meets_the_screen(precondition, call, {FieldValueId(replaced)})

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q13 from the rows, once the acts arrived."""
        assert result is None
        self.land()
        new_values = call.arguments["new_values"]
        replaced = call.arguments["replaced_value"]
        assert isinstance(new_values, list)
        assert isinstance(replaced, uuid.UUID)
        return ReplacementReader(self.scene, self.field_of(call)).holds(
            clause.identifier, new_values, {FieldValueId(replaced)}, expected=_FIRST_VALUE
        )


# What a new species takes, by the act: a merge takes the setting of the most threatened species it
# joins, the second of the two, and a split takes the setting of the one it divides, the first.
_MOST_THREATENED: Final = (ThreatCategory.ENDANGERED, ThreatCategory.NEAR_THREATENED, False)
_FIRST_VALUE: Final = (ThreatCategory.VULNERABLE, None, True)


@dataclass
class ReplacementReader:
    """Reads one clause of a merge or a split back from the rows of the module's file.

    Attributes:
        scene: The founded organisation.
        field: The field whose values changed.
    """

    scene: FieldScene
    field: ObservationFieldId

    def holds(
        self,
        clause: str,
        drafts: list[ValueDraft],
        replaced: set[FieldValueId],
        *,
        expected: tuple[ThreatCategory | None, ThreatCategory | None, bool],
    ) -> bool:
        """Tell whether the clause holds for the values that the act added and retired.

        Args:
            clause: The identifier of the postcondition, from Q1 to Q13.
            drafts: The new values that the act was given.
            replaced: The values that it retired.
            expected: The setting that each new species takes: the IUCN category, the national
                category and the sensitive mark.

        Returns:
            Whether the clause holds.
        """
        world = self.scene.world
        added = {each.name.original: each for each in self._values({each.name for each in drafts})}
        if len(added) != len(drafts):
            return False
        species = {
            str(row[0]): row
            for row in world.rows("SELECT id, scientific_name, rank, feeding_guild FROM species")
        }
        old = {each.id: each for each in self._values(None) if each.id in replaced}
        checks = {
            "Q1": lambda: not any(str(each.id) in species for each in added.values()),
            "Q2": lambda: all(str(each.id) in species for each in added.values()),
            "Q3": lambda: all(
                {lang.value: text for lang, text in added[draft.name].name.translations.items()}
                == {each.language.value: each.text for each in draft.name_translations}
                for draft in drafts
            ),
            "Q4": lambda: all(each.definition is not None for each in added.values()),
            "Q5": lambda: all(each.added_at == world.clock.now() for each in added.values()),
            "Q6": lambda: all(each.field == self.field for each in added.values()),
            "Q7": lambda: all(each.camtrap_term == _TERM for each in added.values()),
            "Q8": lambda: all(
                str(species[str(added[draft.name].id)][1]) == draft.scientific_name
                for draft in drafts
            ),
            "Q9": lambda: all(
                str(species[str(each.id)][2]) == "species" for each in added.values()
            ),
            "Q10": lambda: all(str(species[str(each.id)][3]) == _GUILD for each in added.values()),
            "Q11": lambda: len(old) == len(replaced) and all(each.retired for each in old.values()),
            "Q12": lambda: all(
                each.replaced_by == {value.id for value in added.values()} for each in old.values()
            ),
            "Q13": lambda: all(self._setting_of(each.id) == expected for each in added.values()),
        }
        return checks[clause]()

    def _values(self, names: set[str] | None) -> list[FieldValue]:
        found = FieldReads(self.scene.world.own.connection).find(self.field)
        assert found is not None
        return [each for each in found.values if names is None or each.name.original in names]

    def _setting_of(
        self, species: FieldValueId
    ) -> tuple[ThreatCategory | None, ThreatCategory | None, bool] | None:
        rows = self.scene.world.rows(
            "SELECT iucn_category, national_category, sensitive FROM species_consensus_setting"
            " WHERE species = ? AND consensus_rule = ?",
            str(species),
            str(self.scene.rule_in_force()),
        )
        if len(rows) != 1:
            return None
        iucn, national, sensitive = rows[0]
        return (
            None if iucn is None else ThreatCategory(str(iucn)),
            None if national is None else ThreatCategory(str(national)),
            bool(sensitive),
        )
