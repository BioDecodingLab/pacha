"""The retry of a stopped export over a real data folder (UC-11 E6.2, UC-50 V2 and V4).

Each test stops an export over invented photos, so it reads what the data folder keeps and what a
retry writes. The list of background work is the Desktop shell's own, so a retry and a dismissal
reach Publication as they do in the running core.
"""

import datetime as dt
import json
import tempfile
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from functools import partial
from pathlib import Path
from typing import Any, Final, NoReturn

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.desktop_shell import store
from pacha.desktop_shell.service import DesktopShell
from pacha.local_api.desktop_shell_parts import export_restart_finder
from pacha.local_api.publication_parts import StoreStanding
from pacha.publication.destination import LOCKED_SUFFIX
from pacha.publication.errors import CloudStoreNotSynchronised
from pacha.publication.kept import KeptExports
from pacha.publication.sources import read_packages
from pacha.shared_kernel.dtos import ExportRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    ExportPurpose,
    MediaContent,
    PersonStatus,
    RestartReason,
    Role,
    RoleGrantState,
    SamplingDesign,
    TaskState,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, PublishedPackageId, TaskId
from pacha.shared_kernel.own_lock import open_file, read_locked, save_locked
from pacha.shared_kernel.record_files import PARTIAL_SUFFIX
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.work import CoreClosingError
from tests.support.desktop_shell import ShellSetup
from tests.support.export_fakes import FailingApart
from tests.support.media_samples import photo
from tests.support.publication import RULE_VERSION, PublicationWorld
from tests.support.publication_season import ORGANISATION, SEASON
from tests.support.releases import RUNNING

_ROWS: Final = "pacha.publication.service.read_packages"
"""Where the export looks up its reading of the rows."""
_PASSWORD: Final = "an invented password"  # noqa: S105  # Invented for the locked package.
_PHOTOS: Final = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0004.JPG", "IMG_0005.JPG")
_MIDWAY: Final = 3
"""The report at which a test stops an export that has copied some files and not all."""


@contextmanager
def _world(folder: Path) -> Iterator[tuple[PublicationWorld, FailingApart]]:
    apart = FailingApart()
    with PublicationWorld.open(folder, apart=apart) as world:
        world.season()
        world.arrange_export()
        yield world, apart


@pytest.fixture(name="stoppable")
def _stoppable(tmp_path: Path) -> Iterator[tuple[PublicationWorld, FailingApart]]:
    with _world(tmp_path / "data") as made:
        yield made


def _take_photos(world: PublicationWorld, photos: tuple[bytes, ...]) -> None:
    cards = world.files.folder / "media" / "cards"
    cards.mkdir(parents=True, exist_ok=True)
    for name, content in zip(_PHOTOS, photos, strict=False):
        (cards / name).write_bytes(content)


def _four_photos() -> tuple[bytes, ...]:
    return tuple(photo("JPEG") for _ in _PHOTOS)


def _stop(
    world: PublicationWorld, apart: FailingApart, request: ExportRequest, reports: int = _MIDWAY
) -> TaskId:
    apart.reports_left = reports
    with pytest.raises(OSError, match="stops"):
        world.service.export_package(world.coordinator, request)
    return _last_task(world)[0]


def _last_task(world: PublicationWorld) -> tuple[TaskId, TaskState, str | None]:
    task = store.all_tasks(world.shell.connection)[-1]
    return task.task, task.state, task.failure


def _shell(world: PublicationWorld) -> DesktopShell:
    return ShellSetup(world.shell, RUNNING, clock=world.founding.clock).service


def _retry(world: PublicationWorld, task: TaskId) -> None:
    _shell(world).retry_task(world.coordinator, task)
    world.service.stopped.take_up_retries()


def _state(world: PublicationWorld, task: TaskId) -> TaskState:
    (found,) = [item for item in store.all_tasks(world.shell.connection) if item.task == task]
    return found.state


