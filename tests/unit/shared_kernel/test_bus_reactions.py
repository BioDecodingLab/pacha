"""Unit tests of the declaration of a subscriber's reactions (C13 of D-1066, D-694).

A later version of PACHA may add a handler, replace one by a new class, or change the rows that
``REBUILT`` names. Each test starts one version's subscriber over a module file in memory, lets
records arrive, then starts the next version's subscriber over the same file, as an update does.
"""

import json
import sqlite3
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import (
    EVERY_ROW,
    DerivedRows,
    Reactions,
    RecordHandler,
    Subscriber,
    reaction_name,
)
from pacha.shared_kernel.files import Module, OwnFile, TablesOutcome
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import (
    REBUILT,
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

_TRAINING = DerivedRows.where("kind", "Training")
_DOWNLOAD = ("download-1", "Download")


@pytest.fixture
def own() -> Iterator[OwnFile]:
    connection = sqlite3.connect(":memory:")
    for statement in (*ledger_tables(Module.ANNOTATION).statements, WORK_STATEMENT):
        connection.execute(statement)
    with OwnFile(connection, TablesOutcome.CREATED) as file:
        yield file


@pytest.fixture
def history() -> History:
    return History()


@pytest.fixture
def waiting(history: History) -> Waiting:
    return Waiting(history)


@dataclass
class _Named:
    """A handler that names its reaction itself, as one that composes several does."""

    reaction: str

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        del record, arrival  # The test reads only the handler's name.


class _Earlier:
    """Holds the handler class of an earlier version, whose short name the later one reuses."""

    class Handler:
        """A handler that the test only names."""

        def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
            del record, arrival  # The test reads only the handler's name.


class _Later:
    """Holds the handler class of a later version, with the short name of the earlier one."""

    class Handler:
        """A handler that the test only names."""

        def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
            del record, arrival  # The test reads only the handler's name.


def _start(
    own: OwnFile,
    handlers: Mapping[str, RecordHandler],
    rebuilt: Mapping[str, DerivedRows] = REBUILT,
) -> Subscriber:
    return Subscriber(Module.ANNOTATION, own, handlers, rebuilt=rebuilt)


def _work(own: OwnFile) -> set[tuple[str, str]]:
    return {(str(name), str(kind)) for name, kind in own.connection.execute("SELECT * FROM work")}


def _answers_and_runs(own: OwnFile) -> dict[str, RecordHandler]:
    return {"Answer": Ledger(own.connection), "Run": ListRun(own.connection)}


def _kept_text(own: OwnFile) -> list[str]:
    rows = own.connection.execute("SELECT declaration FROM subscriber_reactions")
    return [str(row[0]) for row in rows]


def test_a_handler_of_its_own_class_takes_the_qualified_name_of_that_class(
    own: OwnFile,
) -> None:
    assert reaction_name(Ledger(own.connection)) == "tests.support.bus.Ledger"


def test_a_handler_that_names_its_reaction_gives_that_name() -> None:
    assert reaction_name(_Named("InOrder(A, B)")) == "InOrder(A, B)"


def test_two_handler_classes_of_one_short_name_inside_other_classes_keep_two_names() -> None:
    earlier, later = reaction_name(_Earlier.Handler()), reaction_name(_Later.Handler())

    assert (earlier, later) == (f"{__name__}._Earlier.Handler", f"{__name__}._Later.Handler")


def test_a_subscriber_declares_each_type_with_its_handler_and_the_rows_of_rebuilt(
    own: OwnFile,
) -> None:
    ledger = Ledger(own.connection)
    rebuilt = {"ledger": EVERY_ROW, "work": _TRAINING}

    subscriber = _start(own, {"Answer": ledger, "Run": ListRun(own.connection)}, rebuilt)

    assert subscriber.reactions == Reactions(
        handlers={
            "Answer": "tests.support.bus.Ledger",
            "Run": "tests.support.bus.ListRun",
        },
        rebuilt=rebuilt,
    )


_DERIVED = st.one_of(
    st.just(EVERY_ROW),
    st.builds(
        DerivedRows,
        st.text(min_size=1, max_size=8),
        st.frozensets(st.text(max_size=8), min_size=1, max_size=4),
    ),
    st.dictionaries(
        st.text(min_size=1, max_size=8),
        st.none() | st.integers() | st.text(max_size=8),
        min_size=1,
        max_size=4,
    ).map(lambda defaults: DerivedRows.resetting(defaults, always_given=min(defaults))),
)
_DECLARATIONS = st.builds(
    Reactions,
    handlers=st.dictionaries(st.text(max_size=12), st.text(max_size=40), max_size=4),
    rebuilt=st.dictionaries(st.text(min_size=1, max_size=12), _DERIVED, max_size=4),
)


@given(_DECLARATIONS)
def test_a_declaration_reads_back_from_its_text_unchanged(declaration: Reactions) -> None:
    assert Reactions.from_json(declaration.to_json()) == declaration


@given(_DECLARATIONS)
def test_a_declaration_writes_its_types_tables_and_values_in_sorted_order(
    declaration: Reactions,
) -> None:
    text = json.loads(declaration.to_json())

    assert list(text["handlers"]) == sorted(declaration.handlers)
    assert list(text["rebuilt"]) == sorted(declaration.rebuilt)
    assert all(rows["values"] == sorted(rows["values"]) for rows in text["rebuilt"].values())
    resets = [[column for column, _ in rows["reset"]] for rows in text["rebuilt"].values()]
    assert all(columns == sorted(columns) for columns in resets)


def test_a_first_start_keeps_its_declaration_and_hands_each_record_once(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answers = [sample_record(number=number) for number in range(2)]
    history.land(*(arrival(answer, minute) for minute, answer in enumerate(answers, start=1)))
    ledger = Ledger(own.connection)

    subscriber = _start(own, {"Answer": ledger})
    subscriber.catch_up(history, waiting)

    assert _kept_text(own) == [subscriber.reactions.to_json()]
    assert [identifier for identifier, _ in ledger.handings] == [
        str(answer.identifier) for answer in answers
    ]


def test_a_restart_with_an_unchanged_declaration_clears_nothing_and_replays_nothing(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answer = sample_record(number=1)
    history.land(arrival(answer, 1))
    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)
    with own.connection:
        own.connection.execute("INSERT INTO ledger VALUES ('a row a replay would drop', NULL, 9)")
    restarted_ledger = Ledger(own.connection)

    restarted = _start(own, {"Answer": restarted_ledger})
    restarted.catch_up(history, waiting)

    assert not restarted_ledger.handings
    assert ("a row a replay would drop", None, 9) in restarted_ledger.rows()
    assert restarted.checkpoint == ArrivalKey(stamp_at(1), answer.identifier)


def test_a_handler_that_a_later_version_adds_covers_the_records_that_arrived_before(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answer, flag = sample_record(number=1), sample_record(record_type="Flag", number=2)
    mine = sample_record(record_type="Flag", number=3)
    waiting.made.append(mine)
    history.land(arrival(answer, 1), arrival(flag, 2))
    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)
    ledger = Ledger(own.connection)

    updated = _start(own, dict.fromkeys(("Answer", "Flag"), ledger))
    updated.catch_up(history, waiting)

    kinds = frozenset({"Answer", "Flag"})
    assert ledger.rows() == replay(history.arrivals.values(), waiting.waiting(), kinds)
    assert [identifier for identifier, _ in ledger.handings] == [
        str(record.identifier) for record in (answer, flag, mine)
    ]
    assert updated.checkpoint == ArrivalKey(stamp_at(2), flag.identifier)


def test_a_type_that_a_later_version_drops_loses_the_rows_of_its_former_handler(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answer, flag = sample_record(number=1), sample_record(record_type="Flag", number=2)
    history.land(arrival(answer, 1), arrival(flag, 2))
    _start(own, dict.fromkeys(("Answer", "Flag"), Ledger(own.connection))).catch_up(
        history, waiting
    )
    ledger = Ledger(own.connection)

    _start(own, {"Answer": ledger}).catch_up(history, waiting)

    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))


def test_a_handler_replaced_by_a_new_class_derives_every_row_again(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answers = [sample_record(number=number) for number in range(3)]
    history.land(*(arrival(answer, minute) for minute, answer in enumerate(answers, start=1)))
    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)
    unranked = UnrankedLedger(Ledger(own.connection))

    _start(own, {"Answer": unranked}).catch_up(history, waiting)

    expected = replay(history.arrivals.values(), [], frozenset({"Answer"}), ranked=False)
    assert unranked.ledger.rows() == expected


def test_a_table_added_to_rebuilt_loses_its_stale_derived_rows_and_keeps_its_others(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    run = sample_record(record_type="Run", number=1)
    history.land(arrival(run, 1))
    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)
    with own.connection:
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)", [_DOWNLOAD, ("stale-run", "Training")]
        )
    handlers: dict[str, RecordHandler] = {
        "Answer": Ledger(own.connection),
        "Run": ListRun(own.connection),
    }

    _start(own, handlers, {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD, (str(run.identifier), "Training")}


def test_a_table_dropped_from_rebuilt_loses_the_rows_of_its_former_handler(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    history.land(arrival(sample_record(record_type="Run", number=1), 1))
    with own.connection:
        own.connection.execute("INSERT INTO work (id, kind) VALUES (?, ?)", _DOWNLOAD)
    earlier: dict[str, RecordHandler] = {
        "Answer": Ledger(own.connection),
        "Run": ListRun(own.connection),
    }
    _start(own, earlier, {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)

    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD}


def test_a_table_that_joins_rebuilt_under_the_same_handlers_loses_its_stale_derived_rows(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    run = sample_record(record_type="Run", number=1)
    history.land(arrival(run, 1))
    _start(own, _answers_and_runs(own)).catch_up(history, waiting)
    with own.connection:
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)", [_DOWNLOAD, ("stale-run", "Training")]
        )

    _start(own, _answers_and_runs(own), {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD, (str(run.identifier), "Training")}


def test_a_table_that_leaves_rebuilt_under_the_same_handlers_loses_its_stale_derived_rows(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    run = sample_record(record_type="Run", number=1)
    history.land(arrival(run, 1))
    _start(own, _answers_and_runs(own), {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)
    with own.connection:
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)", [_DOWNLOAD, ("stale-run", "Training")]
        )

    _start(own, _answers_and_runs(own)).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD, (str(run.identifier), "Training")}


def test_a_value_that_joins_the_derived_rows_of_a_table_clears_the_rows_it_marks(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    run = sample_record(record_type="Run", number=1)
    history.land(arrival(run, 1))
    _start(own, _answers_and_runs(own), {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)
    with own.connection:
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)",
            [_DOWNLOAD, ("stale-evaluation", "Evaluation")],
        )
    wider = DerivedRows.where("kind", "Training", "Evaluation")

    _start(own, _answers_and_runs(own), {**REBUILT, "work": wider}).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD, (str(run.identifier), "Training")}


