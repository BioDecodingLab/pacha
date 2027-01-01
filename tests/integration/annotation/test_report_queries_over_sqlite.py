"""Integration test of the report queries over Annotation's real SQLite file.

The rows of the closings, the act and the released set are written as SQL, the way a replay of
the record files writes them, so the queries read what their joins and their JSON columns hold
and no command stands between the test and the file (UC-05, UC-06, UC-42).
"""

import json
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import AssignmentFilter
from pacha.shared_kernel.enumerations import AssignmentState, HandBackReason, ReadBy
from pacha.shared_kernel.files import database_digest
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.assignment_acts import AssignmentActScene

EVERYONE = AssignmentFilter(read_by=ReadBy.BATCH, batch=None, person=None, state=None, period=None)
CLOSED = "2030-01-08T10:00:00.000000+00:00"


def test_the_queries_read_the_closings_the_act_and_the_set_that_the_rows_hold(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        first = AssignmentActScene.open(world, sequences=2)
        second = first.second_annotator()
        give_facts(world, first.act.offer.sequences)
        world.people.names[first.holder] = "Nora"
        world.people.names[second.holder] = "Oscar"
        replacement = uuid.uuid4()
        with world.own.transaction() as connection:
            for scene, state in ((first, "Handed back"), (second, "Reassigned")):
                connection.execute(
                    "UPDATE assignment SET state = ? WHERE id = ?", (state, str(scene.assignment))
                )
                connection.execute(
                    "INSERT INTO assignment_closing (id, closed_at, assignment) VALUES (?, ?, ?)",
                    (f"closing-{state}", CLOSED, str(scene.assignment)),
                )
            connection.execute(
                "INSERT INTO hand_back (id, reason, note, arrived_at)"
                " VALUES ('closing-Handed back', ?, ?, ?)",
                (HandBackReason.A_PROBLEM_WITH_THE_MEDIA.value, "the clips do not play", CLOSED),
            )
            connection.execute(
                "INSERT INTO reassignment (id, reason, replacement) VALUES ('closing-Reassigned',"
                " 'she left', ?)",
                (str(replacement),),
            )
            connection.execute(
                "INSERT INTO batch_act (id, counts, batches, author, mark) VALUES (?, 1, ?, ?, ?)",
                (
                    str(uuid.UUID(int=1)),
                    json.dumps([str(first.act.offer.batch)]),
                    str(first.coordinator),
                    json.dumps({"kind": "free"}),
                ),
            )
        before = database_digest(world.own.connection)
        service = world.service

        closing = service.get_assignment_closing(first.holder, first.assignment)
        replaced = service.get_assignment_closing(second.holder, second.assignment)
        history = service.list_batch_histories(first.coordinator, EVERYONE)
        rows = service.list_assignments(first.coordinator, EVERYONE)

        assert (closing.state, closing.reason) == (
            AssignmentState.HANDED_BACK,
            HandBackReason.A_PROBLEM_WITH_THE_MEDIA.value,
        )
        assert (replaced.state, replaced.reason) == (AssignmentState.REASSIGNED, "she left")
        [entry] = history[0].hand_backs
        assert (entry.person, entry.reason, entry.note) == (
            "Nora",
            HandBackReason.A_PROBLEM_WITH_THE_MEDIA,
            "the clips do not play",
        )
        assert history[0].people_replaced == ("Oscar",)
        assert sorted(row.state for row in rows) == sorted(
            [AssignmentState.HANDED_BACK, AssignmentState.REASSIGNED]
        )
        assert database_digest(world.own.connection) == before
