"""The observation fields' records against the real SQLite file, the bus and the record files.

Two worlds stand for two computers of one organisation. Each lands the other's records as the
exchange does, so the tests check what arrival decides: the field whose record arrived first
holds the name on both computers and the other stays in the history marked not counted
(UC-43 E1.1, I-72, D-370). The tests then check that a replay of the arrived records, and every
order in which a computer may receive them, rebuilds the live file (C52 of D-1079, D-694), and
that an act leaves in a signed file that the Rust check accepts (D-581).
"""

import dataclasses
import uuid
from pathlib import Path

import pytest

from pacha.annotation.domain import wording_to_json
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_records import FieldRows
from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel.enumerations import FieldKind, FieldReaders
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import Interval
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import check_every_landing, replayed_digest, write_and_check
from tests.support.clock import START, FakeClock
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    SPANISH,
    FieldScene,
    draft,
    number_draft,
    value_row,
)
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test

_FOUNDING = founding_record(FakeClock())


def _shown_names(scene: FieldScene) -> tuple[list[str], list[str]]:
    return scene.names_of("observation_field"), scene.names_of("field_value")


def _counts(scene: FieldScene, *acts: list[Record]) -> list[int]:
    # The judgement of each act's creation, in the order of the acts: 1 counts, 0 does not.
    return [
        int(
            str(
                scene.world.rows(
                    "SELECT counts FROM field_version WHERE id = ?", str(act[0].identifier)
                )[0][0]
            )
        )
        for act in acts
    ]


def _field_of(act: list[Record]) -> ObservationFieldId:
    return ObservationFieldId(uuid.UUID(str(act[0].identifier)))


def _renamed(scene: FieldScene, field: ObservationFieldId, name: str) -> Record:
    # The record of the field's next version, which changes only the Spanish name, as a rename
    # does: a change is a newer record that supersedes the version in force (D-265).
    return scene.later_version(
        field,
        at=START,
        becoming=lambda each: dataclasses.replace(each, name=wording_of(name, SPANISH, ())),
    )


def _two_acts_of_one_name(
    first: FieldScene, second: FieldScene
) -> tuple[list[Record], list[Record]]:
    # Neither computer has seen the other's act, so each author saved the name without a refusal.
    first.create(draft("Altura de la vegetación", values=(value_row("Baja"), value_row("Alta"))))
    second.create(draft("ALTURA DE LA VEGETACIÓN", values=(value_row("Rala"),)), member=COORDINATOR)
    return first.acts_from(), second.acts_from()


def test_the_field_that_arrived_first_holds_the_name_on_both_computers(tmp_path: Path) -> None:
    with (
        FieldScene.open(tmp_path / "first", founding=_FOUNDING) as first,
        FieldScene.open(tmp_path / "second", founding=_FOUNDING) as second,
    ):
        losing, winning = _two_acts_of_one_name(first, second)
        shown_while_waiting = first.names_of("observation_field")

        for scene in (first, second):
            scene.world.arrive(*winning, *losing)

        assert "Altura de la vegetación" in shown_while_waiting
        for scene in (first, second):
            names, values = _shown_names(scene)
            assert "ALTURA DE LA VEGETACIÓN" in names
            assert "Altura de la vegetación" not in names
            assert [name for name in values if name in {"Baja", "Alta", "Rala"}] == ["Rala"]
            assert scene.world.rows(
                "SELECT counts FROM field_version WHERE entity = ?", str(losing[0].identifier)
            ) == [(0,)]
        assert database_digest(first.world.own.connection) == database_digest(
            second.world.own.connection
        )


def test_the_order_of_arrival_decides_whatever_the_order_of_writing(tmp_path: Path) -> None:
    with (
        FieldScene.open(tmp_path / "first", founding=_FOUNDING) as first,
        FieldScene.open(tmp_path / "second", founding=_FOUNDING) as second,
    ):
        written_first, written_second = _two_acts_of_one_name(first, second)

        for scene in (first, second):
            scene.world.arrive(*written_first, *written_second)

        names, _ = _shown_names(second)
        assert "Altura de la vegetación" in names
        assert "ALTURA DE LA VEGETACIÓN" not in names


