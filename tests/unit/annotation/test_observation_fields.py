"""The rules, the classes, the handlers and the reading of the observation fields (UC-43 Create).

The first group checks the pure rules of ``field_rules`` with their classes and boundary values,
and a property that a name finds its holder in any language and any capitals (I-72). The second
checks the data classes that the command builds. The third checks the refusals of the command,
and the fourth the handlers: the rows that an act gives in any order of its records, what a
record that does not count leaves, and the first change of a field that PACHA gave (UC-43 E1,
E1.1, I-50, C52 of D-1079).
"""

import dataclasses
import datetime as dt
import itertools
import json
import tempfile
import unicodedata
import uuid
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.defaults import DEFAULT_FIELDS
from pacha.annotation.domain import (
    NumberField,
    NumberFieldSetting,
    ObservationField,
    wording_from_json,
    wording_to_json,
)
from pacha.annotation.errors import IndividualFieldAlreadyExists, NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import (
    definition_of,
    holds_name,
    level_for,
    names_of,
    refuse_unfit_draft,
    repeated_value_name,
    wording_of,
)
from pacha.shared_kernel.dtos import LocalisedText, NumberRange, ObservationFieldDraft, ValueDraft
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    FieldReaders,
    LevelOfMeasurement,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import Interval, MultilingualText
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.clock import START, FakeClock
from tests.support.fields import (
    COORDINATOR,
    ENGLISH,
    EXPERT,
    SPANISH,
    FieldScene,
    draft,
    number_draft,
    value_row,
)

_NOW = START


def _wording(text: str, english: str | None = None) -> MultilingualText:
    translations = () if english is None else (LocalisedText(language=ENGLISH, text=english),)
    return wording_of(text, SPANISH, translations)


# The rules.


@pytest.mark.parametrize("kind", list(FieldKind))
def test_a_number_is_measured_on_a_ratio_scale_and_every_other_kind_by_name(
    kind: FieldKind,
) -> None:
    expected = LevelOfMeasurement.RATIO if kind is FieldKind.NUMBER else LevelOfMeasurement.NOMINAL

    assert level_for(kind) is expected


@pytest.mark.parametrize(
    ("held", "wanted"),
    [
        ("Largo de la cola", "largo de la cola"),
        ("Largo de la cola", "LARGO DE LA COLA"),
        ("Largo  de la cola ", "largo de la cola"),
        ("Cría", unicodedata.normalize("NFD", "cría")),
    ],
)
def test_a_name_that_differs_only_in_capitals_spaces_or_accent_form_is_the_same(
    held: str, wanted: str
) -> None:
    assert holds_name(_wording(held), names_of(_wording(wanted)))


def test_a_name_that_differs_by_one_letter_is_free() -> None:
    assert not holds_name(_wording("Largo de la cola"), names_of(_wording("Largo de la colas")))


def test_a_name_in_another_language_of_the_holder_holds_it() -> None:
    holder = _wording("Especie", english="Species")

    assert holds_name(holder, names_of(_wording("Otra", english="species")))


@given(
    text=st.text(alphabet="abcdeñáéíóúü ", min_size=1).filter(lambda text: text.strip() != ""),
    swaps=st.lists(st.booleans(), min_size=64, max_size=64),
    spare=st.sampled_from(["", " ", "  "]),
)
def test_a_name_in_any_capitals_and_accent_form_finds_the_wording_that_holds_it(
    text: str, swaps: list[bool], spare: str
) -> None:
    held = wording_of(text, SPANISH, (LocalisedText(language=ENGLISH, text="another name"),))
    typed = "".join(
        letter.upper() if swap else letter
        for letter, swap in zip(text, itertools.cycle(swaps), strict=False)
    )
    typed = unicodedata.normalize("NFD", typed) + spare

    assert holds_name(held, names_of(wording_of(typed, SPANISH, ())))


def test_a_translation_that_repeats_the_original_language_or_is_empty_is_left_out() -> None:
    wording = wording_of(
        " Largo   de la cola ",
        SPANISH,
        (
            LocalisedText(language=SPANISH, text="otro"),
            LocalisedText(language=ENGLISH, text="   "),
        ),
    )

    assert wording == MultilingualText("Largo de la cola", SPANISH, {})


