"""Integration test of the queries that consult sequences, over Annotation's real SQLite file.

The commands of the scene write their records, the subscriber derives the rows, and the queries
read those rows back. The test then reads the file through a second connection, as another process
would, and checks that each figure that a query gave equals what the rows hold (D-1057, UC-52).
"""

import uuid
from pathlib import Path

from pacha.shared_kernel.enumerations import SequenceOrder
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.own_lock import open_file
from tests.support.consult_scene import NO_FILTERS, ConsultScene


def test_the_figures_of_the_queries_equal_the_rows_that_a_second_connection_reads(
    tmp_path: Path,
) -> None:
    with ConsultScene.open(tmp_path / "files") as scene:
        service = scene.world.service
        coordinator = scene.coordinator
        listing = service.get_sequence_listing(
            coordinator, scene.scope, NO_FILTERS, SequenceOrder.CAMERA_ORDER
        )
        queue = service.get_review_queue(coordinator, scene.scope, None, None)
        progress = service.get_batch_progress(coordinator, scene.assign.answered.batch)
        view = service.get_sequence_view(coordinator, scene.sequences[0])
        messages = service.list_conversation_messages(
            coordinator, FieldOfASequenceId(uuid.UUID(scene.assign.row_of(scene.sequences[0])))
        )

        with open_file(own_file_path(scene.world.folder, Module.ANNOTATION)) as other:
            waiting = other.execute(
                "SELECT COUNT(*) FROM review_queue_entry WHERE waiting = 1"
            ).fetchone()
            in_open_batch = other.execute(
                "SELECT COUNT(DISTINCT m.sequence) FROM batch_membership m"
                " JOIN batch b ON b.id = m.batch WHERE m.held = 1 AND b.state = 'Open'"
            ).fetchone()
            final = other.execute(
                "SELECT COUNT(*) FROM field_of_a_sequence WHERE state = 'Final'"
            ).fetchone()
            written = other.execute(
                "SELECT COUNT(*) FROM message WHERE counted = 1 AND erased = 0"
            ).fetchone()
            answers = other.execute(
                "SELECT COUNT(*) FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE o.sequence = ? AND a.state = 'Current' AND a.counted = 1",
                (str(scene.sequences[0]),),
            ).fetchone()

        assert len(queue.lines) == waiting[0]
        assert listing.in_open_batch == in_open_batch[0]
        assert round(progress.share_complete * 3) == final[0]
        assert len(messages) == written[0]
        assert view.fields[0].answer_count == answers[0]