def test_a_replay_of_the_arrived_records_rebuilds_the_live_fields(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        scene.create(number_draft("Largo de la cola"), member=COORDINATOR)
        scene.create(
            draft("Altura", values=(value_row("Baja", english="Low"), value_row("Alta"))),
            member=EXPERT,
        )
        records = scene.acts_from()
        scene.world.arrive(*records)
        live = database_digest(scene.world.own.connection)

        replayed = replayed_digest(tmp_path / "replayed", [_FOUNDING, *records])

    assert replayed == live


def test_every_order_in_which_a_computer_receives_the_records_gives_the_live_fields(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        records = scene.acts_from()
        scene.world.arrive(*records)

        check_every_landing(tmp_path, [_FOUNDING, *records], scene.world)


def test_a_field_leaves_in_a_signed_file_that_the_rust_check_accepts(tmp_path: Path) -> None:
    signer = signer_for_test()
    with FieldScene.open(tmp_path / "world", founding=_FOUNDING, key=signer.key) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"),)))
        (tmp_path / "files").mkdir()

        checked = write_and_check(scene.world, signer, tmp_path / "files" / "fields.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert sorted(record.type for record in checked.waiting) == [
        "FieldValue",
        "NumberFieldSetting",
        "ObservationField",
        "ObservationField",
    ]


def test_a_creation_that_lost_a_name_does_not_hold_it_against_a_later_creation(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        first = scene.written_elsewhere(draft("Pelaje"))
        loser = scene.written_elsewhere(draft("Color", english="Pelaje"))
        later = scene.written_elsewhere(draft("COLOR"))

        scene.world.arrive(*first, *loser, *later)

        assert _counts(scene, first, loser, later) == [1, 0, 1]


def test_a_creation_that_waits_leaves_a_second_creation_of_its_field_as_the_arrival_judged_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        scene.world.arrive(*scene.written_elsewhere(draft("Color")))
        scene.create(draft("Pelaje"))
        waiting = scene.last_act()[0]
        # A forged record creates her field again, under a name that another field holds.
        second = scene.written_elsewhere(draft("Color"))[0]
        second = second.model_copy(update={"body": {**waiting.body, "name": second.body["name"]}})

        scene.world.arrive(second)

        # The computers that never saw her creation do not count the second one either.
        assert _counts(scene, [waiting], [second]) == [1, 0]


@pytest.mark.parametrize("given", [False, True], ids=["a created field", "a field PACHA gave"])
def test_a_rename_that_waits_leaves_the_name_to_the_computers_that_never_saw_it(
    tmp_path: Path, *, given: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        if given:
            held, field = "Sexo", scene.field_named("Sexo")
        else:
            created = scene.written_elsewhere(draft("Pelaje"))
            scene.world.arrive(*created)
            held, field = "Pelaje", _field_of(created)
        scene.world.outbox.append(
            scene.later_version(
                field,
                at=START,
                becoming=lambda each: dataclasses.replace(
                    each, name=wording_of("Otro nombre", SPANISH, ())
                ),
            )
        )
        rival = scene.written_elsewhere(draft(held))

        scene.world.arrive(*rival)

        assert _counts(scene, rival) == [0]


@pytest.mark.parametrize("given", [False, True], ids=["a created field", "a field PACHA gave"])
def test_a_rename_that_arrived_holds_its_new_name_and_frees_the_names_before_it(
    tmp_path: Path, *, given: bool
) -> None:
    with FieldScene.open(tmp_path) as scene:
        if given:
            original, field = "Sexo", scene.field_named("Sexo")
        else:
            created = scene.written_elsewhere(draft("Pelaje"))
            scene.world.arrive(*created)
            original, field = "Pelaje", _field_of(created)
        for name in ("Otro nombre", "Nombre final"):
            scene.world.arrive(_renamed(scene, field, name))
        rivals = [
            scene.written_elsewhere(draft(name))
            for name in ("Nombre final", "Otro nombre", original)
        ]

        scene.world.arrive(*(record for rival in rivals for record in rival))

        assert _counts(scene, *rivals) == [0, 1, 1]


def test_a_rename_that_arrives_later_does_not_judge_an_earlier_creation_again(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        first = scene.written_elsewhere(draft("Pelaje"))
        second = scene.written_elsewhere(draft("Color"))
        scene.world.arrive(*first, *second)
        # Another computer renamed the second field before it saw the first: no rule judges a
        # change against the names, so the change counts and both fields hold the name.
        rename = scene.later_version(
            _field_of(second),
            at=START,
            becoming=lambda each: dataclasses.replace(each, name=wording_of("Pelaje", SPANISH, ())),
        )
        third = scene.written_elsewhere(draft("Tamaño"))

        scene.world.arrive(rename, *third)
        scene.hand_again()

        assert _counts(scene, first, second, third) == [1, 1, 1]
        assert scene.world.rows(
            "SELECT counts FROM field_version WHERE id = ?", str(rename.identifier)
        ) == [(1,)]


def test_the_first_change_of_a_field_that_pacha_gave_is_no_creation(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        rename = scene.later_version(
            scene.field_named("Sexo"),
            at=START,
            becoming=lambda each: dataclasses.replace(
                each, name=wording_of("Especie", SPANISH, ())
            ),
        )

        scene.world.arrive(rename)

        assert scene.world.rows(
            "SELECT counts FROM field_version WHERE id = ?", str(rename.identifier)
        ) == [(1,)]


@pytest.mark.parametrize("given", [False, True], ids=["a created field", "a field PACHA gave"])
def test_a_field_is_never_taken_by_its_own_name(tmp_path: Path, *, given: bool) -> None:
    with FieldScene.open(tmp_path) as scene:
        if given:
            field = scene.field_named("Sexo")
        else:
            created = scene.written_elsewhere(draft("Pelaje"))
            scene.world.arrive(*created)
            field = _field_of(created)
        reading = FieldReads(scene.world.own.connection).find(field)
        assert reading is not None

        taken = FieldRows(scene.world.own.connection).is_taken(field, reading.name, reading.kind)

        assert not taken


def test_a_list_field_arrives_beside_the_individual_field(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        individual = scene.written_elsewhere(draft("Individuo", kind=FieldKind.INDIVIDUAL))
        list_field = scene.written_elsewhere(draft("Pelaje"))

        scene.world.arrive(*individual, *list_field)

        assert _counts(scene, individual, list_field) == [1, 1]


def test_a_value_added_to_a_field_that_pacha_gave_shows_beside_the_given_ones(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        sex = scene.field_named("Sexo")
        reading = FieldReads(scene.world.own.connection).find(sex)
        assert reading is not None
        given = [each.name.original for each in reading.values]
        (added,) = reading.add_values(
            [value_row("Indeterminado")], added_at=START, first_position=len(given)
        )
        record = Record(
            identifier=added.record,
            type="FieldValue",
            version=1,
            author=EXPERT,
            key=scene.world.key,
            time=START,
            superseded_record=None,
            body=added.body(),
        )

        scene.world.arrive(record)

        shown = FieldReads(scene.world.own.connection).find(sex)
        assert shown is not None
        assert [each.name.original for each in shown.values] == [*given, "Indeterminado"]


def test_a_value_whose_creation_never_arrived_shows_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field, value = scene.written_elsewhere(draft("Altura", values=(value_row("Baja"),)))
        orphan = value.model_copy(
            update={
                "identifier": new_record_id(START),
                "superseded_record": value.identifier,
                "body": {**value.body, "version": 2},
            }
        )

        scene.world.arrive(field, orphan)

        assert "Baja" not in scene.names_of("field_value")


def test_a_setting_whose_creation_never_arrived_shows_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field, setting = scene.written_elsewhere(number_draft("Largo de la cola"))
        orphan = setting.model_copy(
            update={
                "identifier": new_record_id(START),
                "superseded_record": setting.identifier,
            }
        )

        scene.world.arrive(field, orphan)

        assert scene.world.rows("SELECT COUNT(*) FROM number_field_setting") == [(0,)]


def test_a_setting_without_an_upper_end_shows_an_open_range(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field, setting = scene.written_elsewhere(number_draft("Largo de la cola"))
        open_ended = setting.model_copy(update={"body": {**setting.body, "highest": None}})

        scene.world.arrive(field, open_ended)

        assert scene.world.rows("SELECT range FROM number_field_setting") == [
            (to_column(Interval(0.0, None)),)
        ]


def test_a_new_version_changes_what_the_field_shows_and_who_it_depends_on(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        species = scene.field_named("Especie")
        made = scene.written_elsewhere(draft("Pelaje", depends_on=frozenset({species})))
        scene.world.arrive(*made)
        field = _field_of(made)
        dependencies = "SELECT depends_on FROM observation_field_dependents WHERE dependents = ?"
        before = scene.world.rows(dependencies, str(field))

        scene.world.arrive(
            scene.later_version(
                field,
                at=START,
                becoming=lambda each: dataclasses.replace(
                    each,
                    name=wording_of("Pelaje largo", SPANISH, ()),
                    description=wording_of("Cómo es el pelo", SPANISH, ()),
                    depends_on=frozenset(),
                    retired=True,
                    readers=FieldReaders.COORDINATORS_ONLY,
                ),
                # Only a coordinator's version may restrict the field (UC-43 V5, QA-5).
                author=COORDINATOR,
            )
        )

        assert before == [(str(species),)]
        assert scene.world.rows(dependencies, str(field)) == []
        assert scene.world.rows(
            "SELECT json_extract(name, '$.original'), json_extract(description, '$.original'),"
            " retired, readers FROM observation_field WHERE id = ?",
            str(field),
        ) == [("Pelaje largo", "Cómo es el pelo", 1, "coordinators only")]


def test_a_new_version_of_a_value_changes_every_column_that_it_carries(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        made = scene.written_elsewhere(
            draft(
                "Altura",
                values=(
                    value_row("Baja", definition="Hasta la rodilla", camtrap_term="low"),
                    value_row("Alta"),
                ),
            )
        )
        value = made[1]
        scene.world.arrive(*made)

        scene.world.arrive(
            value.model_copy(
                update={
                    "identifier": new_record_id(START),
                    "superseded_record": value.identifier,
                    "body": {
                        **value.body,
                        "version": 2,
                        "name": wording_to_json(wording_of("Más baja", SPANISH, ())),
                        "definition": wording_to_json(wording_of("Hasta el tobillo", SPANISH, ())),
                        "shown_first": True,
                        "camtrap_term": "lowest",
                        "retired": True,
                        "position": 7,
                    },
                }
            )
        )

        assert scene.world.rows(
            "SELECT json_extract(name, '$.original'), json_extract(definition, '$.original'),"
            " shown_first, camtrap_term, retired, position FROM field_value WHERE id = ?",
            str(value.identifier),
        ) == [("Más baja", "Hasta el tobillo", 1, "lowest", 1, 7)]
