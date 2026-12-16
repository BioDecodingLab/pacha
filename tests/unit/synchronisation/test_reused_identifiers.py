"""Two records with one identifier and other content: the earliest copy counts (UC-10 E17).

The tests settle record files straight into the exchange's rows, as ``Incoming`` does once a
file's stamps check out, and read the history that the bus hands on (D-583, D-601, D-694). A
module's subscriber that catches up between the files must end where one that caught up once
ends, so every order of arrival counts the same copy (C52 of D-1079). The files, records and
people are invented (D-1082).
"""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import (
    EVERY_ROW,
    SUBSCRIBER_STATEMENTS,
    Arrival,
    ReusedCopy,
    Subscriber,
)
from pacha.shared_kernel.files import Module, OwnFile, Tables, TablesOutcome
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import Record, Verdict, encode_record
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, stamp_at
from tests.support.exchange_world import EveryActCounts, waiting_file
from tests.support.records import sample_record

_KEY = ComputerKeyId("a" * 64)
_RECORD = sample_record(record_type="Answer")


def _copy(content: int) -> Record:
    """Give a copy of the one record of these tests, whose body holds the content's number."""
    return _RECORD.model_copy(update={"body": {"value": content}})


def _path(name: str) -> str:
    return waiting_file(name, "0").path


def _fingerprint(name: str) -> str:
    """Give the invented fingerprint of the file with this name."""
    return f"{name:0>64}"[:64]


def _settle(store: ExchangeStore, name: str, minute: int, *records: Record) -> None:
    """Settle a file of the computer's key that carries the records, stamped at the minute.

    The records wait for the arrival check of acts, as a power cut after the settling leaves them
    (D-577).
    """
    file = replace(waiting_file(name, _fingerprint(name)), key=_KEY)
    read = [ReadRecord.read(encode_record(record)) for record in records]
    store.settle(file, read, stamp_at(minute))


def _arrive(store: ExchangeStore, name: str, minute: int, *records: Record) -> None:
    """Settle a file as ``_settle`` does, then judge its acts, every one of which counts."""
    _settle(store, name, minute, *records)
    store.judge_acts(EveryActCounts(), {})


def _repeated_copy(name: str, minute: int) -> ReceivedFile:
    """Give a byte-for-byte copy of a settled file, copied back to the folder of the day before.

    The copy keeps the file's fingerprint and stays marked repeated (UC-10 E17.1, D-601), and its
    path sorts before the file's own.
    """
    return replace(
        waiting_file(name, _fingerprint(name)),
        path=f"shared/records/2030-01-06/{name}.jsonl",
        key=_KEY,
        state=FileState.REPEATED,
        reason="the file is a copy of a file that this computer applied already",
        arrived_at=stamp_at(minute),
    )


@contextmanager
def _store(folder: Path) -> Iterator[tuple[OwnFile, ExchangeStore, ArrivalHistory]]:
    with open_own_file(folder) as own:
        yield own, ExchangeStore(own), ArrivalHistory(own)


def _copies(history: ArrivalHistory) -> list[Arrival]:
    # A vacated place moves only the subscribers' checkpoints, so these tests read the copies.
    return [item for item in history.after(None) if not item.vacated]


def _counted(history: ArrivalHistory) -> list[Arrival]:
    return [item for item in _copies(history) if item.reused is None]


def _reused(history: ArrivalHistory) -> list[Arrival]:
    return [item for item in _copies(history) if item.reused is not None]


def _refused_rows(own: OwnFile) -> int:
    (count,) = own.connection.execute("SELECT COUNT(*) FROM refused_act").fetchone()
    return int(count)


