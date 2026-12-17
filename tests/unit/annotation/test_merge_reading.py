"""Where a standing merge sends the code of an individual (UC-49 V1, V5, D-1015)."""

import datetime as dt
import json
import sqlite3
import uuid
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.merges import (
    arrived_moves,
    follow_merges,
    individual_kept,
    individuals_held,
    merged_fields,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, IndividualId, PersonId, RecordId
from pacha.shared_kernel.records import Record, new_record_id

_AT = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)


def _bear(number: int) -> IndividualId:
    return IndividualId(uuid.UUID(int=number))


class _Bounded(sqlite3.Connection):
    """A connection that fails a search which never ends, so a broken guard fails a test."""

    reads = 0

    def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:  # noqa: ANN401  # pylint: disable=line-too-long  # The parent's signature.
        self.reads += 1
        assert self.reads < 100, "the search did not end"
        return super().execute(sql, parameters)


@pytest.fixture(name="connection")
def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", factory=_Bounded)
    connection.execute(
        "CREATE TABLE merge (id TEXT PRIMARY KEY, merged_at TEXT, undone_at TEXT,"
        " kept TEXT NOT NULL, absorbed TEXT NOT NULL)"
    )
    return connection


def _merge(
    connection: sqlite3.Connection, kept: int, absorbed: int, *, undone: bool = False
) -> None:
    connection.execute(
        "INSERT INTO merge (id, merged_at, undone_at, kept, absorbed) VALUES (?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()),
            "2030-01-01T00:00:00+00:00",
            "x" if undone else None,
            str(_bear(kept)),
            str(_bear(absorbed)),
        ),
    )


def test_an_individual_that_no_merge_absorbed_keeps_its_own_code(
    connection: sqlite3.Connection,
) -> None:
    assert individual_kept(connection, _bear(1)) == _bear(1)


def test_an_absorbed_individual_counts_for_the_code_kept(connection: sqlite3.Connection) -> None:
    _merge(connection, 1, 2)

    assert (individual_kept(connection, _bear(2)), individual_kept(connection, _bear(1))) == (
        _bear(1),
        _bear(1),
    )


def test_a_merge_that_was_undone_sends_nothing(connection: sqlite3.Connection) -> None:
    _merge(connection, 1, 2, undone=True)

    assert individual_kept(connection, _bear(2)) == _bear(2)


def test_a_code_follows_the_merges_however_deep(connection: sqlite3.Connection) -> None:
    _merge(connection, 2, 3)
    _merge(connection, 1, 2)

    assert individual_kept(connection, _bear(3)) == _bear(1)


def test_a_damaged_file_that_loops_ends_the_search(connection: sqlite3.Connection) -> None:
    _merge(connection, 1, 2)
    _merge(connection, 2, 1)

    assert individual_kept(connection, _bear(1)) == _bear(2)


@given(st.integers(min_value=2, max_value=12))
def test_a_chain_of_merges_leads_every_member_to_its_head(length: int) -> None:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE merge (id TEXT PRIMARY KEY, merged_at TEXT, undone_at TEXT,"
        " kept TEXT NOT NULL, absorbed TEXT NOT NULL)"
    )
    for member in range(2, length + 1):
        _merge(connection, member - 1, member)

    assert {individual_kept(connection, _bear(member)) for member in range(1, length + 1)} == {
        _bear(1)
    }


def test_the_individuals_a_code_holds_come_deepest_first_and_itself_last() -> None:
    absorbs = {1: [2, 3], 2: [4], 3: [], 4: []}

    held = individuals_held(_bear(1), lambda kept: [_bear(each) for each in absorbs[kept.int]])

    assert held == [_bear(4), _bear(2), _bear(3), _bear(1)]


def test_a_search_that_meets_an_individual_twice_goes_no_further() -> None:
    reads: list[IndividualId] = []

    def loops(kept: IndividualId) -> list[IndividualId]:
        reads.append(kept)
        assert len(reads) < 50, "the search did not end"
        return [_bear(1), _bear(2)]

    assert individuals_held(_bear(1), loops) == [_bear(2), _bear(1)]


