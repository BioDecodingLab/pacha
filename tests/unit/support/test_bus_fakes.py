"""Unit tests of the bus's fakes and of the replay model that the bus tests compare with."""

import sqlite3
from collections.abc import Iterator

import pytest

from pacha.shared_kernel.bus import WaitingRecord
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import (
    WORK_STATEMENT,
    CutSwitch,
    History,
    Ledger,
    ListRun,
    PowerCutError,
    UnrankedLedger,
    Waiting,
    arrival,
    ledger_tables,
    replay,
    stamp_at,
)
from tests.support.records import sample_record


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    for statement in ledger_tables(Module.MEDIA).statements:
        connection.execute(statement)
    yield connection
    connection.close()


def test_the_history_lists_arrivals_after_a_key_in_arrival_order_and_counts_up_to_one() -> None:
    first, second, third = (sample_record(number=number) for number in range(3))
    history = History()
    history.land(arrival(third, 3), arrival(first, 1), arrival(second, 2))
    middle = ArrivalKey(stamp_at(2), second.identifier)

    assert [item.record.identifier for item in history.after(None)] == [
        first.identifier,
        second.identifier,
        third.identifier,
    ]
    assert [item.record.identifier for item in history.after(middle)] == [third.identifier]
    assert history.count_through(middle) == 2
    assert history.last() == ArrivalKey(stamp_at(3), third.identifier)
    assert history.reads == 2


def test_a_second_landing_of_one_key_adds_nothing() -> None:
    record = sample_record()
    history = History()
    history.land(arrival(record, 1))

    history.land(arrival(record, 1, Verdict.NOT_COUNTED))

    assert [item.record.verdict for item in history.arrivals.values()] == [Verdict.COUNTS]
    assert History().last() is None


def test_a_record_stops_waiting_once_it_arrived() -> None:
    sent, kept = sample_record(number=1), sample_record(number=2)
    history = History()
    waiting = Waiting(history, [sent, kept])

    history.land(arrival(sent, 1))

    assert waiting.records() == [kept]
    assert [item.record for item in waiting.waiting()] == [kept]


def test_the_cut_switch_cuts_at_the_chosen_handing_then_stays_off() -> None:
    switch = CutSwitch(countdown=2)

    switch.tick()
    with pytest.raises(PowerCutError):
        switch.tick()
    switch.tick()

    assert switch.countdown is None


def test_the_ledger_ranks_arrivals_and_ignores_a_record_that_arrived_already(
    connection: sqlite3.Connection,
) -> None:
    ledger = Ledger(connection)
    first, second = sample_record(number=1), sample_record(number=2)
    early, late = arrival(first, 1), arrival(second, 2, Verdict.NOT_COUNTED)

    ledger.handle(second, None)
    ledger.handle(early.record, early.key)
    ledger.handle(late.record, late.key)
    ledger.handle(early.record, ArrivalKey(stamp_at(5), first.identifier))

    assert ledger.rows() == {
        (str(first.identifier), "counts", 0),
        (str(second.identifier), "not counted", 1),
    }


def test_the_run_lister_lists_a_run_once_whether_it_waits_or_arrived(
    connection: sqlite3.Connection,
) -> None:
    connection.execute(WORK_STATEMENT)
    lister = ListRun(connection)
    run = sample_record(record_type="Run", number=1)
    landed = arrival(run, 1)

    lister.handle(run, None)
    lister.handle(landed.record, landed.key)

    assert connection.execute("SELECT id, kind FROM work").fetchall() == [
        (str(run.identifier), "Training")
    ]


def test_the_unranked_ledger_keeps_each_arrived_verdict_without_a_rank_as_its_replay_predicts(
    connection: sqlite3.Connection,
) -> None:
    unranked = UnrankedLedger(Ledger(connection))
    first, second, mine = (sample_record(number=number) for number in range(3))
    landed = [arrival(first, 1), arrival(second, 2, Verdict.NOT_COUNTED)]

    for item in landed:
        unranked.handle(item.record, item.key)
    unranked.handle(mine, None)

    expected = {
        (str(first.identifier), "counts", None),
        (str(second.identifier), "not counted", None),
        (str(mine.identifier), None, None),
    }
    assert unranked.ledger.rows() == expected
    waiting = [WaitingRecord.stored(mine)]
    assert replay(landed, waiting, frozenset({"Answer"}), ranked=False) == expected


def test_the_replay_ranks_by_arrival_keeps_the_first_copy_and_adds_the_waiting_records() -> None:
    first, second, mine, note = (sample_record(number=number) for number in range(4))
    arrivals = [
        arrival(second, 4),
        arrival(first, 2),
        arrival(first, 6, Verdict.NOT_COUNTED),
        arrival(note.model_copy(update={"type": "Note"}), 1),
    ]

    rows = replay(arrivals, [WaitingRecord.stored(r) for r in (mine, first)], frozenset({"Answer"}))

    assert rows == {
        (str(first.identifier), "counts", 0),
        (str(second.identifier), "counts", 1),
        (str(mine.identifier), None, None),
    }