def test_a_later_copy_with_other_content_stays_in_the_history_marked_as_reused(
    tmp_path: Path,
) -> None:
    with _store(tmp_path) as (own, store, history):
        _arrive(store, "first", 1, _copy(1))
        _arrive(store, "second", 2, _copy(2))

        (counted,) = _counted(history)
        (reused,) = _reused(history)
        refused = _refused_rows(own)

    assert counted.record.body == {"value": 1}
    assert counted.record.verdict is Verdict.COUNTS
    assert reused.record.body == {"value": 2}
    assert reused.record.verdict is Verdict.NOT_COUNTED
    assert reused.key == ArrivalKey(stamp_at(2), _RECORD.identifier)
    assert reused.reused == ReusedCopy(counted_in=_path("first"), kept_in=_path("second"))
    # The mark adds no row to the acts that the coordinators may count (UC-10 E17.2).
    assert refused == 0


def test_an_earlier_copy_that_arrives_last_takes_the_count(tmp_path: Path) -> None:
    with _store(tmp_path) as (own, store, history):
        _arrive(store, "later", 5, _copy(1))
        _arrive(store, "earlier", 3, _copy(2))

        (counted,) = _counted(history)
        (reused,) = _reused(history)
        refused = _refused_rows(own)

    # The arrival check judges again from the late file's stamp (D-694).
    assert counted.record.body == {"value": 2}
    assert counted.key.stamp == stamp_at(3)
    assert reused.record.body == {"value": 1}
    assert reused.reused == ReusedCopy(counted_in=_path("earlier"), kept_in=_path("later"))
    assert refused == 0


def test_a_later_copy_with_the_same_content_is_repeated_and_adds_nothing(tmp_path: Path) -> None:
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "first", 1, _copy(1))
        _arrive(store, "again", 2, _copy(1))

        arrived = list(history.after(None))

    assert [(item.key.stamp, item.reused) for item in arrived] == [(stamp_at(1), None)]


def test_a_copy_of_a_reused_copy_keeps_its_earlier_stamp(tmp_path: Path) -> None:
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "first", 1, _copy(1))
        _arrive(store, "second", 4, _copy(2))
        _arrive(store, "third", 2, _copy(2))
        _arrive(store, "fourth", 6, _copy(2))

        (reused,) = _reused(history)

    assert reused.key.stamp == stamp_at(2)
    assert reused.reused == ReusedCopy(counted_in=_path("first"), kept_in=_path("third"))


def test_a_reused_copy_that_arrives_earliest_leaves_the_reused_copies(tmp_path: Path) -> None:
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "first", 3, _copy(1))
        _arrive(store, "second", 5, _copy(2))
        _arrive(store, "third", 1, _copy(2))

        (counted,) = _counted(history)
        (reused,) = _reused(history)

    assert (counted.record.body, counted.key.stamp) == ({"value": 2}, stamp_at(1))
    assert (reused.record.body, reused.key.stamp) == ({"value": 1}, stamp_at(3))


def test_two_copies_in_one_file_count_by_their_lines_and_the_bus_counts_both(
    tmp_path: Path,
) -> None:
    one, two = sorted(
        (_copy(1), _copy(2)), key=lambda copy: ReadRecord.read(encode_record(copy)).fingerprint
    )
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "both", 1, two, one)

        arrived = list(history.after(None))
        count = history.count_through(ArrivalKey(stamp_at(1), _RECORD.identifier))

    # One stamp leaves the lines' fingerprints to choose, so every computer counts one copy.
    copies = [(item.record.body, item.reused is None) for item in arrived if not item.vacated]
    assert copies == [(one.body, True), (two.body, False)]
    # Both copies, and the place that the copy read first left, share the key, so a cut between
    # them leaves a count that the checkpoint does not hold, and the subscriber replays.
    assert count == len(arrived)


def test_the_history_after_a_checkpoint_lists_the_reused_copies_after_it(tmp_path: Path) -> None:
    other = sample_record(record_type="Answer", number=7)
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "first", 1, _copy(1))
        _arrive(store, "second", 2, other)
        _arrive(store, "third", 3, _copy(2))

        after = list(history.after(ArrivalKey(stamp_at(2), other.identifier)))
        everything = list(history.after(None))

    assert [(item.key.stamp, item.reused is None) for item in after] == [(stamp_at(3), False)]
    assert [item.key.stamp for item in everything] == [stamp_at(1), stamp_at(2), stamp_at(3)]


