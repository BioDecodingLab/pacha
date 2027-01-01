"""An export holds its session from its call to the last row that it reads, and no longer (UC-11).

The session shows the modules' files at the moment that the release record names (D-587). While it
is open, SQLite cannot empty the write-ahead logs of those files, so each end of an export must
close it: the finished one, the refused, the failed, the cancelled, and the one that a closing core
never starts. The tests with a running core and an exchange are in
``tests/integration/local_api/test_core_export_moment.py``.
"""

import csv
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.desktop_shell import store
from pacha.publication import service
from pacha.publication.kept import KeptExports
from pacha.publication.sources import read_packages
from pacha.publication.staging import StagedExport
from pacha.shared_kernel.enumerations import ExportPurpose, TaskState
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from tests.support.desktop_shell import ShellSetup
from tests.support.export_fakes import ParkedApart
from tests.support.opened_files import OpenedFiles
from tests.support.publication import PublicationWorld
from tests.support.releases import RUNNING

_FILES: Final = 3
"""The files that one session opens: those of the Field register, Media and Annotation."""
_PROTECTED_STATION: Final = uuid.UUID(int=12)
"""The season's west station, whose place a package for publication replaces with a code."""


@pytest.fixture(name="apart")
def _apart() -> ParkedApart:
    return ParkedApart()


@pytest.fixture
def world(tmp_path: Path, apart: ParkedApart) -> Iterator[PublicationWorld]:
    """The season, a rule in force and three accepted record files, with the parked runner."""
    with PublicationWorld.open(tmp_path / "data", apart=apart) as made:
        made.season()
        made.arrange_export()
        yield made


@pytest.fixture
def opened(world: PublicationWorld, monkeypatch: pytest.MonkeyPatch) -> OpenedFiles:
    """The files that sessions open once the world stands."""
    del world
    return OpenedFiles(monkeypatch)


def _failing(*_: object, **__: object) -> NoReturn:
    message = "the export stops"
    raise OSError(message)


def _export(world: PublicationWorld) -> None:
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )


def _state(world: PublicationWorld) -> TaskState:
    (task,) = store.all_tasks(world.shell.connection)
    return task.state


def _retry(world: PublicationWorld) -> None:
    (task,) = store.all_tasks(world.shell.connection)
    shell = ShellSetup(world.shell, RUNNING, clock=world.founding.clock).service
    shell.retry_task(world.coordinator, task.task)
    world.service.stopped.take_up_retries()


def test_an_export_closes_its_one_session_before_it_copies_a_photo(
    world: PublicationWorld,
    apart: ParkedApart,
    opened: OpenedFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    open_while_copying: list[int] = []
    add = StagedExport.add

    def copying(*args: object, **kwargs: object) -> object:
        open_while_copying.append(opened.still_open())
        return add(*args, **kwargs)  # type: ignore[arg-type]  # The stand-in passes all on.

    monkeypatch.setattr(StagedExport, "add", copying)

    _export(world)
    open_after_the_call = opened.still_open()
    apart.run_parked()

    assert _state(world) is TaskState.FINISHED
    assert (open_after_the_call, open_while_copying) == (_FILES, [0])
    # A second session would show a later moment than the one that the release record names.
    assert len(opened.connections) == _FILES


def _empty(world: PublicationWorld, module: Module, table: str) -> None:
    with closing(open_file(world.files.path(module))) as connection:
        connection.execute(f'DELETE FROM "{table}"')  # noqa: S608  # nosec B608  # Fixed names only.
        connection.commit()


def _rows_of(world: PublicationWorld, name: str) -> int:
    (table,) = world.out.rglob(f"{name}.csv")
    with table.open(encoding="utf-8", newline="") as lines:
        return len(list(csv.DictReader(lines)))


def test_a_package_holds_every_row_of_the_call_though_each_module_lost_its_rows_since(
    world: PublicationWorld, apart: ParkedApart
) -> None:
    _export(world)
    # A module that starts over clears its rows before it fills them again (C52 of D-1079).
    _empty(world, Module.FIELD_REGISTER, "deployment")
    _empty(world, Module.MEDIA, "media")
    _empty(world, Module.ANNOTATION, "field_of_a_sequence")

    apart.run_parked()

    held = {name: _rows_of(world, name) for name in ("deployments", "media", "observations")}
    assert held == {"deployments": 2, "media": 5, "observations": 4}


def test_a_preview_closes_its_session(world: PublicationWorld, opened: OpenedFiles) -> None:
    world.service.get_export_preview(world.coordinator, world.request())

    assert (len(opened.connections), opened.still_open()) == (_FILES, 0)


type _Arrange = Callable[[PublicationWorld, pytest.MonkeyPatch], None]
"""What a test arranges so that the export ends without a package."""


def _arrange_a_refusal(world: PublicationWorld, _: pytest.MonkeyPatch) -> None:
    world.change(Module.FIELD_REGISTER, "station", _PROTECTED_STATION, random_code=None)


def _arrange_a_failed_read(_: PublicationWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "read_packages", _failing)


def _arrange_no_staging_folder(world: PublicationWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(world.staging, "export_for", _failing)


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param((_arrange_a_refusal, InvalidInputError), id="refused"),
        pytest.param((_arrange_a_failed_read, OSError), id="failed while it reads"),
        pytest.param((_arrange_no_staging_folder, OSError), id="failed before it reads"),
    ],
)
def test_an_export_that_ends_on_its_own_thread_without_a_package_leaves_no_file_open(
    world: PublicationWorld,
    apart: ParkedApart,
    opened: OpenedFiles,
    monkeypatch: pytest.MonkeyPatch,
    ending: tuple[_Arrange, type[Exception]],
) -> None:
    arrange, failure = ending
    arrange(world, monkeypatch)
    _export(world)

    with pytest.raises(failure):
        apart.run_parked()

    assert _state(world) is TaskState.FAILED
    assert (len(opened.connections), opened.still_open()) == (_FILES, 0)


