"""The command update_observation_field through the service and the real file (UC-43 Update).

Each test saves a change as an expert or a coordinator and reads back the rows that the module's
subscriber derived from the records (D-1056), and each refusal checks that nothing was written.
The first group checks each kind of change, the second each refusal with its boundary values, and
the third the order in which the refusals apply (the sequence diagram of the operation).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.domain import ObservationField
from pacha.annotation.errors import (
    DependencyCircle,
    FieldChangedMeanwhile,
    FieldHasCurrentDependents,
    NameAlreadyHeld,
)
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel.dtos import ObservationFieldChange, ValueDraft
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.annotation_founding import founding_record
from tests.support.clock import FakeClock
from tests.support.field_update_contract import (
    arrives_changed,
    change,
    read_field,
    text,
    two_computers,
)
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

_FOUNDING = founding_record(FakeClock())
_BEHAVIOUR = "Qué hace"


def _save(
    scene: FieldScene,
    field: ObservationFieldId,
    changes: ObservationFieldChange,
    *,
    member: PersonId = EXPERT,
) -> list[Record]:
    # The records of the act, in the order that the service wrote them.
    before = len(scene.world.outbox.appended)
    scene.world.service.update_observation_field(member, field, changes)
    return scene.acts_from(before)


def _read(scene: FieldScene, field: ObservationFieldId) -> ObservationField:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return found


def _value(reading: ObservationField, name: str) -> FieldValueId:
    return next(each.id for each in reading.values if each.name.original == name)


def _species_row(name: str, scientific: str, guild: str | None = None) -> ValueDraft:
    return value_row(name).model_copy(
        update={"scientific_name": scientific, "feeding_guild": guild}
    )


def _refused(scene: FieldScene) -> int:
    # What a refusal must leave as it was: the acts that the outbox took.
    return len(scene.world.outbox.appended)


# Each kind of change.


def test_a_rename_makes_the_next_version_and_the_history_keeps_the_earlier_name(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", english="Height"))
        first = _read(scene, field).record

        (record,) = _save(scene, field, change(texts=(text("name", "Altura del pasto"),)))

        reading = _read(scene, field)
        assert reading.name.original == "Altura del pasto"
        assert reading.name.translations == {ENGLISH: "Height"}
        assert (reading.version, reading.record) == (2, record.identifier)
        assert record.superseded_record == first
        history = scene.world.rows(
            "SELECT json_extract(body, '$.name.original') FROM field_version WHERE entity = ?"
            " ORDER BY number",
            str(field),
        )
        assert history == [("Altura",), ("Altura del pasto",)]


def test_a_translation_is_added_replaced_and_removed_by_writing_it_again(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))

        _save(scene, field, change(texts=(text("name", "Height", english=True),)))
        added = _read(scene, field).name.translations
        _save(scene, field, change(texts=(text("name", "Plant height", english=True),)))
        replaced = _read(scene, field).name.translations
        _save(scene, field, change(texts=(text("name", " ", english=True),)))

        assert added == {ENGLISH: "Height"}
        assert replaced == {ENGLISH: "Plant height"}
        assert _read(scene, field).name.translations == {}


def test_a_description_is_written_for_a_field_that_has_none(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))

        _save(scene, field, change(texts=(text("description", "Junto a la cámara"),)))

        assert _read(scene, field).description == wording_of("Junto a la cámara", SPANISH, ())


def test_the_first_change_of_a_field_that_pacha_gave_replaces_no_record(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")

        (first,) = _save(scene, sex, change(texts=(text("name", "Sexo biológico"),)))
        (second,) = _save(scene, sex, change(texts=(text("name", "Sexo del animal"),)))

        assert first.superseded_record is None
        assert first.body["version"] == 2
        assert second.superseded_record == first.identifier
        assert _read(scene, sex).name.original == "Sexo del animal"


def test_values_she_adds_take_the_next_places_and_the_time_of_the_act(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        behaviour = scene.field_named(_BEHAVIOUR)
        held = len(_read(scene, behaviour).values)
        scene.world.clock.advance(dt.timedelta(minutes=7))

        records = _save(
            scene,
            behaviour,
            change(
                added=(
                    value_row("Se revuelca", english="Wallows"),
                    value_row(" "),
                    value_row("Se rasca"),
                )
            ),
        )

        reading = _read(scene, behaviour)
        added = reading.values[held:]
        assert [(each.name.original, each.position) for each in added] == [
            ("Se revuelca", held),
            ("Se rasca", held + 1),
        ]
        assert all(each.added_at == scene.world.clock.current for each in added)
        assert not any(each.retired or each.shown_first for each in added)
        assert [each.type for each in records] == ["FieldValue", "FieldValue"]
        assert _read(scene, behaviour).version == 1


def test_a_value_is_renamed_defined_and_retired_in_versions_of_its_own(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(
            draft("Altura", values=(value_row("Baja"), value_row("Media"), value_row("Alta")))
        )
        reading = _read(scene, field)
        low, medium, high = (each.id for each in reading.values)

        records = _save(
            scene,
            field,
            change(
                texts=(
                    text("name", "Muy baja", value=low),
                    text("definition", "Hasta la rodilla", value=low),
                    text("name", "Rastrera", value=medium),
                ),
                retired_values=frozenset({high, medium}),
            ),
        )

        after = {each.id: each for each in _read(scene, field).values}
        assert after[low].name.original == "Muy baja"
        assert after[low].definition == wording_of("Hasta la rodilla", SPANISH, ())
        assert (after[medium].name.original, after[medium].retired) == ("Rastrera", True)
        assert (after[high].name.original, after[high].retired) == ("Alta", True)
        assert not after[low].retired
        assert [each.body["value"] for each in records] == [str(low), str(medium), str(high)]
        assert all(each.superseded_record is not None for each in records)
        assert _read(scene, field).version == 1


def test_a_change_that_leaves_every_value_as_it_is_writes_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        low = _value(_read(scene, field), "Baja")
        _save(scene, field, change(retired_values=frozenset({low})))
        acts = _refused(scene)

        records = _save(
            scene,
            field,
            change(texts=(text("name", "Baja", value=low),), retired_values=frozenset({low})),
        )

        assert records == []
        assert _refused(scene) == acts


@pytest.mark.parametrize(
    ("scientific", "rank"),
    [("Lycalopex culpaeus", "species"), ("Lycalopex", "genus")],
)
def test_a_species_is_added_with_its_scientific_name_and_the_rank_that_the_name_shows(
    tmp_path: Path, scientific: str, rank: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")

        (record,) = _save(
            scene, species, change(added=(_species_row("Zorro andino", scientific, "carnívoro"),))
        )

        assert record.type == "Species"
        row = scene.world.rows(
            "SELECT s.scientific_name, s.rank, s.feeding_guild, s.sensitive,"
            " s.identified_individually, s.taxonomic_group, v.field"
            " FROM species s JOIN field_value v ON v.id = s.id"
        )
        assert row == [(scientific, rank, "carnívoro", 0, 0, None, str(species))]


def test_a_later_version_of_a_species_value_keeps_its_taxon(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        _save(scene, species, change(added=(_species_row("Zorro andino", "Lycalopex culpaeus"),)))
        fox = _value(_read(scene, species), "Zorro andino")

        (record,) = _save(
            scene, species, change(texts=(text("name", "Zorro de páramo", value=fox),))
        )

        assert record.type == "FieldValue"
        shown = scene.world.rows("SELECT scientific_name FROM species")
        assert shown == [("Lycalopex culpaeus",)]
        later = _read(scene, species).values[0]
        assert later.name.original == "Zorro de páramo"
        assert (later.version, later.record) == (2, record.identifier)


def test_dependencies_are_replaced_cleared_or_kept(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species, sex = scene.field_named("Especie"), scene.field_named("Sexo")
        field = scene.create(draft("Altura", depends_on=frozenset({species})))

        _save(scene, field, change(texts=(text("description", "Alta"),)))
        kept = _read(scene, field).depends_on
        _save(scene, field, change(depends_on=frozenset({sex})))
        replaced = _read(scene, field).depends_on, _read(scene, sex).dependents
        _save(scene, field, change(depends_on=frozenset()))

        assert kept == frozenset({species})
        assert replaced == (frozenset({sex}), frozenset({field}))
        assert _read(scene, field).depends_on == frozenset()
        assert _read(scene, sex).dependents == frozenset()


def test_a_field_is_retired_and_a_number_field_keeps_its_unit(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        number = scene.create(number_draft("Largo de la cola"))
        plain = scene.create(draft("Altura"))

        (record,) = _save(scene, number, change(retired=True))
        _save(scene, plain, change())

        assert _read(scene, number).retired
        assert not _read(scene, plain).retired
        assert scene.world.rows("SELECT unit FROM number_field WHERE id = ?", str(number)) == [
            ("cm",)
        ]
        assert record.body["retired"] is True
        assert record.body["unit"] == "cm"


def test_a_retired_value_that_a_change_does_not_name_gets_no_record(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        _save(scene, field, change(retired_values=frozenset({_value(_read(scene, field), "Baja")})))

        records = _save(scene, field, change(added=(value_row("Media"),)))

        assert [each.body["value"] for each in records] != []
        assert [each.type for each in records] == ["FieldValue"]
        assert [each.superseded_record for each in records] == [None]


def test_a_field_that_holds_a_name_already_may_change_in_other_ways(tmp_path: Path) -> None:
    # An arrival does not judge a rename against held names, so two fields may hold one name. A
    # change that leaves the name alone is no new name, and nothing refuses it (UC-43 E1).
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        field = scene.create(draft("Altura"))
        scene.world.arrive(*scene.acts_from())
        arrives_changed(
            scene,
            field,
            lambda each: dataclasses.replace(each, name=wording_of("Sexo", SPANISH, ())),
        )

        _save(scene, field, change(texts=(text("description", "Junto a la cámara"),)))
        _save(scene, field, change(retired=True))

        assert _read(scene, field).retired
        assert _read(scene, field).name.original == _read(scene, sex).name.original


def test_a_change_that_names_nothing_to_change_writes_no_record(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", english="Height"))
        acts = _refused(scene)

        records = _save(
            scene,
            field,
            change(texts=(text("name", "Altura"),), depends_on=frozenset(), retired=False),
        )

        assert records == []
        assert _refused(scene) == acts


def test_a_field_that_is_retired_already_writes_no_second_retirement(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        (retirement,) = _save(scene, field, change(retired=True))
        acts = _refused(scene)

        records = _save(scene, field, change(retired=True))

        # Her second retirement is no change, so the field keeps the version that retired it.
        assert records == []
        assert _refused(scene) == acts
        assert _read(scene, field).record == retirement.identifier


def test_the_added_values_come_first_then_the_changed_ones_and_the_field_last(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"),)))
        low = _value(_read(scene, field), "Baja")

        records = _save(
            scene,
            field,
            change(
                added=(value_row("Alta"),),
                texts=(text("name", "Rastrera", value=low), text("name", "Altura del pasto")),
                retired=True,
            ),
        )

        assert [each.type for each in records] == ["FieldValue", "FieldValue", "ObservationField"]
        assert records[1].body["value"] == str(low)
        assert records[2].body["retired"] is True


# The refusals.


@pytest.mark.parametrize(
    ("language_is_english", "written"),
    [(False, "sexo"), (False, "SEXO"), (False, "  Sexo  "), (True, "SEX"), (True, "sex")],
)
def test_a_field_name_that_another_field_holds_is_refused_whatever_language_and_capitals(
    tmp_path: Path, written: str, *, language_is_english: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        acts = _refused(scene)

        with pytest.raises(NameAlreadyHeld, match="«Sexo»"):
            _save(scene, field, change(texts=(text("name", written, english=language_is_english),)))

        assert _refused(scene) == acts
        assert _read(scene, field).name.original == "Altura"


def test_the_name_of_a_retired_field_stays_held(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        old = scene.create(draft("Largo de la cola"))
        field = scene.create(draft("Altura"))
        _save(scene, old, change(retired=True))

        with pytest.raises(NameAlreadyHeld, match="«Largo de la cola»"):
            _save(scene, field, change(texts=(text("name", "largo de la cola"),)))


def test_a_field_may_take_its_own_name_again_in_other_capitals(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        behaviour = scene.field_named(_BEHAVIOUR)

        _save(scene, behaviour, change(texts=(text("name", "QUÉ HACE"),)))

        assert _read(scene, behaviour).name.original == "QUÉ HACE"


@pytest.mark.parametrize(
    ("written", "told"), [("baja", "baja"), ("BAJA", "BAJA"), (" baja ", "baja")]
)
def test_a_new_value_that_a_retired_value_names_is_refused(
    tmp_path: Path, written: str, told: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        _save(scene, field, change(retired_values=frozenset({_value(_read(scene, field), "Baja")})))
        acts = _refused(scene)

        # The refusal names the retired value that holds the name, as UC-43 E1 says.
        with pytest.raises(
            NameAlreadyHeld, match=f"value «Baja» of the field holds the name «{told}»"
        ):
            _save(scene, field, change(added=(value_row(written),)))

        assert _refused(scene) == acts


def test_rows_without_a_name_are_no_values_and_clash_with_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))

        _save(scene, field, change(added=(value_row(" "), value_row("Baja"), value_row(""))))

        assert [each.name.original for each in _read(scene, field).values] == ["Baja"]


def test_two_new_values_of_one_name_are_refused_and_none_is_added(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        acts = _refused(scene)

        with pytest.raises(NameAlreadyHeld):
            _save(scene, field, change(added=(value_row("Baja"), value_row("BAJA"))))

        assert _refused(scene) == acts
        assert _read(scene, field).values == ()


def test_a_value_renamed_to_the_name_of_another_value_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        low = _value(_read(scene, field), "Baja")

        with pytest.raises(
            NameAlreadyHeld, match="value «Alta» of the field holds the name «alta»"
        ):
            _save(scene, field, change(texts=(text("name", "alta", value=low),)))


def test_a_value_may_take_the_name_that_another_value_leaves_in_the_same_change(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        reading = _read(scene, field)
        low, high = _value(reading, "Baja"), _value(reading, "Alta")

        _save(
            scene,
            field,
            change(texts=(text("name", "Alta", value=low), text("name", "Mediana", value=high))),
        )

        assert [each.name.original for each in _read(scene, field).values] == ["Alta", "Mediana"]


def test_a_new_value_may_take_the_name_that_a_value_leaves_in_the_same_change(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura", values=(value_row("Baja"),)))
        low = _value(_read(scene, field), "Baja")

        _save(
            scene,
            field,
            change(added=(value_row("Baja"),), texts=(text("name", "Rastrera", value=low),)),
        )

        assert [each.name.original for each in _read(scene, field).values] == ["Rastrera", "Baja"]


@pytest.mark.parametrize("written", ["Lycalopex culpaeus", "lycalopex  CULPAEUS"])
def test_a_scientific_name_that_another_species_holds_is_refused_and_names_the_holder(
    tmp_path: Path, written: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        _save(scene, species, change(added=(_species_row("Zorro andino", "Lycalopex culpaeus"),)))
        acts = _refused(scene)

        # UC-43 E1: «Puma andino» is refused «since «Puma» already holds that scientific name».
        with pytest.raises(
            NameAlreadyHeld, match=f"species «Zorro andino» holds the scientific name «{written}»"
        ):
            _save(scene, species, change(added=(_species_row("Zorro", written),)))

        assert _refused(scene) == acts


def test_the_holder_of_a_scientific_name_is_named_as_it_shows_now(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        _save(scene, species, change(added=(_species_row("Zorro andino", "Lycalopex culpaeus"),)))
        fox = _value(_read(scene, species), "Zorro andino")
        _save(scene, species, change(texts=(text("name", "Zorro de páramo", value=fox),)))

        with pytest.raises(NameAlreadyHeld, match="species «Zorro de páramo» holds"):
            _save(scene, species, change(added=(_species_row("Otro", "Lycalopex culpaeus"),)))


def test_the_scientific_name_of_a_retired_species_stays_held(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        _save(scene, species, change(added=(_species_row("Zorro andino", "Lycalopex culpaeus"),)))
        fox = _value(_read(scene, species), "Zorro andino")
        _save(scene, species, change(retired_values=frozenset({fox})))

        with pytest.raises(NameAlreadyHeld, match="species «Zorro andino» holds"):
            _save(scene, species, change(added=(_species_row("Otro", "Lycalopex culpaeus"),)))


def test_a_repeated_scientific_name_in_one_change_is_refused_and_a_list_field_has_none(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        plain = scene.create(draft("Altura"))

        with pytest.raises(
            NameAlreadyHeld,
            match="species «Zorro andino» holds the scientific name «puma concolor»",
        ):
            _save(
                scene,
                species,
                change(
                    added=(
                        _species_row("Zorro   andino", "Puma concolor"),
                        _species_row("Gato", "puma concolor"),
                    )
                ),
            )
        _save(
            scene,
            plain,
            change(
                added=(_species_row("Baja", "Puma concolor"), _species_row("Alta", "Puma concolor"))
            ),
        )

        assert [each.name.original for each in _read(scene, plain).values] == ["Baja", "Alta"]


def test_a_species_row_without_a_name_is_no_species_and_clashes_with_nothing(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        _save(scene, species, change(added=(_species_row("Zorro andino", "Lycalopex culpaeus"),)))
        acts = _refused(scene)

        records = _save(scene, species, change(added=(_species_row(" ", "Lycalopex culpaeus"),)))

        assert records == []
        assert _refused(scene) == acts


def test_a_dependency_on_the_field_itself_is_a_circle(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))

        with pytest.raises(DependencyCircle, match="«Altura» would depend on «Altura»"):
            _save(scene, field, change(depends_on=frozenset({field})))


def test_a_circle_through_other_fields_is_named_from_the_field_back(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({sex})))
        far = scene.create(draft("Cría grande", depends_on=frozenset({carries})))
        acts = _refused(scene)

        with pytest.raises(
            DependencyCircle,
            match=(
                "«Sexo» would depend on «Cría grande», which depends on «Lleva cría», "
                "which depends on «Sexo»"
            ),
        ):
            _save(scene, sex, change(depends_on=frozenset({far})))

        assert _refused(scene) == acts
        assert _read(scene, sex).depends_on == frozenset({scene.field_named("Especie")})


def test_two_fields_that_depend_on_one_field_close_no_circle(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        left = scene.create(draft("Izquierda", depends_on=frozenset({species})))
        right = scene.create(draft("Derecha", depends_on=frozenset({species})))
        top = scene.create(draft("Arriba"))

        _save(scene, top, change(depends_on=frozenset({left, right})))

        assert _read(scene, top).depends_on == {left, right}


def test_a_field_that_a_current_field_depends_on_is_not_retired(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        scene.create(draft("Lleva cría", depends_on=frozenset({sex})))
        acts = _refused(scene)

        with pytest.raises(
            FieldHasCurrentDependents,
            match="«Lleva cría» depends on «Sexo»; retire each dependent field first",
        ):
            _save(scene, sex, change(retired=True))

        assert _refused(scene) == acts
        assert not _read(scene, sex).retired


def test_a_field_whose_dependents_are_retired_retires_and_a_change_that_keeps_it_needs_none(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({sex})))
        _save(scene, sex, change(texts=(text("description", "El sexo"),)))
        _save(scene, carries, change(retired=True))

        _save(scene, sex, change(retired=True))

        assert _read(scene, sex).retired


def test_a_field_that_someone_else_saved_since_she_read_it_is_refused(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        sex = first.field_named("Sexo")
        read_field(first, EXPERT, sex)
        _save(second, sex, change(texts=(text("description", "El sexo"),)), member=COORDINATOR)
        first.world.arrive(*second.acts_from())
        acts = _refused(first)

        with pytest.raises(FieldChangedMeanwhile, match="«Sexo»"):
            _save(first, sex, change(texts=(text("description", "Otro"),)))

        assert _refused(first) == acts
        assert _read(first, sex).description == wording_of("El sexo", SPANISH, ())


def test_her_own_save_is_the_version_she_reads_next(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        read_field(scene, EXPERT, field)

        _save(scene, field, change(texts=(text("description", "Uno"),)))
        _save(scene, field, change(texts=(text("description", "Dos"),)))

        assert _read(scene, field).description == wording_of("Dos", SPANISH, ())


def test_a_person_who_read_no_version_is_refused_by_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        read_field(scene, COORDINATOR, field)
        _save(scene, field, change(texts=(text("description", "Uno"),)), member=COORDINATOR)

        _save(scene, field, change(texts=(text("description", "Dos"),)))

        assert _read(scene, field).description == wording_of("Dos", SPANISH, ())


def test_another_expert_who_saved_leaves_the_stale_reader_refused_and_herself_free(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))
        for person in (EXPERT, COORDINATOR):
            read_field(scene, person, field)
        _save(scene, field, change(texts=(text("description", "Uno"),)), member=COORDINATOR)

        with pytest.raises(FieldChangedMeanwhile):
            _save(scene, field, change(texts=(text("description", "Dos"),)))
        _save(scene, field, change(texts=(text("description", "Tres"),)), member=COORDINATOR)

        assert _read(scene, field).description == wording_of("Tres", SPANISH, ())


def test_a_value_that_someone_else_saved_does_not_move_the_version_of_the_field(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour = first.field_named(_BEHAVIOUR)
        read_field(first, EXPERT, behaviour)
        _save(second, behaviour, change(added=(value_row("Bosteza"),)), member=COORDINATOR)
        first.world.arrive(*second.acts_from())

        _save(first, behaviour, change(added=(value_row("Se rasca"),)))

        assert {"Bosteza", "Se rasca"} <= {
            each.name.original for each in _read(first, behaviour).values
        }


@pytest.mark.parametrize(
    "changes",
    [
        change(retired=True),
        change(texts=(text("name", "Otro"),)),
        change(texts=(text("colour", "Rojo"),)),
        change(retired_values=frozenset({FieldValueId(uuid.UUID(int=99))})),
        change(added=(value_row("Baja"),)),
    ],
)
def test_a_change_that_the_screen_never_offers_is_refused_and_writes_nothing(
    tmp_path: Path, changes: ObservationFieldChange
) -> None:
    with FieldScene.open(tmp_path) as scene:
        count = scene.field_named("Cuántos")
        acts = _refused(scene)

        with pytest.raises(InvalidInputError):
            _save(scene, count, changes)

        assert _refused(scene) == acts


# The order of the refusals.


def test_a_held_name_is_told_before_a_circle(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.create(draft("Altura"))

        with pytest.raises(NameAlreadyHeld):
            _save(
                scene,
                field,
                change(texts=(text("name", "Sexo"),), depends_on=frozenset({field})),
            )


def test_a_circle_is_told_before_current_dependents(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({sex})))

        with pytest.raises(DependencyCircle):
            _save(scene, sex, change(depends_on=frozenset({carries}), retired=True))


def test_current_dependents_are_told_before_a_change_meanwhile(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        scene.create(draft("Lleva cría", depends_on=frozenset({sex})))
        read_field(scene, EXPERT, sex)
        arrives_changed(
            scene,
            sex,
            lambda each: dataclasses.replace(each, description=wording_of("El sexo", SPANISH, ())),
        )

        with pytest.raises(FieldHasCurrentDependents):
            _save(scene, sex, change(retired=True))
