"""An export writes the data of the moment that its release record names (UC-11 main.2, D-587).

The core's thread runs a call or an exchange at a time, and the export reads its rows later, on a
thread of its own. An exchange can therefore write the modules' files in between. Each test here
holds the export's thread before it reads the rows, lets an exchange of the running core write, and
then reads the package. The founder registers a visit and imports a card through the local API, so
every row comes from a record and an exchange can hand it over again (C52 of D-1079).
"""

import csv
import json
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, NoReturn, Self

import pytest
from pydantic import JsonValue

from pacha.field_register.records import RowHandler
from pacha.media.records import RowHandler as MediaRowHandler
from pacha.publication import service
from pacha.publication.sources import read_packages
from pacha.shared_kernel.dtos import BackgroundTask, ExportScope
from pacha.shared_kernel.enumerations import ExportPurpose, TaskKind, TaskState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import SurveyId, TaskId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, places_medium
from pacha.shared_kernel.values import ArrivalKey
from tests.support.exchange_world import Computer
from tests.support.export_fakes import plain_request
from tests.support.field_register import camera_details
from tests.support.founded_core import FoundedCore, FounderInProcess, founded_core
from tests.support.main_journey import CARD, import_the_card, register_a_visit
from tests.support.running_cores import ended_tasks

_OLD_NAME: Final = "CAM 207"
"""The name of the camera of ``register_a_visit``."""
_NEW_NAME: Final = "CAM 300"
_PHOTOS: Final = 6
"""The photos of the card of ``import_the_card``, in three sequences of two."""
_TO_THE_NEXT_SEND: Final = 15
"""The minutes after which a tick of the clock sends what waits (D-583)."""
_EXCHANGES: Final = 20
"""More exchanges than the stamps of the scene's record files take, two for each file."""
# Only a fault of the test takes this long, since each wait ends at an event of another thread.
_PATIENCE_S: Final = 60


class _Halt:
    """A place where one thread stops until the test lets it go on."""

    def __init__(self) -> None:
        self.reached = threading.Event()
        self._go_on = threading.Event()

    def stop_here(self) -> None:
        """Stop the calling thread; once the test let it go on, no later call stops."""
        self.reached.set()
        assert self._go_on.wait(_PATIENCE_S), "the test never let this thread go on"

    def let_go(self) -> None:
        """Let the stopped thread go on."""
        self._go_on.set()


class _HeldRows:
    """The hold on the export's thread, which stops right before it reads the packages' rows."""

    def __init__(self) -> None:
        self.before = _Halt()
        self._read = threading.Event()

    def reading(self, *args: Any, **kwargs: Any) -> Any:  # noqa: ANN401  # The hold passes all on.
        """Stand in for ``read_packages``, which reads once the test lets it go on."""
        self.before.stop_here()
        try:
            return read_packages(*args, **kwargs)
        finally:
            self._read.set()

    def let_it_read(self) -> None:
        """Let the export read its rows while the modules' files stand as they are now."""
        self.before.let_go()
        assert self._read.wait(_PATIENCE_S), "the export never read its rows"

    @contextmanager
    def let_go_at_the_end(self) -> Iterator[None]:
        """Let the export's thread go on when the block ends, also after a failed assertion.

        Enter this block after the core's, so that it ends first: a closing core waits for the
        export's thread.
        """
        try:
            yield
        finally:
            self.before.let_go()


@pytest.fixture
def rows(monkeypatch: pytest.MonkeyPatch) -> _HeldRows:
    held = _HeldRows()
    monkeypatch.setattr(service, "read_packages", held.reading)
    return held