def test_an_export_cancelled_while_it_reads_leaves_no_file_open(
    world: PublicationWorld,
    apart: ParkedApart,
    opened: OpenedFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shell = ShellSetup(world.shell, RUNNING, clock=world.founding.clock).service

    def cancelled(*args: object, **kwargs: object) -> object:
        (task,) = store.all_tasks(world.shell.connection)
        shell.cancel_task(world.coordinator, task.task)
        return read_packages(*args, **kwargs)  # type: ignore[arg-type]  # The stand-in passes all on.

    monkeypatch.setattr(service, "read_packages", cancelled)
    _export(world)

    apart.run_parked()

    assert _state(world) is TaskState.CANCELLED
    assert (len(opened.connections), opened.still_open()) == (_FILES, 0)


def test_a_closing_core_that_starts_neither_an_export_nor_its_retry_leaves_no_file_open(
    world: PublicationWorld,
    apart: ParkedApart,
    opened: OpenedFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(service, "read_packages", _failing)
        _export(world)
        with pytest.raises(OSError, match="stops"):
            apart.run_parked()
    apart.closing = True

    _retry(world)
    after_the_retry = (len(opened.connections), opened.still_open())
    _export(world)

    assert not apart.parked
    # The first export, its retry and the second export opened a session each.
    assert after_the_retry == (2 * _FILES, 0)
    assert (len(opened.connections), opened.still_open()) == (3 * _FILES, 0)


def test_an_export_whose_request_cannot_be_kept_leaves_no_file_open(
    world: PublicationWorld, opened: OpenedFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(KeptExports, "save", _failing)

    with pytest.raises(OSError, match="stops"):
        _export(world)

    assert (len(opened.connections), opened.still_open()) == (_FILES, 0)


def test_a_call_that_refuses_the_export_opens_no_session(
    world: PublicationWorld, opened: OpenedFiles
) -> None:
    # The rule is the last fact whose absence refuses the call, so every other refusal comes sooner.
    with closing(open_file(world.files.path(Module.ANNOTATION))) as connection:
        connection.execute('UPDATE "consensus_rule" SET "organisation_ruled" = NULL')
        connection.commit()

    with pytest.raises(UnknownIdentifierError):
        _export(world)

    assert not opened.connections


def test_a_retry_that_goes_on_from_the_kept_plans_opens_no_session(
    world: PublicationWorld,
    apart: ParkedApart,
    opened: OpenedFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(StagedExport, "add", _failing)
        _export(world)
        with pytest.raises(OSError, match="stops"):
            apart.run_parked()

    _retry(world)
    apart.run_parked()

    assert _state(world) is TaskState.FINISHED
    assert len(opened.connections) == _FILES
