"""A founding against the real SQLite files: what Annotation writes when the record reaches it.

The first tests found an invented organisation through Synchronisation and membership, as the
founder's computer does, write the record file and land its records on a second computer that
runs Annotation's subscriber. The second computer must hold the rule, the fields and their
starting values once, also after a second handing of the record and after a replay (D-1098, C52
of D-1079, D-694). The property test checks the same for any founding record, handed in any way.
"""

import datetime as dt
import json
import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.defaults import DEFAULT_FIELDS
from pacha.annotation.subscriber import FOUNDING_RECORD, AnnotationSubscriber, FoundingRecordHandler
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.synchronisation import records
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_founding import FOUNDER, FOUNDING_TABLES, ORGANISATION
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import DETAILS, PLACE, SHARED, FoundingWorld, access, founding_world
from tests.support.records import record_ids

_DEFAULT_TABLES = FOUNDING_TABLES


def _records_of_a_founding(world: FoundingWorld, path: Path) -> list[Record]:
    """Write the founder's record file and read its records back, as another computer does."""
    waiting = world.outbox.records_for(SHARED)
    body = records.read_body(
        records.FoundingBody,
        next(record for record in waiting if record.type == records.FOUNDING_RECORD),
    )
    signer = world.secrets.signer_of(body.computer_key)
    world.outbox.write_file(SHARED, waiting, body.organisation, signer, path)
    # The first line and the last are the file's own; the records lie between them (D-581).
    return [decode_record(line) for line in read_locked(path).splitlines()[1:-1]]


class _Computer:
    """A second computer: Annotation's own file, a bus and the history of what arrived."""

    def __init__(self, own: OwnFile) -> None:
        self.own = own
        self.history = History()
        self.bus = RecordBus(self.history, Waiting(self.history))
        self.bus.subscribe(AnnotationSubscriber(own).subscriber)

    def land(self, *landed: Record, first_minute: int = 1) -> None:
        for minute, record in enumerate(landed, start=first_minute):
            self.history.land(arrival(record, minute))
        self.bus.catch_up()

    def rows(self, statement: str) -> list[tuple[object, ...]]:
        return [tuple(row) for row in self.own.connection.execute(statement)]

    def digest(self) -> str:
        return database_digest(self.own.connection)


def _rows_of_the_defaults(computer: _Computer) -> list[list[tuple[object, ...]]]:
    return [
        computer.rows(
            f'SELECT * FROM "{table}" ORDER BY 1, 2'  # noqa: S608  # nosec B608 # Fixed table names.
        )
        for table in _DEFAULT_TABLES
    ]


def test_a_computer_that_receives_the_record_file_finds_the_rule_and_the_fields_once(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "member").mkdir()
    with founding_world(tmp_path / "founder") as founder:
        founder.service.found_organisation(access(), PLACE, DETAILS)
        landed = _records_of_a_founding(founder, tmp_path / "file.jsonl")
        body = records.read_body(
            records.FoundingBody, next(r for r in landed if r.type == records.FOUNDING_RECORD)
        )
        with open_own_file(tmp_path / "member") as own:
            member = _Computer(own)

            member.land(*landed)

            rule = member.rows("SELECT organisation, signed_by, number FROM consensus_rule")
            assert rule == [(str(body.organisation), str(body.coordinator), 1)]
            fields = member.rows("SELECT organisation FROM observation_field")
            assert fields == [(str(body.organisation),)] * len(DEFAULT_FIELDS)
            assert member.rows("SELECT COUNT(*) FROM number_field") == [(1,)]
            assert member.rows("SELECT COUNT(*) FROM observation_field_dependents") == [(3,)]


def _values_in_order(computer: _Computer) -> list[tuple[str, int, str]]:
    # Each value as its field's Camtrap DP column, its position and its Spanish name.
    return [
        (str(column), int(str(position)), str(json.loads(str(name))["original"]))
        for column, position, name in computer.rows(
            "SELECT f.camtrap_column, v.position, v.name FROM field_value v"
            " JOIN observation_field f ON f.id = v.field ORDER BY f.camtrap_column, v.position"
        )
    ]


def test_a_member_finds_each_starting_value_once_and_in_order_also_after_a_second_handing(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "member").mkdir()
    with founding_world(tmp_path / "founder") as founder:
        founder.service.found_organisation(access(), PLACE, DETAILS)
        landed = _records_of_a_founding(founder, tmp_path / "file.jsonl")
        founding = next(r for r in landed if r.type == records.FOUNDING_RECORD)
        expected = sorted(
            (default.camtrap_column, position, value.name.original)
            for default in DEFAULT_FIELDS
            for position, value in enumerate(default.values)
        )
        with open_own_file(tmp_path / "member") as own:
            member = _Computer(own)
            member.land(*landed)
            first, before = _values_in_order(member), member.digest()

            # The second handing carries the arrival that land gave the record.
            again = arrival(founding, landed.index(founding) + 1)
            with own.transaction():
                FoundingRecordHandler(own).handle(again.record, again.key)

            assert member.digest() == before
            assert first == _values_in_order(member) == expected
            assert len(expected) == 21
            assert member.rows("SELECT COUNT(DISTINCT id) FROM field_value") == [(21,)]
            assert member.rows(
                "SELECT DISTINCT f.organisation FROM field_value v"
                " JOIN observation_field f ON f.id = v.field"
            ) == [(founding.body["organisation"],)]


