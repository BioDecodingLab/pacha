"""Annotation's reactions to Media's records, through the real bus and the real SQLite file.

The tests land Media's records of a repair, a restore and a withdrawal among the records of a
batch, then check two rules of the subscriber. Whatever order the four acts arrive in, the
sequence returns at the restore, and a replay of the arrived records rebuilds the live rows
(C52 of D-1079, D-371, D-694). After a restart, the subscriber resumes from the checkpoint that
its file keeps and applies only what arrived since (D-1091).
"""

import datetime as dt
import itertools
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import FileState, MembershipEnd
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.answers import AnswerScene
from tests.support.bus import Waiting, arrival, stamp_at
from tests.support.media_facts import MediaFacts
from tests.support.take import Scene

# Four acts that may reach the cloud store in any order: the coordinator's batch, the repair of
# one sequence's medium, its restore, and the withdrawal of the other sequence. A restore that
# arrives before the repair stands for a record that waited on the annotator's computer.
_ACTS = ("batch", "repair", "restore", "withdrawal")


@dataclass(frozen=True)
class _Acts:
    """The records of the four acts, by act, and the two sequences of the batch."""

    records: dict[str, list[Record]]
    repaired: SequenceId
    withdrawn: SequenceId


def _acts(world: PartitionWorld) -> _Acts:
    scene, media = Scene(world), MediaFacts(world)
    repaired, withdrawn = scene.annotation_batch(sequences=2).sequences
    medium = media.medium_of(repaired)
    records = {
        "batch": scene.written(),
        "repair": [media.medium(medium, repaired, FileState.UNREADABLE)],
        "restore": [media.medium(medium, repaired, FileState.AVAILABLE)],
        "withdrawal": [media.sequence(withdrawn, withdrawn=True)],
    }
    return _Acts(records, repaired, withdrawn)


@pytest.mark.parametrize("order", list(itertools.permutations(_ACTS)))
def test_a_replay_rebuilds_the_live_rows_whatever_order_the_acts_arrived_in(
    tmp_path: Path, order: tuple[str, ...]
) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        acts = _acts(world)
        arrived = [record for act in order for record in acts.records[act]]

        world.arrive(*arrived)

        held = {
            str(row[0])
            for row in world.rows("SELECT sequence FROM batch_membership WHERE held = 1")
        }
        freed = world.rows(
            "SELECT freed_because FROM batch_membership WHERE sequence = ?", str(acts.withdrawn)
        )
        repair = world.rows("SELECT in_repair, returned_at FROM sequence_repair")
        live = database_digest(world.own.connection)
        replay = replayed_digest(tmp_path / "replay", arrived, live=world)

    restored = acts.records["restore"][0]
    assert held == {str(acts.repaired)}
    assert freed == [(MembershipEnd.WITHDRAWN_FROM_ANNOTATION.value,)]
    assert repair == [(0, to_column(restored.time))]
    assert replay == live


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint(tmp_path: Path) -> None:
    folder = tmp_path / "live"
    with PartitionWorld.open(folder) as world:
        acts = _acts(world)
        broken, restored = acts.records["repair"][0], acts.records["restore"][0]
        world.arrive(*acts.records["batch"], broken)
        history, minute = world.history, world.minutes
    # The computer is off while the restore reaches the cloud store.
    history.land(arrival(restored, minute + 1))

    with open_own_file(folder) as own:
        subscriber = AnnotationSubscriber(own).subscriber
        kept = subscriber.checkpoint
        subscriber.catch_up(history, Waiting(history))
        moved = subscriber.checkpoint
        repair = own.connection.execute("SELECT in_repair, returned_at FROM sequence_repair")
        rows = [tuple(row) for row in repair]

    assert kept == ArrivalKey(stamp_at(minute), broken.identifier)
    assert moved == ArrivalKey(stamp_at(minute + 1), restored.identifier)
    assert rows == [(0, to_column(restored.time))]


@pytest.mark.parametrize(
    ("restored", "next_up"),
    [("after the take", 1), ("at the take", 0), ("before the take", 0)],
)
def test_a_sequence_that_came_back_during_her_assignment_comes_after_the_others(
    tmp_path: Path, restored: str, next_up: int
) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        repaired, media = SequenceId(uuid.uuid4()), MediaFacts(world)
        medium = media.medium_of(repaired)

        def unreadable() -> Record:
            return media.medium(medium, repaired, FileState.UNREADABLE)

        def available() -> Record:
            return media.medium(medium, repaired, FileState.AVAILABLE)

        def take() -> AnswerScene:
            return AnswerScene.take(world, sequences=2, held=(repaired,))

        if restored == "before the take":
            # The repair and the restore are made a day before she takes the batch.
            made = [unreadable(), available()]
            world.clock.advance(dt.timedelta(days=1))
            scene = take()
        elif restored == "at the take":
            # The clock does not move between the take and the restore.
            first = unreadable()
            scene = take()
            made = [first, available()]
        else:
            scene = take()
            made = [unreadable(), available()]
        ((issued,),) = world.rows(
            "SELECT issued_at FROM assignment WHERE id = ?", str(scene.assignment)
        )
        # Only a restore after the issue is a return during her assignment (UC-02 E1.2).
        assert (made[-1].time == dt.datetime.fromisoformat(str(issued))) is (
            restored == "at the take"
        )
        world.arrive(*made)

        shown = world.service.get_next_sequence(scene.holder, scene.assignment)

    # The repaired sequence is the camera's earlier one, so it leads unless it came back later.
    assert shown is not None
    assert shown.sequence == scene.offer.sequences[next_up]
