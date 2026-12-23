"""The backup places that still hold a field's blanked answers (UC-43 E8).

The contract test reads one disk that ran before the blanking. These tests cover the places that
the answer leaves out or keeps beside it.
"""

import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.restores import restore_scene_in

_FIELD = ObservationFieldId(uuid.UUID(int=4309))


def test_the_places_that_ran_before_the_blanking_or_never_ran_still_hold_the_answers(
    tmp_path: Path,
) -> None:
    with restore_scene_in(tmp_path) as scene:
        scene.back_up()
        world = scene.world
        world.shell.later()
        world.queries.blanking_times[_FIELD] = world.shell.clock.now()
        # A run at the very time of the blanking copies the media as the blanking left them.
        scene.back_up_onto(scene.backups.place("Disco al día"))
        scene.backups.place("Disco B")
        later = scene.backups.place("Disco C")
        world.shell.later()
        scene.back_up_onto(later)

        holding = world.service.list_backups_holding_field_answers(world.coordinator, _FIELD)

    assert holding == ["Disco A", "Disco B"]


def test_a_field_with_no_blanked_answer_is_refused(tmp_path: Path) -> None:
    with restore_scene_in(tmp_path) as scene, pytest.raises(UnknownIdentifierError):
        scene.world.service.list_backups_holding_field_answers(scene.world.coordinator, _FIELD)
