"""Unit tests of list_fields_to_answer: what the annotation screen names of her assignment (UC-02).

Each test arranges the annotator's taken batch of two asked fields, a list field and a number
field (tests/support/answers.py), changes the rows that its rule reads, and calls the query on
Annotation's real SQLite file. The query answers the fields that get_next_sequence lists, by the
same rule, so several tests read both queries side by side (UC-02 main steps 1 to 3, V10, E15).
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import FieldToAnswer, LocalisedText, NumberRange
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    FieldReaders,
    InterfaceLanguage,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.values import MultilingualText
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.answers import AnswerScene, given_value
from tests.support.partition_data import give_dependency

_HOUR = dt.timedelta(hours=1)


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        yield scene


def _listed(scene: AnswerScene) -> list[FieldToAnswer]:
    return scene.world.service.list_fields_to_answer(scene.holder, scene.assignment)


def _of(shown: list[FieldToAnswer], field: ObservationFieldId) -> FieldToAnswer:
    (found,) = (each for each in shown if each.field == field)
    return found


def _values_of(shown: FieldToAnswer) -> list[str]:
    return [choice.value for choice in shown.choices]


def _rename(scene: AnswerScene, field: ObservationFieldId, wording: MultilingualText) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET name = ? WHERE id = ?",
            (to_column(wording), str(field)),
        )


def _restrict(scene: AnswerScene, field: ObservationFieldId, readers: FieldReaders) -> None:
    # A coordinator marks a field restricted while the annotator works (UC-02 E15, UC-43 V5).
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?", (readers.value, str(field))
        )


@pytest.fixture(name="two_sequences")
def _two_sequences(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world, sequences=2)
        for sequence in scene.offer.sequences:
            world.media.orders[sequence] = scene.media
        yield scene


def _answer_second_sequence(scene: AnswerScene, value: FieldValueId) -> None:
    # She answers the sequence beside the first, so the first stays next on her screen.
    later = scene.offer.sequences[1]
    track = scene.add_track(later)
    given = (scene.chose(value), given_value(scene.number, "1"))
    scene.record(scene.answer_tracks({track: given}, sequence=later), sequence=later)


def _found_the_organisation(scene: AnswerScene, organisation: OrganisationId = ORGANISATION) -> str:
    # The founding gives the organisation its first version of the consensus rule, which rules
    # at once (A204).
    scene.world.arrive(founding_record(scene.world.clock, organisation=organisation))
    (rule,) = scene.world.rows(
        "SELECT id FROM consensus_rule WHERE organisation = ?", str(organisation)
    )
    return str(rule[0])


def _give_number_setting(
    scene: AnswerScene,
    rule: str,
    *,
    range_text: str,
    unit: str | None = None,
    field: ObservationFieldId | None = None,
) -> None:
    # The setting is a number field's range and tolerance in one version of the rule (A238).
    named = field or scene.number
    with scene.world.own.transaction() as connection:
        if unit is not None:
            connection.execute(
                "INSERT OR REPLACE INTO number_field (id, unit) VALUES (?, ?)", (str(named), unit)
            )
        connection.execute(
            "INSERT INTO number_field_setting (id, range, tolerance, consensus_rule, number_field)"
            " VALUES (?, ?, 2.0, ?, ?)",
            (str(uuid.uuid4()), range_text, rule, str(named)),
        )


def _interval(lowest: float, highest: float | None) -> str:
    return json.dumps({"start": lowest, "end": highest})


def _stop_ruling(scene: AnswerScene, rule: str) -> None:
    # A version that a later signature replaced names no organisation as ruled (A204).
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE consensus_rule SET organisation_ruled = NULL WHERE id = ?", (rule,)
        )


def test_the_query_names_each_field_the_batch_asks_with_its_kind_and_answer_shape(
    scene: AnswerScene,
) -> None:
    shown = _listed(scene)

    listed = _of(shown, scene.listed)
    number = _of(shown, scene.number)
    assert {each.field for each in shown} == {scene.listed, scene.number}
    assert (listed.kind, listed.several_values) == (FieldKind.LIST_OF_VALUES, True)
    assert listed.answer_granularity is AnswerGranularity.ONE_ANSWER_PER_ANIMAL
    assert (number.kind, number.several_values) == (FieldKind.NUMBER, False)


@pytest.mark.parametrize(
    "readers",
    [FieldReaders.COORDINATORS_ONLY, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS],
)
def test_a_field_that_a_coordinator_restricted_from_her_roles_stays_out(
    scene: AnswerScene, readers: FieldReaders
) -> None:
    _restrict(scene, scene.number, readers)

    shown = _listed(scene)
    next_sequence = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert [each.field for each in shown] == [scene.listed]
    assert next_sequence is not None
    assert [status.field for status in next_sequence.fields] == [scene.listed]


def test_a_restricted_field_stays_in_for_a_role_that_its_mark_admits(scene: AnswerScene) -> None:
    scene.world.people.give(scene.holder, Role.ANNOTATOR, Role.EXPERT)
    _restrict(scene, scene.number, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

    shown = _listed(scene)

    assert {each.field for each in shown} == {scene.listed, scene.number}


def test_a_retired_value_stays_out_of_the_choices(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET retired = 1 WHERE id = ?", (str(scene.values[0]),)
        )

    choices = _values_of(_of(_listed(scene), scene.listed))

    assert str(scene.values[0]) not in choices
    assert sorted(choices) == sorted([str(scene.values[1]), str(scene.person)])


def test_a_species_carries_its_scientific_name_and_rank_and_another_value_carries_neither(
    scene: AnswerScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
            ' identified_individually, taxonomic_group, "group")'
            " VALUES (?, 'Tremarctos ornatus', ?, NULL, 0, 0, NULL, NULL)",
            (str(scene.values[0]), TaxonRank.SPECIES.value),
        )

    choices = {c.value: c for c in _of(_listed(scene), scene.listed).choices}

    species = choices[str(scene.values[0])]
    other = choices[str(scene.values[1])]
    assert (species.scientific_name, species.rank) == ("Tremarctos ornatus", TaxonRank.SPECIES)
    assert (other.scientific_name, other.rank) == (None, None)


def test_a_species_of_a_coarser_rank_keeps_its_rank(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
            ' identified_individually, taxonomic_group, "group")'
            " VALUES (?, 'Felidae', ?, NULL, 0, 0, NULL, NULL)",
            (str(scene.values[0]), TaxonRank.FAMILY.value),
        )

    choices = {c.value: c for c in _of(_listed(scene), scene.listed).choices}

    assert choices[str(scene.values[0])].rank is TaxonRank.FAMILY


def test_a_number_field_carries_its_unit_and_the_range_of_the_rule_in_force(
    scene: AnswerScene,
) -> None:
    earlier = _found_the_organisation(scene)
    _give_number_setting(scene, earlier, range_text=_interval(0.0, 50.0), unit="cm")
    # A second founding gives the rule that rules; the first version stops ruling beside it.
    current = _found_the_organisation(scene, OrganisationId(uuid.UUID(int=4)))
    _stop_ruling(scene, earlier)
    _give_number_setting(scene, current, range_text=_interval(0.0, 120.0))

    shown = _listed(scene)

    number = _of(shown, scene.number)
    assert (number.unit, number.range) == ("cm", NumberRange(lowest=0.0, highest=120.0))


def test_a_list_field_carries_no_unit_and_no_range_even_when_a_stray_row_names_it(
    scene: AnswerScene,
) -> None:
    rule = _found_the_organisation(scene)
    _give_number_setting(scene, rule, range_text=_interval(0.0, 5.0), unit="cm", field=scene.listed)

    listed = _of(_listed(scene), scene.listed)

    assert (listed.unit, listed.range) == (None, None)


def test_a_number_field_without_a_setting_in_the_rule_has_a_unit_and_no_range(
    scene: AnswerScene,
) -> None:
    _found_the_organisation(scene)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO number_field (id, unit) VALUES (?, '')", (str(scene.number),)
        )

    number = _of(_listed(scene), scene.number)

    assert (number.unit, number.range) == ("", None)


def test_a_range_without_an_end_is_refused_since_the_screen_shows_both_limits(
    scene: AnswerScene,
) -> None:
    rule = _found_the_organisation(scene)
    _give_number_setting(scene, rule, range_text=_interval(0.0, None), unit="cm")

    with pytest.raises(ValueError, match="no upper limit"):
        _listed(scene)


def test_a_field_follows_the_field_it_depends_on_even_when_its_name_comes_first(
    scene: AnswerScene,
) -> None:
    _rename(scene, scene.listed, wording_of("Especie"))
    _rename(scene, scene.number, wording_of("Cuántos"))
    before = [each.field for each in _listed(scene)]
    give_dependency(scene.world, base=scene.listed, dependent=scene.number)

    after = _listed(scene)

    assert before == [scene.number, scene.listed]
    assert [each.field for each in after] == [scene.listed, scene.number]
    assert _of(after, scene.number).depends_on == (scene.listed,)
    assert _of(after, scene.listed).depends_on == ()


def test_a_dependency_outside_the_batch_is_listed_and_holds_no_field_back(
    scene: AnswerScene,
) -> None:
    outside = ObservationFieldId(uuid.uuid4())
    _rename(scene, scene.listed, wording_of("Especie"))
    _rename(scene, scene.number, wording_of("Cuántos"))
    give_dependency(scene.world, base=outside, dependent=scene.number)

    shown = _listed(scene)

    assert [each.field for each in shown] == [scene.number, scene.listed]
    assert _of(shown, scene.number).depends_on == (outside,)


def test_names_order_without_case_and_accents(scene: AnswerScene) -> None:
    # Raw code points would put «Zorro» before «águila», and the accent alone would put it first.
    _rename(scene, scene.listed, wording_of("Zorro"))
    _rename(scene, scene.number, wording_of("águila"))

    assert [each.field for each in _listed(scene)] == [scene.number, scene.listed]


def test_a_name_and_a_definition_come_as_written_with_their_translations_beside_them(
    scene: AnswerScene,
) -> None:
    translated = MultilingualText(
        "Especie", InterfaceLanguage.SPANISH, {InterfaceLanguage.ENGLISH: "Species"}
    )
    defined = MultilingualText(
        "Avanza al paso.",
        InterfaceLanguage.SPANISH,
        {InterfaceLanguage.ENGLISH: "Moves at a walk."},
    )
    _rename(scene, scene.listed, translated)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET name = ?, definition = ? WHERE id = ?",
            (to_column(wording_of("Camina")), to_column(defined), str(scene.values[0])),
        )

    listed = _of(_listed(scene), scene.listed)

    choice = {c.value: c for c in listed.choices}[str(scene.values[0])]
    other = {c.value: c for c in listed.choices}[str(scene.values[1])]
    assert (listed.name, listed.name_translations) == (
        "Especie",
        (LocalisedText(language=InterfaceLanguage.ENGLISH, text="Species"),),
    )
    assert (choice.name, choice.name_translations) == ("Camina", ())
    assert (choice.definition, choice.definition_translations) == (
        "Avanza al paso.",
        (LocalisedText(language=InterfaceLanguage.ENGLISH, text="Moves at a walk."),),
    )
    assert (other.definition, other.definition_translations) == (None, ())


def test_a_value_shown_first_comes_before_the_others_and_says_so(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET shown_first = 1 WHERE id = ?", (str(scene.person),)
        )

    choices = _of(_listed(scene), scene.listed).choices

    assert [c.value for c in choices] == [
        str(scene.person),
        str(scene.values[0]),
        str(scene.values[1]),
    ]
    assert [c.shown_first for c in choices] == [True, False, False]


def test_her_latest_answer_that_names_a_value_sets_when_she_last_answered_it(
    two_sequences: AnswerScene,
) -> None:
    scene = two_sequences
    first = scene.world.clock.now()
    scene.record(scene.answer(scene.chose(scene.values[0])))
    scene.world.clock.advance(_HOUR)
    second = scene.world.clock.now()
    _answer_second_sequence(scene, scene.values[0])

    choices = {c.value: c for c in _of(_listed(scene), scene.listed).choices}

    assert second > first
    assert choices[str(scene.values[0])].last_answered_at == second
    assert choices[str(scene.values[1])].last_answered_at is None
    assert choices[str(scene.person)].last_answered_at is None


def test_the_query_orders_her_recent_choices_as_get_next_sequence_does(
    two_sequences: AnswerScene,
) -> None:
    scene = two_sequences
    _answer_second_sequence(scene, scene.values[1])
    service = scene.world.service

    shown = _of(_listed(scene), scene.listed)
    next_sequence = service.get_next_sequence(scene.holder, scene.assignment)

    assert next_sequence is not None
    status = {each.field: each for each in next_sequence.fields}[scene.listed]
    # The value she chose lately comes first, and the two others keep the order of the list.
    assert _values_of(shown)[0] == str(scene.values[1])
    assert _values_of(shown) == [c.value for c in status.choices]


def test_the_query_answers_for_a_sequence_she_answered_when_nothing_is_left_to_answer(
    scene: AnswerScene,
) -> None:
    scene.record()

    shown = _listed(scene)

    assert scene.world.service.get_next_sequence(scene.holder, scene.assignment) is None
    assert {each.field for each in shown} == {scene.listed, scene.number}


def test_a_person_the_organisation_does_not_hold_is_refused(scene: AnswerScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_fields_to_answer(PersonId(uuid.uuid4()), scene.assignment)


def test_an_assignment_that_the_store_does_not_hold_is_refused(scene: AnswerScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_fields_to_answer(scene.holder, AssignmentId(uuid.uuid4()))


def test_a_field_that_the_batch_asks_and_the_file_lacks_is_refused(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM observation_field WHERE id = ?", (str(scene.number),))

    with pytest.raises(UnknownIdentifierError, match=str(scene.number)):
        _listed(scene)