def test_a_value_that_leaves_the_derived_rows_of_a_table_clears_the_rows_it_marked(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    run = sample_record(record_type="Run", number=1)
    history.land(arrival(run, 1))
    wider = DerivedRows.where("kind", "Training", "Evaluation")
    _start(own, _answers_and_runs(own), {**REBUILT, "work": wider}).catch_up(history, waiting)
    with own.connection:
        own.connection.executemany(
            "INSERT INTO work (id, kind) VALUES (?, ?)",
            [_DOWNLOAD, ("stale-evaluation", "Evaluation")],
        )

    _start(own, _answers_and_runs(own), {**REBUILT, "work": _TRAINING}).catch_up(history, waiting)

    assert _work(own) == {_DOWNLOAD, (str(run.identifier), "Training")}


def test_a_replay_that_a_failure_cut_short_resumes_from_its_checkpoint_at_the_next_start(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answers = [sample_record(number=number) for number in range(3)]
    history.land(*(arrival(answer, minute) for minute, answer in enumerate(answers, start=1)))
    _start(own, {"Answer": Ledger(own.connection)}).catch_up(history, waiting)
    cut = UnrankedLedger(Ledger(own.connection, CutSwitch(countdown=2)))
    with pytest.raises(PowerCutError):
        _start(own, {"Answer": cut}).catch_up(history, waiting)
    resumed = UnrankedLedger(Ledger(own.connection))

    _start(own, {"Answer": resumed}).catch_up(history, waiting)

    expected = replay(history.arrivals.values(), [], frozenset({"Answer"}), ranked=False)
    assert resumed.ledger.rows() == expected
    assert [identifier for identifier, _ in resumed.ledger.handings] == [
        str(answer.identifier) for answer in answers[1:]
    ]


@pytest.mark.parametrize(
    "table", ["subscriber_checkpoint", "subscriber_reactions", "subscriber_waiting"]
)
def test_a_subscriber_refuses_to_rebuild_a_table_that_it_keeps_itself(
    own: OwnFile, table: str
) -> None:
    with pytest.raises(ValueError, match=f"{table} is the subscriber's own table"):
        _start(own, {}, {table: EVERY_ROW})


def test_a_start_refuses_a_kept_declaration_that_does_not_read_and_changes_nothing(
    own: OwnFile, history: History, waiting: Waiting
) -> None:
    answer = sample_record(number=1)
    history.land(arrival(answer, 1))
    ledger = Ledger(own.connection)
    _start(own, {"Answer": ledger}).catch_up(history, waiting)
    with own.connection:
        own.connection.execute("UPDATE subscriber_reactions SET declaration = 'not a declaration'")

    with pytest.raises(ValueError, match="Reactions"):
        _start(own, dict.fromkeys(("Answer", "Flag"), Ledger(own.connection)))

    assert _kept_text(own) == ["not a declaration"]
    assert ledger.rows() == replay(history.arrivals.values(), [], frozenset({"Answer"}))
