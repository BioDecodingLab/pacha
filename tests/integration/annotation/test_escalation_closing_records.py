"""The closings of an escalation, over the real SQLite file and a signed record file.

Each test runs a command of UC-19 E5.1 or E10.1 through the real outbox, bus and subscriber. The
record of the act leaves in a signed record file that the Rust check accepts, and a replay of the
arrived records into an empty file gives the live rows (D-581, D-1046, C52 of D-1079, D-1091).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import ReviewReason, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.review_answers import ReviewScene

DAY = dt.timedelta(days=1)


def _hand_back(world: PartitionWorld, _: AssignmentId) -> None:
    world.people.keys[world.key] = PersonId(uuid.uuid4())
    world.service.hand_back_overdue_assignments(world.clock.now())


def _cancel(world: PartitionWorld, assignment: AssignmentId) -> None:
    world.service.cancel_assignment(PersonId(uuid.uuid4()), assignment, "de viaje", set())


def _replace(world: PartitionWorld, assignment: AssignmentId) -> None:
    named = world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    world.time_limits.days[named] = 3
    world.service.reassign_assignment(PersonId(uuid.uuid4()), assignment, named, "de viaje", set())


@pytest.mark.parametrize(
    ("close", "kind"),
    [(_hand_back, "HandBack"), (_cancel, "Cancellation"), (_replace, "Reassignment")],
    ids=["time limit", "cancel", "replace"],
)
def test_the_record_of_a_closing_leaves_in_a_signed_file_and_rebuilds_the_live_rows(
    close: Callable[[PartitionWorld, AssignmentId], None], kind: str, tmp_path: Path
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "live", key=signer.key) as world:
        scene = ReviewScene.take(world, doubts=2)
        # The take reaches the cloud store too, so that a replay holds it.
        world.arrive(*(each for act in world.outbox.appended for each in act))
        # A replacement hands on a field only while it waits in the review queue, so another
        # expert's doubt queues the second field by a record that the replay reads too.
        doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
        world.service.doubt_field(PersonId(uuid.uuid4()), scene.fields[1], doubt)
        world.arrive(*world.outbox.appended[-1])
        specialist = scene.another_expert(Role.SPECIALIST)
        # The expert escalated two days ago on her own computer, so a limit of one day has passed
        # by the stamps that the live file and the replay give.
        written = scene.escalation_record(specialist, *scene.fields, time_limit=DAY)
        issued = (world.clock.now() - 2 * DAY).isoformat()
        escalation = written.model_copy(update={"body": {**written.body, "issued_at": issued}})
        world.arrive(escalation)
        world.service.record_answer(specialist, scene.fields[0], scene.value_answer())
        world.arrive(*world.outbox.appended[-1])
        close(world, AssignmentId(escalation.identifier))
        (record,) = world.outbox.appended[-1]
        world.arrive(record)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

        assert (checked.verdict, record.type) == (FileVerdict.ACCEPTED, kind)
        assert world.rows("SELECT COUNT(*) FROM assignment_closing") == [(1,)]
        arrived = [each.record for _, each in sorted(world.history.arrivals.items())]
        assert replayed_digest(
            tmp_path / f"replay-{uuid.uuid4()}", arrived, live=world
        ) == database_digest(world.own.connection)