def test_the_spaces_of_a_translation_collapse_as_those_of_the_original_do() -> None:
    wording = wording_of(
        "Cola", SPANISH, (LocalisedText(language=ENGLISH, text=" Tail   of  the animal "),)
    )

    assert wording.translations == {ENGLISH: "Tail of the animal"}


def test_a_definition_in_the_language_of_the_name_is_the_original() -> None:
    definitions = (
        LocalisedText(language=ENGLISH, text="Sniffs"),
        LocalisedText(language=SPANISH, text="Huele"),
    )

    assert definition_of(SPANISH, definitions) == MultilingualText(
        "Huele", SPANISH, {ENGLISH: "Sniffs"}
    )


def test_definitions_only_in_another_language_take_the_first_as_original() -> None:
    wording = definition_of(SPANISH, (LocalisedText(language=ENGLISH, text="Sniffs"),))

    assert wording == MultilingualText("Sniffs", ENGLISH, {})


def test_no_definition_gives_none() -> None:
    assert definition_of(SPANISH, (LocalisedText(language=SPANISH, text="  "),)) is None


@pytest.mark.parametrize(
    ("rows", "repeated"),
    [
        ([value_row("Baja"), value_row("Alta")], None),
        ([value_row("Baja"), value_row("BAJA")], "BAJA"),
        ([value_row("Baja", english="Low"), value_row("Corta", english="low")], "Corta"),
        ([value_row("Baja"), value_row("  "), value_row(" ")], None),
        ([value_row("Baja"), value_row("Alta"), value_row("baja")], "baja"),
    ],
)
def test_two_values_of_one_field_never_share_a_name_in_any_language(
    rows: list[ValueDraft], repeated: str | None
) -> None:
    assert repeated_value_name(rows) == repeated


def _unfit(name: str, new_field: ObservationFieldDraft) -> tuple[str, ObservationFieldDraft]:
    return name, new_field


_NUMBER = number_draft("Largo de la cola")
_UNFIT_DRAFTS = [
    _unfit("an empty name", draft("  ")),
    _unfit("a second species field", draft("Otra especie", kind=FieldKind.SPECIES)),
    _unfit(
        "an individual field with a list",
        draft("Individuo", kind=FieldKind.INDIVIDUAL, values=(value_row("Uno"),)),
    ),
    _unfit("a list field with a unit", draft("Lista").model_copy(update={"unit": "cm"})),
    _unfit(
        "a list field with a range",
        draft("Lista").model_copy(update={"range": NumberRange(lowest=0.0, highest=1.0)}),
    ),
    _unfit("a list field with a tolerance", draft("Lista").model_copy(update={"tolerance": 1.0})),
    _unfit("a number without its unit", _NUMBER.model_copy(update={"unit": None})),
    _unfit("a number with a blank unit", _NUMBER.model_copy(update={"unit": " "})),
    _unfit("a number without its range", _NUMBER.model_copy(update={"range": None})),
    _unfit("a number without its tolerance", _NUMBER.model_copy(update={"tolerance": None})),
    _unfit("a negative tolerance", _NUMBER.model_copy(update={"tolerance": -0.1})),
    _unfit(
        "a range that runs backwards",
        _NUMBER.model_copy(update={"range": NumberRange(lowest=1.0, highest=0.9)}),
    ),
    _unfit("a number with a list", _NUMBER.model_copy(update={"values": (value_row("Uno"),)})),
    _unfit("a number with several values", _NUMBER.model_copy(update={"values_per_answer": True})),
    _unfit(
        "a number with time ranges",
        _NUMBER.model_copy(
            update={"answer_granularity": AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK}
        ),
    ),
]


@pytest.mark.parametrize(
    "new_field", [d for _, d in _UNFIT_DRAFTS], ids=[n for n, _ in _UNFIT_DRAFTS]
)
def test_a_draft_that_the_screen_never_offers_is_refused(new_field: ObservationFieldDraft) -> None:
    with pytest.raises(InvalidInputError) as raised:
        refuse_unfit_draft(new_field)

    assert raised.value.location == "field"


