"""The starting values that the founding handler writes into the ``field_value`` table.

Each test lands a founding record through the real bus, or hands it to the handler twice, and
asserts the value rows that remain (C18 of D-1066). Every computer must hold the same rows, a
second handing must write nothing more, and a record that does not count must take its rows
back (D-1098, C52 of D-1079, D-370). The counts of every table of the founding live in
test_founding_handler.py.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.defaults import DEFAULT_FIELDS
from pacha.annotation.subscriber import REBUILT, FoundingRecordHandler
from pacha.shared_kernel.bus import EVERY_ROW
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.bus import arrival

_OTHER_ORGANISATION = OrganisationId(uuid.UUID(int=4))
# The starting values of one founding: four observation types, two sexes, three life stages and
# twelve behaviours.
_ONE_FOUNDING = {"observationType": 4, "sex": 2, "lifeStage": 3, "behavior": 12}


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _values_by_column(world: PartitionWorld) -> dict[str, int]:
    rows = world.rows(
        "SELECT f.camtrap_column, COUNT(*) FROM field_value v"
        " JOIN observation_field f ON f.id = v.field GROUP BY f.camtrap_column"
    )
    return {str(row[0]): int(str(row[1])) for row in rows}


def _spanish_names(world: PartitionWorld, column: str) -> list[str]:
    rows = world.rows(
        "SELECT v.name FROM field_value v JOIN observation_field f ON f.id = v.field"
        " WHERE f.camtrap_column = ? ORDER BY v.position",
        column,
    )
    return [str(json.loads(str(row[0]))["original"]) for row in rows]


def _value_id(record: Record, role: str, spanish: str) -> str:
    return str(uuid.uuid5(record.identifier, f"annotation: field value: {role}: {spanish}"))


def _digest(world: PartitionWorld) -> str:
    return database_digest(world.own.connection)


def _wait_then_write(
    world: PartitionWorld, record: Record, statement: str, rows: list[tuple[str, ...]]
) -> None:
    # The record waits, and a later act of the organisation writes rows that name its values.
    world.bus.hand_on_waiting((record,))
    with world.own.transaction() as connection:
        connection.executemany(statement, rows)


def _refuse(world: PartitionWorld, record: Record) -> None:
    # The handler alone hears the refusal, so what goes is what the handler takes back. The bus
    # would clear every derived row besides (C52 of D-1079).
    refused = arrival(record, 1, Verdict.NOT_COUNTED)
    with world.own.transaction():
        FoundingRecordHandler(world.own).handle(refused.record, refused.key)


def _handle_twice(world: PartitionWorld, record: Record) -> None:
    # The handler runs outside the bus here, so the second handing is the handler's own.
    key = arrival(record, 1).key
    for _ in range(2):
        with world.own.transaction():
            FoundingRecordHandler(world.own).handle(record, key)


def test_a_founding_record_writes_the_starting_values_of_the_four_list_fields(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    assert _values_by_column(world) == _ONE_FOUNDING


def test_each_stored_value_holds_its_default_in_its_position(world: PartitionWorld) -> None:
    record = founding_record(world.clock)

    world.arrive(record)

    for default in DEFAULT_FIELDS:
        rows = world.rows(
            "SELECT v.position, v.name, v.definition, v.camtrap_term, v.shown_first, v.retired"
            " FROM field_value v JOIN observation_field f ON f.id = v.field"
            " WHERE f.camtrap_column = ? ORDER BY v.position",
            default.camtrap_column,
        )
        expected = [
            (
                position,
                to_column(value.name),
                to_column(value.definition),
                value.camtrap_term,
                0,
                0,
            )
            for position, value in enumerate(default.values)
        ]
        assert rows == expected, default.role


def test_the_values_of_each_field_come_back_in_the_order_of_its_list(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    assert _spanish_names(world, "observationType") == ["Animal", "Persona", "Vehículo", "Vacía"]
    assert _spanish_names(world, "sex") == ["Macho", "Hembra"]
    assert _spanish_names(world, "lifeStage") == ["Adulto", "Juvenil", "Cría"]
    assert _spanish_names(world, "behavior")[:2] == ["Camina", "Corre"]
    assert _spanish_names(world, "behavior")[-1] == "Trepa o está posado"


def test_a_definition_is_stored_in_both_languages_for_each_behaviour(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    rows = world.rows(
        "SELECT v.definition FROM field_value v JOIN observation_field f ON f.id = v.field"
        " WHERE f.camtrap_column = 'behavior' AND v.position = 0"
    )
    assert json.loads(str(rows[0][0])) == {
        "original": "Avanza al paso.",
        "original_language": "Spanish",
        "translations": {"English": "Moves at a walk."},
    }


def test_each_value_was_added_when_the_record_was_made_and_the_arrival_keeps_that_time(
    world: PartitionWorld,
) -> None:
    # The clock starts on a whole second, and a time with microseconds shows that the column
    # keeps the record's time whole.
    world.clock.advance(dt.timedelta(microseconds=250))
    record = founding_record(world.clock)
    made = record.time.isoformat(timespec="microseconds")
    assert made.endswith(".000250+00:00")
    world.bus.hand_on_waiting((record,))
    assert set(world.rows("SELECT added_at FROM field_value")) == {(made,)}

    world.clock.advance(dt.timedelta(minutes=5))
    world.arrive(record)

    assert set(world.rows("SELECT added_at FROM field_value")) == {(made,)}


def test_the_value_identifiers_follow_the_pinned_derivation_that_every_version_shares(
    world: PartitionWorld,
) -> None:
    # A computer on an older version and one on a newer version must derive the same
    # identifiers from one founding record, so the derivation is written out here.
    record = founding_record(world.clock)

    world.arrive(record)

    field = str(uuid.uuid5(record.identifier, "annotation: observation field: sex"))
    assert world.rows(
        "SELECT id, field FROM field_value WHERE camtrap_term IN ('male', 'female')"
        " ORDER BY position"
    ) == [
        (_value_id(record, "sex", "Macho"), field),
        (_value_id(record, "sex", "Hembra"), field),
    ]
    expected = sorted(
        _value_id(record, default.role.value, value.name.original)
        for default in DEFAULT_FIELDS
        for value in default.values
    )
    assert [row[0] for row in world.rows("SELECT id FROM field_value ORDER BY id")] == expected


def test_two_computers_that_receive_one_record_hold_the_same_value_rows(
    world: PartitionWorld, tmp_path: Path
) -> None:
    record = founding_record(world.clock)
    world.bus.hand_on_waiting((record,))
    world.arrive(record)
    with PartitionWorld.open(tmp_path / "other") as other:
        other.arrive(record)

        statement = "SELECT * FROM field_value ORDER BY id"
        assert world.rows(statement) == other.rows(statement)


def test_a_second_handing_of_the_record_writes_no_value_more(world: PartitionWorld) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    before = _digest(world)

    _handle_twice(world, record)

    assert _digest(world) == before
    assert _values_by_column(world) == _ONE_FOUNDING


def test_a_second_handing_keeps_a_change_that_a_later_record_made_to_a_value(
    world: PartitionWorld,
) -> None:
    # An organisation renames, retires or shows first a value through its own acts (UC-43), and
    # a second handing of the founding record must not undo the change (C52 of D-1079).
    record = founding_record(world.clock)
    world.arrive(record)
    renamed = '{"original":"Hembra adulta","original_language":"Spanish","translations":{}}'
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET shown_first = 1, retired = 1, name = ?"
            " WHERE camtrap_term = 'female'",
            (renamed,),
        )
    before = _digest(world)

    _handle_twice(world, record)

    assert _digest(world) == before
    assert world.rows(
        "SELECT name, shown_first, retired FROM field_value WHERE camtrap_term = 'female'"
    ) == [(renamed, 1, 1)]


def test_a_record_that_does_not_count_takes_back_its_values_and_spares_another(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    other = founding_record(world.clock, organisation=_OTHER_ORGANISATION)
    world.arrive(other)
    world.bus.hand_on_waiting((record,))
    assert len(world.rows("SELECT id FROM field_value")) == 2 * sum(_ONE_FOUNDING.values())

    world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert _values_by_column(world) == _ONE_FOUNDING
    assert world.rows(
        "SELECT DISTINCT f.organisation FROM field_value v JOIN observation_field f"
        " ON f.id = v.field"
    ) == [(str(_OTHER_ORGANISATION),)]


def test_a_value_that_a_later_record_added_to_a_default_field_goes_with_its_field(
    world: PartitionWorld,
) -> None:
    # A value whose field has no row names nothing, whichever record added it.
    record = founding_record(world.clock)
    _wait_then_write(
        world,
        record,
        "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term, added_at,"
        " retired, field, position) SELECT ?, name, NULL, 0, NULL, added_at, 0, field, 12"
        " FROM field_value WHERE position = 11",
        [("a later value",)],
    )

    _refuse(world, record)

    assert world.rows("SELECT id FROM field_value") == []


def test_a_replacement_link_that_names_a_forgotten_value_goes_with_it(
    world: PartitionWorld,
) -> None:
    # A later split or merge links a retired value to the values that replace it (A198). A link
    # that names a forgotten value from either end names nothing, and a link between values of
    # another organisation stays.
    record = founding_record(world.clock)
    other = founding_record(world.clock, organisation=_OTHER_ORGANISATION)
    world.arrive(other)
    kept = (_value_id(other, "sex", "Macho"), _value_id(other, "sex", "Hembra"))
    _wait_then_write(
        world,
        record,
        "INSERT INTO field_value_replacing_values (replaced_values, replacing_values)"
        " VALUES (?, ?)",
        [
            (_value_id(record, "sex", "Macho"), "a value of no record"),
            ("a value of no record", _value_id(record, "behaviour", "Corre")),
            kept,
        ],
    )

    _refuse(world, record)

    assert world.rows(
        "SELECT replaced_values, replacing_values FROM field_value_replacing_values"
    ) == [kept]


def test_two_foundings_give_each_organisation_its_own_values(world: PartitionWorld) -> None:
    first = founding_record(world.clock)
    world.clock.advance(dt.timedelta(seconds=1))
    second = founding_record(world.clock, organisation=_OTHER_ORGANISATION)

    world.arrive(first, second)

    assert world.rows(
        "SELECT f.organisation, COUNT(DISTINCT v.id) FROM field_value v JOIN observation_field f"
        " ON f.id = v.field GROUP BY f.organisation ORDER BY f.organisation"
    ) == [(str(ORGANISATION), 21), (str(_OTHER_ORGANISATION), 21)]


def test_a_replay_clears_the_values_that_the_founding_handler_writes() -> None:
    assert REBUILT["field_value"] is EVERY_ROW
