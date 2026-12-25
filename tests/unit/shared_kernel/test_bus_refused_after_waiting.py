"""Unit tests of the replay that takes back what a waiting record gave (D-370, C52 of D-1079).

A computer applies its own records while they wait. When one of them arrives not counted, the
subscriber clears the derived rows and replays the records that arrived. Each test hands the
status keeper numbered records over a module file in memory. The keeper writes a number into a
member's row and never takes it back, so the row shows whether the subscriber replayed.
"""

import dataclasses
import sqlite3
from collections.abc import Iterator, Mapping

import pytest

from pacha.shared_kernel.bus import (
    EVERY_ROW,
    DerivedRows,
    ReusedCopy,
    Subscriber,
    WaitingRecord,
)
from pacha.shared_kernel.files import ColumnValue, Module, OwnFile, TablesOutcome
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import (
    MEMBER,
    MEMBER_NAME,
    MEMBER_REBUILT,
    MEMBER_STATEMENT,
    NO_STATUS,
    CutSwitch,
    History,
    MemberRow,
    PowerCutError,
    StatusKeeper,
    Waiting,
    add_member,
    arrival,
    kept,
    ledger_tables,
    member_rows,
)
from tests.support.records import sample_record


@pytest.fixture
def own() -> Iterator[OwnFile]:
    connection = sqlite3.connect(":memory:")
    for statement in (*ledger_tables(Module.SYNCHRONISATION).statements, MEMBER_STATEMENT):
        connection.execute(statement)
    add_member(connection)
    with OwnFile(connection, TablesOutcome.CREATED) as file:
        yield file


@pytest.fixture
def history() -> History:
    return History()


@pytest.fixture
def waiting(history: History) -> Waiting:
    return Waiting(history)


@dataclasses.dataclass(frozen=True)
class _ProgressKeeper:
    """A handler that keeps a row outside the derived ones for each record that waits.

    The handler finds that row through the member's derived row, as the Desktop shell finds the
    progress of a listed run through the run's row.

    Attributes:
        keeper: The status keeper, which writes the derived rows.
    """

    keeper: StatusKeeper

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        connection = self.keeper.connection
        number = str(record.body["number"])
        if arrival is None:
            connection.execute("INSERT OR IGNORE INTO kept (note) VALUES (?)", (number,))
        if record.verdict is Verdict.NOT_COUNTED:
            connection.execute(
                "DELETE FROM kept WHERE note = ? AND note IN (SELECT status FROM member)",
                (number,),
            )
        self.keeper.handle(record, arrival)


def _about(member: str, number: int, note: str | None = None) -> Record:
    body = {"member": member, "number": number, "note": note}
    return sample_record().model_copy(update={"body": body})


def _lena(status: str, note: str | None = None) -> MemberRow:
    return (MEMBER, MEMBER_NAME, status, note)


def _started(own: OwnFile) -> tuple[Subscriber, StatusKeeper]:
    keeper = StatusKeeper(own.connection)
    subscriber = Subscriber(Module.SYNCHRONISATION, own, {"Answer": keeper}, rebuilt=MEMBER_REBUILT)
    return subscriber, keeper


def _lines(own: OwnFile) -> list[str]:
    return [str(line) for (line,) in own.connection.execute("SELECT line FROM subscriber_waiting")]