@dataclass(frozen=True)
class _Scene:
    """A founded core whose survey holds one deployment and the photos of its one card.

    Attributes:
        founded: The core.
        founder: The founder, who is a coordinator, at the core.
        survey: The survey.
        rows: The hold on the export's thread.
        out: The destination of the package.
    """

    founded: FoundedCore
    founder: FounderInProcess
    survey: SurveyId
    rows: _HeldRows
    out: Path

    @classmethod
    def arrange(cls, founded: FoundedCore, rows: _HeldRows, folder: Path) -> Self:
        """Register the visit and import the card through the local API."""
        founder = founded.caller()
        survey = register_a_visit(founder)
        import_the_card(founder, folder / CARD)
        return cls(founded, founder, survey, rows, folder / "out")

    def export(self, purpose: ExportPurpose = ExportPurpose.INTERNAL) -> None:
        """Ask for the survey's package, and wait until its thread is about to read the rows."""
        self._ask(purpose)
        self._wait_for_the_thread()

    def failed_export(self) -> TaskId:
        """Ask for the survey's package, let it fail before it reads the rows, and give its task."""

        def failing(*_: object, **__: object) -> NoReturn:
            message = "the export stops"
            raise OSError(message)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(service, "read_packages", failing)
            self._ask(ExportPurpose.INTERNAL)
            stopped = self.ended()
        assert stopped.state is TaskState.FAILED
        return stopped.task

    def retry(self, task: TaskId) -> None:
        """Retry a failed export, and wait until its thread is about to read the rows."""
        self.founder.call("retry_task", member=self.founder.person, task=task)
        self._wait_for_the_thread()

    def _ask(self, purpose: ExportPurpose) -> None:
        scope = ExportScope(surveys=frozenset({self.survey}), deployments=frozenset(), period=None)
        self.founder.call(
            "export_package",
            coordinator=self.founder.person,
            request=plain_request(self.out, scope=scope, purpose=purpose),
        )

    def _wait_for_the_thread(self) -> None:
        assert self.rows.before.reached.wait(_PATIENCE_S), "the export never came to its rows"

    def ended(self) -> BackgroundTask:
        """Wait until no work runs, and give the one export that the core lists."""

        def listed() -> object:
            return self.founder.call("list_background_tasks", member=self.founder.person)

        tasks = ended_tasks(listed, core="the founder's core")
        (task,) = [task for task in tasks if task.kind is TaskKind.EXPORT]
        return task

    def tables(self) -> dict[str, list[dict[str, str]]]:
        """Wait for the end of the export and read two tables of its one package."""
        task = self.ended()
        assert task.state is TaskState.FINISHED, task.failure
        found = {}
        for name in ("deployments", "media"):
            (table,) = self.out.rglob(f"{name}.csv")
            with table.open(encoding="utf-8", newline="") as lines:
                found[name] = list(csv.DictReader(lines))
        return found

    def files_named(self) -> set[str]:
        """Read the fingerprints of the record files that the export's release record names."""
        query = "SELECT record_files_read FROM release_record"
        ((files,),) = self.founded.rows(Module.PUBLICATION, query)
        return set(json.loads(files))

    def files_that_count(self) -> set[str]:
        """Read the fingerprints of the record files that this computer has accepted until now."""
        accepted = "SELECT fingerprint FROM received_file WHERE state = 'accepted'"
        rows = self.shown_now(Module.SYNCHRONISATION, accepted)
        return {str(fingerprint) for (fingerprint,) in rows}

    def receive(self, laptop: Computer, record: Record) -> None:
        """Let an exchange bring a record file from the founder's second computer."""
        before = self.files_that_count()
        _sent_by(laptop, self.founded, record)
        self.founded.world.advance(_TO_THE_NEXT_SEND)
        self.founded.core.tick()
        assert self.files_that_count() > before, "the exchange brought no record file"

    def rename_the_camera(self) -> None:
        """Give the camera its new name, a minute after the last act."""
        # Two acts of one instant have no order but that of their random identifiers.
        self.founded.world.advance(1)
        coordinator = self.founder.person
        listed = self.founder.call("list_cameras", member=coordinator, state=None, owner=None)
        assert isinstance(listed, list)
        self.founder.call(
            "update_camera",
            coordinator=coordinator,
            camera=listed[0].camera,
            details=camera_details(_NEW_NAME),
        )

    def let_every_record_arrive(self) -> None:
        """Run exchanges until no record file waits for its stamps, which a later file carries."""
        waiting = "SELECT path FROM received_file WHERE state = 'waiting for stamps'"
        for _ in range(_EXCHANGES):
            self.founded.world.advance(_TO_THE_NEXT_SEND)
            self.founded.core.tick()
            if not self.shown_now(Module.SYNCHRONISATION, waiting):
                return
        message = f"a record file still waits for its stamps after {_EXCHANGES} exchanges"
        raise AssertionError(message)

    def shown_now(self, module: Module, query: str) -> list[tuple[object, ...]]:
        """Read a module's file at once, also in the middle of an exchange."""
        path = own_file_path(self.founded.data, module)
        with closing(open_file(path, read_only=True)) as connection:
            return connection.execute(query).fetchall()


def _stop_at(
    monkeypatch: pytest.MonkeyPatch,
    handler: type[RowHandler | MediaRowHandler],
    reached: Callable[[Record], bool],
) -> _Halt:
    """Make a module stop before it applies the first record that ``reached`` picks.

    The core keeps its handlers from its opening on, so the test calls this before it opens one.
    """
    midway, handle = _Halt(), handler.handle

    def stopping(
        self: RowHandler | MediaRowHandler, record: Record, arrival: ArrivalKey | None
    ) -> None:
        if reached(record):
            midway.stop_here()
        handle(self, record, arrival)  # type: ignore[arg-type]  # The class is that of the handler.

    monkeypatch.setattr(handler, "handle", stopping)
    return midway


@contextmanager
def _stopped_midway(start: Callable[[], object], midway: _Halt) -> Iterator[None]:
    """Start an exchange, and hold the core's thread midway for the length of the block."""
    with ThreadPoolExecutor(max_workers=1) as apart:
        exchange = apart.submit(start)
        try:
            assert midway.reached.wait(_PATIENCE_S), "the exchange never came midway"
            yield
        finally:
            midway.let_go()
        exchange.result()