@pytest.mark.parametrize(
    "new_field",
    [
        draft("Lista", values=(value_row("Uno"),), several=True),
        draft("Individuo", kind=FieldKind.INDIVIDUAL),
        number_draft("Un punto", lowest=5.0, highest=5.0, tolerance=0.0),
    ],
    ids=["a list", "an individual field", "a number whose range is one point"],
)
def test_a_draft_that_the_screen_offers_is_accepted_at_its_boundaries(
    new_field: ObservationFieldDraft,
) -> None:
    refuse_unfit_draft(new_field)


# The classes.


def test_a_list_field_is_version_one_of_a_record_that_is_the_field_itself() -> None:
    new_field = ObservationField.create(
        ORGANISATION,
        draft("Altura", english="Height", description="  Qué tan alta es  ", several=True),
        LevelOfMeasurement.NOMINAL,
        made_at=_NOW,
    )

    assert not isinstance(new_field, NumberField)
    assert new_field.record == RecordId(new_field.id)
    assert (new_field.version, new_field.supersedes, new_field.retired) == (1, None, False)
    assert new_field.name == MultilingualText("Altura", SPANISH, {ENGLISH: "Height"})
    assert new_field.description == MultilingualText("Qué tan alta es", SPANISH, {})
    assert (new_field.several_values, new_field.readers) == (True, FieldReaders.EVERY_MEMBER)
    assert (new_field.fixed, new_field.model_on, new_field.has_standard_column) == (False,) * 3


def test_a_field_without_a_description_has_none() -> None:
    new_field = ObservationField.create(
        ORGANISATION, draft("Altura", description="  "), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )

    assert new_field.description is None


def test_a_number_field_is_the_class_of_its_kind_with_its_unit() -> None:
    new_field = ObservationField.create(
        ORGANISATION, number_draft("Largo", unit=" cm "), LevelOfMeasurement.RATIO, made_at=_NOW
    )

    assert isinstance(new_field, NumberField)
    assert new_field.unit == "cm"
    assert new_field.level_of_measurement is LevelOfMeasurement.RATIO
    assert new_field.body()["unit"] == "cm"


def test_a_field_is_a_number_field_exactly_when_its_kind_is_number() -> None:
    number = ObservationField.create(
        ORGANISATION, number_draft("Largo"), LevelOfMeasurement.RATIO, made_at=_NOW
    )
    list_field = ObservationField.create(
        ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )

    with pytest.raises(ValueError, match="disagree"):
        dataclasses.replace(number, kind=FieldKind.LIST_OF_VALUES)
    with pytest.raises(ValueError, match="disagree"):
        dataclasses.replace(list_field, kind=FieldKind.NUMBER)


def test_a_number_field_cannot_be_created_without_its_unit() -> None:
    with pytest.raises(ValueError, match="unit"):
        ObservationField.create(
            ORGANISATION,
            draft("Largo", kind=FieldKind.NUMBER),
            LevelOfMeasurement.RATIO,
            made_at=_NOW,
        )


def test_the_body_holds_the_whole_field_and_reads_back_as_the_same_wording() -> None:
    dependency = ObservationFieldId(uuid.UUID(int=9))
    new_field = ObservationField.create(
        ORGANISATION,
        draft("Altura", english="Height", depends_on=frozenset({dependency})),
        LevelOfMeasurement.NOMINAL,
        made_at=_NOW,
    )

    body = new_field.body()

    assert wording_from_json(body["name"]) == new_field.name
    assert body["depends_on"] == [str(dependency)]
    assert body["readers"] == FieldReaders.EVERY_MEMBER.value
    assert (body["field"], body["unit"], body["description"]) == (str(new_field.id), None, None)


