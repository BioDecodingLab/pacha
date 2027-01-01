"""The steps of UC-43 on a species table and on the fields that depend on others.

The flows are V2, E7, E9, E11 and E12.
"""

from collections.abc import Sequence
from typing import Final

from pacha.annotation.errors import (
    DependencyCircle,
    FieldHasCurrentDependents,
    ValueTableLacksColumn,
)
from pacha.shared_kernel.dtos import (
    ValueImportResult,
    ValueRow,
    ValueTable,
)
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    Role,
    ThreatCategory,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.field_reading import may_answer
from tests.scenario_bindings.annotation.uc_43_world import (
    CARRIES,
    SEX,
    SPECIES,
    World,
    species_draft,
    step,
)
from tests.support.field_update_contract import change
from tests.support.fields import (
    COORDINATOR,
)

# A species table (V2) and a table that lacks a column (E7)


def _table(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> ValueTable:
    return ValueTable(
        column_names=tuple(columns), rows=tuple(ValueRow(cells=tuple(each)) for each in rows)
    )


_HELD: Final = (("Oso andino", "Tremarctos ornatus"), ("Puma", "Puma concolor"))


_HEADINGS: Final = (
    "nombre comun",
    "nombre cientifico",
    "clase",
    "orden",
    "familia",
    "categoria uicn",
    "categoria nacional",
    "gremio trofico",
)


@step('"Especie" already holds the Andean bear and the puma')
def _holds_bear_and_puma(world: World) -> None:
    world.add(SPECIES, *(species_draft(name, scientific) for name, scientific in _HELD))


@step("the organisation's species table has 44 rows, each with a common and a scientific name")
def _has_rows(world: World) -> None:
    # The bear, the puma and the tapir leave 41 invented species.
    invented = [
        (f"Animal {n}", f"Inventum numerus{chr(97 + n // 26)}{chr(97 + n % 26)}") for n in range(41)
    ]
    world.facts["rows"] = [*_HELD, ("Danta de montaña", "Tapirus pinchaque"), *invented]
    assert len(world.facts["rows"]) == 44


@step(
    "the table carries the class, order, family, common and scientific names, the threat"
    " categories of the IUCN and of the national red list, and the feeding guild"
)
def _carries_columns(world: World) -> None:
    rows = world.facts["rows"]
    assert isinstance(rows, list)
    world.facts["table"] = _table(
        _HEADINGS,
        [
            (
                name,
                scientific,
                "Mammalia",
                "Perissodactyla" if scientific.startswith("Tapirus") else "Carnivora",
                "Familia",
                "VU" if scientific.startswith("Tapirus") else "LC",
                "",
                "herbívoro",
            )
            for name, scientific in rows
        ],
    )


@step("the table lists the mountain tapir as vulnerable or worse")
def _lists_tapir(world: World) -> None:
    table = world.facts["table"]
    assert isinstance(table, ValueTable)
    assert any(row.cells[0] == "Danta de montaña" and row.cells[5] == "VU" for row in table.rows)


@step("the mountain tapir is not on the organisation's sensitive list")
def _tapir_open(world: World) -> None:
    rule = world.scene.world.service.get_consensus_rule(COORDINATOR)
    assert not rule.parameters.sensitive_species


@step('Celia, a coordinator and an expert, gives that table to "Especie"')
def _gives_table(world: World) -> None:
    table = world.facts["table"]
    assert isinstance(table, ValueTable)
    world.scene.world.service.add_field_values(COORDINATOR, world.field_id(SPECIES), table)


def _imported(world: World) -> ValueImportResult:
    return world.scene.world.service.get_value_import_result(COORDINATOR, world.field_id(SPECIES))


@step("PACHA adds 42 of the 44 species")
def _adds_42(world: World) -> bool:
    return len(_imported(world).added) == 42


@step("PACHA refuses the Andean bear and the puma as already in use")
def _refuses_held(world: World) -> bool:
    return _imported(world).refused == ("Oso andino", "Puma")


@step("the table's orders, such as Carnivora and Perissodactyla, join the list of specialties")
def _orders_join(world: World) -> bool:
    names = str(world.scene.world.rows("SELECT name FROM taxonomic_group"))
    return "Carnivora" in names and "Perissodactyla" in names


@step("PACHA shows the table's threat categories as proposals to the coordinators")
def _shows_threats(world: World) -> bool:
    proposals = _imported(world).threat_proposals
    return any(
        each.scientific_name == "Tapirus pinchaque"
        and each.iucn_category is ThreatCategory.VULNERABLE
        for each in proposals
    )


@step(
    "the sensitive list stays as it was, without the mountain tapir, until a coordinator accepts"
    " the species listed as vulnerable or worse in Configure the consensus rule, after a preview"
    " of the locations that would change"
)
def _list_stays(world: World) -> bool:
    rule = world.scene.world.service.get_consensus_rule(COORDINATOR)
    return not rule.parameters.sensitive_species


@step(
    "Celia, a coordinator and an expert, holds a species table whose scientific names are in a"
    " column PACHA does not recognise"
)
def _holds_table(world: World) -> None:
    world.facts["rows"] = list(_HELD)
    world.facts["table"] = _table(("nombre comun", "latin"), list(_HELD))


@step('Celia gives that table to "Especie"')
def _gives_unread_table(world: World) -> None:
    table = world.facts["table"]
    assert isinstance(table, ValueTable)
    try:
        world.scene.world.service.add_field_values(COORDINATOR, world.field_id(SPECIES), table)
    except ValueTableLacksColumn as error:
        world.errors = [error]


@step("PACHA says that the column of scientific names is missing and adds nothing")
def _says_column_missing(world: World) -> bool:
    try:
        _imported(world)
    except UnknownIdentifierError:
        # A refused table is no import, so no result stands for it.
        said = str(world.errors[0]).lower()
        return ("cient" in said or "scientific" in said) and not world.values_of(SPECIES)
    return False


@step("Celia gives that column the heading PACHA asks for and gives the table again")
def _gives_headed_table(world: World) -> None:
    table = _table(("nombre comun", "nombre cientifico"), list(_HELD))
    world.scene.world.service.add_field_values(COORDINATOR, world.field_id(SPECIES), table)


@step("PACHA reads the table and shows the values it added")
def _reads_table(world: World) -> bool:
    return _imported(world).added == ("Oso andino", "Puma")


# The fields that depend on others: E9, E11 and E12


@step('"Lleva cría" depends on "Sexo"')
def _depends(world: World) -> None:
    world.create(CARRIES, "Sí", "No", depends_on=(SEX,))


@step('Celia, a coordinator and an expert, makes "Sexo" depend on "Lleva cría"')
def _closes_circle(world: World) -> None:
    chosen = frozenset({world.field_id(SPECIES), world.field_id(CARRIES)})
    world.facts["chosen"] = chosen
    world.errors = world.save(SEX, change(depends_on=chosen))


@step(
    'PACHA refuses, naming the circle: "Sexo" would depend on "Lleva cría", which depends on "Sexo"'
)
def _names_circle(world: World) -> bool:
    chosen = world.facts["chosen"]
    assert isinstance(chosen, frozenset)
    circle = world.scene.world.service.list_dependency_circle(
        COORDINATOR, world.field_id(SEX), set(chosen)
    )
    return circle == [SEX, CARRIES, SEX] and any(
        isinstance(each, DependencyCircle) for each in world.errors
    )


@step('"Sexo" keeps depending on the species alone')
def _keeps_species(world: World) -> bool:
    return world.view(SEX).depends_on == (SPECIES,)


@step('Alba, an annotator, answered "Sexo" and "Lleva cría" on sequence RIO07_R1-0260')
def _alba_answered_both(world: World) -> None:
    world.answers(SEX, "Macho", 1)
    world.answers(CARRIES, "Sí", 1)


@step('Celia, a coordinator and an expert, tries to retire "Sexo"')
def _tries_to_retire(world: World) -> None:
    world.errors = world.save(SEX, change(retired=True))


def _dependents_of_sex(world: World) -> list[str]:
    return world.scene.world.service.list_dependent_fields(COORDINATOR, world.field_id(SEX))


@step('PACHA names "Lleva cría" and retires nothing')
def _names_dependent(world: World) -> bool:
    return (
        _dependents_of_sex(world) == [CARRIES]
        and any(isinstance(each, FieldHasCurrentDependents) for each in world.errors)
        and not world.view(SEX).retired
    )


@step('Celia retires "Lleva cría" and then "Sexo"')
def _retires_both(world: World) -> None:
    for name in (CARRIES, SEX):
        assert not world.save(name, change(retired=True))


@step("PACHA shows both fields retired, and Alba's answers to them on RIO07_R1-0260 stay readable")
def _both_retired(world: World) -> bool:
    return all(
        world.view(name).retired and sum(each.answers for each in world.view(name).values) == 1
        for name in (SEX, CARRIES)
    )


@step('Celia, a coordinator, marks "Sexo" as restricted, kept to the coordinators')
def _restricts_sex(world: World) -> None:
    world.errors = world.restrict(SEX)


@step(
    'PACHA names "Lleva cría" and marks nothing, since an answer that an animal carries young'
    " would tell its sex"
)
def _marks_nothing(world: World) -> bool:
    return (
        _dependents_of_sex(world) == [CARRIES]
        and bool(world.errors)
        and world.readers_of(SEX) is FieldReaders.EVERY_MEMBER
    )


@step('Celia marks "Lleva cría" restricted, kept to the coordinators, and then "Sexo"')
def _restricts_both(world: World) -> None:
    before = len(world.scene.acts_from())
    for name in (CARRIES, SEX):
        assert not world.restrict(name)
    world.facts["marks"] = world.scene.acts_from()[before:]


@step("PACHA records both marks with Celia's signature")
def _records_marks(world: World) -> bool:
    marks = world.facts["marks"]
    assert isinstance(marks, list)
    return all(
        world.view(name).readers is FieldReaders.COORDINATORS_ONLY for name in (SEX, CARRIES)
    ) and {record.author for record in marks} == {COORDINATOR}


@step("Alba, an annotator, sees neither field")
def _alba_sees_neither(world: World) -> bool:
    return not any(
        may_answer(world.readers_of(name), frozenset({Role.ANNOTATOR})) for name in (SEX, CARRIES)
    )
