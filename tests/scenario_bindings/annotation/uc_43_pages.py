"""The steps of UC-43 that read the list of fields and the page of a field.

The flows are main-list, main-retrieve, V1, V4, E1 and E2.
"""

import uuid

from pacha.annotation.errors import (
    NameAlreadyHeld,
)
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldReaders,
    ValueStatus,
)
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ModelId,
    SequenceId,
)
from tests.scenario_bindings.annotation.uc_43_world import (
    BEHAVIOUR,
    BURROW,
    HEIGHT,
    SEX,
    SPECIES,
    STAGE,
    TAIL,
    World,
    page_of,
    species_draft,
    step,
    unbuilt,
)
from tests.support.answers import insert_proposal
from tests.support.field_update_contract import change, text
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    number_draft,
)

# The list of fields (main-list) and a withdrawal (V1)


@step(
    'the organisation holds PACHA\'s default fields: the species, "Cuántos",'
    ' "Tipo de observación", "Sexo", the life stage and "Qué hace"'
)
def _defaults(world: World) -> None:
    for name in (SPECIES, "Cuántos", "Tipo de observación", SEX, STAGE, BEHAVIOUR):
        world.field_id(name)


@step(
    'the life stage holds adult, juvenile and young, and "Qué hace" holds its twelve'
    " starting values"
)
def _default_values(world: World) -> None:
    assert list(world.values_of(STAGE)) == ["Adulto", "Juvenil", "Cría"]
    assert len(world.values_of(BEHAVIOUR)) == 12


@step("Celia, a coordinator, lists the organisation's observation fields")
def _lists(world: World) -> None:
    world.facts["listed"] = world.scene.world.service.list_observation_fields(COORDINATOR)


@step("PACHA shows each field with the number of its values, current or retired")
def _shows_counts(world: World) -> bool:
    return all(
        item.current_values + item.retired_values
        == len(world.scene.world.rows("SELECT 1 FROM field_value WHERE field = ?", str(item.field)))
        for item in world.facts["listed"]
    )


@step('the life stage shows 3 values, and "Qué hace" shows 12')
def _shows_two_counts(world: World) -> bool:
    listed = world.facts["listed"]
    counts = {each.name: each.current_values for each in listed}
    return (counts[STAGE], counts[BEHAVIOUR]) == (3, 12)


@step('Celia, a coordinator and an expert, starts to create "Largo de la cola"')
def _starts(world: World) -> None:
    world.facts["before"] = world.scene.world.service.list_observation_fields(COORDINATOR)


@step("Celia has typed its name and its unit")
def _types(world: World) -> None:
    # What she types stays on the screen until she saves, so the core receives nothing.
    world.facts["typed"] = number_draft(TAIL)


@step("Celia withdraws before saving")
def _withdraws(world: World) -> None:
    del world.facts["typed"]


@step("PACHA discards what she typed")
def _discarded(world: World) -> bool:
    return not world.scene.world.rows(
        "SELECT 1 FROM observation_field WHERE name LIKE ?", f"%{TAIL}%"
    )


@step("the organisation's fields are as they were")
def _as_before(world: World) -> bool:
    listed = world.scene.world.service.list_observation_fields(COORDINATOR)
    return bool(listed == world.facts["before"])


# The page of a field (main-retrieve, V4)


@step('"Especie" holds "Zorro andino", Lycalopex culpaeus, whose earlier name was "Lobo de páramo"')
def _renamed_fox(world: World) -> None:
    world.add(SPECIES, species_draft("Lobo de páramo", "Lycalopex culpaeus"))
    fox = world.values_of(SPECIES)["Lobo de páramo"]
    world.save(SPECIES, change(texts=(text("name", "Zorro andino", value=fox),)))


@step('"Especie" holds the retired value "Venado", used by 47 answers')
def _retired_deer(world: World) -> None:
    world.add(SPECIES, species_draft("Venado", "Odocoileus virginianus"))
    world.answers(SPECIES, "Venado", 47)
    world.retire(SPECIES, "Venado")


@step('Celia, a coordinator, keeps "Altura de la vegetación" to the coordinators')
def _keeps_height(world: World) -> None:
    world.create(HEIGHT, "Baja", "Media", "Alta")
    assert not world.restrict(HEIGHT)


@step('Celia, a coordinator and an expert, selects "Especie"')
def _selects_species(world: World) -> None:
    world.facts["page"] = world.view(SPECIES)