class _Counted(dict[int, int]):
    """Pairs of merges that fail a search which never ends, so a broken guard fails a test."""

    reads = 0

    def __getitem__(self, key: int) -> int:
        self.reads += 1
        assert self.reads < 50, "the search did not end"
        return super().__getitem__(key)


def test_an_option_that_no_pair_absorbed_stays_as_it_is() -> None:
    assert follow_merges({2: 1}, 5) == 5


def test_a_pair_sends_the_absorbed_option_on_however_deep() -> None:
    assert follow_merges({3: 2, 2: 1}, 3) == 1


def test_a_loop_of_pairs_ends_the_search() -> None:
    assert follow_merges(_Counted({1: 2, 2: 1}), 1) == 2


def _merge_record(kept: int, absorbed: int) -> Record:
    return Record(
        identifier=RecordId(new_record_id(_AT)),
        type="Merge",
        version=1,
        author=PersonId(uuid.UUID(int=9)),
        key=ComputerKeyId("0" * 64),
        time=_AT,
        superseded_record=None,
        body={"kept": str(_bear(kept)), "absorbed": str(_bear(absorbed))},
    )


def _answer(connection: sqlite3.Connection, field: int, individual: int, *, arrived: bool) -> None:
    connection.execute(
        "INSERT INTO observation (id, arrived_at, field_of_a_sequence, named_individual)"
        " VALUES (?, ?, ?, ?)",
        (
            str(uuid.uuid4()),
            "2030-01-01T00:00:00+00:00" if arrived else None,
            str(uuid.UUID(int=field)),
            str(_bear(individual)),
        ),
    )


def test_a_merge_judges_again_only_the_fields_that_name_what_it_moves(
    connection: sqlite3.Connection,
) -> None:
    connection.execute(
        "CREATE TABLE observation (id TEXT PRIMARY KEY, arrived_at TEXT,"
        " field_of_a_sequence TEXT NOT NULL, named_individual TEXT)"
    )
    _merge(connection, 2, 4)
    _answer(connection, 101, 1, arrived=True)
    _answer(connection, 102, 2, arrived=True)
    _answer(connection, 103, 4, arrived=True)
    _answer(connection, 104, 3, arrived=True)
    _answer(connection, 105, 2, arrived=False)

    touched = merged_fields(connection, _merge_record(1, 2), None)

    assert touched == [uuid.UUID(int=field) for field in (101, 102, 103)]


def test_an_undo_that_landed_moves_votes_at_the_arrival_of_its_own_record(
    connection: sqlite3.Connection,
) -> None:
    connection.execute(
        "CREATE TABLE catalogue_version (id TEXT PRIMARY KEY, entity TEXT NOT NULL,"
        " supersedes TEXT, body TEXT NOT NULL, arrived_stamp TEXT, counts INTEGER NOT NULL)"
    )
    merging, undoing = uuid.UUID(int=1), uuid.UUID(int=2)
    for record, supersedes, stamp, undone in (
        (merging, None, "2030-01-01T00:00:00+00:00", None),
        (undoing, merging, "2030-01-02T00:00:00+00:00", "2030-01-02T00:00:00+00:00"),
    ):
        body = {"kept": str(_bear(1)), "absorbed": str(_bear(2)), "undone_at": undone}
        connection.execute(
            "INSERT INTO catalogue_version VALUES (?, ?, ?, ?, ?, 1)",
            (
                str(record),
                str(merging),
                None if supersedes is None else str(supersedes),
                json.dumps(body),
                stamp,
            ),
        )

    moves = sorted(arrived_moves(connection), key=lambda move: move.arrival.stamp)

    assert [(move.arrival.record, move.standing) for move in moves] == [
        (merging, True),
        (undoing, False),
    ]
