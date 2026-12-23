"""Models and datasets reads Media's real records of a regrouping and of a move (UC-14 V3, V8).

A coordinator imports a card of four invented photos, then regroups it by another interval or
moves two photos to another deployment. A second coordinator may regroup the card on a laptop,
whose records reach the office in a synchronise. Models and datasets listens on the same bus as
Media, as PACHA's start wires them (D-1056), so the tests prove the keys that it reads from
Media's records.
"""

import contextlib
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.media.domain import Card
from pacha.models.worker_messages import Ended, JobOutcome
from pacha.shared_kernel.identifiers import DeploymentId, MediaId
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst
from tests.support.models_on_media import hold_copies, models_on

_CARD = "/cards/CAM03_R4"
_TARGET = DeploymentId(uuid.UUID(int=32))


def _import(world: MediaWorld) -> None:
    world.source.add_card(_CARD, burst(FIRST_PHOTO, [10, 50, 10]))
    world.import_card(_CARD)
    world.shell.later()


def test_a_regrouping_stops_the_run_of_the_card_and_runs_its_new_sequences(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world, models_on(world, tmp_path / "models") as models:
        line, worker, _ = models
        _import(world)
        hold_copies(tmp_path / "models", world)
        (first,) = line.start_owed()
        before = {row.id for row in world.sequences()}

        world.service.regroup_sequences(
            world.coordinator, Card.id_of("CAM03_R4"), dt.timedelta(seconds=300)
        )
        started = line.start_owed()
        line.receive(Ended(subject=str(first), outcome=JobOutcome.STOPPED, reason=None))
        line.deliver()

        assert len(before) == 2
        assert worker.stopped == [first]
        assert [sheet.subject for sheet in worker.submitted] == [str(first), str(started[0])]
        assert [path.name for path in worker.submitted[-1].media_paths] == [
            f"IMG_000{number}.JPG" for number in (1, 2, 3, 4)
        ]


@pytest.mark.parametrize(
    "laptop_holds_copies", [False, True], ids=["laptop without copies", "laptop with copies"]
)
def test_the_new_sequence_of_another_computers_regrouping_runs_on_one_computer(
    tmp_path: Path,
    laptop_holds_copies: bool,  # noqa: FBT001  # A case of the parametrization.
) -> None:
    with TwoComputers.open(tmp_path) as computers, contextlib.ExitStack() as stack:
        computers.add_card(_CARD, burst(FIRST_PHOTO, [10, 50, 10]))
        office, office_worker, _ = stack.enter_context(
            models_on(computers.office, tmp_path / "office")
        )
        laptop, laptop_worker, _ = stack.enter_context(
            models_on(computers.laptop, tmp_path / "laptop")
        )
        computers.office.import_card(_CARD)
        hold_copies(tmp_path / "office", computers.office)
        if laptop_holds_copies:
            hold_copies(tmp_path / "laptop", computers.office)
        (first,) = office.start_owed()
        computers.synchronise(computers.office)
        # The trusted time of the regrouping follows the time of the import (D-371).
        computers.laptop.shell.later(minutes=5)
        computers.laptop.service.regroup_sequences(
            computers.laptop.coordinator, Card.id_of("CAM03_R4"), dt.timedelta(seconds=300)
        )
        laptop.start_owed()

        computers.synchronise(computers.laptop)
        started = office.start_owed()
        office.receive(Ended(subject=str(first), outcome=JobOutcome.STOPPED, reason=None))
        office.deliver()

        assert office_worker.stopped == [first]
        # The laptop's run takes the new sequence where it can; otherwise the office's does.
        assert len(laptop_worker.submitted) == int(laptop_holds_copies)
        assert len(started) == int(not laptop_holds_copies)
        sheets = laptop_worker.submitted if laptop_holds_copies else office_worker.submitted[1:]
        (sheet,) = sheets
        assert [path.name for path in sheet.media_paths] == [
            f"IMG_000{number}.JPG" for number in (1, 2, 3, 4)
        ]


def test_a_move_keeps_the_deployment_of_each_moved_medium(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world, models_on(world, tmp_path / "models") as models:
        _, _, own = models
        _import(world)
        moved = {MediaId(uuid.UUID(row.id)) for row in world.card_media()[:2]}

        world.service.move_media(world.coordinator, moved, _TARGET)

        rows = own.connection.execute("SELECT medium, deployment FROM moved_medium").fetchall()
        assert {tuple(row) for row in rows} == {(str(medium), str(_TARGET)) for medium in moved}