@step(
    "PACHA shows its names in Spanish and English, what it records, and that one answer takes"
    " one value"
)
def _shows_names(world: World) -> bool:
    page = page_of(world)
    return (
        page.name == SPECIES
        and any(each.text == "Species" for each in page.name_translations)
        and page.kind is FieldKind.SPECIES
        and not page.several_values
    )


@step(
    'PACHA shows its values with their scientific names, "Zorro andino" with its earlier name'
    ' "Lobo de páramo"'
)
def _shows_scientific(world: World) -> bool:
    by_name = {each.name: each for each in page_of(world).values}
    fox = by_name["Zorro andino"]
    return (fox.scientific_name, fox.earlier_names) == ("Lycalopex culpaeus", ("Lobo de páramo",))


@step('PACHA shows the retired "Venado", still readable in its 47 answers')
def _shows_retired(world: World) -> bool:
    deer = next(each for each in page_of(world).values if each.name == "Venado")
    return (deer.status, deer.answers) == (ValueStatus.RETIRED, 47)


@step("PACHA shows how many answers use each value")
def _shows_uses(world: World) -> bool:
    uses = {each.name: each.answers for each in page_of(world).values}
    return (uses["Venado"], uses["Zorro andino"]) == (47, 0)


@step('Irene, an expert, selects "Altura de la vegetación"')
def _irene_selects(world: World) -> None:
    world.facts["page"] = world.view(HEIGHT, EXPERT)


@step("PACHA shows it only as hidden, without its values or their counts")
def _shows_hidden(world: World) -> bool:
    page = page_of(world)
    return page.hidden and page.values == ()


@step('"Qué hace" holds the value "Mira la cámara"')
def _holds_look(world: World) -> None:
    assert "Mira la cámara" in world.values_of(BEHAVIOUR)


@step('Celia, a coordinator and an expert, marks "Mira la cámara" as a value annotators see first')
def _marks_first(world: World) -> None:
    world.facts["before"] = list(world.values_of(BEHAVIOUR))
    world.scene.world.service.mark_values_shown_first(
        COORDINATOR,
        world.field_id(BEHAVIOUR),
        {world.values_of(BEHAVIOUR)["Mira la cámara"]},
    )


@step('PACHA shows "Qué hace" with "Mira la cámara" first and the other values after it')
def _shows_first(world: World) -> bool:
    before = world.facts["before"]
    assert isinstance(before, list)
    others = [each for each in before if each != "Mira la cámara"]
    values = world.view(BEHAVIOUR).values
    return values[0].shown_first and [each.name for each in values] == ["Mira la cámara", *others]


# Names already held (E1)


@step(
    '"Especie" holds the retired value "Venado" and the value "Puma", whose scientific name is'
    " Puma concolor"
)
def _holds_deer_and_puma(world: World) -> None:
    world.add(
        SPECIES,
        species_draft("Venado", "Odocoileus virginianus"),
        species_draft("Puma", "Puma concolor"),
    )
    world.retire(SPECIES, "Venado")


@step('Celia, a coordinator and an expert, adds the value "venado" to "Especie"')
def _adds_deer(world: World) -> None:
    world.add(SPECIES, species_draft("venado", "Mazama americana"))


@step(
    'PACHA says that the retired value "Venado" already holds that name, whatever the capitals,'
    " and adds nothing"
)
def _says_deer_held(world: World) -> bool:
    holder = world.scene.world.service.get_name_holder(
        COORDINATOR, "venado", world.field_id(SPECIES)
    )
    return (
        any(isinstance(each, NameAlreadyHeld) for each in world.errors)
        and (holder.field, holder.value, holder.retired) == (SPECIES, "Venado", True)
        and "venado" not in world.values_of(SPECIES)
    )


@step('Celia gives the name again as "Venado de páramo"')
def _gives_again(world: World) -> None:
    world.add(SPECIES, species_draft("Venado de páramo", "Mazama rufina"))


@step('PACHA adds "Venado de páramo" to "Especie"')
def _added_deer(world: World) -> bool:
    return "Venado de páramo" in world.values_of(SPECIES)


@step('Celia adds the value "Puma andino" with the scientific name Puma concolor')
def _adds_puma(world: World) -> None:
    world.add(SPECIES, species_draft("Puma andino", "Puma concolor"))


@step('PACHA refuses it, since "Puma" already holds that scientific name')
def _refuses_puma(world: World) -> bool:
    holder = world.scene.world.service.get_name_holder(
        COORDINATOR, "Puma concolor", world.field_id(SPECIES)
    )
    return (
        any(isinstance(each, NameAlreadyHeld) for each in world.errors)
        and holder.value == "Puma"
        and "Puma andino" not in world.values_of(SPECIES)
    )


