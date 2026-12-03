"""Integration test of list_fields_to_answer over the rows that a real founding writes (D-1098).

The founding subscriber writes the six default fields of an organisation and the starting values of
its four list fields, each name and definition as a wording with its English translation (D-807,
D-808). A batch that asks all six fields then reads back through the query as the annotation
screen of UC-02 will show it, without a row that the test wrote by hand.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.defaults import DEFAULT_FIELDS, FieldRole
from pacha.shared_kernel.dtos import FieldToAnswer, LocalisedText
from pacha.shared_kernel.enumerations import AnswerGranularity, FieldKind, InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import AssignmentId, ObservationFieldId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.take import Scene

_ENGLISH = InterfaceLanguage.ENGLISH


def _field_of(founding: uuid.UUID, role: FieldRole) -> ObservationFieldId:
    # The subscriber derives each default field's identifier from the founding record and the
    # field's role (C52 of D-1079).
    return ObservationFieldId(uuid.uuid5(founding, f"annotation: observation field: {role.value}"))


@pytest.fixture(name="founded")
def _founded(tmp_path: Path) -> Iterator[tuple[PartitionWorld, PersonId, AssignmentId]]:
    with PartitionWorld.open(tmp_path) as world:
        founding = founding_record(world.clock)
        world.arrive(founding)
        asked = tuple(_field_of(founding.identifier, each.role) for each in DEFAULT_FIELDS)
        scene = Scene(world)
        holder = scene.person("annotator", Role.ANNOTATOR)
        offer = scene.annotation_batch(sequences=1, founded=asked)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(holder, offer.batch)
        yield world, holder, AssignmentId(scene.written()[-1].identifier)


def _named(shown: list[FieldToAnswer], name: str) -> FieldToAnswer:
    (found,) = (each for each in shown if each.name == name)
    return found


def test_the_six_default_fields_come_after_the_species_that_three_of_them_depend_on(
    founded: tuple[PartitionWorld, PersonId, AssignmentId],
) -> None:
    world, holder, assignment = founded

    shown = world.service.list_fields_to_answer(holder, assignment)

    # By name alone «Cuántos» would come first. The count, the life stage and the sex each wait
    # for the species (A66, D-805), which comes first among the fields that wait for nothing,
    # and the others then follow by name.
    assert [each.name for each in shown] == [
        "Especie",
        "Cuántos",
        "Etapa de desarrollo",
        "Qué hace",
        "Sexo",
        "Tipo de observación",
    ]
    assert _named(shown, "Cuántos").depends_on == (_named(shown, "Especie").field,)


def test_a_default_field_reads_back_with_its_english_name_and_its_shape(
    founded: tuple[PartitionWorld, PersonId, AssignmentId],
) -> None:
    world, holder, assignment = founded

    shown = world.service.list_fields_to_answer(holder, assignment)

    behaviour = _named(shown, "Qué hace")
    assert behaviour.kind is FieldKind.LIST_OF_VALUES
    assert behaviour.several_values is True
    assert _named(shown, "Especie").kind is FieldKind.SPECIES
    assert behaviour.answer_granularity is AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK
    assert behaviour.name_translations == (LocalisedText(language=_ENGLISH, text="Behaviour"),)


def test_the_twelve_behaviours_come_with_their_definitions_in_both_languages(
    founded: tuple[PartitionWorld, PersonId, AssignmentId],
) -> None:
    world, holder, assignment = founded

    shown = world.service.list_fields_to_answer(holder, assignment)

    choices = {each.name: each for each in _named(shown, "Qué hace").choices}
    walks = choices["Camina"]
    assert len(choices) == 12
    assert walks.definition == "Avanza al paso."
    assert walks.definition_translations == (
        LocalisedText(language=_ENGLISH, text="Moves at a walk."),
    )
    assert walks.name_translations == (LocalisedText(language=_ENGLISH, text="Walks"),)
    assert (walks.scientific_name, walks.rank) == (None, None)


def test_the_count_has_an_empty_unit_and_no_range_before_a_rule_sets_one(
    founded: tuple[PartitionWorld, PersonId, AssignmentId],
) -> None:
    world, holder, assignment = founded

    count = _named(world.service.list_fields_to_answer(holder, assignment), "Cuántos")

    assert (count.kind, count.unit, count.range) == (FieldKind.NUMBER, "", None)
    assert count.choices == ()
