"""Each module's subscriber keeps its checkpoint in the module's real file (C52 of D-1079).

The five modules on Python's sqlite3 and the two on Peewee open their files through their
generated openers, so these tests cover the subscriber's tables that tools/module_tables adds to
every file, and the transactions of both kinds of file (D-1057, D-1087).
"""

import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, Self

import pytest

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation
from pacha.desktop_shell import subscriber as shell
from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.kept_acts import KeptActsReading
from pacha.desktop_shell.subscriber import DesktopShellSubscriber, RefusalNotices
from pacha.desktop_shell.tables import open_own_file as open_desktop_shell
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import open_own_file as open_field_register
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import open_own_file as open_media
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file as open_models
from pacha.publication.subscriber import PublicationSubscriber
from pacha.publication.tables import open_own_file as open_publication
from pacha.shared_kernel.bus import Arrival, DerivedRows, RecordBus, Subscriber
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.files import Module, OwnFile, OwnRows, TablesOutcome, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file as open_synchronisation
from tests.support.bus import History, Waiting, arrival, stamp_at
from tests.support.records import sample_record


class _HasSubscriber(Protocol):
    @property
    def subscriber(self) -> Subscriber: ...


@dataclass
class _Opened:
    """One module's file, open with the module's subscriber over it."""

    own: OwnFile | OwnRows
    subscriber: Subscriber

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *details: object) -> None:
        self.own.__exit__(None, None, None)


def _opener[F: (OwnFile, OwnRows)](
    open_file: Callable[[Path], F], subscriber_of: Callable[[F], _HasSubscriber]
) -> Callable[[Path], _Opened]:
    def open_with_subscriber(folder: Path) -> _Opened:
        own = open_file(folder)
        return _Opened(own, subscriber_of(own).subscriber)

    return open_with_subscriber


OPENERS: dict[Module, Callable[[Path], _Opened]] = {
    Module.ANNOTATION: _opener(open_annotation, AnnotationSubscriber),
    Module.SYNCHRONISATION: _opener(open_synchronisation, SynchronisationSubscriber),
    Module.MODELS: _opener(open_models, ModelsSubscriber),
    Module.FIELD_REGISTER: _opener(open_field_register, FieldRegisterSubscriber),
    Module.MEDIA: _opener(open_media, MediaSubscriber),
    Module.PUBLICATION: _opener(open_publication, PublicationSubscriber),
    Module.DESKTOP_SHELL: _opener(open_desktop_shell, DesktopShellSubscriber),
}


@pytest.mark.parametrize("module", list(Module))
def test_a_module_keeps_its_checkpoint_in_its_file_across_a_restart(
    data_folder: Path, module: Module
) -> None:
    history = History()
    first, last = sample_record(number=1), sample_record(record_type="NoHandledType", number=2)
    history.land(arrival(first, 1), arrival(last, 2))

    with OPENERS[module](data_folder) as opened:
        assert opened.subscriber.checkpoint is None
        opened.subscriber.catch_up(history, Waiting(history))
    with OPENERS[module](data_folder) as reopened:
        assert reopened.subscriber.checkpoint == ArrivalKey(stamp_at(2), last.identifier)


@pytest.mark.parametrize("module", [Module.ANNOTATION, Module.MEDIA])
def test_a_file_replaced_by_an_update_has_no_checkpoint_so_the_module_replays(
    data_folder: Path, module: Module
) -> None:
    history = History()
    history.land(arrival(sample_record(), 1))
    with OPENERS[module](data_folder) as opened:
        opened.subscriber.catch_up(history, Waiting(history))
    with closing(open_file(own_file_path(data_folder, module))) as older:
        older.execute("PRAGMA user_version = 1")

    with OPENERS[module](data_folder) as reopened:
        assert reopened.own.outcome is TablesOutcome.REPLACED
        assert reopened.own.outcome.needs_replay
        assert reopened.subscriber.checkpoint is None


def _task(identifier: str, kind: TaskKind) -> tuple[str | None, ...]:
    """Give a running row of the Desktop shell's background work, owned by an invented person."""
    started = "2030-01-07T09:30:00.000000+00:00"
    return (
        *(identifier, kind.value, TaskState.RUNNING.value, '{"units":0}', None, "person-1"),
        *("None", "Start", started, started, None, None),
    )