def test_a_record_that_arrives_not_counted_leaves_a_column_that_no_other_gives_at_its_default(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, _ = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    mine = _about(MEMBER, 2, "away until May")
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    while_it_waited = member_rows(own.connection)
    history.land(arrival(mine, 2, Verdict.NOT_COUNTED))

    subscriber.catch_up(history, waiting)

    # No record gives the member's name, so the name stays (D-770).
    assert while_it_waited == [_lena("2", "away until May")]
    assert member_rows(own.connection) == [_lena("1")]


@pytest.mark.parametrize("always_given", ["status", "note"])
def test_a_member_whom_only_a_refused_record_gave_loses_her_row(
    own: OwnFile, history: History, waiting: Waiting, always_given: str
) -> None:
    # The default of the status is a text and the default of the note is NULL.
    defaults: dict[str, ColumnValue] = {"status": NO_STATUS, "note": None}
    rebuilt = {"member": DerivedRows.resetting(defaults, always_given=always_given)}
    keeper = StatusKeeper(own.connection)
    subscriber = Subscriber(Module.SYNCHRONISATION, own, {"Answer": keeper}, rebuilt=rebuilt)
    history.land(arrival(_about(MEMBER, 1, "on leave"), 1))
    mine = _about("nuno", 2, "new")
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    while_it_waited = member_rows(own.connection)
    history.land(arrival(mine, 2, Verdict.NOT_COUNTED))

    subscriber.catch_up(history, waiting)

    assert while_it_waited == [_lena("1", "on leave"), ("nuno", None, "2", "new")]
    assert member_rows(own.connection) == [_lena("1", "on leave")]


def test_a_member_whom_no_record_gives_loses_her_row_after_a_replay_that_a_cut_stopped(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    # The cut comes after the clearing, so the next catch-up goes on from the checkpoint and
    # starts no replay of its own.
    switch = CutSwitch()
    keeper = StatusKeeper(own.connection, switch)
    subscriber = Subscriber(Module.SYNCHRONISATION, own, {"Answer": keeper}, rebuilt=MEMBER_REBUILT)
    history.land(arrival(sample_record(number=1), 1))
    mine = _about("nuno", 2)
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    history.land(arrival(mine, 2, Verdict.NOT_COUNTED))
    switch.countdown = 2
    with pytest.raises(PowerCutError):
        subscriber.catch_up(history, waiting)
    after_the_cut = member_rows(own.connection)

    subscriber.catch_up(history, waiting)

    assert after_the_cut == [_lena(NO_STATUS), ("nuno", None, NO_STATUS, None)]
    assert member_rows(own.connection) == [_lena("1")]


def test_a_member_keeps_her_row_until_a_catch_up_that_hands_every_record(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    # Record 1 does not count and starts the replay. The file with record 2, which gives the
    # member, went up and has not come back, so the subscriber cannot tell that a record gives her.
    subscriber, _ = _started(own)
    refused, hers = sample_record(number=1), sample_record(number=2)
    waiting.made.append(refused)
    subscriber.catch_up(history, waiting)
    history.land(arrival(refused, 1, Verdict.NOT_COUNTED))
    waiting.some_missing = True
    subscriber.catch_up(history, waiting)
    while_it_was_missing = member_rows(own.connection)
    waiting.some_missing = False
    history.land(arrival(hers, 2))

    subscriber.catch_up(history, waiting)

    assert while_it_was_missing == [_lena(NO_STATUS)]
    assert member_rows(own.connection) == [_lena("2")]


def test_a_member_whom_a_waiting_record_gives_keeps_her_name_through_a_replay(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    # Record 1 does not count and starts the replay. Only record 2 gives the member again, and
    # the subscriber hands it after every arrived record.
    subscriber, _ = _started(own)
    refused, hers = sample_record(number=1), sample_record(number=2)
    waiting.made.extend([refused, hers])
    subscriber.catch_up(history, waiting)
    history.land(arrival(refused, 1, Verdict.NOT_COUNTED))

    subscriber.catch_up(history, waiting)

    assert member_rows(own.connection) == [_lena("2")]


def test_a_cut_while_the_line_is_written_leaves_neither_the_rows_nor_the_line(
    own: OwnFile,
) -> None:
    # Rows without their line would stay for good if their record arrived not counted.
    subscriber, _ = _started(own)
    own.connection.execute(
        "CREATE TRIGGER cut BEFORE INSERT ON subscriber_waiting"
        " BEGIN SELECT RAISE(ABORT, 'the power went out'); END"
    )

    with pytest.raises(sqlite3.IntegrityError, match="the power went out"):
        subscriber.take_waiting([sample_record(number=1)])

    assert member_rows(own.connection) == [_lena(NO_STATUS)]
    assert _lines(own) == []


def test_a_record_refused_after_a_restart_leaves_what_the_counted_records_give(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, _ = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    mine = sample_record(number=2)
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    history.land(arrival(mine, 2, Verdict.NOT_COUNTED))

    restarted, keeper = _started(own)
    restarted.catch_up(history, waiting)

    assert member_rows(own.connection) == [_lena("1")]
    # The handler hears the refused record before the clearing, and again in the replay.
    assert keeper.handings == ["2", "1", "2"]


@pytest.mark.parametrize("late", [False, True], ids=["alone", "beside a late record"])
def test_the_handler_hears_each_refusal_while_the_rows_that_the_records_gave_still_stand(
    own: OwnFile, history: History, waiting: Waiting, *, late: bool
) -> None:
    # The handler can delete a row outside the derived ones only while the derived rows that lead
    # to it stand. A late record starts a replay of its own, which must not skip the refusals.
    keeper = _ProgressKeeper(StatusKeeper(own.connection))
    subscriber = Subscriber(Module.SYNCHRONISATION, own, {"Answer": keeper}, rebuilt=MEMBER_REBUILT)
    history.land(arrival(sample_record(number=1), 1))
    first, second = _about("nuno", 2), _about("elsa", 3)
    waiting.made.extend([first, second])
    subscriber.catch_up(history, waiting)
    while_they_waited = kept(own.connection)
    history.land(*(arrival(record, 2, Verdict.NOT_COUNTED) for record in (first, second)))
    if late:
        history.land(arrival(sample_record(number=4), 0))

    subscriber.catch_up(history, waiting)

    assert while_they_waited == {"2", "3"}
    assert kept(own.connection) == set()
    assert member_rows(own.connection) == [_lena("1")]


def test_a_vacated_place_of_a_refused_record_reaches_no_handler(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    # Two files of one exchange carried the refused record, and the later-stamped came first. The
    # record moved to the earlier stamp and left a vacated place (UC-10 E14.2).
    subscriber, keeper = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    mine = sample_record(number=2)
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    keeper.handings.clear()
    vacated = dataclasses.replace(arrival(mine, 3, Verdict.NOT_COUNTED), vacated=True)
    history.land(arrival(mine, 2, Verdict.NOT_COUNTED), vacated)

    subscriber.catch_up(history, waiting)

    # The refused record comes once before the clearing and once in the replay.
    assert keeper.handings == ["2", "1", "2"]


def test_each_of_two_waiting_records_is_taken_back_when_it_arrives_not_counted(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, _ = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    first, second = sample_record(number=2), sample_record(number=3)
    waiting.made.extend([first, second])
    subscriber.catch_up(history, waiting)

    history.land(arrival(first, 2, Verdict.NOT_COUNTED))
    subscriber.catch_up(history, waiting)
    after_first = member_rows(own.connection)
    history.land(arrival(second, 3, Verdict.NOT_COUNTED))
    subscriber.catch_up(history, waiting)

    assert after_first == [_lena("3")]
    assert member_rows(own.connection) == [_lena("1")]


def test_a_record_that_arrives_counted_starts_no_replay_and_takes_its_line_out(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, keeper = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    mine = sample_record(number=2)
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    kept_while_it_waited = _lines(own)
    history.land(arrival(mine, 2))

    subscriber.catch_up(history, waiting)

    # Record 1 is handed once, so the second catch-up resumed after the checkpoint.
    assert keeper.handings == ["1", "2", "2"]
    assert history.reads == 2
    assert kept_while_it_waited == [WaitingRecord.stored(mine).fingerprint]
    assert _lines(own) == []


@pytest.mark.parametrize("record_type", ["Answer", "Flag"])
def test_a_refused_record_that_no_handler_applied_here_starts_no_replay(
    own: OwnFile, history: History, waiting: Waiting, record_type: str
) -> None:
    # Another computer made the Answer, and no handler of this module takes a Flag made here. The
    # line of record 3, which still waits, is no reason to replay.
    subscriber, keeper = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    refused = sample_record(record_type=record_type, number=2)
    waiting.made.append(sample_record(number=3))
    if record_type == "Flag":
        waiting.made.append(refused)
    subscriber.catch_up(history, waiting)
    history.land(arrival(refused, 2, Verdict.NOT_COUNTED))

    subscriber.catch_up(history, waiting)

    assert keeper.handings.count("1") == 1
    assert member_rows(own.connection) == [_lena("3")]


def test_a_copy_that_loses_its_identifier_to_another_copy_is_taken_back(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    # The other copy reuses the identifier with other content and the earlier stamp, so it counts
    # and the copy made here does not (UC-10 E17). No handler takes the type of the other copy,
    # so only the replay can bring the status back. The line tells the two copies apart.
    subscriber, _ = _started(own)
    history.land(arrival(sample_record(number=1), 1))
    mine = sample_record(number=2)
    other = mine.model_copy(update={"type": "Flag"})
    waiting.made.append(mine)
    subscriber.catch_up(history, waiting)
    files = ReusedCopy(counted_in="records/other.jsonl", kept_in="records/mine.jsonl")
    losing = dataclasses.replace(arrival(mine, 3, Verdict.NOT_COUNTED), reused=files)
    history.land(arrival(other, 2), losing)

    subscriber.catch_up(history, waiting)

    assert member_rows(own.connection) == [_lena("1")]


def test_the_line_of_a_record_that_the_outbox_took_back_goes_with_the_next_replay(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, _ = _started(own)
    history.land(arrival(sample_record(number=2), 2))
    taken_back = sample_record(number=3)
    subscriber.take_waiting([taken_back])
    subscriber.catch_up(history, waiting)
    kept_before = _lines(own)
    history.land(arrival(sample_record(number=1), 1))

    subscriber.catch_up(history, waiting)

    assert len(kept_before) == 1
    assert _lines(own) == []
    assert member_rows(own.connection) == [_lena("2")]


_RESET = (("status", NO_STATUS),)


@pytest.mark.parametrize(
    ("reset", "always_given"),
    [(_RESET, None), (_RESET, "colour"), ((), "status")],
    ids=["no such column", "a column that is not reset", "a table that deletes its rows"],
)
def test_a_table_names_the_column_that_every_record_fills_only_among_those_it_resets(
    reset: tuple[tuple[str, ColumnValue], ...], always_given: str | None
) -> None:
    with pytest.raises(ValueError, match="names the reset column that every record fills"):
        DerivedRows(reset=reset, always_given=always_given)


def test_a_table_never_deletes_rows_and_resets_columns_at_once() -> None:
    with pytest.raises(ValueError, match="either deletes its derived rows or resets"):
        DerivedRows("kind", frozenset({"Training"}), _RESET, "status")


@pytest.mark.parametrize(
    "rebuilt",
    [
        {
            "member": DerivedRows.resetting(
                {"status": NO_STATUS, "colour": None}, always_given="status"
            )
        },
        {
            "ledger": EVERY_ROW,
            "member": DerivedRows.resetting({"colour": None}, always_given="colour"),
        },
    ],
    ids=["beside a known column", "in the second table"],
)
def test_a_subscriber_refuses_to_reset_a_column_that_its_table_lacks(
    own: OwnFile, rebuilt: Mapping[str, DerivedRows]
) -> None:
    with pytest.raises(ValueError, match=r"table member of .+ has no column colour"):
        Subscriber(Module.SYNCHRONISATION, own, {}, rebuilt=rebuilt)