def test_the_history_holds_back_the_reused_copies_and_vacated_places_after_an_unjudged_record(
    tmp_path: Path,
) -> None:
    other = sample_record(record_type="Answer", number=7)
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "later", 3, _copy(1))
        _arrive(store, "earlier", 1, _copy(2))
        _settle(store, "between", 2, other)

        waiting = [
            (item.key.stamp, item.reused is None, item.vacated) for item in history.after(None)
        ]
        store.judge_acts(EveryActCounts(), {})
        judged = [
            (item.key.stamp, item.reused is None, item.vacated) for item in history.after(None)
        ]

    # The minute-1 copy counts, so the minute-3 copy is reused and leaves a vacated place at
    # minute 3. Both wait behind the unjudged minute-2 record, so a role grant there would have
    # its verdict before any coordinator hears of the copy (D-370, C52 of D-1079).
    assert waiting == [(stamp_at(1), True, False)]
    assert judged == [
        (stamp_at(1), True, False),
        (stamp_at(2), True, False),
        (stamp_at(3), False, False),
        (stamp_at(3), True, True),
    ]


def test_a_reused_copy_names_the_accepted_files_before_their_repeated_copies(
    tmp_path: Path,
) -> None:
    with _store(tmp_path) as (_, store, history):
        _arrive(store, "first", 1, _copy(1))
        _arrive(store, "second", 2, _copy(2))
        store.note_file(_repeated_copy("first", 1))
        store.note_file(_repeated_copy("second", 2))

        (reused,) = _reused(history)

    # The notice sends the coordinators to the accepted files, whose records count, though the
    # repeated copies' paths sort first (UC-10 E17.2, D-601).
    assert reused.reused == ReusedCopy(counted_in=_path("first"), kept_in=_path("second"))


# A module's own file, with one row per record that counts and one per reused copy, as the
# rows that Annotation and the shell's notices derive from what the bus hands on.
_SEEN_STATEMENTS: Final = (
    (
        'CREATE TABLE "counted" ("record" TEXT NOT NULL PRIMARY KEY, "body" TEXT NOT NULL,'
        ' "stamp" TEXT NOT NULL) STRICT'
    ),
    (
        'CREATE TABLE "reused" ("line" TEXT NOT NULL PRIMARY KEY, "body" TEXT NOT NULL,'
        ' "stamp" TEXT NOT NULL, "counted_in" TEXT NOT NULL, "kept_in" TEXT NOT NULL) STRICT'
    ),
)
_SEEN_ROWS: Final = {"counted": EVERY_ROW, "reused": EVERY_ROW}

type Seen = tuple[list[tuple[object, ...]], list[tuple[object, ...]]]
"""The rows that a module derived: the copies that it counts, then the reused copies."""


class _Seen:
    """Keeps the copy of each record that counts, and the files of each reused copy."""

    def __init__(self, own: OwnFile) -> None:
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        if arrival is None:
            return
        self._own.connection.execute(
            "INSERT OR REPLACE INTO counted (record, body, stamp) VALUES (?, ?, ?)",
            (str(record.identifier), json.dumps(record.body), arrival.stamp.isoformat()),
        )

    def refused(self, arrival: Arrival) -> None:
        files = arrival.reused
        if files is None:
            return
        self._own.connection.execute(
            "INSERT OR REPLACE INTO reused (line, body, stamp, counted_in, kept_in)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                arrival.fingerprint,
                json.dumps(arrival.record.body),
                arrival.key.stamp.isoformat(),
                files.counted_in,
                files.kept_in,
            ),
        )


@contextmanager
def _module() -> Iterator[tuple[OwnFile, Subscriber]]:
    connection = sqlite3.connect(":memory:")
    tables = Tables(Module.ANNOTATION, 1, (*_SEEN_STATEMENTS, *SUBSCRIBER_STATEMENTS))
    for statement in tables.statements:
        connection.execute(statement)
    with OwnFile(connection, TablesOutcome.CREATED) as own:
        seen = _Seen(own)
        yield (
            own,
            Subscriber(Module.ANNOTATION, own, {"Answer": seen}, rebuilt=_SEEN_ROWS, refusals=seen),
        )


