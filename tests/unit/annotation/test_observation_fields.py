"""The rules, the classes, the handlers and the reading of the observation fields (UC-43 Create).

The first group checks the pure rules of ``field_rules`` with their classes and boundary values,
and a property that a name finds its holder in any language and any capitals (I-72). The second
checks the data classes that the command builds. The third checks the refusals of the command,
and the fourth the handlers: the rows that an act gives in any order of its records, what a
record that does not count leaves, and the first change of a field that PACHA gave (UC-43 E1,
E1.1, I-50, C52 of D-1079).
"""

import dataclasses
import itertools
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
)
from pacha.annotation.errors import IndividualFieldAlreadyExists, NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_records import (
    FieldValueHandler,
    NumberFieldSettingHandler,
    ObservationFieldHandler,
)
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
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, RecordId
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
    assert new_field.body()["unit"] == "cm"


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


# The command's refusals.


def test_a_name_that_another_field_holds_in_another_language_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        with pytest.raises(NameAlreadyHeld):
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

        handler: dict[
            str,
            type[ObservationFieldHandler | FieldValueHandler | NumberFieldSettingHandler],
        ] = {
            "ObservationField": ObservationFieldHandler,
            "FieldValue": FieldValueHandler,
            "NumberFieldSetting": NumberFieldSettingHandler,
        }
        with scene.world.own.transaction():
            for arrived in scene.world.history.arrivals.values():
                if arrived.record.type in handler:
                    handler[arrived.record.type](scene.world.own).handle(
                        arrived.record, arrived.key
                    )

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
        assert (again.version, again.record) == (2, renamed.record)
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