@step(
    'Irene, an expert, adds "Venado del monte" to "Especie" on another computer, and her value'
    " reaches the cloud first"
)
def _irene_adds_first(world: World) -> None:
    other = world.other
    changes = change(added=(species_draft("Venado del monte", "Mazama gouazoubira"),))
    other.world.service.update_observation_field(EXPERT, other.field_named(SPECIES), changes)


@step("Celia's computer has not yet received Irene's value")
def _not_received(world: World) -> None:
    assert "Venado del monte" not in world.values_of(SPECIES)


@step('Celia adds the value "Venado del monte", free on her computer, a few seconds after Irene')
def _celia_adds_late(world: World) -> None:
    before = len(world.scene.acts_from())
    world.add(SPECIES, species_draft("Venado del monte", "Mazama nemorivaga"))
    hers = world.scene.acts_from()[before:]
    world.synchronise()
    world.acts_of_other(0)
    world.scene.world.arrive(*hers)


@step("Celia's value stays in the history, marked not counted")
def _celia_not_counted(world: World) -> bool:
    holder = world.scene.world.service.get_name_holder(
        COORDINATOR, "Venado del monte", world.field_id(SPECIES)
    )
    named = [each for each in world.view(SPECIES).values if each.name == "Venado del monte"]
    return holder.value == "Venado del monte" and [each.scientific_name for each in named] == [
        "Mazama gouazoubira"
    ]


@step("PACHA tells Celia")
def _tells_celia(world: World) -> None:
    del world
    unbuilt("waits for the notice to the author of a change that lost to an earlier arrival")


# What a model proposes (E2)


@step('the model in use for "Especie" proposes "Conejo andino" in 88 sequences')
def _model_proposes(world: World) -> None:
    world.add(SPECIES, species_draft("Conejo andino", "Sylvilagus andinus"))
    model = ModelId(uuid.uuid4())
    found = world.field_id(SPECIES)
    rabbit = world.values_of(SPECIES)["Conejo andino"]
    module = world.scene.world
    for _ in range(88):
        sequence = SequenceId(uuid.uuid4())
        module.give_field_of_a_sequence(sequence, found)
        row = module.rows("SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence))[
            0
        ][0]
        insert_proposal(module, sequence, str(row), (rabbit, 0.9, model))
    module.field_uses.current_models[model] = {found}


@step('270 answers use "Conejo andino"')
def _answers_rabbit(world: World) -> None:
    world.answers(SPECIES, "Conejo andino", 270)


@step('Celia, a coordinator and an expert, retires "Conejo andino" from "Especie"')
def _means_to_retire(world: World) -> None:
    world.facts["rabbit"] = world.values_of(SPECIES)["Conejo andino"]


@step(
    "PACHA warns that the model in use proposes it in 88 sequences, and that those proposals"
    " stay as made"
)
def _warns_proposals(world: World) -> bool:
    rabbit = world.facts["rabbit"]
    count = world.scene.world.service.count_proposals_naming(
        COORDINATOR,
        world.field_id(SPECIES),
        FieldValueId(rabbit),
    )
    return count == 88


@step("Celia confirms")
def _confirms(world: World) -> None:
    if "rabbit" in world.facts:
        world.retire(SPECIES, "Conejo andino")
    else:
        world.scene.world.service.change_field_readers(
            COORDINATOR, world.field_id(BURROW), FieldReaders.COORDINATORS_ONLY
        )


@step('PACHA shows "Conejo andino" retired, still readable in its 270 answers')
def _rabbit_retired(world: World) -> bool:
    rabbit = next(each for each in world.view(SPECIES).values if each.name == "Conejo andino")
    return rabbit.status is ValueStatus.RETIRED and rabbit.answers == 270


@step(
    'the 88 proposals stay as made, and PACHA offers no annotator "Conejo andino" in them from'
    " then on"
)
def _proposals_stay(world: World) -> bool:
    kept = world.scene.world.rows(
        "SELECT COUNT(*) FROM observation_values v JOIN proposal p ON p.id = v.observation"
        " WHERE v.field_value = ?",
        str(world.facts["rabbit"]),
    )
    return kept[0][0] == 88 and world.status_of(SPECIES, "Conejo andino") is ValueStatus.RETIRED


@step("Teo, an ML practitioner, may map the model's category again in Import an external model")
def _may_map_again(world: World) -> bool:
    # A mapping names one of the field's values in use, which the retired value no longer is.
    offered = [
        each.name for each in world.view(SPECIES).values if each.status is ValueStatus.CURRENT
    ]
    return "Conejo andino" not in offered