def test_the_rule_and_the_fields_are_the_same_on_the_founders_computer_and_on_a_members(
    tmp_path: Path,
) -> None:
    for name in ("founder", "member", "annotation"):
        (tmp_path / name).mkdir()
    with founding_world(tmp_path / "founder") as founder:
        founder.service.found_organisation(access(), PLACE, DETAILS)
        landed = _records_of_a_founding(founder, tmp_path / "file.jsonl")
        waiting = [r for r in landed if r.type == records.FOUNDING_RECORD]
        with (
            open_own_file(tmp_path / "annotation") as first_own,
            open_own_file(tmp_path / "member") as second_own,
        ):
            # The founder's computer hands the record while it waits, then when it arrives.
            first, second = _Computer(first_own), _Computer(second_own)
            first.bus.hand_on_waiting(tuple(waiting))
            first.land(*landed)
            second.land(*landed)

            assert _rows_of_the_defaults(first) == _rows_of_the_defaults(second)
            assert first.digest() == second.digest()


def test_a_replay_after_a_late_record_leaves_the_rule_and_the_fields_as_they_were(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "member").mkdir()
    with founding_world(tmp_path / "founder") as founder:
        founder.service.found_organisation(access(), PLACE, DETAILS)
        landed = _records_of_a_founding(founder, tmp_path / "file.jsonl")
        founding = next(r for r in landed if r.type == records.FOUNDING_RECORD)
        late = next(r for r in landed if r.type == records.PERSON)
        with open_own_file(tmp_path / "member") as own:
            member = _Computer(own)
            member.land(founding, first_minute=5)
            before = _rows_of_the_defaults(member)

            # A record that arrives before the checkpoint makes the subscriber clear what its
            # handlers derived and replay every arrived record (D-694).
            member.history.land(arrival(late, 1))
            member.bus.catch_up()

            assert _rows_of_the_defaults(member) == before
            assert member.rows("SELECT COUNT(*) FROM consensus_rule") == [(1,)]


def test_a_fresh_file_that_replays_every_record_holds_the_rows_of_the_live_file(
    tmp_path: Path,
) -> None:
    for name in ("founder", "live", "fresh"):
        (tmp_path / name).mkdir()
    with founding_world(tmp_path / "founder") as founder:
        founder.service.found_organisation(access(), PLACE, DETAILS)
        landed = _records_of_a_founding(founder, tmp_path / "file.jsonl")
        with (
            open_own_file(tmp_path / "live") as live_own,
            open_own_file(tmp_path / "fresh") as fresh_own,
        ):
            live, fresh = _Computer(live_own), _Computer(fresh_own)
            live.bus.hand_on_waiting(tuple(landed))
            live.land(*landed)
            fresh.land(*landed)

            assert _rows_of_the_defaults(live) == _rows_of_the_defaults(fresh)


def _founding(identifier: RecordId, made: dt.datetime) -> Record:
    return Record(
        identifier=identifier,
        type=FOUNDING_RECORD,
        version=1,
        author=FOUNDER,
        key=KEY,
        time=made,
        superseded_record=None,
        body={"organisation": str(ORGANISATION), "coordinator": str(FOUNDER)},
    )


# Hypothesis draws a time with its zone from naive bounds, so these two are never clock readings.
_EARLIEST = dt.datetime(2000, 1, 1)  # noqa: DTZ001  # A naive bound for Hypothesis, never a clock reading.
_LATEST = dt.datetime(2100, 1, 1)  # noqa: DTZ001  # The same kind of bound.


def test_any_founding_record_leaves_the_same_rows_however_often_and_whenever_it_is_handed() -> None:
    @given(
        identifier=record_ids,
        made=st.datetimes(min_value=_EARLIEST, max_value=_LATEST, timezones=st.just(dt.UTC)),
        minute=st.integers(min_value=1, max_value=2000),
        waits_first=st.booleans(),
        repeats=st.integers(min_value=1, max_value=3),
    )
    def check(
        identifier: RecordId, made: dt.datetime, minute: int, *, waits_first: bool, repeats: int
    ) -> None:
        record = _founding(identifier, made)
        landed = arrival(record, minute)
        with tempfile.TemporaryDirectory() as folder:
            with PartitionWorld.open(Path(folder) / "once") as once:
                once.history.land(landed)
                once.bus.catch_up()
                expected = database_digest(once.own.connection)
            with PartitionWorld.open(Path(folder) / "often") as often:
                if waits_first:
                    often.bus.hand_on_waiting((record,))
                for _ in range(repeats):
                    with often.own.transaction():
                        FoundingRecordHandler(often.own).handle(landed.record, landed.key)
                often.history.land(landed)
                often.bus.catch_up()

                assert database_digest(often.own.connection) == expected

    check()  # pylint: disable=no-value-for-parameter,missing-kwoa  # Hypothesis supplies the arguments.
