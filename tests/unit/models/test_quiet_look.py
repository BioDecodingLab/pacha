"""Unit tests of the cost of the looks for owed work and of the starts of a run.

A look for owed work follows each call of the window, and the store of a project keeps millions of
rows, so a look that read a whole table would slow every click (QA-6, D-1114). One test asks SQLite
how it runs each statement of a look that starts nothing, since the plan of a query stays the same
whatever the number of rows. The others count the instructions that SQLite runs, a count that no
busy node changes. They count while cards wait for their weights and while a run starts, whose cost
may not grow with the sequences that other runs classified.
"""

import json
import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.models.following import FollowingPorts, TrackFilling
from pacha.models.local_models import LocalFillingModel
from pacha.models.reference_photos import PhotoPorts, ReferencePhotoChecks
from pacha.shared_kernel.enumerations import ModelUseRole
from pacha.shared_kernel.identifiers import ModelId
from tests.support.inference import current_detector, regroup_first_sequence, request_over
from tests.support.models import KEY, PRACTITIONER, FakeFiles, ModelsWorld


def _scans(connection: sqlite3.Connection, statement: str) -> list[str]:
    """Give the steps of a statement that read a whole table or a whole index."""
    steps = connection.execute(f"EXPLAIN QUERY PLAN {statement}").fetchall()
    return [str(step[3]) for step in steps if str(step[3]).startswith("SCAN")]


def test_a_look_that_finds_nothing_owed_reads_by_index_while_a_long_run_works(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        for _ in range(2):
            card = world.import_card([1, 1])
            world.service.start_inference_run(PRACTITIONER, request_over(card))
        filling = FollowingPorts(
            outbox=world.outbox,
            clock=world.clock,
            key=lambda: KEY,
            worker=world.worker,
            filling=LocalFillingModel(tmp_path / "models"),
            media_store=world.store,
        )
        photos = PhotoPorts(
            outbox=world.outbox,
            clock=world.clock,
            key=lambda: KEY,
            worker=world.worker,
            model_files=FakeFiles(tmp_path / "weights"),
        )
        looks = [
            world.runs.start_owed,
            TrackFilling(world.own, filling).start_owed,
            ReferencePhotoChecks(world.own, photos).start_owed,
        ]
        # The first look takes up the last launch and the marks of the sequences just sent.
        for look in looks:
            look()
        asked: dict[sqlite3.Connection, list[str]] = {
            world.own.connection: [],
            world.shell.own.connection: [],
        }
        for connection, statements in asked.items():
            connection.set_trace_callback(statements.append)

        for look in looks:
            look()

        for connection, statements in asked.items():
            connection.set_trace_callback(None)
            assert statements
            assert all(statement.startswith("SELECT") for statement in statements)
            scanned = {statement: _scans(connection, statement) for statement in statements}
            assert not any(scanned.values()), scanned


def _instructions(connection: sqlite3.Connection, look: Callable[[], object]) -> int:
    """Count the instructions that SQLite runs on a connection during a look."""
    count = 0

    def one_more() -> int:
        nonlocal count
        count += 1
        return 0

    connection.set_progress_handler(one_more, 1)
    look()
    connection.set_progress_handler(None, 0)
    return count


def test_a_look_costs_the_same_however_many_cards_wait_for_their_weights(tmp_path: Path) -> None:
    # A season's cards may wait days for the weights of the detector (D-833).
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        world.line_files.absent.add(detector)
        world.import_card([1, 1])
        world.runs.start_owed()
        few = _instructions(world.own.connection, world.runs.start_owed)

        for _ in range(5):
            world.import_card([1] * 10)
        many = _instructions(world.own.connection, world.runs.start_owed)

        assert few > 0
        assert many == few
        world.line_files.absent.clear()
        assert len(world.runs.start_owed()) == 6


def _classified_earlier(world: ModelsWorld, detector: ModelId, sequences: int) -> None:
    """Write a finished run of the detector over sequences that no card of the test holds."""
    run = str(uuid.uuid4())
    covered = [str(uuid.uuid4()) for _ in range(sequences)]
    world.write(
        "inference_run",
        id=run,
        state="Finished",
        uses_usual_settings=1,
        covered_sequences=json.dumps(covered),
    )
    world.write(
        "model_use",
        id=str(uuid.uuid4()),
        role=ModelUseRole.CURRENT.value,
        inference_run=run,
        model=str(detector),
    )
    for sequence in covered:
        world.write("run_sequence", inference_run=run, sequence=sequence)


def _launch_after_an_import(world: ModelsWorld) -> Callable[[], object]:
    world.import_card([1, 1])
    return world.runs.start_owed


def _restart_after_a_regrouping(world: ModelsWorld) -> Callable[[], object]:
    imported = world.import_card([1, 1])
    world.runs.start_owed()
    regroup_first_sequence(world, imported)
    return world.runs.start_owed


def _start_by_a_person(world: ModelsWorld) -> Callable[[], object]:
    request = request_over(world.import_card([1, 1]))
    return lambda: world.service.start_inference_run(PRACTITIONER, request)


def _runs_recorded(world: ModelsWorld) -> int:
    return sum(made.type == "InferenceRun" for made in world.outbox.waiting.made)


@pytest.mark.parametrize(
    "arrange", [_launch_after_an_import, _restart_after_a_regrouping, _start_by_a_person]
)
def test_starting_a_run_costs_the_same_however_many_sequences_other_runs_classified(
    tmp_path: Path, arrange: Callable[[ModelsWorld], Callable[[], object]]
) -> None:
    # The window waits for each of these starts, so none may read the project's results (QA-6).
    costs = []
    for earlier in (1, 100):
        with ModelsWorld.open(tmp_path / str(earlier)) as world:
            _classified_earlier(world, current_detector(world), earlier)
            start = arrange(world)
            before = _runs_recorded(world)

            costs.append(_instructions(world.own.connection, start))

            assert _runs_recorded(world) > before
    # Random identifiers move a few instructions from one project to the other, while a read of
    # the 99 added results takes hundreds.
    assert costs[1] - costs[0] < 50
