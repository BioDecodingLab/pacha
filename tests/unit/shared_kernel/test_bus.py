"""Unit tests of the event bus and the subscriber's checkpoint (D-1056, D-1091, C52 of D-1079).

Each subscriber writes a module file in memory, so each test owns its data.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

import pytest

from pacha.shared_kernel.bus import (
    CHECKPOINT_TABLE,
    EVERY_ROW,
    Arrival,
    DerivedRows,
    RecordBus,
    RecordHandler,
    Subscriber,
)
from pacha.shared_kernel.files import Module, OwnFile, TablesOutcome
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from tests.support.bus import (
    REBUILT,
    WORK_STATEMENT,
    CutSwitch,
    History,
    Ledger,
    ListRun,
    Waiting,
    arrival,
    keep,
    kept,
    ledger_tables,
    replay,
    stamp_at,
)
from tests.support.records import sample_record

type FileMaker = Callable[[], OwnFile]


@pytest.fixture
def new_file() -> Iterator[FileMaker]:
    with ExitStack() as files:

        def make() -> OwnFile:
            connection = sqlite3.connect(":memory:")
            for statement in ledger_tables(Module.ANNOTATION).statements:
                connection.execute(statement)
            return files.enter_context(OwnFile(connection, TablesOutcome.CREATED))

        yield make


@pytest.fixture
def own(new_file: FileMaker) -> OwnFile:
    return new_file()


@pytest.fixture
def history() -> History:
    return History()


@pytest.fixture
def waiting(history: History) -> Waiting:
    return Waiting(history)


def _wired(
    own: OwnFile, *types: str, module: Module = Module.ANNOTATION
) -> tuple[Subscriber, Ledger]:
    ledger = Ledger(own.connection)
    return Subscriber(module, own, dict.fromkeys(types, ledger), rebuilt=REBUILT), ledger


def _subscriber(own: OwnFile, *types: str, module: Module = Module.ANNOTATION) -> Subscriber:
    return _wired(own, *types, module=module)[0]


def test_a_key_orders_by_stamp_then_by_record() -> None:
    low, high = uuid.UUID(int=1), uuid.UUID(int=2)

    keys = [
        ArrivalKey(stamp_at(2), RecordId(low)),
        ArrivalKey(stamp_at(1), RecordId(high)),
        ArrivalKey(stamp_at(1), RecordId(low)),
    ]

    assert sorted(keys) == [keys[2], keys[1], keys[0]]


def test_a_key_refuses_a_stamp_without_its_time_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        ArrivalKey(dt.datetime(2030, 1, 7, 9, 30), RecordId(uuid.UUID(int=1)))  # noqa: DTZ001  # Naive on purpose.


def test_an_arrival_refuses_the_key_of_another_record() -> None:
    record = sample_record()
    other = arrival(sample_record(), 1)

    with pytest.raises(ValueError, match="cannot place"):
        Arrival(other.key, record.model_copy(update={"verdict": Verdict.COUNTS}), other.fingerprint)


def test_an_arrival_refuses_a_record_without_its_verdict() -> None:
    record = sample_record()

    with pytest.raises(ValueError, match="verdict"):
        Arrival(ArrivalKey(stamp_at(1), record.identifier), record, Fingerprint("ab" * 32))


def test_a_new_file_has_no_checkpoint_and_the_subscriber_names_its_types(own: OwnFile) -> None:
    subscriber = _subscriber(own, "Answer", "Flag")

    assert subscriber.checkpoint is None
    assert subscriber.types == {"Answer", "Flag"}


def test_a_waiting_record_reaches_its_handler_and_leaves_the_checkpoint(own: OwnFile) -> None:
    subscriber, ledger = _wired(own, "Answer")
    answer, flag = sample_record(), sample_record(record_type="Flag")

    subscriber.take_waiting([answer, flag])

    assert ledger.handings == [(str(answer.identifier), None)]
    assert ledger.rows() == {(str(answer.identifier), None, None)}
    assert subscriber.checkpoint is None


def test_a_record_with_a_verdict_no_longer_waits(own: OwnFile) -> None:
    subscriber = _subscriber(own, "Answer")

    with pytest.raises(ValueError, match="no longer waits"):
        subscriber.take_waiting([arrival(sample_record(), 1).record])


def test_arrived_records_reach_the_handler_in_arrival_order_with_their_verdicts(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    first, second, third = (sample_record(number=number) for number in range(3))
    history.land(arrival(third, 9), arrival(first, 2), arrival(second, 5, Verdict.NOT_COUNTED))

    subscriber.catch_up(history, waiting)

    assert [identifier for identifier, _ in ledger.handings] == [
        str(record.identifier) for record in (first, second, third)
    ]
    assert ledger.rows() == {
        (str(first.identifier), "counts", 0),
        (str(second.identifier), "not counted", 1),
        (str(third.identifier), "counts", 2),
    }
    assert subscriber.checkpoint == ArrivalKey(stamp_at(9), third.identifier)


def test_records_of_other_types_move_the_checkpoint_without_a_handler(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    answer, note = sample_record(), sample_record(record_type="Note")
    history.land(arrival(answer, 1), arrival(note, 2))

    subscriber.catch_up(history, waiting)

    assert ledger.handings == [(str(answer.identifier), ArrivalKey(stamp_at(1), answer.identifier))]
    assert subscriber.checkpoint == ArrivalKey(stamp_at(2), note.identifier)
    assert _subscriber(own, "Answer").checkpoint == subscriber.checkpoint


def test_a_second_catch_up_hands_no_arrived_record_again(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    history.land(arrival(sample_record(), 1))
    subscriber.catch_up(history, waiting)

    subscriber.catch_up(history, waiting)

    assert len(ledger.handings) == 1


def test_each_catch_up_starts_from_the_checkpoint_and_hands_each_record_once(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    note = sample_record(record_type="Note", number=0)
    answers = [sample_record(number=number) for number in range(1, 4)]
    history.land(arrival(note, 1), arrival(answers[0], 2))
    subscriber.catch_up(history, waiting)
    history.land(arrival(answers[1], 3))
    subscriber.catch_up(history, waiting)
    history.land(arrival(answers[2], 4))

    subscriber.catch_up(history, waiting)

    assert [identifier for identifier, _ in ledger.handings] == [
        str(answer.identifier) for answer in answers
    ]
    assert subscriber.checkpoint == ArrivalKey(stamp_at(4), answers[2].identifier)


def test_a_restarted_subscriber_reads_its_checkpoint_and_handles_only_what_came_after(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    before, after = sample_record(number=1), sample_record(number=2)
    history.land(arrival(before, 1))
    _subscriber(own, "Answer").catch_up(history, waiting)
    history.land(arrival(after, 2))

    restarted, restarted_ledger = _wired(own, "Answer")
    restarted.catch_up(history, waiting)

    assert restarted.checkpoint == ArrivalKey(stamp_at(2), after.identifier)
    assert [identifier for identifier, _ in restarted_ledger.handings] == [str(after.identifier)]


def test_a_record_that_lands_before_the_checkpoint_replays_every_record_in_order(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    early, late, mine = (sample_record(number=number) for number in range(3))
    waiting.made.append(mine)
    history.land(arrival(late, 5))
    subscriber.catch_up(history, waiting)

    history.land(arrival(early, 3))
    subscriber.catch_up(history, waiting)

    rows = ledger.rows()
    assert rows == replay(history.arrivals.values(), waiting.waiting(), frozenset({"Answer"}))
    assert (str(early.identifier), "counts", 0) in rows
    assert (str(mine.identifier), None, None) in rows
    assert subscriber.checkpoint == ArrivalKey(stamp_at(5), late.identifier)


def test_a_withdrawal_replays_every_record_when_a_late_record_keeps_the_count(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    withdrawn, late, last = (sample_record(number=number) for number in range(3))
    history.land(arrival(withdrawn, 3), arrival(last, 5))
    subscriber.catch_up(history, waiting)
    history.withdraw(ArrivalKey(stamp_at(3), withdrawn.identifier))
    history.land(arrival(late, 4))

    subscriber.catch_up(history, waiting)
    handed = len(ledger.handings)
    subscriber.catch_up(history, waiting)

    # One record left and one landed before the checkpoint, so only the withdrawal changes the
    # count; the replay keeps the history's count, and the next catch-up hands nothing again
    # (UC-10 E14.2, C52 of D-1079).
    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))
    assert [identifier for identifier, _ in ledger.handings][2:] == [
        str(record.identifier) for record in (late, last)
    ]
    assert len(ledger.handings) == handed


def test_a_late_record_clears_only_the_tables_that_the_handlers_write(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    early, late = sample_record(number=1), sample_record(number=2)
    history.land(arrival(late, 5))
    subscriber.catch_up(history, waiting)
    keep(own.connection, "exchange of 09:35")
    history.land(arrival(early, 3))

    subscriber.catch_up(history, waiting)

    assert kept(own.connection) == {"exchange of 09:35"}
    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))
    assert [identifier for identifier, _ in ledger.handings] == [
        str(record.identifier) for record in (late, early, late)
    ]


def test_a_late_record_clears_the_derived_rows_of_a_table_and_keeps_its_other_rows(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    own.connection.execute(WORK_STATEMENT)
    derived = DerivedRows.where("kind", "Training", "Evaluation")
    subscriber = Subscriber(
        Module.DESKTOP_SHELL, own, {"Run": ListRun(own.connection)}, rebuilt={"work": derived}
    )
    early, late = (sample_record(record_type="Run", number=number) for number in (1, 2))
    history.land(arrival(late, 5))
    subscriber.catch_up(history, waiting)
    stale = [("download-1", "Download"), ("stale-run", "Training"), ("stale-test", "Evaluation")]
    with own.connection:
        own.connection.executemany("INSERT INTO work (id, kind) VALUES (?, ?)", stale)
    history.land(arrival(early, 3))

    subscriber.catch_up(history, waiting)

    rows = set(own.connection.execute("SELECT id, kind FROM work"))
    assert rows == {
        ("download-1", "Download"),
        (str(early.identifier), "Training"),
        (str(late.identifier), "Training"),
    }


def test_a_late_record_clears_the_derived_rows_of_every_table_that_rebuilt_names(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    own.connection.execute(WORK_STATEMENT)
    ledger = Ledger(own.connection)
    handlers: dict[str, RecordHandler] = {"Answer": ledger, "Run": ListRun(own.connection)}
    rebuilt = {"ledger": EVERY_ROW, "work": DerivedRows.where("kind", "Training")}
    subscriber = Subscriber(Module.DESKTOP_SHELL, own, handlers, rebuilt=rebuilt)
    answer = sample_record(number=1)
    early, late = (sample_record(record_type="Run", number=number) for number in (2, 3))
    history.land(arrival(answer, 4), arrival(late, 5))
    subscriber.catch_up(history, waiting)
    with own.connection:
        own.connection.execute("INSERT INTO ledger VALUES ('stale-answer', 'counts', 7)")
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)",
            [("stale-run", "Training"), ("download-1", "Download")],
        )
    history.land(arrival(early, 3))

    subscriber.catch_up(history, waiting)

    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))
    assert set(own.connection.execute("SELECT id, kind FROM work")) == {
        ("download-1", "Download"),
        (str(early.identifier), "Training"),
        (str(late.identifier), "Training"),
    }


@pytest.mark.parametrize(("column", "values"), [("kind", frozenset()), (None, frozenset({"x"}))])
def test_derived_rows_take_a_column_and_its_values_together(
    column: str | None, values: frozenset[str]
) -> None:
    with pytest.raises(ValueError, match="only together with their values"):
        DerivedRows(column, values)


def test_a_subscriber_refuses_a_column_that_only_another_table_of_its_file_holds(
    own: OwnFile,
) -> None:
    # The table kept holds the column note, so a check over every table would accept it, and
    # SQLite would then read the quoted unknown name as a text and delete nothing.
    with pytest.raises(ValueError, match=r"table ledger of .+ has no column note"):
        Subscriber(
            Module.ANNOTATION, own, {}, rebuilt={"ledger": DerivedRows.where("note", "Training")}
        )


def test_a_subscriber_checks_the_column_of_every_table_it_rebuilds(own: OwnFile) -> None:
    own.connection.execute(WORK_STATEMENT)
    rebuilt = {"ledger": EVERY_ROW, "work": DerivedRows.where("note", "Training")}

    with pytest.raises(ValueError, match=r"table work of .+ has no column note"):
        Subscriber(Module.DESKTOP_SHELL, own, {}, rebuilt=rebuilt)


def test_a_subscriber_refuses_to_rebuild_a_table_that_its_file_lacks(own: OwnFile) -> None:
    with pytest.raises(ValueError, match="no table answer_rows"):
        Subscriber(
            Module.ANNOTATION, own, {}, rebuilt={"ledger": EVERY_ROW, "answer_rows": EVERY_ROW}
        )


def test_a_subscriber_refuses_to_rebuild_its_checkpoint_table(own: OwnFile) -> None:
    with pytest.raises(ValueError, match="subscriber's own table"):
        Subscriber(Module.ANNOTATION, own, {}, rebuilt={CHECKPOINT_TABLE: EVERY_ROW})


def test_a_waiting_record_handed_again_after_it_arrived_changes_nothing(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    mine = sample_record()
    subscriber.take_waiting([mine])
    history.land(arrival(mine, 4))
    subscriber.catch_up(history, waiting)

    subscriber.take_waiting([mine])

    assert ledger.rows() == {(str(mine.identifier), "counts", 0)}


def test_a_failing_handler_keeps_neither_its_rows_nor_the_checkpoint_of_its_record(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    first, second = sample_record(number=1), sample_record(number=2)
    history.land(arrival(first, 1), arrival(second, 2))
    ledger.switch.countdown = 2

    with pytest.raises(RuntimeError):
        subscriber.catch_up(history, waiting)

    assert ledger.rows() == {(str(first.identifier), "counts", 0)}
    assert subscriber.checkpoint == ArrivalKey(stamp_at(1), first.identifier)
    subscriber.catch_up(history, waiting)
    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))


def test_the_bus_hands_a_waiting_record_only_to_the_subscribers_of_its_type(
    new_file: FileMaker, history: History, waiting: Waiting
) -> None:
    answers, answers_ledger = _wired(new_file(), "Answer")
    notes, notes_ledger = _wired(new_file(), "Note", module=Module.MEDIA)
    bus = RecordBus(history, waiting)
    bus.subscribe(answers)
    bus.subscribe(notes)
    answer = sample_record()

    bus.hand_on_waiting([answer])

    assert answers_ledger.handings == [(str(answer.identifier), None)]
    assert not notes_ledger.handings


def test_a_failing_subscriber_leaves_the_others_to_catch_up_and_raises_after(
    new_file: FileMaker, history: History, waiting: Waiting
) -> None:
    failing, failing_ledger = _wired(new_file(), "Answer")
    failing_ledger.switch.countdown = 1
    other = _subscriber(new_file(), "Note", module=Module.MEDIA)
    bus = RecordBus(history, waiting)
    bus.subscribe(failing)
    bus.subscribe(other)
    note = sample_record(record_type="Note")
    history.land(arrival(sample_record(), 1), arrival(note, 2))

    with pytest.raises(ExceptionGroup) as raised:
        bus.catch_up()

    assert len(raised.value.exceptions) == 1
    assert other.checkpoint == ArrivalKey(stamp_at(2), note.identifier)
    assert failing.checkpoint is None


def test_the_bus_refuses_a_second_subscriber_of_one_module(
    new_file: FileMaker, history: History, waiting: Waiting
) -> None:
    bus = RecordBus(history, waiting)
    bus.subscribe(_subscriber(new_file(), "Answer"))

    with pytest.raises(ValueError, match="already has a subscriber"):
        bus.subscribe(_subscriber(new_file(), "Note"))


def test_a_handler_that_calls_the_bus_is_refused(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    bus = RecordBus(history, waiting)
    calls: list[Record] = []

    class Echo:
        """Hands each record it receives back to the bus."""

        def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
            del arrival  # The echo hands every record back, whatever its key.
            calls.append(record)
            bus.hand_on_waiting([record])

    bus.subscribe(Subscriber(Module.ANNOTATION, own, {"Answer": Echo()}, rebuilt={}))

    with pytest.raises(ExceptionGroup) as raised:
        bus.hand_on_waiting([sample_record()])

    assert raised.group_contains(RuntimeError, match="may not hand records")
    assert len(calls) == 1


def test_the_bus_refuses_a_call_from_another_thread(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    subscriber, ledger = _wired(own, "Answer")
    bus = RecordBus(history, waiting)
    bus.subscribe(subscriber)

    with ThreadPoolExecutor(max_workers=1) as other:
        call = other.submit(bus.hand_on_waiting, [sample_record()])

    with pytest.raises(RuntimeError, match="only on the thread that made it"):
        call.result()
    assert not ledger.handings


def test_a_subscriber_makes_each_handler_of_its_table_over_the_module_file(
    own: OwnFile,
) -> None:
    made: list[OwnFile] = []

    def make(file: OwnFile) -> Ledger:
        made.append(file)
        return Ledger(file.connection)

    subscriber = Subscriber.over(Module.MEDIA, own, {"Answer": make, "Flag": make}, REBUILT)

    assert made == [own, own]
    assert subscriber.types == {"Answer", "Flag"}
    assert subscriber.module is Module.MEDIA


def test_a_cut_switch_left_off_never_cuts() -> None:
    switch = CutSwitch()

    switch.tick()

    assert switch.countdown is None


class _Heard:
    """A listener that keeps the records of each act it hears of.

    Given a subscriber's ledger, it also notes how many handings the ledger held at that moment,
    so a test can tell whether the listener heard before or after the subscriber took the act.
    """

    def __init__(self, ledger: Ledger | None = None) -> None:
        self.acts: list[list[str]] = []
        self.handings_when_heard: list[int] = []
        self._ledger = ledger

    def saved(self, records: Sequence[Record]) -> None:
        self.acts.append([str(record.identifier) for record in records])
        if self._ledger is not None:
            self.handings_when_heard.append(len(self._ledger.handings))


def test_a_listener_hears_of_each_act_after_its_subscribers_took_it(
    new_file: FileMaker, history: History, waiting: Waiting
) -> None:
    answers, answers_ledger = _wired(new_file(), "Answer")
    bus = RecordBus(history, waiting)
    bus.subscribe(answers)
    heard = _Heard(answers_ledger)
    bus.listen(heard)
    act = [sample_record(), sample_record(record_type="Note")]

    bus.hand_on_waiting(act)

    assert heard.acts == [[str(record.identifier) for record in act]]
    assert heard.handings_when_heard == [1]
    assert answers_ledger.handings == [(str(act[0].identifier), None)]


def test_a_listener_hears_of_an_act_whose_subscriber_failed(
    new_file: FileMaker, history: History, waiting: Waiting
) -> None:
    failing, failing_ledger = _wired(new_file(), "Answer")
    failing_ledger.switch.countdown = 1
    bus = RecordBus(history, waiting)
    bus.subscribe(failing)
    heard = _Heard()
    bus.listen(heard)
    answer = sample_record()

    with pytest.raises(ExceptionGroup):
        bus.hand_on_waiting([answer])

    assert heard.acts == [[str(answer.identifier)]]


def test_a_listener_hears_nothing_of_arrived_records(history: History, waiting: Waiting) -> None:
    bus = RecordBus(history, waiting)
    heard = _Heard()
    bus.listen(heard)
    history.land(arrival(sample_record(), 1))

    bus.catch_up()

    assert not heard.acts
