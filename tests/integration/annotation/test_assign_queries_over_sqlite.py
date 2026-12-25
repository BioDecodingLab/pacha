"""Integration test of the queries that assign batches, over Annotation's real SQLite file.

The commands of UC-01 and UC-07 write their records, the subscriber derives the rows, and the
queries read those rows back. The test then reads the file again through a second connection, as
another process would, and checks that the same queries find the same figures in a file that holds
only what the first connection committed (D-1057).
"""

from pathlib import Path

from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from tests.support.assign_queries import DAY, AssignScene


def test_the_queries_read_what_the_commands_and_the_subscriber_wrote_to_the_file(
    tmp_path: Path,
) -> None:
    with AssignScene.open(tmp_path / "files") as scene:
        service = scene.world.service
        now = scene.world.clock.now()

        listed = service.list_batches_to_distribute(scene.coordinator)
        silent = service.list_silent_assignments(scene.coordinator)
        needs = service.list_batch_needs(scene.coordinator, {scene.fresh.batch})
        issued = service.list_issued_assignments(scene.coordinator, {scene.answered.batch})

        # A second connection to the same file sees the rows that the queries read.
        with open_file(own_file_path(scene.world.folder, Module.ANNOTATION)) as other:
            held = other.execute(
                "SELECT COUNT(*) FROM assignment a JOIN batch_assignment b ON b.id = a.id"
                " WHERE b.batch = ? AND a.state = 'Issued'",
                (str(scene.answered.batch),),
            ).fetchone()
            answers = other.execute("SELECT COUNT(*) FROM answer").fetchone()
        assert held == (len(issued),)
        assert answers == (8,)
        assert {each.batch for each in listed} == {
            scene.answered.batch,
            scene.fresh.batch,
            scene.review.batch,
        }
        assert [each.since for each in silent] == [
            (now - 20 * DAY).date(),
            (now - 15 * DAY).date(),
        ]
        assert [(each.answers_needed, each.more_people_allowed) for each in needs] == [(9, 2)]
