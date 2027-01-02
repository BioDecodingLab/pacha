"""The rules that shape what the queries of the observation fields return (UC-43).

The contract tests read each query over one state, and the scenarios walk the main flows. These
tests cover the rules that neither reaches: which holder of a name answers, what a restricted
field keeps from a person, and what a field's page takes from the rule in force.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.domain import FieldValue, ObservationField
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import names_of, wording_of
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import (
    FieldValueView,
    LocalisedText,
    NameHolder,
    NumberRange,
    ObservationFieldView,
    ThreatProposal,
)
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    FieldReaders,
    InterfaceLanguage,
    ThreatCategory,
    ValueStatus,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from tests.support.field_queries import BURROW, FAR, NEAR
from tests.support.field_restriction_contract import answer_the_field, restrict
from tests.support.field_update_contract import change, text
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    FieldScene,
    draft,
    number_draft,
    value_row,
)
from tests.support.value_tables import species_row, species_table


@pytest.fixture(name="scene")
def fixture_scene(tmp_path: Path) -> Iterator[FieldScene]:
    with FieldScene.open(tmp_path) as scene:
        yield scene


@pytest.fixture(name="burrow")
def fixture_burrow(scene: FieldScene) -> ObservationFieldId:
    return scene.create(
        draft(BURROW, english="Burrow", values=(value_row(NEAR), value_row(FAR))),
        member=COORDINATOR,
    )


def _stored(scene: FieldScene, field: ObservationFieldId) -> ObservationField:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return found


def _value(field: ObservationField, name: str) -> FieldValue:
    return next(each for each in field.values if each.name.original == name)


def _names(text: str) -> frozenset[str]:
    return names_of(wording_of(text, InterfaceLanguage.SPANISH, ()))


def test_the_field_that_she_works_on_does_not_hold_its_own_name(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service

    with pytest.raises(UnknownIdentifierError):
        service.get_name_holder(COORDINATOR, BURROW, burrow)

    assert service.get_name_holder(COORDINATOR, BURROW, None) == NameHolder(
        field=BURROW, value=None, retired=False
    )


def test_a_value_that_stands_holds_a_name_before_one_that_a_merge_replaced(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    stored = _stored(scene, burrow)
    standing = _value(stored, NEAR)
    successor = FieldValueId(uuid.uuid4())
    replaced = dataclasses.replace(
        standing,
        id=FieldValueId(uuid.uuid4()),
        retired=True,
        replaced_by=frozenset({successor}),
        position=0,
    )
    both = dataclasses.replace(stored, values=(replaced, dataclasses.replace(standing, position=9)))

    holder = both.holder_of(_names(NEAR), worked_on=None, scientific_names={})

    assert holder == NameHolder(field=BURROW, value=NEAR, retired=False)


def test_a_species_holds_its_scientific_name_whatever_the_capitals(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    stored = _stored(scene, burrow)
    scientific = {_value(stored, FAR).id: "Puma concolor"}

    holder = stored.holder_of(_names("puma CONCOLOR"), worked_on=None, scientific_names=scientific)

    assert holder == NameHolder(field=BURROW, value=FAR, retired=False)


def test_a_new_field_learns_no_value_of_a_field_that_she_may_not_see(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    restrict(scene.world.service, burrow)

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_name_holder(EXPERT, NEAR, None)

    assert scene.world.service.get_name_holder(COORDINATOR, NEAR, None).value == NEAR


_HIDDEN_READS: dict[str, Callable[[Annotation, ObservationFieldId], object]] = {
    "get_name_holder": lambda service, field: service.get_name_holder(EXPERT, NEAR, field),
    "count_proposals_naming": lambda service, field: service.count_proposals_naming(
        EXPERT, field, None
    ),
    "get_field_as_asked": lambda service, field: service.get_field_as_asked(
        EXPERT, field, change()
    ),
    "get_value_import_result": lambda service, field: service.get_value_import_result(
        EXPERT, field
    ),
    "get_value_change_result": lambda service, field: service.get_value_change_result(
        EXPERT, field
    ),
    "get_removal_summary": lambda service, field: service.get_removal_summary(
        EXPERT, field, FieldValueId(uuid.uuid4())
    ),
}


@pytest.mark.parametrize("read", _HIDDEN_READS.values(), ids=_HIDDEN_READS)
def test_a_restricted_field_keeps_its_values_from_a_person_its_mark_does_not_admit(
    scene: FieldScene,
    burrow: ObservationFieldId,
    read: Callable[[Annotation, ObservationFieldId], object],
) -> None:
    restrict(scene.world.service, burrow)

    with pytest.raises(InvalidInputError):
        read(scene.world.service, burrow)


def test_a_number_fields_page_shows_the_unit_range_and_tolerance_in_force(
    scene: FieldScene,
) -> None:
    scene.create(number_draft("Largo de la cola"))

    page = scene.world.service.get_observation_field_by_name(EXPERT, "Largo de la cola")

    assert (page.unit, page.range, page.tolerance) == (
        "cm",
        NumberRange(lowest=0.0, highest=120.0),
        2.0,
    )


def test_a_field_is_found_by_any_of_its_names_whatever_the_capitals(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service

    page = service.get_observation_field_by_name(EXPERT, "bURROW")

    assert page.field == burrow
    with pytest.raises(UnknownIdentifierError):
        service.get_observation_field_by_name(EXPERT, "   ")


def test_the_listing_counts_retired_values_apart_and_leaves_a_deleted_field_out(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service
    near = _value(_stored(scene, burrow), NEAR)
    gone = scene.create(draft("Rastro"), member=COORDINATOR)
    service.update_observation_field(
        COORDINATOR, burrow, change(retired_values=frozenset({near.id}))
    )

    service.delete_observation_field(COORDINATOR, gone)
    restrict(service, burrow)
    lines = {line.field: line for line in service.list_observation_fields(COORDINATOR)}

    assert gone not in lines
    line = lines[burrow]
    # The coordinator is one of the field's readers, so her line stays open with its counts.
    assert (line.hidden, line.current_values, line.retired_values) == (False, 1, 1)


def test_the_same_readers_move_no_answer(scene: FieldScene, burrow: ObservationFieldId) -> None:
    answer_the_field(scene, burrow)
    service = scene.world.service

    kept = service.get_answers_to_move(COORDINATOR, burrow, FieldReaders.EVERY_MEMBER)
    narrowed = service.get_answers_to_move(COORDINATOR, burrow, FieldReaders.COORDINATORS_ONLY)

    assert (kept.answers, narrowed.answers) == (0, 1)


def test_the_field_as_asked_leaves_out_retired_values_and_puts_the_marked_ones_first(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    stored = _stored(scene, burrow)
    near, far = _value(stored, NEAR), _value(stored, FAR)
    changed = (
        dataclasses.replace(near, retired=True),
        dataclasses.replace(far, shown_first=True),
        dataclasses.replace(
            far,
            id=FieldValueId(uuid.uuid4()),
            name=wording_of("Bajo un tronco", InterfaceLanguage.SPANISH, ()),
            position=0,
            shown_first=False,
        ),
    )

    asked = stored.as_asked(stored.name, changed)

    assert [value.name for value in asked.values] == [FAR, "Bajo un tronco"]


def test_a_new_dependency_that_makes_no_circle_lists_no_name(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    other = scene.create(draft("Huella", values=(value_row("Sí"),)))

    names = scene.world.service.list_dependency_circle(EXPERT, burrow, {other})

    assert names == []


def test_each_person_reads_only_her_own_last_deletion(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service
    near = _value(_stored(scene, burrow), NEAR)

    service.delete_field_value(COORDINATOR, burrow, near.id)

    assert service.get_removal_summary(COORDINATOR, burrow, near.id).removed_value == NEAR
    with pytest.raises(UnknownIdentifierError):
        service.get_removal_summary(EXPERT, burrow, near.id)


def test_an_unchanged_field_is_asked_as_it_is_and_nothing_is_saved(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    before = len(scene.world.outbox.appended)

    asked = scene.world.service.get_field_as_asked(EXPERT, burrow, change())

    assert [value.name for value in asked.values] == [NEAR, FAR]
    assert len(scene.world.outbox.appended) == before


def test_a_value_keeps_its_definition_in_the_language_that_it_was_written_in(
    scene: FieldScene,
) -> None:
    scene.create(draft("Rastro", values=(value_row("Huella", definition="Marca en el suelo"),)))

    page = scene.world.service.get_observation_field_by_name(EXPERT, "Rastro")

    assert page.values[0].definitions == (
        LocalisedText(language=InterfaceLanguage.SPANISH, text="Marca en el suelo"),
    )


def test_the_dependent_fields_are_listed_by_name_whatever_the_capitals(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    for name in ("zanja", "Acceso"):
        scene.create(draft(name, depends_on=frozenset({burrow})), member=COORDINATOR)
        # The later field gets the later identifier, so the rows alone would list «zanja» first.
        scene.world.clock.advance(dt.timedelta(seconds=1))

    names = scene.world.service.list_dependent_fields(EXPERT, burrow)

    assert names == ["Acceso", "zanja"]


def test_each_person_reads_only_her_own_last_merge(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service
    near = _value(_stored(scene, burrow), NEAR)
    renamed = change(texts=(text("name", "A la orilla", value=near.id),))
    service.update_observation_field(COORDINATOR, burrow, renamed)
    stored = _stored(scene, burrow)

    service.merge_values(
        COORDINATOR, burrow, {each.id for each in stored.values}, value_row("Junto al agua")
    )

    result = service.get_value_change_result(COORDINATOR, burrow)
    assert [value.name for value in result.new_values] == ["Junto al agua"]
    assert sorted(value.earlier_names for value in result.old_values) == [(), (NEAR,)]
    with pytest.raises(UnknownIdentifierError):
        service.get_value_change_result(EXPERT, burrow)


def test_a_restricted_fields_page_shows_a_person_outside_its_mark_nothing_that_it_records(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    drafted = number_draft("Largo de la cola", depends_on=frozenset({burrow})).model_copy(
        update={"description": "Desde la base hasta la punta."}
    )
    tail = scene.create(drafted, member=COORDINATOR)
    restrict(scene.world.service, tail)

    page = scene.world.service.get_observation_field(EXPERT, tail)

    assert page == ObservationFieldView(
        field=tail,
        name="Largo de la cola",
        hidden=True,
        name_translations=(),
        description=None,
        kind=None,
        several_values=None,
        answer_granularity=None,
        unit=None,
        range=None,
        tolerance=None,
        depends_on=(BURROW,),
        retired=None,
        fixed=False,
        readers=None,
        values=(),
    )


def test_a_fields_page_shows_what_the_field_and_each_of_its_values_record(
    scene: FieldScene,
) -> None:
    row = value_row(
        "Huella", english="Track", definition="Marca en el suelo.", camtrap_term="track"
    )
    field = scene.create(
        draft(
            "Rastro",
            values=(row,),
            description="Lo que deja el animal.",
            several=True,
            granularity=AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
        ),
        member=COORDINATOR,
    )
    value = _stored(scene, field).values[0].id
    service = scene.world.service
    for written in (
        text("definition", "A mark on the ground.", value=value, english=True),
        text("name", "Pisada", value=value),
        text("name", "Huella de pata", value=value),
    ):
        service.update_observation_field(COORDINATOR, field, change(texts=(written,)))

    page = service.get_observation_field(EXPERT, field)

    assert page == ObservationFieldView(
        field=field,
        name="Rastro",
        hidden=False,
        name_translations=(),
        description="Lo que deja el animal.",
        kind=FieldKind.LIST_OF_VALUES,
        several_values=True,
        answer_granularity=AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
        unit=None,
        range=None,
        tolerance=None,
        depends_on=(),
        retired=False,
        fixed=False,
        readers=FieldReaders.EVERY_MEMBER,
        values=(
            FieldValueView(
                value=value,
                name="Huella de pata",
                earlier_names=("Huella", "Pisada"),
                name_translations=(
                    LocalisedText(language=InterfaceLanguage.ENGLISH, text="Track"),
                ),
                definitions=(
                    LocalisedText(language=InterfaceLanguage.SPANISH, text="Marca en el suelo."),
                    LocalisedText(language=InterfaceLanguage.ENGLISH, text="A mark on the ground."),
                ),
                scientific_name=None,
                camtrap_term="track",
                status=ValueStatus.CURRENT,
                shown_first=False,
                answers=0,
                identified_individually=False,
            ),
        ),
    )


def test_a_value_that_pacha_gave_keeps_its_founding_name_first_among_its_earlier_names(
    scene: FieldScene,
) -> None:
    service = scene.world.service
    field = scene.field_named("Qué hace")
    value = _value(_stored(scene, field), "Corre").id
    held: list[tuple[str, ...]] = []

    for name in ("Corre rápido", "Galopa"):
        written = text("name", name, value=value)
        service.update_observation_field(COORDINATOR, field, change(texts=(written,)))
        page = service.get_observation_field(EXPERT, field)
        held.append(next(each.earlier_names for each in page.values if each.value == value))

    assert held == [("Corre",), ("Corre", "Corre rápido")]


def test_a_name_that_another_field_holds_names_that_field_while_she_works_on_one(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    service = scene.world.service
    other = scene.create(draft("Rastro"), member=COORDINATOR)
    service.update_observation_field(COORDINATOR, other, change(retired=True))

    holder = service.get_name_holder(COORDINATOR, "Rastro", burrow)

    assert holder == NameHolder(field="Rastro", value=None, retired=True)


def test_the_name_of_a_value_is_sought_in_the_field_that_she_works_on_alone(
    scene: FieldScene,
) -> None:
    scene.create(draft("Huella", values=(value_row("Sí"),)), member=COORDINATOR)
    # The later field gets the later identifier, so a search of every field would find the first.
    scene.world.clock.advance(dt.timedelta(seconds=1))
    second = scene.create(draft("Cría presente", values=(value_row("Sí"),)), member=COORDINATOR)

    holder = scene.world.service.get_name_holder(COORDINATOR, "Sí", second)

    assert holder == NameHolder(field="Cría presente", value="Sí", retired=False)


def test_the_field_as_asked_takes_the_name_that_the_change_gives_it(
    scene: FieldScene, burrow: ObservationFieldId
) -> None:
    renamed = change(texts=(text("name", "Guarida"),))

    asked = scene.world.service.get_field_as_asked(EXPERT, burrow, renamed)

    assert asked.name == "Guarida"


def test_the_import_result_shows_the_categories_of_both_lists_that_the_last_table_proposes(
    scene: FieldScene,
) -> None:
    service = scene.world.service
    species = scene.field_named("Especie")
    service.add_field_values(
        EXPERT,
        species,
        species_table(species_row("Oso andino", "Tremarctos ornatus", iucn="VU")),
    )
    last = species_table(
        species_row("Puma", "Puma concolor", iucn="LC", national="VU"),
        species_row("Danta", "Tapirus pinchaque", national="CR"),
        species_row("Venado", "Mazama rufina", iucn="VU"),
    )
    service.add_field_values(EXPERT, species, last)

    proposed = service.get_value_import_result(EXPERT, species).threat_proposals

    assert proposed == (
        ThreatProposal(
            scientific_name="Mazama rufina",
            iucn_category=ThreatCategory.VULNERABLE,
            national_category=None,
        ),
        ThreatProposal(
            scientific_name="Puma concolor",
            iucn_category=ThreatCategory.LEAST_CONCERN,
            national_category=ThreatCategory.VULNERABLE,
        ),
        ThreatProposal(
            scientific_name="Tapirus pinchaque",
            iucn_category=None,
            national_category=ThreatCategory.CRITICALLY_ENDANGERED,
        ),
    )
