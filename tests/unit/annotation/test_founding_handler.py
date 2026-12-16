"""The handler of the founding record: the first rule, the default fields and their dependencies.

Each test lands a founding record through the real bus and asserts the rows that remain
(C18 of D-1066). The handler writes the rows at once, when the record only waits, and moves the
version's arrival when the record arrives. A second handing, a record that does not count and a
record that names no organisation must each leave the rows as the design says (D-1098, C52 of
D-1079, D-370).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.defaults import DEFAULT_FIELDS, DEFAULT_RULE, RULE_PARAMETERS
from pacha.annotation.subscriber import (
    FOUNDING_RECORD,
    HANDLERS,
    REBUILT,
    FoundingRecordHandler,
)
from pacha.shared_kernel.bus import EVERY_ROW, reaction_name
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import (
    FOUNDER,
    FOUNDING_TABLES,
    ORGANISATION,
    founding_record,
    row_of,
)
from tests.support.bus import arrival, stamp_at

_OTHER_ORGANISATION = OrganisationId(uuid.UUID(int=4))
_TABLES = FOUNDING_TABLES
# The rows that one founding leaves in each table of _TABLES: the rule, the six fields, the unit
# of the count, the three dependencies on the species, and the 21 starting values of the four
# list fields.
_ONE_FOUNDING = [1, 6, 1, 3, 21]
_NO_ROW = [0] * len(_TABLES)


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _count(world: PartitionWorld, table: str) -> int:
    return len(world.rows(f'SELECT 1 FROM "{table}"'))  # noqa: S608  # nosec B608 # A constant names the table.


def _arrivals(world: PartitionWorld) -> list[tuple[str, str]]:
    return [
        (str(row[0]), str(row[1]))
        for row in world.rows("SELECT organisation, arrived_at FROM consensus_rule ORDER BY 2")
    ]


def _digest(world: PartitionWorld) -> str:
    return database_digest(world.own.connection)


def _position(name: str) -> int:
    # The order of UC-43, so each stored name pairs with its default.
    return next(
        index
        for index, default in enumerate(DEFAULT_FIELDS)
        if f'"original":"{default.name.original}"' in name
    )


def _handle_twice(world: PartitionWorld, record: Record, minute: int) -> None:
    # The handler runs outside the bus here, so the second handing is the handler's own.
    key = arrival(record, minute).key
    for _ in range(2):
        with world.own.transaction():
            FoundingRecordHandler(world.own).handle(record, key)


def test_a_founding_record_writes_version_one_of_the_rule_with_the_defaults_of_uc_37(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)

    world.arrive(record)

    rule = row_of(world, "consensus_rule")
    assert rule["number"] == 1
    for name in RULE_PARAMETERS:
        assert rule[name] == getattr(DEFAULT_RULE, name), name


def test_the_rule_names_its_organisation_its_signer_and_the_time_the_record_was_made(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)

    world.arrive(record)

    rule = row_of(world, "consensus_rule")
    assert rule["organisation"] == str(ORGANISATION)
    assert rule["signed_by"] == str(FOUNDER)
    assert rule["signed_at"] == record.time.isoformat(timespec="microseconds")
    assert rule["replaces"] is None


def test_the_first_version_is_the_one_in_force_from_the_arrival_of_the_record(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)

    world.arrive(record)

    stamp = stamp_at(1).isoformat(timespec="microseconds")
    rule = row_of(world, "consensus_rule")
    assert rule["organisation_ruled"] == str(ORGANISATION)
    assert rule["arrived_at"] == stamp
    assert rule["arrived_record"] == str(record.identifier)
    assert rule["in_force"] == f'{{"end":null,"start":"{stamp}"}}'


def test_a_founding_record_writes_the_six_default_fields_of_its_organisation(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    rows = world.rows("SELECT name, organisation, readers, retired FROM observation_field")
    assert len(rows) == len(DEFAULT_FIELDS) == 6
    assert {row[1] for row in rows} == {str(ORGANISATION)}
    assert {row[2] for row in rows} == {FieldReaders.EVERY_MEMBER.value}
    assert {row[3] for row in rows} == {0}
    assert {_position(str(row[0])) for row in rows} == set(range(len(DEFAULT_FIELDS)))


def test_each_default_field_keeps_the_attributes_that_the_design_gives_it(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    rows = world.rows(
        "SELECT name, kind, several_values, answer_granularity, level_of_measurement, fixed,"
        " camtrap_column, has_standard_column, models, model_on, description FROM observation_field"
    )
    stored = {_position(str(row[0])): row[1:] for row in rows}
    for position, default in enumerate(DEFAULT_FIELDS):
        assert stored[position] == (
            default.kind.value,
            int(default.several_values),
            default.answer_granularity.value,
            default.level_of_measurement.value,
            int(default.fixed),
            default.camtrap_column,
            1,
            "[]",
            0,
            None,
        ), default.role


def test_the_count_is_the_only_field_with_a_row_in_the_number_field_table(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    count = world.rows(
        "SELECT f.name, n.unit FROM number_field n JOIN observation_field f ON f.id = n.id"
    )
    assert len(count) == 1
    assert '"original":"Cuántos"' in str(count[0][0])
    assert count[0][1] == ""


def _dependencies(world: PartitionWorld) -> set[tuple[str, str]]:
    # Each link as the Camtrap DP columns of the field depended on and of the dependent field,
    # so the test reads the direction of the link by what each field is.
    return {
        (str(row[0]), str(row[1]))
        for row in world.rows(
            "SELECT a.camtrap_column, b.camtrap_column FROM observation_field_dependents d"
            " JOIN observation_field a ON a.id = d.depends_on"
            " JOIN observation_field b ON b.id = d.dependents"
        )
    }


def test_the_count_the_sex_and_the_life_stage_depend_on_the_species_in_the_file(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    assert _dependencies(world) == {
        ("scientificName", "count"),
        ("scientificName", "sex"),
        ("scientificName", "lifeStage"),
    }


def test_the_species_the_observation_type_and_the_behaviour_depend_on_no_field(
    world: PartitionWorld,
) -> None:
    world.arrive(founding_record(world.clock))

    dependents = {dependent for _, dependent in _dependencies(world)}
    assert dependents.isdisjoint({"scientificName", "observationType", "behavior"})


def test_the_dependency_rows_take_the_identifiers_of_the_founding_record(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)

    world.arrive(record)

    def field(role: str) -> str:
        return str(uuid.uuid5(record.identifier, f"annotation: observation field: {role}"))

    assert set(world.rows("SELECT depends_on, dependents FROM observation_field_dependents")) == {
        (field("species"), field("count")),
        (field("species"), field("sex")),
        (field("species"), field("life stage")),
    }


def test_the_dependency_rows_of_a_waiting_record_exist_at_once(world: PartitionWorld) -> None:
    world.bus.hand_on_waiting((founding_record(world.clock),))

    assert _count(world, "observation_field_dependents") == 3


def test_a_dependency_that_a_later_record_added_survives_a_second_handing(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field_dependents (depends_on, dependents)"
            " SELECT a.id, b.id FROM observation_field a, observation_field b"
            " WHERE a.camtrap_column = 'sex' AND b.camtrap_column = 'behavior'"
        )
    before = _digest(world)

    _handle_twice(world, record, minute=1)

    assert _digest(world) == before
    assert ("sex", "behavior") in _dependencies(world)


def test_a_record_that_does_not_count_takes_back_its_dependency_rows_and_spares_another(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    other = founding_record(world.clock, organisation=_OTHER_ORGANISATION)
    world.arrive(other)
    world.bus.hand_on_waiting((record,))
    assert _count(world, "observation_field_dependents") == 6

    world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert _count(world, "observation_field_dependents") == 3
    assert world.rows(
        "SELECT DISTINCT f.organisation FROM observation_field_dependents d"
        " JOIN observation_field f ON f.id = d.dependents"
    ) == [(str(_OTHER_ORGANISATION),)]


def test_a_link_that_names_a_field_of_the_forgotten_record_goes_with_it(
    world: PartitionWorld,
) -> None:
    # A later record may link another field to a default field. The default field is gone with
    # its record, so a link that names it from either end goes too, and no link names a field
    # that has no row.
    record = founding_record(world.clock)
    world.bus.hand_on_waiting((record,))
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field_dependents (depends_on, dependents)"
            " SELECT a.id, 'a field of no record' FROM observation_field a"
            " WHERE a.camtrap_column = 'behavior'"
        )
        connection.execute(
            "INSERT INTO observation_field_dependents (depends_on, dependents)"
            " SELECT 'a field of no record', a.id FROM observation_field a"
            " WHERE a.camtrap_column = 'observationType'"
        )

    world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert _count(world, "observation_field_dependents") == 0


def test_the_rows_of_a_waiting_record_exist_at_once_with_the_record_time_as_arrival(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)

    world.bus.hand_on_waiting((record,))

    rule = row_of(world, "consensus_rule")
    assert rule["arrived_at"] == record.time.isoformat(timespec="microseconds")
    assert _count(world, "observation_field") == 6


def test_the_arrival_of_a_waiting_record_moves_only_the_start_of_the_span_in_force(
    world: PartitionWorld,
    tmp_path: Path,
) -> None:
    record = founding_record(world.clock)
    world.bus.hand_on_waiting((record,))
    world.arrive(record)
    with PartitionWorld.open(tmp_path / "direct") as direct:
        direct.arrive(record)

        assert _digest(world) == _digest(direct)


def test_the_arrival_keeps_the_end_that_a_later_version_gave_the_span(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    closed = stamp_at(30).isoformat(timespec="microseconds")
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE consensus_rule SET organisation_ruled = NULL,"
            " in_force = json_set(in_force, '$.end', ?)",
            (closed,),
        )
    before = _digest(world)

    _handle_twice(world, record, minute=1)

    assert _digest(world) == before
    rule = row_of(world, "consensus_rule")
    start = stamp_at(1).isoformat(timespec="microseconds")
    assert rule["organisation_ruled"] is None
    assert rule["in_force"] == f'{{"end":"{closed}","start":"{start}"}}'


def test_each_arrival_moves_the_arrival_of_its_own_rule_and_no_other(
    world: PartitionWorld,
) -> None:
    first = founding_record(world.clock)
    world.clock.advance(dt.timedelta(seconds=1))
    second = founding_record(world.clock, organisation=_OTHER_ORGANISATION)
    world.bus.hand_on_waiting((first, second))

    world.arrive(first)
    after_first = dict(_arrivals(world))
    world.arrive(second)

    # The first arrival moved only its own rule: the second record still waits at its own time.
    assert after_first == {
        str(ORGANISATION): stamp_at(1).isoformat(timespec="microseconds"),
        str(_OTHER_ORGANISATION): second.time.isoformat(timespec="microseconds"),
    }
    # The second arrival left the first rule at the first stamp.
    assert _arrivals(world) == [
        (str(ORGANISATION), stamp_at(1).isoformat(timespec="microseconds")),
        (str(_OTHER_ORGANISATION), stamp_at(2).isoformat(timespec="microseconds")),
    ]
    spans = world.rows("SELECT organisation, json_extract(in_force, '$.start') FROM consensus_rule")
    assert sorted((str(row[0]), str(row[1])) for row in spans) == _arrivals(world)


def test_a_second_handing_leaves_a_later_version_of_the_rule_as_it_was(
    world: PartitionWorld,
) -> None:
    # C52 of D-1079: a record handled again changes no row that a later record gave. The task
    # that signs later versions relies on it.
    record = founding_record(world.clock)
    world.arrive(record)
    later = stamp_at(30).isoformat(timespec="microseconds")
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE consensus_rule SET organisation_ruled = NULL,"
            " in_force = json_set(in_force, '$.end', ?)",
            (later,),
        )
        connection.execute(
            "INSERT INTO consensus_rule SELECT ?, 2, signed_at, ?, json_object('start', ?,"
            " 'end', NULL), ordinary_target, sensitive_target, annotator_starting_reliability,"
            " expert_starting_reliability, minimum_agreeing_people, animal_answer_weight,"
            " blank_answer_weight, blank_minimum_annotators, detector_blank_weight,"
            " answers_before_experts, sensitive_species_experts, annotators_beside_one_expert,"
            " individual_needs_expert, count_tolerance_share, blank_audit_share,"
            " random_check_share, audit_line, box_match_overlap, organisation, organisation,"
            " signed_by, id, ? FROM consensus_rule WHERE number = 1",
            ("a later version", later, later, "the later version's record"),
        )
    before = _digest(world)

    _handle_twice(world, record, minute=1)

    assert _digest(world) == before
    assert world.rows("SELECT arrived_at FROM consensus_rule WHERE number = 2") == [(later,)]


def test_a_second_handing_of_the_record_writes_nothing_more(world: PartitionWorld) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    before = _digest(world)

    _handle_twice(world, record, minute=1)

    assert _digest(world) == before
    assert [_count(world, table) for table in _TABLES] == _ONE_FOUNDING


def test_a_second_handing_does_not_undo_a_change_that_a_later_record_made_to_a_field(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    with world.own.transaction() as connection:
        connection.execute("UPDATE observation_field SET retired = 1 WHERE camtrap_column = 'sex'")
    before = _digest(world)

    _handle_twice(world, record, minute=1)

    assert _digest(world) == before
    assert world.rows("SELECT retired FROM observation_field WHERE camtrap_column = 'sex'") == [
        (1,)
    ]


def test_a_record_that_does_not_count_writes_no_row(world: PartitionWorld) -> None:
    world.arrive(founding_record(world.clock), verdict=Verdict.NOT_COUNTED)

    assert [_count(world, table) for table in _TABLES] == _NO_ROW


def test_a_waiting_record_that_arrives_without_counting_loses_every_row_it_gave(
    world: PartitionWorld,
) -> None:
    record = founding_record(world.clock)
    other = founding_record(world.clock, organisation=_OTHER_ORGANISATION)
    world.arrive(other)
    world.bus.hand_on_waiting((record,))
    assert _count(world, "consensus_rule") == 2

    world.arrive(record, verdict=Verdict.NOT_COUNTED)

    # The other organisation keeps its rule, its six fields and their dependencies.
    assert world.rows("SELECT organisation FROM consensus_rule") == [(str(_OTHER_ORGANISATION),)]
    assert [_count(world, table) for table in _TABLES] == _ONE_FOUNDING
    assert world.rows("SELECT DISTINCT organisation FROM observation_field") == [
        (str(_OTHER_ORGANISATION),)
    ]


def test_a_record_that_names_no_organisation_writes_nothing_and_the_checkpoint_moves_past_it(
    world: PartitionWorld,
) -> None:
    broken = founding_record(world.clock).model_copy(update={"body": {"coordinator": "none"}})

    world.arrive(broken)

    assert [_count(world, table) for table in _TABLES] == _NO_ROW
    assert world.rows("SELECT record FROM subscriber_checkpoint") == [(str(broken.identifier),)]


def test_a_record_whose_organisation_is_not_an_identifier_writes_nothing(
    world: PartitionWorld,
) -> None:
    broken = founding_record(world.clock).model_copy(update={"body": {"organisation": "Andes"}})

    world.arrive(broken)

    assert [_count(world, table) for table in _TABLES] == _NO_ROW


def test_two_foundings_give_each_organisation_its_own_rule_and_fields(
    world: PartitionWorld,
) -> None:
    first = founding_record(world.clock)
    world.clock.advance(dt.timedelta(seconds=1))
    second = founding_record(world.clock, organisation=_OTHER_ORGANISATION)

    world.arrive(first, second)

    assert [_count(world, table) for table in _TABLES] == [2, 12, 2, 6, 42]
    assert world.rows(
        "SELECT organisation, COUNT(*) FROM observation_field GROUP BY organisation"
        " ORDER BY organisation"
    ) == [(str(ORGANISATION), 6), (str(_OTHER_ORGANISATION), 6)]
    assert world.rows("SELECT COUNT(DISTINCT id) FROM observation_field") == [(12,)]


def test_the_identifiers_of_the_rows_follow_the_founding_record_alone(
    world: PartitionWorld, tmp_path: Path
) -> None:
    record = founding_record(world.clock)
    world.arrive(record)
    with PartitionWorld.open(tmp_path / "other") as other:
        other.arrive(record)

        assert world.rows("SELECT id FROM consensus_rule") == other.rows(
            "SELECT id FROM consensus_rule"
        )
        assert world.rows("SELECT id FROM observation_field ORDER BY id") == other.rows(
            "SELECT id FROM observation_field ORDER BY id"
        )


def test_the_identifiers_follow_the_pinned_derivation_that_every_version_of_pacha_shares(
    world: PartitionWorld,
) -> None:
    # A computer on an older version and one on a newer version must derive the same
    # identifiers from one founding record, so a change of this derivation breaks the tests. The
    # six texts are written out, so a renamed role breaks them too.
    record = founding_record(world.clock)

    world.arrive(record)

    assert world.rows("SELECT id FROM consensus_rule") == [
        (str(uuid.uuid5(record.identifier, "annotation: consensus rule")),)
    ]
    expected = sorted(
        str(uuid.uuid5(record.identifier, f"annotation: observation field: {role}"))
        for role in ("species", "count", "observation type", "sex", "life stage", "behaviour")
    )
    assert [
        row[0] for row in world.rows("SELECT id FROM observation_field ORDER BY id")
    ] == expected


def test_a_record_of_another_type_gives_no_rule_and_no_field(world: PartitionWorld) -> None:
    other = founding_record(world.clock).model_copy(update={"type": "Organisation"})

    world.arrive(other)

    assert [_count(world, table) for table in _TABLES] == _NO_ROW


def test_the_subscriber_hands_the_founding_record_to_this_handler(world: PartitionWorld) -> None:
    # The consensus rule judges the fields after the handler, so the handler sits inside the judge.
    made = HANDLERS[FOUNDING_RECORD](world.own)

    assert reaction_name(made).startswith(reaction_name(FoundingRecordHandler(world.own)))


def test_a_replay_clears_every_table_that_the_founding_handler_fills() -> None:
    assert {table: REBUILT[table] for table in _TABLES} == dict.fromkeys(_TABLES, EVERY_ROW)