def _sent_by(laptop: Computer, founded: FoundedCore, record: Record) -> str:
    """Send one record from the founder's second computer, and give the path of its record file."""
    before = set(founded.store.files)
    laptop.outbox.append(record)
    laptop.synchronise()
    (path,) = set(founded.store.files) - before
    return path


def _camera_body(founded: FoundedCore) -> dict[str, JsonValue]:
    """Read the body of the record that made the camera, from the files of the cloud store."""
    lines = [
        json.loads(line)
        for path, content in founded.store.files.items()
        if path.endswith(".jsonl")
        for line in content.splitlines()
    ]
    (body,) = [line["body"] for line in lines if line.get("type") == "Camera"]
    assert isinstance(body, dict)
    return body


@pytest.mark.parametrize("purpose", ExportPurpose)
def test_an_export_beside_an_exchange_that_hands_a_rename_over_again_names_the_new_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rows: _HeldRows, purpose: ExportPurpose
) -> None:
    midway = _stop_at(
        monkeypatch,
        RowHandler,
        lambda record: rows.before.reached.is_set() and record.body.get("identifier") == _NEW_NAME,
    )

    with founded_core(tmp_path, monkeypatch) as founded, rows.let_go_at_the_end():
        # Without a stamp the records go on waiting, so each exchange hands them over again.
        founded.world.silence_notaries()
        scene = _Scene.arrange(founded, rows, tmp_path)
        scene.rename_the_camera()

        scene.export(purpose)
        # The founder changes her own name, and the exchange of that act hands both records of
        # the camera over again.
        with _stopped_midway(lambda: founded.rename("Another name"), midway):
            shown = scene.shown_now(Module.FIELD_REGISTER, "SELECT identifier FROM camera")
            rows.let_it_read()
        tables = scene.tables()

    assert shown == [(_OLD_NAME,)]
    assert [row["cameraID"] for row in tables["deployments"]] == [_NEW_NAME]


def test_an_export_beside_a_module_that_starts_over_holds_every_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rows: _HeldRows
) -> None:
    recorded: list[Record] = []

    def beyond_half_of_the_photos(record: Record) -> bool:
        # An import writes two records for each photo, and the one that places it gives no row.
        gives_a_row = record.type == "CardMedium" and not places_medium(record)
        if rows.before.reached.is_set() and gives_a_row:
            recorded.append(record)
        return len(recorded) > _PHOTOS // 2

    midway = _stop_at(monkeypatch, MediaRowHandler, beyond_half_of_the_photos)

    with founded_core(tmp_path, monkeypatch) as founded, rows.let_go_at_the_end():
        laptop = founded.second_computer()
        # The laptop's file has its stamps from before the card's import, and this computer
        # finds it only after that, so every module starts over (C52 of D-1079, D-694).
        late = _sent_by(laptop, founded, laptop.record())
        content = founded.store.files.pop(late)
        founded.world.advance(1)
        scene = _Scene.arrange(founded, rows, tmp_path)
        scene.let_every_record_arrive()

        scene.export()
        founded.store.files[late] = content
        founded.world.advance(_TO_THE_NEXT_SEND)
        with _stopped_midway(founded.core.tick, midway):
            shown = scene.shown_now(Module.MEDIA, "SELECT count(*) FROM card_medium")
            rows.let_it_read()
        tables = scene.tables()

    assert shown == [(_PHOTOS // 2,)]
    assert {name: len(found) for name, found in tables.items()} == {
        "deployments": 1,
        "media": _PHOTOS,
    }


def _start_an_export(scene: _Scene, _: Computer) -> None:
    scene.export()


def _start_an_export_again(scene: _Scene, laptop: Computer) -> None:
    stopped = scene.failed_export()
    # This file counts at the retry and did not at the failed start, so it tells the two apart.
    scene.receive(laptop, laptop.record())
    scene.retry(stopped)


@pytest.mark.parametrize(
    "start",
    [
        pytest.param(_start_an_export, id="a new export"),
        pytest.param(_start_an_export_again, id="a retry that starts again"),
    ],
)
def test_an_export_beside_an_exchange_that_brings_a_file_holds_nothing_of_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rows: _HeldRows,
    start: Callable[[_Scene, Computer], None],
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded, rows.let_go_at_the_end():
        laptop = founded.second_computer()
        scene = _Scene.arrange(founded, rows, tmp_path)
        scene.let_every_record_arrive()

        start(scene, laptop)
        at_the_start = scene.files_that_count()
        renamed = _camera_body(founded) | {"identifier": _NEW_NAME}
        scene.receive(laptop, laptop.record("Camera", **renamed))
        shown = scene.shown_now(Module.FIELD_REGISTER, "SELECT identifier FROM camera")
        rows.let_it_read()
        tables, named = scene.tables(), scene.files_named()

    assert shown == [(_NEW_NAME,)]
    assert [row["cameraID"] for row in tables["deployments"]] == [_OLD_NAME]
    assert named == at_the_start
