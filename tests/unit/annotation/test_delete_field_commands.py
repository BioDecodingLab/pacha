"""The commands delete_observation_field and delete_field_value through the service and the file.

Each test deletes as an expert or a coordinator and reads back what the module's reads show and
what its subscriber derived from the records (D-1056). Each refusal checks that nothing was
written. The first group checks the deletion of a field, the second the deletion of a value, the
third what the author sees before her deletion arrives, and the last PACHA's own fields and values
(UC-43 Delete, E3, E11, D-802).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.domain import ObservationField, Species
from pacha.annotation.errors import (
    FieldHasCurrentDependents,
    FieldOrValueInUse,
    IndividualFieldAlreadyExists,
    NameAlreadyHeld,
)
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.enumerations import FieldKind
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.field_delete_contract import create_tail_length, use_field, value_ids
from tests.support.field_update_contract import change
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row

_BEHAVIOUR = "Qué hace"


def _delete_field(
    scene: FieldScene, field: ObservationFieldId, *, member: PersonId = EXPERT
) -> list[Record]:
    # The records of the act, in the order that the service wrote them.
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_observation_field(member, field)
    return scene.acts_from(before)


def _delete_value(
    scene: FieldScene, field: ObservationFieldId, value: FieldValueId, *, member: PersonId = EXPERT
) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_field_value(member, field, value)
    return scene.acts_from(before)


def _acts(scene: FieldScene) -> int:
    # What a refusal must leave as it was: the acts that the outbox took.
    return len(scene.world.outbox.appended)


def _arrive(scene: FieldScene) -> None:
    # Land every act of the scene in order, as the cloud store hands them back.
    scene.world.arrive(*scene.acts_from())


def _read(scene: FieldScene, field: ObservationFieldId) -> ObservationField | None:
    return FieldReads(scene.world.own.connection).find(field)


def _shown_values(scene: FieldScene, field: ObservationFieldId) -> list[str]:
    reading = _read(scene, field)
    assert reading is not None
    return [each.name.original for each in reading.values]


def _row_names(scene: FieldScene, table: str) -> list[str]:
    return scene.names_of(table)


def _link_rows(scene: FieldScene, field: ObservationFieldId) -> list[tuple[object, ...]]:
    return scene.world.rows(
        "SELECT * FROM observation_field_dependents WHERE depends_on = ? OR dependents = ?",
        str(field),
        str(field),
    )


# The deletion of a field.


def test_a_field_that_no_answer_uses_is_deleted_with_its_values_in_one_record(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        first = _read(scene, field)
        assert first is not None

        (record,) = _delete_field(scene, field)
        _arrive(scene)

        assert record.type == "ObservationField"
        assert record.superseded_record == first.record
        assert record.body["removed"] == str(field)
        assert (record.body["field"], record.body["version"]) == (str(field), 2)
        assert _read(scene, field) is None
        assert "Largo de la cola" not in _row_names(scene, "observation_field")
        assert scene.world.rows("SELECT * FROM field_value WHERE field = ?", str(field)) == []


def test_the_deletion_of_a_field_leaves_the_other_fields_and_their_values(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        behaviour = scene.field_named(_BEHAVIOUR)
        kept = _shown_values(scene, behaviour)

        _delete_field(scene, field)
        _arrive(scene)

        assert _shown_values(scene, behaviour) == kept
        assert len(kept) == 12


def test_a_retired_field_that_no_answer_uses_is_deleted(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        scene.world.service.update_observation_field(EXPERT, field, change(retired=True))

        _delete_field(scene, field, member=COORDINATOR)

        assert _read(scene, field) is None


def test_a_field_with_an_answer_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        use_field(scene, field)
        acts = _acts(scene)

        with pytest.raises(FieldOrValueInUse):
            _delete_field(scene, field)

        assert _acts(scene) == acts
        assert _read(scene, field) is not None


@pytest.mark.parametrize(("answers", "counted"), [(1, "1 answer"), (2, "2 answers")])
def test_the_refusal_of_a_field_counts_its_answers_in_the_number_that_agrees(
    tmp_path: Path, answers: int, counted: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        for _ in range(answers):
            use_field(scene, field)

        with pytest.raises(FieldOrValueInUse) as refused:
            _delete_field(scene, field)

        assert str(refused.value) == (
            f"the field «Largo de la cola» has {counted}; retire it instead of deleting it"
        )


def test_an_answer_to_a_value_of_the_field_is_an_answer_to_the_field(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        use_field(scene, field, value_ids(scene, field)[1])

        with pytest.raises(FieldOrValueInUse):
            _delete_field(scene, field)


def test_an_answer_to_another_field_does_not_hold_the_field_back(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        use_field(scene, scene.field_named(_BEHAVIOUR))

        (record,) = _delete_field(scene, field)

        assert record.body["removed"] == str(field)


def test_a_models_proposal_does_not_hold_the_field_back(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        use_field(scene, field, value_ids(scene, field)[0], by_model=True)

        (record,) = _delete_field(scene, field)

        assert record.body["removed"] == str(field)


def test_a_field_that_a_current_field_depends_on_is_refused_naming_the_dependents(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        scene.create(draft("Mide el hocico", depends_on=frozenset({field})))
        acts = _acts(scene)

        with pytest.raises(FieldHasCurrentDependents) as refused:
            _delete_field(scene, field)

        # The dependents come in the order of their identifiers, which two creations at one
        # instant leave to chance.
        assert "«Lleva cría»" in str(refused.value)
        assert "«Mide el hocico»" in str(refused.value)
        assert _acts(scene) == acts


def test_the_refusal_names_one_dependent_with_a_verb_that_agrees_and_says_what_to_do(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        scene.create(draft("Lleva cría", depends_on=frozenset({field})))

        with pytest.raises(FieldHasCurrentDependents) as refused:
            _delete_field(scene, field)

        assert str(refused.value) == (
            "«Lleva cría» depends on «Largo de la cola»;"
            " retire or delete each dependent field first"
        )


def test_the_refusal_names_several_dependents_with_a_verb_that_agrees(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        scene.create(draft("Mide el hocico", depends_on=frozenset({field})))

        with pytest.raises(FieldHasCurrentDependents, match=r" depend on «Largo de la cola»; "):
            _delete_field(scene, field)


def test_a_field_in_use_that_others_depend_on_is_refused_as_in_use_first(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        use_field(scene, field)

        with pytest.raises(FieldOrValueInUse):
            _delete_field(scene, field)


def test_a_field_whose_dependents_are_retired_is_deleted_and_their_links_go(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        scene.world.service.update_observation_field(EXPERT, carries, change(retired=True))

        _delete_field(scene, field)
        _arrive(scene)

        assert _link_rows(scene, field) == []
        reading = _read(scene, carries)
        assert reading is not None
        assert reading.depends_on == frozenset()


@pytest.mark.parametrize("name", ["Cuántos", "Tipo de observación"])
def test_nobody_deletes_the_two_fixed_fields_of_pacha(tmp_path: Path, name: str) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = scene.field_named(name)
        acts = _acts(scene)

        with pytest.raises(InvalidInputError, match="fixed"):
            _delete_field(scene, field)

        assert _acts(scene) == acts
        assert _read(scene, field) is not None


# The deletion of a value.


def test_a_value_that_no_answer_uses_is_deleted_and_the_field_keeps_its_version(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short, long = value_ids(scene, field)
        before = _read(scene, field)
        assert before is not None

        (record,) = _delete_value(scene, field, short)
        _arrive(scene)

        assert record.type == "FieldValue"
        assert record.body["removed"] == str(short)
        assert (record.body["value"], record.body["field"]) == (str(short), str(field))
        assert record.body["version"] == 2
        after = _read(scene, field)
        assert after is not None
        assert after.record == before.record
        assert [each.id for each in after.values] == [long]
        remaining = scene.world.rows("SELECT id FROM field_value WHERE field = ?", str(field))
        assert remaining == [(str(long),)]


def test_a_value_that_an_answer_names_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        use_field(scene, field, short)
        acts = _acts(scene)

        with pytest.raises(FieldOrValueInUse):
            _delete_value(scene, field, short)

        assert _acts(scene) == acts
        assert "Corta" in _shown_values(scene, field)


def test_the_sibling_of_a_value_that_an_answer_names_is_deleted(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short, long = value_ids(scene, field)
        use_field(scene, field, short)

        (record,) = _delete_value(scene, field, long)

        assert record.body["removed"] == str(long)
        assert _shown_values(scene, field) == ["Corta"]


@pytest.mark.parametrize(("answers", "counted"), [(1, "1 answer"), (2, "2 answers")])
def test_the_refusal_of_a_value_counts_its_answers_in_the_number_that_agrees(
    tmp_path: Path, answers: int, counted: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        for _ in range(answers):
            use_field(scene, field, short)

        with pytest.raises(FieldOrValueInUse) as refused:
            _delete_value(scene, field, short)

        assert str(refused.value) == (
            f"the value «Corta» of the field «Largo de la cola» has {counted};"
            " retire it instead of deleting it"
        )


def test_a_models_proposal_does_not_hold_the_value_back(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        use_field(scene, field, short, by_model=True)

        (record,) = _delete_value(scene, field, short)

        assert record.body["removed"] == str(short)


def test_a_retired_value_that_no_answer_uses_is_deleted(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        scene.world.service.update_observation_field(
            EXPERT, field, change(retired_values=frozenset({short}))
        )

        (record,) = _delete_value(scene, field, short)

        assert record.body["version"] == 3
        assert _shown_values(scene, field) == ["Larga"]


def test_a_value_that_belongs_to_another_field_is_refused(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        foreign = value_ids(scene, scene.field_named(_BEHAVIOUR))[0]
        acts = _acts(scene)

        with pytest.raises(InvalidInputError, match="does not belong"):
            _delete_value(scene, field, foreign)
        with pytest.raises(InvalidInputError, match="does not belong"):
            _delete_value(scene, field, FieldValueId(uuid.uuid4()))

        assert _acts(scene) == acts


def test_nobody_deletes_a_value_of_a_fixed_field(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        kind = scene.field_named("Tipo de observación")
        value = value_ids(scene, kind)[0]
        acts = _acts(scene)

        with pytest.raises(InvalidInputError, match="fixed"):
            _delete_value(scene, kind, value)

        assert _acts(scene) == acts


# What the author sees before her deletion arrives.


def test_the_author_reads_a_deleted_field_as_gone_while_its_rows_wait_for_the_arrival(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        _arrive(scene)

        _delete_field(scene, field)

        assert _read(scene, field) is None
        assert "Largo de la cola" in _row_names(scene, "observation_field")


def test_a_field_that_she_deleted_cannot_be_deleted_again_while_its_deletion_waits(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        _delete_field(scene, field)
        acts = _acts(scene)

        with pytest.raises(UnknownIdentifierError, match="does not exist"):
            _delete_field(scene, field)

        assert _acts(scene) == acts


def test_the_author_reads_a_deleted_value_as_gone_while_its_row_waits_for_the_arrival(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        _arrive(scene)

        _delete_value(scene, field, short)

        assert _shown_values(scene, field) == ["Larga"]
        assert len(scene.world.rows("SELECT * FROM field_value WHERE field = ?", str(field))) == 2


def test_a_name_that_her_deletion_frees_is_free_at_once(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        with pytest.raises(NameAlreadyHeld):
            scene.create(draft("largo de la cola"))

        _delete_field(scene, field)

        scene.create(draft("largo de la cola"))


def test_the_individual_field_that_she_deleted_makes_room_for_another_at_once(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        individual = scene.create(draft("Individuo", kind=FieldKind.INDIVIDUAL))
        with pytest.raises(IndividualFieldAlreadyExists):
            scene.create(draft("Otro individuo", kind=FieldKind.INDIVIDUAL))

        _delete_field(scene, individual)

        scene.create(draft("Otro individuo", kind=FieldKind.INDIVIDUAL))


def test_a_field_whose_dependent_she_deleted_is_deleted_without_waiting(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({field})))

        _delete_field(scene, carries)
        _delete_field(scene, field)

        assert _read(scene, field) is None


# What PACHA gave.


def test_a_value_that_pacha_gave_is_deleted_by_a_record_that_names_no_version_before_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        behaviour = scene.field_named(_BEHAVIOUR)
        value = value_ids(scene, behaviour)[0]
        names = _shown_values(scene, behaviour)

        (record,) = _delete_value(scene, behaviour, value)
        waiting = _shown_values(scene, behaviour)
        scene.world.arrive(record)

        assert (record.superseded_record, record.body["version"]) == (None, 2)
        assert waiting == names[1:]
        assert _shown_values(scene, behaviour) == names[1:]
        assert (
            len(scene.world.rows("SELECT * FROM field_value WHERE field = ?", str(behaviour))) == 11
        )


def test_a_field_that_pacha_gave_is_deleted_by_a_record_that_names_no_version_before_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")

        (record,) = _delete_field(scene, sex)
        scene.world.arrive(record)

        assert _read(scene, sex) is None
        assert "Sexo" not in _row_names(scene, "observation_field")
        assert scene.world.rows("SELECT * FROM field_value WHERE field = ?", str(sex)) == []
        assert _link_rows(scene, sex) == []


# The records' identifiers, the species and the links of a value.


def _starts_at(record: Record, instant_ms: int) -> bool:
    # A record identifier is a UUID version 7: its first 48 bits count milliseconds since 1970.
    return record.identifier.int >> 80 == instant_ms


def test_a_deletion_takes_an_identifier_that_starts_with_the_trusted_time_of_the_act(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short = value_ids(scene, field)[0]
        scene.world.clock.advance(dt.timedelta(minutes=5))
        instant = int(scene.world.clock.now().timestamp() * 1000)

        (of_value,) = _delete_value(scene, field, short)
        (of_field,) = _delete_field(scene, field)

        assert _starts_at(of_value, instant)
        assert _starts_at(of_field, instant)


def _listed_species(scene: FieldScene) -> tuple[ObservationField, Species, dt.datetime]:
    # The species field with one species added, as the reads show them, and the instant of the act.
    species = _read(scene, scene.field_named("Especie"))
    assert species is not None
    now = scene.world.clock.now()
    row = value_row("Zorro andino").model_copy(
        update={"scientific_name": "Lycalopex culpaeus", "feeding_guild": "carnívoro"}
    )
    (taxon,) = species.add_values([row], added_at=now)
    assert isinstance(taxon, Species)
    return dataclasses.replace(species, values=(taxon,)), taxon, now


def test_the_deletion_of_a_species_is_a_field_value_record(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        _, taxon, now = _listed_species(scene)

        deletion = taxon.destroy(made_at=now)

        assert deletion.record_type == "FieldValue"


def test_the_field_removes_a_species_with_a_field_value_record(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        listed, taxon, now = _listed_species(scene)

        deletion = listed.remove_value(taxon.id, made_at=now)

        assert deletion.record_type == "FieldValue"


def test_the_field_refuses_to_remove_a_value_that_is_not_its_own(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        listed, _, now = _listed_species(scene)

        with pytest.raises(ValueError, match="does not belong"):
            listed.remove_value(FieldValueId(uuid.uuid4()), made_at=now)


def test_the_field_refuses_to_say_whether_a_value_that_is_not_its_own_is_in_use(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        listed, _, _ = _listed_species(scene)

        with pytest.raises(ValueError, match="does not belong"):
            listed.is_value_in_use(FieldValueId(uuid.uuid4()))


def test_a_scientific_name_that_her_deletion_freed_is_free_at_once(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        row = value_row("Zorro andino").model_copy(
            update={"scientific_name": "Lycalopex culpaeus", "feeding_guild": "carnívoro"}
        )
        again = value_row("Zorro culpeo").model_copy(
            update={"scientific_name": "Lycalopex culpaeus"}
        )
        scene.world.service.update_observation_field(EXPERT, species, change(added=(row,)))
        taxon = value_ids(scene, species)[0]
        with pytest.raises(NameAlreadyHeld, match="Lycalopex culpaeus"):
            scene.world.service.update_observation_field(EXPERT, species, change(added=(again,)))

        _delete_value(scene, species, taxon)

        scene.world.service.update_observation_field(EXPERT, species, change(added=(again,)))
        assert _shown_values(scene, species) == ["Zorro culpeo"]


def test_a_deleted_value_takes_the_links_that_name_it_as_replaced_or_replacing(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_tail_length(scene)
        short, long = value_ids(scene, field)
        # A split or a merge writes these links, and no task of this module builds either yet.
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value_replacing_values (replaced_values, replacing_values)"
                " VALUES (?, ?)",
                (str(short), str(long)),
            )
        _delete_value(scene, field, short)

        _arrive(scene)

        assert scene.world.rows("SELECT * FROM field_value_replacing_values") == []