def _exchange(identifier: str) -> tuple[str | int | None, ...]:
    """Give a completed row of the exchange log of Synchronisation and membership."""
    started = "2030-01-07T09:30:00.000000+00:00"
    return (
        *(identifier, "ab" * 32, started, started, "Request", "RecordsAndMedia"),
        *(0, 0, 0, 0, "completed", None),
    )


def _finding(identifier: str) -> tuple[str | int | None, ...]:
    """Give a mark of the check of the cloud store in Media's file, with the state before it."""
    found = "2030-01-07T09:30:00.000000+00:00"
    return (
        *(identifier, "Altered", "SharedFolder", identifier, identifier, found, found, 0, 1),
        *("Available", None, found),
    )


@dataclass(frozen=True)
class _KeptRow:
    """A row that the module writes without a record, with the statements that store and read it."""

    insert: str
    select: str
    row: tuple[str | int | None, ...]


# The update that adds a reaction to the shell must keep this download too, so two tests use it.
_DOWNLOAD_ROW: Final = _KeptRow(
    "INSERT INTO background_task VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    "SELECT * FROM background_task",
    _task("task-1", TaskKind.DOWNLOAD),
)

# Synchronisation and membership logs each exchange it made, Models and datasets keeps the task
# that lists each run it starts (IR13), Media keeps what the check of the cloud store found, and
# the Desktop shell lists a download of a new version that it starts itself and keeps what each
# task works on; no record gives any of these rows (UC-10 E20.2).
_KEPT_ROWS: tuple[tuple[Module, _KeptRow], ...] = (
    (
        Module.SYNCHRONISATION,
        _KeptRow(
            "INSERT INTO exchange_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            "SELECT * FROM exchange_log",
            _exchange("exchange-1"),
        ),
    ),
    (
        Module.MODELS,
        _KeptRow(
            "INSERT INTO run_task VALUES (?, ?)", "SELECT * FROM run_task", ("run-1", "task-1")
        ),
    ),
    (
        Module.MEDIA,
        _KeptRow(
            "INSERT INTO store_finding VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            "SELECT * FROM store_finding",
            _finding("medium-1"),
        ),
    ),
    (Module.DESKTOP_SHELL, _DOWNLOAD_ROW),
    (
        Module.DESKTOP_SHELL,
        _KeptRow(
            "INSERT INTO task_works_on VALUES (?, ?)",
            "SELECT * FROM task_works_on",
            ("task-1", "card-1"),
        ),
    ),
)


@pytest.mark.parametrize(
    ("module", "kept"),
    _KEPT_ROWS,
    ids=[kept.select.removeprefix("SELECT * FROM ") for _, kept in _KEPT_ROWS],
)
def test_a_late_record_keeps_the_rows_that_no_handler_writes(
    data_folder: Path, module: Module, kept: _KeptRow
) -> None:
    history = History()
    early, last = sample_record(number=1), sample_record(number=2)
    history.land(arrival(last, 5))
    with OPENERS[module](data_folder) as opened:
        with opened.own.transaction() as connection:
            connection.execute(kept.insert, kept.row)
        opened.subscriber.catch_up(history, Waiting(history))
        history.land(arrival(early, 3))

        opened.subscriber.catch_up(history, Waiting(history))

        with opened.own.transaction() as connection:
            rows = connection.execute(kept.select).fetchall()
        assert rows == [kept.row]
        assert opened.subscriber.checkpoint == ArrivalKey(stamp_at(5), last.identifier)


@dataclass
class _ListTrainingRun:
    """Lists a training run as background work, as a handler of the Desktop shell may."""

    connection: sqlite3.Connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        del arrival  # The row is the same whether the run waits or arrived.
        self.connection.execute(
            "INSERT OR IGNORE INTO background_task VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            _task(str(record.identifier), TaskKind.TRAINING),
        )


