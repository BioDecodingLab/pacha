"""The end of a file's days in «Papelera», on two computers and a fake clock (UC-10 V7.1, D-968)."""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.media.recycle_bin import RecycleBin
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState, Role, TaskKind, TaskState
from tests.support.bus import arrival
from tests.support.media_world import FakeOrganisation
from tests.support.restores import restore_scene_in
from tests.support.store_check import StoreScene

PLAIN = "IMG_0002.JPG"
BIN, ERASED = FileState.IN_THE_RECYCLE_BIN, FileState.ERASED


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[StoreScene]:
    """Open a coordinator's computer that sent a photo to «Papelera» at the clock's present time."""
    with restore_scene_in(tmp_path) as made:
        opened = StoreScene.over(made.world)
        made.world.service.change_file_state(
            made.world.coordinator,
            MediaSelection(media=frozenset({made.medium(PLAIN)}), card=None, deployment=None),
            BIN,
            "borrosa",
        )
        yield opened


def _bin(scene: StoreScene) -> RecycleBin:
    return RecycleBin(scene.world.own, scene.world.ports, scene.world.service.change_file_state)


def _emptyings(scene: StoreScene) -> list[BackgroundTask]:
    return [task for task in scene.world.tasks() if task.kind is TaskKind.RECYCLE_BIN_EMPTYING]


def test_a_file_is_erased_once_when_its_thirty_days_have_passed(scene: StoreScene) -> None:
    scene.world.shell.clock.advance(dt.timedelta(days=30, seconds=-1))
    assert _bin(scene).erase_due() == 0
    assert scene.state(PLAIN) is BIN
    scene.world.shell.clock.advance(dt.timedelta(seconds=1))

    erased = [_bin(scene).erase_due(), _bin(scene).erase_due()]

    assert erased == [1, 0]
    assert (scene.state(PLAIN), scene.reason(PLAIN)) == (ERASED, None)
    # The removal of the files lists the task of the emptying once the act arrived (GF12).
    assert _emptyings(scene) == []


def test_an_emptying_that_fails_shows_as_failed(scene: StoreScene) -> None:
    scene.world.shell.clock.advance(dt.timedelta(days=31))

    def refuse(*_given: object) -> None:
        message = "the disk is full"
        raise OSError(message)

    with pytest.raises(OSError, match="the disk is full"):
        RecycleBin(scene.world.own, scene.world.ports, refuse).erase_due()

    (task,) = _emptyings(scene)
    assert (task.state, task.progress.units_total) == (TaskState.FAILED, 1)
    assert scene.world.failure_of(task) == "the disk is full"


def test_the_days_are_the_organisations_setting(scene: StoreScene) -> None:
    organisation = scene.world.ports.organisations
    assert isinstance(organisation, FakeOrganisation)
    organisation.bin_days = 7

    scene.world.shell.clock.advance(dt.timedelta(days=7))

    assert _bin(scene).erase_due() == 1


def test_only_a_coordinators_computer_empties_the_bin(scene: StoreScene) -> None:
    scene.world.shell.clock.advance(dt.timedelta(days=40))
    scene.hold_roles(Role.ANNOTATOR, Role.EXPERT, Role.SPECIALIST, Role.ML_PRACTITIONER)

    assert _bin(scene).erase_due() == 0
    assert scene.state(PLAIN) is BIN


def test_a_file_that_another_coordinators_computer_erased_is_not_erased_again(
    scene: StoreScene, tmp_path: Path
) -> None:
    with restore_scene_in(tmp_path / "second") as made:
        second = StoreScene.over(made.world)
        history = made.world.outbox.waiting.history
        for minute, record in enumerate(scene.world.outbox.appended, start=1):
            history.land(arrival(record, minute))
        made.world.outbox.bus.catch_up()
        for world in (scene.world, made.world):
            world.shell.clock.advance(dt.timedelta(days=30))
        assert _bin(scene).erase_due() == 1
        history.land(arrival(scene.world.outbox.appended[-1], 90))
        made.world.outbox.bus.catch_up()

        assert _bin(second).erase_due() == 0
