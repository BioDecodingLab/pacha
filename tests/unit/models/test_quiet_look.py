"""Unit tests of the looks for owed work that start nothing, which follow each call of the window.

The store of a project keeps millions of rows, so a look that read a whole table would slow every
click while it finds nothing (QA-6, D-1114). One test asks SQLite how it runs each statement of
such a look, since the plan of a query stays the same whatever the number of rows. The other counts
the instructions that SQLite runs while cards wait for their weights, a count that no busy node
changes.
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from pacha.models.following import FollowingPorts, TrackFilling
from pacha.models.local_models import LocalFillingModel
from pacha.models.reference_photos import PhotoPorts, ReferencePhotoChecks
from tests.support.inference import current_detector, request_over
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