def test_a_version_never_changes() -> None:
    new_field = ObservationField.create(
        ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        new_field.retired = True  # type: ignore[misc]  # The test shows that a version is frozen.


def test_values_take_the_next_places_and_a_row_without_a_name_is_no_value() -> None:
    new_field = ObservationField.create(
        ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )
    rows = [value_row("Baja", definition="Hasta la rodilla"), value_row(" "), value_row("Alta")]

    added = new_field.add_values(rows, added_at=_NOW, first_position=3)

    assert [(each.name.original, each.position) for each in added] == [("Baja", 3), ("Alta", 4)]
    assert all(each.field == new_field.id and each.added_at == _NOW for each in added)
    assert added[0].definition == MultilingualText("Hasta la rodilla", SPANISH, {})
    assert added[1].definition is None
    assert all(each.record == RecordId(each.id) and not each.retired for each in added)


def test_a_setting_is_its_own_record_with_the_range_and_the_tolerance() -> None:
    rule = RecordId(uuid.UUID(int=4))
    field = ObservationFieldId(uuid.UUID(int=5))

    setting = NumberFieldSetting.create(rule, field, Interval(0.0, 120.0), 2.0, made_at=_NOW)

    assert setting.record == setting.id
    assert setting.body() == {
        "rule": str(rule),
        "field": str(field),
        "lowest": 0.0,
        "highest": 120.0,
        "tolerance": 2.0,
    }


def test_a_value_with_an_empty_camtrap_term_has_none() -> None:
    new_field = ObservationField.create(
        ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )

    (added,) = new_field.add_values([value_row("Baja", camtrap_term="")], added_at=_NOW)

    assert added.camtrap_term is None


def test_the_body_of_a_value_holds_the_whole_value() -> None:
    new_field = ObservationField.create(
        ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )
    (added,) = new_field.add_values(
        [value_row("Baja", definition="Hasta la rodilla", camtrap_term="low")], added_at=_NOW
    )

    body = dataclasses.replace(added, shown_first=True, retired=True).body()

    assert body["value"] == str(added.id)
    assert body["field"] == str(new_field.id)
    assert (body["shown_first"], body["retired"], body["camtrap_term"]) == (True, True, "low")
    assert wording_from_json(body["name"]) == added.name
    assert wording_from_json(body["definition"]) == added.definition


# The command's refusals.


def test_a_name_that_another_field_holds_in_another_language_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        with pytest.raises(NameAlreadyHeld, match="«Especie»"):
            scene.create(draft("Altura", english="Species"))

        assert not scene.world.outbox.appended


@pytest.mark.parametrize("typed", ["ESPECIE", "  especie ", "Etapa  de  desarrollo"])
def test_the_capitals_and_the_spaces_of_a_held_name_do_not_matter(
    tmp_path: Path, typed: str
) -> None:
    with FieldScene.open(tmp_path) as scene, pytest.raises(NameAlreadyHeld):
        scene.create(draft(typed))


def test_a_retired_field_keeps_its_name(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET retired = 1")

        with pytest.raises(NameAlreadyHeld):
            scene.create(draft("Sexo"))


def test_two_values_of_the_draft_may_not_share_a_name(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene, pytest.raises(NameAlreadyHeld):
        scene.create(draft("Altura", values=(value_row("Baja"), value_row("baja"))))


def test_a_second_individual_field_is_refused_and_the_first_stays(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(draft("Individuo", kind=FieldKind.INDIVIDUAL))
        before = database_digest(scene.world.own.connection)

        with pytest.raises(IndividualFieldAlreadyExists):
            scene.create(draft("Otro individuo", kind=FieldKind.INDIVIDUAL))

        assert database_digest(scene.world.own.connection) == before
        assert len(scene.world.outbox.appended) == 1


def test_an_individual_field_does_not_stop_a_field_of_another_kind(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(draft("Individuo", kind=FieldKind.INDIVIDUAL))

        scene.create(draft("Pelaje"))

        assert "Pelaje" in scene.names_of("observation_field")


def test_a_draft_that_the_screen_never_offers_is_refused_before_anything_is_saved(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        before = database_digest(scene.world.own.connection)

        with pytest.raises(InvalidInputError):
            scene.create(draft("Otra especie", kind=FieldKind.SPECIES))

        assert database_digest(scene.world.own.connection) == before
        assert not scene.world.outbox.appended


def test_a_number_field_of_an_organisation_without_a_rule_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.world.people.organisation = OrganisationId(uuid.UUID(int=99))

        with pytest.raises(UnknownIdentifierError):
            scene.create(number_draft("Largo de la cola"))

        assert not scene.world.outbox.appended


def test_a_person_the_people_view_does_not_know_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene, pytest.raises(UnknownIdentifierError):
        scene.create(draft("Altura"), member=PersonId(uuid.UUID(int=99)))


def test_one_act_holds_the_field_the_setting_and_each_value_in_the_order_of_the_design(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))

        kinds = [[record.type for record in act] for act in scene.world.outbox.appended]

        assert kinds == [
            ["ObservationField", "NumberFieldSetting"],
            ["ObservationField", "FieldValue", "FieldValue"],
        ]


def test_the_author_sees_her_field_at_once(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        identifier = scene.create(number_draft("Largo de la cola"), member=COORDINATOR)

        rows = scene.world.rows(
            "SELECT json_extract(name, '$.original'), kind, retired, readers"
            " FROM observation_field WHERE id = ?",
            str(identifier),
        )

        assert rows == [("Largo de la cola", "number", 0, "every member")]


# The handlers.


def _shown(scene: FieldScene) -> list[list[tuple[object, ...]]]:
    # What the module shows of the fields, without the arrival stamps that differ with the order.
    return [
        scene.world.rows(statement)
        for statement in (
            "SELECT id, name, kind, retired FROM observation_field ORDER BY id",
            "SELECT depends_on, dependents FROM observation_field_dependents ORDER BY 1, 2",
            "SELECT id, unit FROM number_field ORDER BY id",
            (
                "SELECT id, range, tolerance, consensus_rule, number_field"
                " FROM number_field_setting ORDER BY id"
            ),
            "SELECT id, name, definition, added_at, field, position FROM field_value ORDER BY id",
        )
    ]


_FOUNDING = founding_record(FakeClock())


def _author_records(folder: Path, new_field: ObservationFieldDraft) -> list[Record]:
    with FieldScene.open(folder, founding=_FOUNDING) as author:
        author.create(new_field)
        return author.acts_from(0)


@pytest.mark.parametrize(
    "new_field",
    [
        number_draft("Largo de la cola"),
        draft("Altura", values=(value_row("Baja", english="Low"), value_row("Alta"))),
    ],
    ids=["a field and its setting", "a field and its values"],
)
def test_an_act_gives_the_same_rows_on_another_computer_in_any_order_of_its_records(
    tmp_path: Path, new_field: ObservationFieldDraft
) -> None:
    records = _author_records(tmp_path / "author", new_field)
    results = []
    for index, order in enumerate(itertools.permutations(records)):
        with FieldScene.open(tmp_path / str(index), founding=_FOUNDING) as other:
            other.world.arrive(*order)
            results.append(_shown(other))

    assert all(shown == results[0] for shown in results)
    assert len(results[0][0]) == len(DEFAULT_FIELDS) + 1


def test_a_record_handled_twice_changes_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"),)))
        records = scene.acts_from(0)
        scene.world.arrive(*records)
        once = database_digest(scene.world.own.connection)

        scene.hand_again()

        assert database_digest(scene.world.own.connection) == once


def test_a_record_that_arrives_not_counted_leaves_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        given = (scene.names_of("observation_field"), scene.names_of("field_value"))
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"),)))

        scene.world.arrive(*scene.acts_from(0), verdict=Verdict.NOT_COUNTED)

        assert scene.world.rows("SELECT COUNT(*) FROM field_version") == [(0,)]
        assert scene.world.rows("SELECT COUNT(*) FROM number_field_setting") == [(0,)]
        assert (scene.names_of("observation_field"), scene.names_of("field_value")) == given


def test_a_value_that_arrives_not_counted_leaves_its_field_showing_without_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(draft("Altura", values=(value_row("Baja"),)))
        field, value = scene.acts_from(0)
        scene.world.arrive(field)

        scene.world.arrive(value, verdict=Verdict.NOT_COUNTED)

        assert "Altura" in scene.names_of("observation_field")
        assert "Baja" not in scene.names_of("field_value")


@pytest.mark.parametrize("number", [True, False], ids=["a number field", "a list field"])
def test_a_creation_that_loses_its_name_after_it_showed_leaves_no_row_of_its_own(
    tmp_path: Path, *, number: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        needs_species = frozenset({species})
        mine = scene.create(
            number_draft("Largo", depends_on=needs_species)
            if number
            else draft("Largo", values=(value_row("Corto"),), depends_on=needs_species)
        )
        rival = scene.written_elsewhere(draft("LARGO"))

        scene.world.arrive(*rival)

        for statement in (
            "SELECT id FROM observation_field WHERE id = ?",
            "SELECT id FROM number_field WHERE id = ?",
            "SELECT id FROM number_field_setting WHERE number_field = ?",
            "SELECT dependents FROM observation_field_dependents WHERE dependents = ?",
            "SELECT id FROM field_value WHERE field = ?",
        ):
            assert scene.world.rows(statement, str(mine)) == [], statement


def test_a_creation_that_arrives_after_a_pacha_name_loses_it_with_its_values_and_setting(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        given = (scene.names_of("observation_field"), scene.names_of("field_value"))
        records = [
            *scene.written_elsewhere(number_draft("Especie")),
            *scene.written_elsewhere(draft("Sexo", values=(value_row("Baja"),))),
        ]

        scene.world.arrive(*records)

        assert scene.world.rows(
            "SELECT counts FROM field_version WHERE record_type = 'ObservationField'"
        ) == [(0,), (0,)]
        assert scene.world.rows("SELECT COUNT(*) FROM number_field_setting") == [(0,)]
        assert (scene.names_of("observation_field"), scene.names_of("field_value")) == given


def test_a_creation_that_waits_counts_for_its_author_until_the_name_is_taken_first(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        mine = scene.create(draft("Altura de la vegetación"))
        theirs = scene.written_elsewhere(draft("ALTURA DE LA VEGETACIÓN"))
        waiting = scene.world.rows("SELECT counts FROM field_version WHERE entity = ?", str(mine))

        scene.world.arrive(*theirs)

        assert waiting == [(1,)]
        assert scene.world.rows("SELECT id FROM observation_field WHERE id = ?", str(mine)) == []
        assert scene.world.rows(
            "SELECT json_extract(name, '$.original') FROM observation_field WHERE id = ?",
            str(theirs[0].identifier),
        ) == [("ALTURA DE LA VEGETACIÓN",)]
        assert scene.world.rows("SELECT counts FROM field_version WHERE entity = ?", str(mine)) == [
            (0,)
        ]


def test_a_second_individual_field_that_arrives_later_does_not_count(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        first = scene.written_elsewhere(draft("Individuo", kind=FieldKind.INDIVIDUAL))
        second = scene.written_elsewhere(draft("Individuos", kind=FieldKind.INDIVIDUAL))

        scene.world.arrive(*first, *second)

        judged = {
            str(entity): counts
            for entity, counts in scene.world.rows(
                "SELECT entity, counts FROM field_version WHERE record_type = 'ObservationField'"
            )
        }
        assert judged == {str(first[0].identifier): 1, str(second[0].identifier): 0}
        assert scene.world.rows(
            "SELECT json_extract(name, '$.original') FROM observation_field"
            " WHERE kind = 'individual'"
        ) == [("Individuo",)]


def test_the_first_change_of_a_field_that_pacha_gave_replaces_the_field_itself(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        reading = FieldReads(scene.world.own.connection).find(sex)
        assert reading is not None
        renamed = dataclasses.replace(
            reading,
            name=_wording("Sexo biológico", "Biological sex"),
            version=reading.version + 1,
            record=RecordId(new_record_id(_NOW)),
            supersedes=None,
        )
        record = Record(
            identifier=renamed.record,
            type=ObservationField.record_type,
            version=1,
            author=EXPERT,
            key=scene.world.key,
            time=_NOW,
            superseded_record=renamed.supersedes,
            body=renamed.body(),
        )

        scene.world.arrive(record)

        again = FieldReads(scene.world.own.connection).find(sex)
        assert again is not None
        assert again.name == renamed.name
        assert (again.version, again.record, again.supersedes) == (2, renamed.record, None)
        assert [each.name.original for each in again.values] == ["Macho", "Hembra"]


# The reading.


def test_the_reading_gives_the_values_in_order_the_dependencies_and_the_version(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        identifier = scene.create(
            draft(
                "Altura",
                values=(value_row("Baja", definition="Hasta la rodilla"), value_row("Alta")),
                depends_on=frozenset({species}),
            )
        )

        reading = FieldReads(scene.world.own.connection).find(identifier)
        assert reading is not None
        species_reading = FieldReads(scene.world.own.connection).find(species)
        assert species_reading is not None

        assert [each.name.original for each in reading.values] == ["Baja", "Alta"]
        assert [each.position for each in reading.values] == [0, 1]
        assert reading.depends_on == frozenset({species})
        assert reading.record == RecordId(identifier)
        assert (reading.version, reading.answers, reading.dependents) == (1, 0, frozenset())
        assert identifier in species_reading.dependents


def test_the_reading_gives_every_attribute_that_the_rows_and_the_versions_hold(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        made = scene.written_elsewhere(
            draft(
                "Pelaje",
                english="Fur",
                description="Cómo es el pelo",
                several=True,
                granularity=AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
                depends_on=frozenset({species}),
                values=(
                    value_row(
                        "Corto",
                        english="Short",
                        definition="Menos de dos dedos",
                        camtrap_term="short",
                    ),
                    value_row("Largo"),
                ),
            )
        )
        field_record, short_record, _ = made
        scene.world.arrive(*made)
        field = ObservationFieldId(uuid.UUID(str(field_record.identifier)))
        later_field = scene.later_version(
            field,
            at=_NOW,
            becoming=lambda each: dataclasses.replace(
                each, retired=True, readers=FieldReaders.COORDINATORS_ONLY
            ),
            # Only a coordinator's version may restrict the field (UC-43 V5, QA-5).
            author=COORDINATOR,
        )
        later_short = short_record.model_copy(
            update={
                "identifier": RecordId(new_record_id(_NOW)),
                "superseded_record": short_record.identifier,
                "body": {**short_record.body, "version": 2, "shown_first": True, "retired": True},
            }
        )
        scene.world.arrive(later_field, later_short)
        model = ModelId(uuid.UUID(int=31))
        with scene.world.own.transaction() as connection:
            # Models and datasets decides these two columns, and no record of this task writes them,
            # so the test sets them as the reaction to a record of that module would (D-1056).
            connection.execute(
                "UPDATE observation_field SET model_on = 1, models = ? WHERE id = ?",
                (json.dumps([str(model)]), str(field)),
            )

        reading = FieldReads(scene.world.own.connection).find(field)

        assert reading is not None
        assert (reading.name, reading.description) == (
            _wording("Pelaje", "Fur"),
            _wording("Cómo es el pelo"),
        )
        assert (reading.kind, reading.level_of_measurement) == (
            FieldKind.LIST_OF_VALUES,
            LevelOfMeasurement.NOMINAL,
        )
        assert (reading.several_values, reading.answer_granularity) == (
            True,
            AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
        )
        assert (reading.retired, reading.readers) == (True, FieldReaders.COORDINATORS_ONLY)
        assert (reading.model_on, reading.models) == (True, frozenset({model}))
        assert (reading.fixed, reading.camtrap_column, reading.organisation) == (
            False,
            None,
            ORGANISATION,
        )
        assert (reading.version, reading.record, reading.supersedes) == (
            2,
            later_field.identifier,
            field_record.identifier,
        )
        short, long = reading.values
        assert (short.name, short.definition, short.camtrap_term) == (
            _wording("Corto", "Short"),
            _wording("Menos de dos dedos"),
            "short",
        )
        assert (short.shown_first, short.retired, short.position) == (True, True, 0)
        assert short.added_at == dt.datetime.fromisoformat(str(short_record.body["added_at"]))
        assert (short.version, short.record, short.supersedes) == (
            2,
            later_short.identifier,
            short_record.identifier,
        )
        assert (long.definition, long.camtrap_term, long.shown_first, long.retired) == (
            None,
            None,
            False,
            False,
        )
        assert (long.position, long.version, long.supersedes) == (1, 1, None)


def test_the_reading_of_a_field_that_pacha_gave_keeps_its_fixed_mark_and_its_column(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        reading = FieldReads(scene.world.own.connection).find(scene.field_named("Cuántos"))

        assert isinstance(reading, NumberField)
        assert (reading.fixed, reading.camtrap_column, reading.unit) == (True, "count", "")
        assert (reading.kind, reading.level_of_measurement, reading.several_values) == (
            FieldKind.NUMBER,
            LevelOfMeasurement.RATIO,
            False,
        )
        assert (reading.version, reading.supersedes) == (1, None)


def test_the_reading_of_a_number_field_gives_its_unit(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.create(number_draft("Largo de la cola", unit="cm"))

        reading = FieldReads(scene.world.own.connection).find(scene.field_named("Largo de la cola"))

        assert isinstance(reading, NumberField)
        assert reading.unit == "cm"


def test_the_reading_gives_a_value_in_the_version_in_force(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field, value = scene.written_elsewhere(draft("Altura", values=(value_row("Baja"),)))
        scene.world.arrive(field, value)
        renamed = value.model_copy(
            update={
                "identifier": RecordId(new_record_id(_NOW)),
                "superseded_record": value.identifier,
                "body": {
                    **value.body,
                    "version": 2,
                    "name": wording_to_json(_wording("Más baja")),
                },
            }
        )

        scene.world.arrive(renamed)

        reading = FieldReads(scene.world.own.connection).find(
            ObservationFieldId(uuid.UUID(str(field.identifier)))
        )
        assert reading is not None
        (shown,) = reading.values
        assert (shown.name.original, shown.version, shown.record) == (
            "Más baja",
            2,
            renamed.identifier,
        )


def test_the_reading_counts_the_answers_of_the_field_and_no_other(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex, species = scene.field_named("Sexo"), scene.field_named("Especie")
        sequence = SequenceId(uuid.UUID(int=7))
        scene.world.give_field_of_a_sequence(sequence, sex)
        scene.world.give_field_of_a_sequence(sequence, species)
        (row,) = scene.world.rows("SELECT id FROM field_of_a_sequence WHERE field = ?", str(sex))
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', ?, NULL, NULL, ?, ?, NULL)",
                (str(uuid.uuid4()), _NOW.isoformat(), str(sequence), str(row[0])),
            )
        reads = FieldReads(scene.world.own.connection)

        counted = [reads.find(each) for each in (sex, species)]

        assert [reading.answers for reading in counted if reading is not None] == [1, 0]


def _holder_of(
    scene: FieldScene, name: str, excluding: ObservationFieldId | None
) -> ObservationField | None:
    # pylint: disable-next=protected-access  # The update command, built later, calls this finder.
    return scene.world.service._find_holder(_wording(name), excluding)  # noqa: SLF001  # The update command calls it.


def test_the_holder_of_a_name_is_found_unless_it_is_the_field_that_asks(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")

        holder = _holder_of(scene, "especie", None)
        own_name = _holder_of(scene, "especie", species)

        assert holder is not None
        assert holder.id == species
        assert own_name is None


def test_the_reading_of_a_missing_field_is_none_and_the_service_refuses_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        missing = ObservationFieldId(uuid.UUID(int=77))

        assert FieldReads(scene.world.own.connection).find(missing) is None
        with pytest.raises(UnknownIdentifierError):
            # pylint: disable-next=protected-access  # The queries of later tasks call this finder.
            scene.world.service._find_observation_field(missing)  # noqa: SLF001  # The same reason.


@settings(max_examples=25, deadline=None)
@given(name=st.text(alphabet="abcdefghij ", min_size=1).filter(lambda text: text.strip() != ""))
def test_a_name_in_any_language_and_any_capitals_finds_the_field_that_holds_it(name: str) -> None:
    # Each example opens a world of its own, in a folder of its own, since Hypothesis repeats the
    # test body and a function-scoped fixture would share one world between the examples.
    with tempfile.TemporaryDirectory() as folder, FieldScene.open(Path(folder)) as scene:
        english = f"{name.strip()} in english"
        created = scene.create(draft("Mi campo", english=english))
        reads = FieldReads(scene.world.own.connection)

        holder = reads.find_holder(wording_of(english.upper(), ENGLISH, ()), None)
        free = reads.find_holder(wording_of(english.upper(), ENGLISH, ()), created)

        assert holder is not None
        assert holder.id == created
        assert free is None
