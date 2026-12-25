"""The retry of a stopped export over a real data folder (UC-11 E6.2, UC-50 V2 and V4).

Each test stops an export over invented photos, so it reads what the data folder keeps and what a
retry writes. The list of background work is the Desktop shell's own, so a retry and a dismissal
reach Publication as they do in the running core.
"""

import json
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Final

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.desktop_shell import store
from pacha.local_api.desktop_shell_parts import export_restart_finder
from pacha.publication.destination import LOCKED_SUFFIX
from pacha.publication.errors import CloudStoreNotSynchronised
from pacha.publication.kept import KeptExports
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import (
    ExportPurpose,
    MediaContent,
    RestartReason,
    TaskState,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PublishedPackageId, TaskId
from pacha.shared_kernel.own_lock import open_file
from tests.support.desktop_shell import ShellSetup
from tests.support.export_fakes import FailingApart
from tests.support.media_samples import photo
from tests.support.publication import PublicationWorld
from tests.support.releases import RUNNING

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


def _retry(world: PublicationWorld, task: TaskId) -> None:
    shell = ShellSetup(world.shell, RUNNING, clock=world.founding.clock).service
    shell.retry_task(world.coordinator, task)
    world.service.stopped.settle()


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
    shell = ShellSetup(world.shell, RUNNING, clock=world.founding.clock).service

    shell.dismiss_task(world.coordinator, task)
    world.service.stopped.settle()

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

    world.service.stopped.settle()

    assert not (_staging(world) / task.hex).exists()
    locked = _files(_staging(world) / "kept" / task.hex / "files")
    assert [path.name for path in locked] == ["a-photo.jpg"]
    assert b"an invented photo" not in locked[0].read_bytes()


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


def test_the_files_of_an_export_that_still_runs_are_left_alone(
    stoppable: tuple[PublicationWorld, FailingApart],
) -> None:
    world, apart = stoppable
    working = _staging(world) / "a-running-export"
    working.mkdir(parents=True)
    (working / "a-file").write_bytes(b"half built")
    apart.busy = True

    world.service.stopped.settle()

    assert _files(working)