def _change(world: PublicationWorld, module: Module, statement: str) -> None:
    with closing(open_file(world.files.path(module))) as connection:
        connection.execute(statement)
        connection.commit()


def _files(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*") if path.is_file())


def _written(world: PublicationWorld) -> dict[str, bytes]:
    # The package's own identifier and release record are new in every export.
    found = {}
    for path in _files(world.out):
        content = path.read_bytes()
        if path.name == "datapackage.json":
            descriptor = json.loads(content)
            descriptor.pop("id", None)
            content = json.dumps(descriptor, sort_keys=True).encode()
        found[path.relative_to(world.out).as_posix()] = content
    return found


def _staging(world: PublicationWorld) -> Path:
    return world.files.folder / "export-staging"


@settings(max_examples=8, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    # One report gives the total, then one follows each of at most five units.
    reports=st.integers(min_value=0, max_value=5),
    sizes=st.lists(st.integers(min_value=8, max_value=64), min_size=1, max_size=4),
)
def test_an_export_stopped_after_any_file_and_retried_writes_the_bytes_of_one_never_stopped(
    reports: int, sizes: list[int]
) -> None:
    photos = tuple(photo("JPEG", size=(size, size)) for size in sizes)
    with tempfile.TemporaryDirectory() as folder:
        with _world(Path(folder) / "whole") as (whole, _):
            _take_photos(whole, photos)
            whole.service.export_package(
                whole.coordinator, whole.request(media_content=MediaContent.FILES)
            )
            expected = _written(whole)
        with _world(Path(folder) / "stopped") as (world, apart):
            _take_photos(world, photos)
            request = world.request(media_content=MediaContent.FILES)
            apart.reports_left = reports
            try:
                world.service.export_package(world.coordinator, request)
            except OSError:
                # A stopped export leaves nothing at the destination (UC-11 E6).
                assert not _files(world.out)
                _retry(world, _last_task(world)[0])

            assert _written(world) == expected
            assert not _files(_staging(world))


def test_a_retry_writes_the_box_rows_that_the_stopped_export_read(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    world.files.arrange(
        Module.ANNOTATION,
        "box_in_force",
        {
            "id": uuid.UUID(int=1),
            "sequence": SEASON.tapir,
            "track": uuid.UUID(int=4001),
            "medium": SEASON.media[SEASON.tapir][0],
            "box": json.dumps([0.1, 0.2, 0.3, 0.4]),
        },
    )
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    # The retry goes on from the kept plans and opens no session, so this box cannot reach it.
    _change(world, Module.ANNOTATION, 'DELETE FROM "box_in_force"')

    _retry(world, task)

    (package,) = (path for path in world.out.iterdir() if not path.name.startswith("."))
    table = (package / "observations.csv").read_text(encoding="utf-8")
    assert table.count(",media,") == 1


_CHANGES: Final = {
    "an anonymisation": (
        Module.SYNCHRONISATION,
        'UPDATE "person" SET "anonymised" = 1',
        RestartReason.ANONYMISATION,
    ),
    "an access": (
        Module.SYNCHRONISATION,
        'UPDATE "computer_key" SET "revoked" = 1',
        RestartReason.ACCESS_CHANGED,
    ),
    "a station's protection": (
        Module.FIELD_REGISTER,
        'UPDATE "station" SET "protected_since" = \'2026-01-01\', "random_code" = \'K7\'',
        None,
    ),
    "a blanked answer": (
        Module.ANNOTATION,
        'UPDATE "answer" SET "blanked" = 1',
        RestartReason.ANSWER_BLANKED,
    ),
    "an erased file": (
        Module.MEDIA,
        # The first photo that the export finished.
        'UPDATE "media" SET "file_state" = \'erased\' WHERE "id" LIKE \'%044d\'',
        RestartReason.FILE_ERASED,
    ),
    "a file in the recycle bin": (
        Module.MEDIA,
        'UPDATE "media" SET "file_state" = \'in the recycle bin\' WHERE "id" LIKE \'%044d\'',
        RestartReason.FILE_ERASED,
    ),
    "a retained file": (
        Module.MEDIA,
        'UPDATE "media" SET "file_state" = \'retained\' WHERE "id" LIKE \'%044d\'',
        RestartReason.FILE_ERASED,
    ),
    "a medium's mark not public": (
        Module.ANNOTATION,
        'UPDATE "not_public_mark" SET "lifted" = 0',
        RestartReason.NOT_PUBLIC_MARK_CHANGED,
    ),
    "a field's restriction": (
        Module.ANNOTATION,
        'UPDATE "observation_field" SET "readers" = \'coordinators only\'',
        None,
    ),
    "the choice on media showing people": (
        Module.SYNCHRONISATION,
        'UPDATE "organisation" SET "includes_people_media" = 1',
        RestartReason.PEOPLE_MEDIA_CHOICE_CHANGED,
    ),
    # A finished clip may carry voices that the new choice keeps back.
    "the choice on clips' sound": (
        Module.SYNCHRONISATION,
        'UPDATE "organisation" SET "allows_clip_sound" = 1',
        None,
    ),
}


@pytest.mark.parametrize(("module", "statement", "reason"), _CHANGES.values(), ids=_CHANGES)
def test_a_retry_starts_again_after_each_change_that_could_let_something_leave(
    stoppable: tuple[PublicationWorld, FailingApart],
    module: Module,
    statement: str,
    reason: RestartReason | None,
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    restart_reason = export_restart_finder(world.files.folder, world.people)
    now = world.founding.clock.now()
    assert restart_reason(task, now) is None

    _change(world, module, statement)
    # No store holds a photo any more, so only a file of the first attempt could leave now.
    for path in _files(world.files.folder / "media" / "cards"):
        path.unlink()
    found = restart_reason(task, now)
    _retry(world, task)

    assert found == reason
    assert _last_task(world)[1] is TaskState.FINISHED
    assert not [path for path in _files(world.out) if "media" in path.parts]


def test_a_retry_takes_the_finished_files_from_what_the_export_kept(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    # No store holds a photo any more, so only the kept files can reach the destination.
    for path in _files(world.files.folder / "media" / "cards"):
        path.unlink()

    _retry(world, task)

    assert len([path for path in _files(world.out) if "media" in path.parts]) == 2


@pytest.mark.parametrize("starts_again", [False, True])
def test_no_kept_file_opens_without_the_key_and_none_holds_the_password(
    stoppable: tuple[PublicationWorld, FailingApart],
    starts_again: bool,  # noqa: FBT001  # Pytest passes each case by name.
) -> None:
    world, apart = stoppable
    photos = _four_photos()
    _take_photos(world, photos)
    request = world.request(media_content=MediaContent.FILES, exact_places=True, password=_PASSWORD)

    task = _stop(world, apart, request)

    kept = _files(_staging(world))
    assert [path for path in kept if "files" in path.parts]
    assert all(path.relative_to(_staging(world)).parts[0] == "kept" for path in kept)
    for path in kept:
        content = path.read_bytes()
        # A JPEG starts with these bytes, and the job names the request and its photos.
        assert b"\xff\xd8\xff" not in content
        assert _PASSWORD.encode() not in content
        assert str(world.out).encode() not in content
    held = KeptExports(_staging(world)).load(task)
    assert held is not None
    assert held.job.request.password is None
    if starts_again:
        _change(world, Module.SYNCHRONISATION, 'UPDATE "person" SET "anonymised" = 1')
    # A retry locks the package with what the export kept, since no file holds the password.
    _retry(world, task)
    # Only the marker that names a locked package stays readable.
    assert [path.name for path in _files(world.out) if not path.name.endswith(LOCKED_SUFFIX)] == [
        "pacha-package.json"
    ]


@pytest.mark.parametrize(("completed", "waiting"), [(False, 0), (True, 1)])
def test_a_publication_waits_until_the_exchange_completed_and_no_record_waits(
    stoppable: tuple[PublicationWorld, FailingApart],
    completed: bool,  # noqa: FBT001  # Pytest passes each case by name.
    waiting: int,
) -> None:
    world, _ = stoppable
    world.cloud.completed, world.cloud.waiting = completed, waiting

    with pytest.raises(CloudStoreNotSynchronised):
        world.service.export_package(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )

    assert not store.all_tasks(world.shell.connection)
    assert not _files(world.out)


def test_a_retried_publication_waits_for_the_cloud_store_and_keeps_its_files(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    request = world.request(purpose=ExportPurpose.PUBLICATION, media_content=MediaContent.FILES)
    task = _stop(world, apart, request)
    kept = _files(_staging(world))
    world.cloud.completed = False

    _retry(world, task)

    _, state, failure = _last_task(world)
    assert (state, failure is not None and "cloud store" in failure) == (TaskState.FAILED, True)
    assert _files(_staging(world)) == kept
    assert not _files(world.out)


def test_a_retry_by_someone_who_no_longer_coordinates_writes_nothing_and_keeps_nothing(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    _change(world, Module.SYNCHRONISATION, 'DELETE FROM "role_grant"')

    _retry(world, task)

    assert _last_task(world)[1:] == (TaskState.FAILED, "only a coordinator exports the data")
    assert not _files(world.out)
    assert not _files(_staging(world))


def test_a_dismissed_export_keeps_nothing(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    _shell(world).dismiss_task(world.coordinator, task)
    world.service.stopped.take_up_retries()

    assert _last_task(world)[1:] == (TaskState.CANCELLED, "the export stops")
    assert not _files(_staging(world))


def test_the_files_that_a_power_cut_left_in_the_clear_are_locked_at_the_next_opening(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    left = _staging(world) / task.hex / "a-package" / "media"
    left.mkdir(parents=True)
    (left / "a-photo.jpg").write_bytes(b"an invented photo")
    (left / ".half.part.jpg").write_bytes(b"half a photo")
    (left / "empty.jpg").write_bytes(b"")

    world.service.stopped.take_up_after_opening()

    assert not (_staging(world) / task.hex).exists()
    locked = _files(_staging(world) / "kept" / task.hex / "files")
    assert [path.name for path in locked] == ["a-photo.jpg"]
    assert b"an invented photo" not in locked[0].read_bytes()


def test_a_retry_after_a_power_cut_goes_on_from_the_files_that_the_opening_locked(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    kept = KeptExports(_staging(world))
    export = kept.load(task)
    assert export is not None
    locked = _staging(world) / "kept" / task.hex / "files" / export.job.attempt.hex
    finished = {path.name for path in _files(locked)}
    # As a power cut leaves them: the finished photos in the clear and none of them locked. No
    # store holds a photo any more, so only these can leave.
    for package in locked.iterdir():
        working = _staging(world) / task.hex / package.name
        working.mkdir(parents=True)
        kept.restore(task, export.job.attempt, working)
    kept.discard_files(task)
    for path in _files(world.files.folder / "media" / "cards"):
        path.unlink()

    world.service.stopped.take_up_after_opening()
    _retry(world, task)

    written = {path.name for path in _files(world.out) if "media" in path.parts}
    assert finished
    assert written == finished


def test_a_retried_new_version_takes_the_next_free_number(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )
    (first,) = world.packages()
    request = world.request(
        purpose=ExportPurpose.PUBLICATION,
        earlier_package=PublishedPackageId(uuid.UUID(first.id)),
    )
    task = _stop(world, apart, request, reports=1)
    world.service.export_package(world.coordinator, request)

    _retry(world, task)

    assert [item.version for item in world.packages()] == ["1.0", "1.1", "1.2"]


def test_a_retried_internal_export_needs_no_cloud_store(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    world.cloud.completed = False

    _retry(world, task)

    assert _last_task(world)[1] is TaskState.FINISHED


def test_a_retried_publication_keeps_the_version_that_the_coordinator_typed(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    request = world.request(purpose=ExportPurpose.PUBLICATION, version="2.0")
    task = _stop(world, apart, request, reports=1)

    _retry(world, task)

    assert [item.version for item in world.packages()] == ["2.0"]


def _leave_as_after_a_power_cut(world: PublicationWorld, task: TaskId) -> Path:
    left = _staging(world) / task.hex / "a-package" / "media"
    left.mkdir(parents=True)
    (left / "a-photo.jpg").write_bytes(b"an invented photo")
    return left


def test_the_opening_locks_apart_and_no_export_starts_beside_it(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    left = _leave_as_after_a_power_cut(world, task)
    apart.holding = True

    world.service.stopped.take_up_after_opening()

    assert _files(left)
    with pytest.raises(InvalidInputError, match="another export is still running"):
        world.service.export_package(world.coordinator, world.request())
    apart.run_held()
    assert not _files(left)


def test_a_core_that_closes_while_it_locks_leaves_the_folder_for_the_next_opening(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    left = _leave_as_after_a_power_cut(world, task)
    apart.holding = True
    world.service.stopped.take_up_after_opening()
    apart.closing = True

    with pytest.raises(CoreClosingError):
        apart.run_held()

    assert _files(left)


def test_a_second_retry_waits_for_the_first_and_then_runs(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    first = _stop(world, apart, world.request(), reports=0)
    # The list orders tasks by their start, so the second starts later.
    world.founding.clock.advance(dt.timedelta(seconds=1))
    second = _stop(world, apart, world.request(destination=f"{world.out}-2"), reports=0)
    assert first != second
    apart.holding = True
    _shell(world).retry_task(world.coordinator, first)
    _shell(world).retry_task(world.coordinator, second)

    world.service.stopped.take_up_retries()
    apart.run_held()
    world.service.stopped.take_up_retries()

    assert (_state(world, first), _state(world, second)) == (TaskState.FINISHED,) * 2


@pytest.mark.parametrize("seen_while_waiting", [False, True])
def test_a_retry_cancelled_while_it_waits_ends_cancelled_and_keeps_nothing(
    stoppable: tuple[PublicationWorld, FailingApart],
    seen_while_waiting: bool,  # noqa: FBT001  # Pytest passes each case by name.
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    apart.busy = True
    _shell(world).retry_task(world.coordinator, task)
    if seen_while_waiting:
        world.service.stopped.take_up_retries()
    _shell(world).cancel_task(world.coordinator, task)
    # A core that restarted never saw the retry wait, and finds it among the kept exports.
    apart.busy = seen_while_waiting

    world.service.stopped.take_up_retries()

    assert _state(world, task) is TaskState.CANCELLED
    assert not _files(_staging(world))


def test_a_file_that_another_program_left_among_the_kept_ones_stops_no_retry(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    (_staging(world) / "kept" / ".DS_Store").write_bytes(b"")

    _retry(world, task)

    assert _state(world, task) is TaskState.FINISHED


def test_an_export_that_the_list_no_longer_holds_keeps_nothing(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _stop(world, apart, world.request(), reports=0)
    # An update that changes the shell's tables empties the list (S2 of D-1061).
    world.shell.connection.execute("DELETE FROM background_task")
    world.shell.connection.commit()

    world.service.stopped.take_up_retries()

    assert not _files(_staging(world))


def _fail_once_to_read_the_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(*_: object, **__: object) -> NoReturn:
        monkeypatch.setattr(_ROWS, read_packages)
        message = "the export stops"
        raise OSError(message)

    monkeypatch.setattr(_ROWS, failing)


def _act_once_before_the_rows_are_read(
    monkeypatch: pytest.MonkeyPatch, act: Callable[[], None]
) -> None:
    def reading(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401  # The fake passes all on.
        monkeypatch.setattr(_ROWS, read_packages)
        act()
        return read_packages(*args, **kwargs)

    monkeypatch.setattr(_ROWS, reading)


def test_an_export_stopped_before_its_rows_were_read_starts_again_when_retried(
    stoppable: tuple[PublicationWorld, FailingApart], monkeypatch: pytest.MonkeyPatch
) -> None:
    world, _ = stoppable
    _fail_once_to_read_the_rows(monkeypatch)
    with pytest.raises(OSError, match="stops"):
        world.service.export_package(world.coordinator, world.request())

    _retry(world, _last_task(world)[0])

    assert _last_task(world)[1] is TaskState.FINISHED
    assert _written(world)


def test_a_new_start_that_stops_while_it_reads_can_be_retried_again(
    stoppable: tuple[PublicationWorld, FailingApart], monkeypatch: pytest.MonkeyPatch
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    _change(world, Module.SYNCHRONISATION, 'UPDATE "person" SET "anonymised" = 1')
    _fail_once_to_read_the_rows(monkeypatch)
    _retry(world, task)
    assert _state(world, task) is TaskState.FAILED
    # The files of the first start went before the new start read anything.
    assert not _files(_staging(world) / "kept" / task.hex / "files")

    _retry(world, task)

    assert _state(world, task) is TaskState.FINISHED


def test_a_change_while_the_rows_are_read_starts_the_retry_again(
    stoppable: tuple[PublicationWorld, FailingApart], monkeypatch: pytest.MonkeyPatch
) -> None:
    world, apart = stoppable
    anonymise = partial(
        _change, world, Module.SYNCHRONISATION, 'UPDATE "person" SET "anonymised" = 1'
    )
    _act_once_before_the_rows_are_read(monkeypatch, anonymise)
    task = _stop(world, apart, world.request(), reports=0)
    find = export_restart_finder(world.files.folder, world.people)

    assert find(task, world.founding.clock.now()) is RestartReason.ANONYMISATION


def test_a_retry_keeps_the_rule_the_record_files_and_the_moment_of_its_first_start(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    started = world.founding.clock.now()
    task = _stop(world, apart, world.request(), reports=0)
    world.founding.clock.advance(dt.timedelta(days=2))
    world.files.arrange(
        Module.SYNCHRONISATION,
        "received_file",
        {"path": "records/later.jsonl", "fingerprint": "f" * 64, "state": "accepted"},
    )
    _change(world, Module.ANNOTATION, 'UPDATE "consensus_rule" SET "number" = "number" + 1')

    _retry(world, task)

    ((rule, record_files),) = world.releases()
    (descriptor,) = world.out.rglob("datapackage.json")
    created = json.loads(descriptor.read_bytes())["created"]
    assert (rule, len(record_files)) == (RULE_VERSION, 3)
    (observations,) = world.out.rglob("observations.csv")
    assert f"PACHA, regla de consenso v{RULE_VERSION}" in observations.read_text()
    assert created.startswith(started.date().isoformat())


def _arrange_person(world: PublicationWorld) -> uuid.UUID:
    person = uuid.uuid4()
    world.files.arrange(
        Module.SYNCHRONISATION, "person", {"id": person, "status": PersonStatus.ACTIVE}
    )
    return person


def _arrange_grant(world: PublicationWorld, person: uuid.UUID, ends: dt.datetime | None) -> None:
    begun = world.founding.clock.now() - dt.timedelta(days=1)
    world.files.arrange(
        Module.SYNCHRONISATION,
        "role_grant",
        {
            "person": str(person),
            "role": Role.SPECIALIST,
            "validity": Interval(begun, ends),
            "state": RoleGrantState.GRANTED,
        },
    )


@pytest.mark.parametrize("changed", ["a new grant", "a standing", "a grant that ran out"])
def test_a_retry_names_an_access_that_changed_by_grant_standing_or_time(
    stoppable: tuple[PublicationWorld, FailingApart], changed: str
) -> None:
    world, apart = stoppable
    person = _arrange_person(world)
    if changed == "a grant that ran out":
        _arrange_grant(world, person, world.founding.clock.now() + dt.timedelta(hours=1))
    task = _stop(world, apart, world.request(), reports=0)
    find = export_restart_finder(world.files.folder, world.people)

    if changed == "a new grant":
        # The person has no row, so the grant changes no holder of a role.
        _arrange_grant(world, uuid.uuid4(), None)
    elif changed == "a standing":
        world.change(Module.SYNCHRONISATION, "person", person, status=PersonStatus.INACTIVE)
    else:
        world.founding.clock.advance(dt.timedelta(hours=2))

    assert find(task, world.founding.clock.now()) is RestartReason.ACCESS_CHANGED


def test_the_core_s_reading_of_the_cloud_store_counts_the_outbox_and_the_exchanges(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, _ = stoppable
    standing = StoreStanding(world.files.folder)
    before = standing.last_exchange_completed()
    _change(world, Module.SYNCHRONISATION, 'DELETE FROM "exchange_log"')

    assert (before, standing.last_exchange_completed()) == (True, False)


def test_a_retry_copies_again_a_kept_file_that_does_not_open(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    damaged, whole, *_ = _files(_staging(world) / "kept" / task.hex / "files")
    # A copy whose write a power cut ended keeps its unfinished name, and stays out.
    whole.with_name(f"{whole.name}{PARTIAL_SUFFIX}").write_bytes(whole.read_bytes())
    damaged.write_bytes(b"damaged")

    _retry(world, task)

    media = [path for path in _files(world.out) if "media" in path.parts]
    # The season's export carries three of its photos, each whole: a JPEG ends with these bytes.
    assert [path.suffix for path in media] == [".jpg"] * 3
    assert all(path.read_bytes().endswith(b"\xff\xd9") for path in media)


def _damage(kept: Path) -> None:
    kept.write_bytes(b"damaged")


def _keep_in_another_form(kept: Path) -> None:
    # It opens with the folder's key, as after an update that changed what PACHA keeps.
    save_locked(kept, b'{"job": {}, "plans": null}')


def _keep_plans_without_boxes(kept: Path) -> None:
    # A plan from before PACHA exported boxes names no kept box rows, and a retry from it would
    # write a package that lacks every box.
    form = json.loads(read_locked(kept))
    for plan in form["plans"]:
        del plan["boxed"]
    save_locked(kept, json.dumps(form).encode())


@pytest.mark.parametrize("spoil", [_damage, _keep_in_another_form, _keep_plans_without_boxes])
def test_a_retry_that_cannot_read_the_kept_request_asks_for_a_new_export(
    stoppable: tuple[PublicationWorld, FailingApart], spoil: Callable[[Path], None]
) -> None:
    world, apart = stoppable
    task = _stop(world, apart, world.request(), reports=0)
    spoil(_staging(world) / "kept" / task.hex / "export.locked")

    _retry(world, task)

    _, state, failure = _last_task(world)
    assert state is TaskState.FAILED
    assert failure is not None
    assert "export the package again" in failure


def test_a_photo_cut_in_the_middle_of_its_copy_leaves_whole_after_the_retry(
    stoppable: tuple[PublicationWorld, FailingApart], monkeypatch: pytest.MonkeyPatch
) -> None:
    world, _ = stoppable
    _take_photos(world, _four_photos())
    write = Path.write_bytes

    def filling(path: Path, data: bytes) -> int:
        if path.parent.name != "media" or "export-staging" not in path.parts:
            return write(path, data)
        write(path, data[: len(data) // 2])
        message = "the disk is full"
        raise OSError(message)

    with monkeypatch.context() as full:
        full.setattr(Path, "write_bytes", filling)
        with pytest.raises(OSError, match="full"):
            world.service.export_package(
                world.coordinator, world.request(media_content=MediaContent.FILES)
            )

    _retry(world, _last_task(world)[0])

    media = [path for path in _files(world.out) if "media" in path.parts]
    # A whole JPEG ends with these two bytes.
    assert media
    assert all(path.read_bytes().endswith(b"\xff\xd9") for path in media)


@pytest.mark.parametrize("error", [OSError, OverflowError, MemoryError])
def test_a_file_that_cannot_be_kept_costs_neither_the_others_nor_the_reason_of_the_stop(
    stoppable: tuple[PublicationWorld, FailingApart],
    monkeypatch: pytest.MonkeyPatch,
    error: type[Exception],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    refused: list[Path] = []

    def refusing(path: Path, content: bytes) -> None:
        if path.parent.name == "media" and not refused:
            refused.append(path)
            raise error
        save_locked(path, content)

    monkeypatch.setattr("pacha.publication.kept.save_locked", refusing)

    # _stop checks that the export ends with the reason of the stop.
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))

    assert refused
    assert _files(_staging(world) / "kept" / task.hex / "files")


def test_a_retry_with_fewer_files_than_were_done_still_finishes(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    request = world.request(purpose=ExportPurpose.PUBLICATION, media_content=MediaContent.FILES)
    task = _stop(world, apart, request, reports=4)
    # A protected station keeps its photos back, and the list has no reason that would reset
    # the count of the units done.
    _change(
        world,
        Module.FIELD_REGISTER,
        'UPDATE "station" SET "protected_since" = \'2026-01-01\', "random_code" = \'K7\''
        ' WHERE "protected_since" IS NULL',
    )

    _retry(world, task)

    assert _state(world, task) is TaskState.FINISHED


def _by_deployments(world: PublicationWorld, **changes: object) -> ExportRequest:
    scope = ExportScope(
        surveys=frozenset(),
        deployments=frozenset({DeploymentId(SEASON.east), DeploymentId(SEASON.west)}),
        period=None,
    )
    return world.request(scope=scope, **changes)


def _add_a_second_design(world: PublicationWorld) -> None:
    survey = uuid.uuid4()
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": survey,
            "name": "Caminos 2025",
            "code": "C25",
            "period": Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31)),
            "sampling_design": SamplingDesign.OPPORTUNISTIC,
            "organisation": ORGANISATION,
        },
    )
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        {"survey": survey, "deployment": SEASON.west},
    )


def test_each_design_s_package_has_a_salt_and_a_key_of_its_own(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    _add_a_second_design(world)
    request = _by_deployments(world, exact_places=True, password=_PASSWORD)

    task = _stop(world, apart, request, reports=0)

    held = KeptExports(_staging(world)).load(task)
    assert held is not None
    first, second = held.job.locks
    assert first.salt != second.salt
    assert first.key != second.key


def test_a_new_start_with_more_designs_than_it_can_lock_writes_nothing(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    request = _by_deployments(world, exact_places=True, password=_PASSWORD)
    task = _stop(world, apart, request, reports=0)
    _add_a_second_design(world)
    _change(world, Module.SYNCHRONISATION, 'UPDATE "person" SET "anonymised" = 1')

    _retry(world, task)

    _, state, failure = _last_task(world)
    assert state is TaskState.FAILED
    assert failure is not None
    assert "with its password" in failure
    assert not list(world.out.rglob("*"))


def test_a_new_start_takes_back_no_file_that_the_deletion_left_behind(
    stoppable: tuple[PublicationWorld, FailingApart], monkeypatch: pytest.MonkeyPatch
) -> None:
    world, apart = stoppable
    _take_photos(world, _four_photos())
    task = _stop(world, apart, world.request(media_content=MediaContent.FILES))
    # Another program holds the files open, so the deletion leaves them.
    monkeypatch.setattr(KeptExports, "discard_files", lambda *_: None)
    _change(world, Module.SYNCHRONISATION, 'UPDATE "person" SET "anonymised" = 1')
    for path in _files(world.files.folder / "media" / "cards"):
        path.unlink()

    _retry(world, task)

    assert _state(world, task) is TaskState.FINISHED
    assert not [path for path in _files(world.out) if "media" in path.parts]