def _rows(own: OwnFile) -> Seen:
    counted = own.connection.execute("SELECT * FROM counted ORDER BY record").fetchall()
    reused = own.connection.execute("SELECT * FROM reused ORDER BY line").fetchall()
    return counted, reused


def _caught_up_between(folder: Path, files: Sequence[tuple[str, int, int]]) -> tuple[Seen, Seen]:
    """Settle the files in order, with a catch-up after each; then replay the history once.

    Returns:
        The rows of the module that caught up after each file, then those of a fresh module that
        caught up once, at the end.
    """
    with _store(folder) as (_, store, history), _module() as (own, subscriber):
        for name, minute, content in files:
            _arrive(store, name, minute, _copy(content))
            subscriber.catch_up(history, Waiting(History()))
        with _module() as (fresh_own, fresh):
            fresh.catch_up(history, Waiting(History()))
            return _rows(own), _rows(fresh_own)


def test_an_earlier_copy_with_a_reused_line_makes_the_modules_count_it(tmp_path: Path) -> None:
    files = [("first", 3, 1), ("second", 5, 2), ("third", 1, 2)]

    between, once = _caught_up_between(tmp_path, files)

    # The third file's copy has the earliest stamp and the content of the second file's copy,
    # so it counts, and the first file's copy becomes the reused one (UC-10 E17.2, D-601).
    assert between == once
    counted, reused = between
    assert counted == [(str(_RECORD.identifier), '{"value": 2}', stamp_at(1).isoformat())]
    assert [row[1:] for row in reused] == [
        ('{"value": 1}', stamp_at(3).isoformat(), _path("third"), _path("first"))
    ]


def test_a_reused_copy_that_comes_again_earlier_names_its_earlier_file(tmp_path: Path) -> None:
    files = [("first", 1, 1), ("second", 5, 2), ("fourth", 3, 2)]

    between, once = _caught_up_between(tmp_path, files)

    assert between == once
    _, reused = between
    assert [row[2:] for row in reused] == [
        (stamp_at(3).isoformat(), _path("first"), _path("fourth"))
    ]


def test_a_counted_copy_that_comes_again_earlier_moves_the_count_to_its_file(
    tmp_path: Path,
) -> None:
    files = [("first", 3, 1), ("second", 5, 2), ("third", 1, 1)]

    between, once = _caught_up_between(tmp_path, files)

    # The reused copy's notice names the file whose copy counts, which is now the third.
    assert between == once
    counted, reused = between
    assert [row[2] for row in counted] == [stamp_at(1).isoformat()]
    assert [row[3:] for row in reused] == [(_path("third"), _path("second"))]


_FILES = st.lists(st.tuples(st.integers(0, 3), st.integers(0, 2)), min_size=2, max_size=4).map(
    lambda files: [(f"file{n}", minute, content) for n, (minute, content) in enumerate(files)]
)


@given(data=st.data(), files=_FILES)
def test_every_order_of_arrival_counts_the_same_copy(
    tmp_path_factory: pytest.TempPathFactory, data: st.DataObject, files: list[tuple[str, int, int]]
) -> None:
    order = data.draw(st.permutations(files), label="order")

    between, _ = _caught_up_between(tmp_path_factory.mktemp("order"), order)
    _, in_file_order = _caught_up_between(tmp_path_factory.mktemp("file_order"), files)

    # A module that caught up between files counts what a module that read the files in another
    # order, once, counts: the copy with the earliest stamp (UC-10 E17.2, C52 of D-1079).
    assert between == in_file_order
    counted, _ = between
    earliest = min(minute for _, minute, _ in files)
    assert [row[2] for row in counted] == [stamp_at(earliest).isoformat()]