def test_a_late_record_keeps_a_download_beside_the_runs_in_the_shells_background_work(
    data_folder: Path,
) -> None:
    history = History()
    early, last = (sample_record(record_type="TrainingRun", number=number) for number in (1, 2))
    history.land(arrival(last, 5))
    with open_desktop_shell(data_folder) as own:
        subscriber = Subscriber(
            Module.DESKTOP_SHELL,
            own,
            {"TrainingRun": _ListTrainingRun(own.connection)},
            rebuilt={"background_task": DerivedRows.where("kind", TaskKind.TRAINING.value)},
        )
        with own.transaction() as connection:
            connection.execute(
                "INSERT INTO background_task VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                _task("download-1", TaskKind.DOWNLOAD),
            )
        subscriber.catch_up(history, Waiting(history))
        history.land(arrival(early, 3))

        subscriber.catch_up(history, Waiting(history))

        with own.transaction() as connection:
            rows = set(connection.execute("SELECT id, kind FROM background_task"))
    assert rows == {
        ("download-1", TaskKind.DOWNLOAD.value),
        (str(early.identifier), TaskKind.TRAINING.value),
        (str(last.identifier), TaskKind.TRAINING.value),
    }


def test_the_bus_over_a_real_module_file_refuses_a_call_from_another_thread(
    data_folder: Path,
) -> None:
    history = History()
    history.land(arrival(sample_record(), 1))
    with OPENERS[Module.ANNOTATION](data_folder) as opened:
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(opened.subscriber)

        with ThreadPoolExecutor(max_workers=1) as other:
            call = other.submit(bus.catch_up)

        with pytest.raises(RuntimeError, match="only on the thread that made it"):
            call.result()
        assert opened.subscriber.checkpoint is None


def _write_a_checkpoint_then_fail(own: OwnFile | OwnRows) -> None:
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO subscriber_checkpoint VALUES (?, ?, ?, ?)",
            ("test", "2030-01-07T09:31:00.000000+00:00", str(sample_record().identifier), 1),
        )
        raise LookupError


@pytest.mark.parametrize("module", [Module.ANNOTATION, Module.FIELD_REGISTER])
def test_a_failed_transaction_leaves_no_checkpoint_in_either_kind_of_file(
    data_folder: Path, module: Module
) -> None:
    with OPENERS[module](data_folder) as opened:
        with pytest.raises(LookupError):
            _write_a_checkpoint_then_fail(opened.own)

        with opened.own.transaction() as connection:
            rows = connection.execute("SELECT count(*) FROM subscriber_checkpoint").fetchone()
        assert rows == (0,)


def _noticed(opened: _Opened) -> set[str]:
    with opened.own.transaction() as connection:
        return {str(record) for (record,) in connection.execute("SELECT record FROM notice")}


class _NoVisitNotices:
    """The shell's notices of refusals as an earlier version had them: none for a refused visit."""

    def __init__(self, own: OwnFile, audience: NoticeAudience, kept: KeptActsReading) -> None:
        self._notices = RefusalNotices(own, audience, kept)

    def refused(self, refused: Arrival) -> None:
        if refused.record.type != "Visit":
            self._notices.refused(refused)


def test_a_reaction_that_a_later_version_adds_covers_the_records_that_arrived_before_it(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = _DOWNLOAD_ROW
    answer, visit = sample_record(number=1), sample_record(record_type="Visit", number=2)
    refused = (arrival(answer, 1, Verdict.NOT_COUNTED), arrival(visit, 2, Verdict.NOT_COUNTED))
    history = History()
    history.land(*refused)
    with monkeypatch.context() as earlier_version:
        # The earlier version listed no notice for a refused visit.
        earlier_version.setattr(shell, "RefusalNotices", _NoVisitNotices)
        with OPENERS[Module.DESKTOP_SHELL](data_folder) as earlier:
            with earlier.own.transaction() as connection:
                connection.execute(kept.insert, kept.row)
            earlier.subscriber.catch_up(history, Waiting(history))
            assert _noticed(earlier) == {str(answer.identifier)}

    with OPENERS[Module.DESKTOP_SHELL](data_folder) as updated:
        updated.subscriber.catch_up(history, Waiting(history))

        assert _noticed(updated) == {str(answer.identifier), str(visit.identifier)}
        with updated.own.transaction() as connection:
            assert connection.execute(kept.select).fetchall() == [kept.row]
        assert updated.subscriber.checkpoint == ArrivalKey(stamp_at(2), visit.identifier)
