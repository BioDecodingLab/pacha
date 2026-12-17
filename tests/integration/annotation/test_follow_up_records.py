"""The acts that give back, doubt, release, exclude and lift travel as records and rebuild the rows.

The tests run against the module's real SQLite file and the Rust check of a record file, with one
folder per test (UC-19 E8, UC-21 V16, UC-20 main.3, UC-36 V12.3, UC-11 V5, D-1046, C52 of D-1079).
"""

import datetime as dt
from pathlib import Path

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import ReviewReason, Role, TrackKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import ModelId, SequenceId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.coordinators import FakeCoordinators
from tests.support.give_backs import GiveBackScene
from tests.support.marks import proposal_mark
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test

_TABLES = (
    "give_back",
    "assignment",
    "escalation",
    "escalation_escalated_fields",
    "review_queue_entry",
    "message",
    "prioritised_set",
    "not_public_mark",
    "discard",
    "discard_discarded_answers",
    "answer",
)


def _acts(world: PartitionWorld) -> GiveBackScene:
    # A specialist gives one field back, her colleague doubts the other, an expert releases a set,
    # a program's proposal marks both media of a sequence and a coordinator lifts one mark, then
    # the expert answers with a person's boxes, which marks the media again, and the coordinator
    # excludes the expert's answers (UC-19 E8, UC-21 V16, UC-20 main.3, UC-11 V5, UC-36 V12.3).
    assert isinstance(world.coordinators, FakeCoordinators)
    given = GiveBackScene.issued(world)
    scene = given.scene
    coordinator = scene.another_expert(Role.COORDINATOR)
    world.coordinators.coordinators.add(coordinator)
    given.give_back(given.fields[0])
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.doubt_field(
        scene.expert,
        given.fields[1],
        Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text="no estoy segura"),
    )
    world.service.release_prioritised_set(
        scene.expert,
        [SequenceId(each) for each in reversed(scene.offer.sequences)],
        ModelId(scene.track),
    )
    world.outbox.append(*(proposal_mark(world, medium, scene.expert) for medium in scene.media))
    _land_what_waits(world)
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.lift_not_public_mark(coordinator, scene.media[0])
    _land_what_waits(world)
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.record_answer(
        scene.expert, scene.field, scene.value_answer(tracks=(scene.drawn(TrackKind.PERSON),))
    )
    _land_what_waits(world)
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.exclude_person_answers(coordinator, scene.expert, Role.EXPERT)
    _land_what_waits(world)
    return given


def _land_what_waits(world: PartitionWorld) -> None:
    landed = {each.record.identifier for each in world.history.arrivals.values()}
    waiting = [
        record for act in world.outbox.appended for record in act if record.identifier not in landed
    ]
    world.arrive(*waiting)


def _arrived(world: PartitionWorld) -> list[Record]:
    return [world.history.arrivals[key].record for key in sorted(world.history.arrivals)]


def _all_rows(world: PartitionWorld) -> list[list[tuple[object, ...]]]:
    return [
        world.rows(f"SELECT * FROM {table} ORDER BY 1")  # noqa: S608  # Fixed table names.
        for table in _TABLES
    ]


def test_the_acts_leave_in_a_signed_file_that_the_rust_check_accepts(tmp_path: Path) -> None:
    """Every record of the five acts reaches the record file whole, and the file passes."""
    signer = signer_for_test()
    with PartitionWorld.open(
        tmp_path / "world", key=signer.key, coordinators=FakeCoordinators()
    ) as world:
        _acts(world)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    kinds = [record.type for record in checked.waiting]
    for each in ("GiveBack", "ReviewQueueEntry", "PrioritisedSet", "Discard"):
        assert kinds.count(each) == 1
    # Two marks that the proposal set, one lift, and two marks that the answer set.
    assert kinds.count("NotPublicMark") == 5


def test_the_rows_that_the_acts_leave_equal_a_replay_of_the_arrived_records(
    tmp_path: Path,
) -> None:
    """The rows of the author's computer equal those of a fresh file in arrival order."""
    with PartitionWorld.open(tmp_path / "world", coordinators=FakeCoordinators()) as world:
        given = _acts(world)
        digest = database_digest(world.own.connection)

        assert replayed_digest(tmp_path / "replay", _arrived(world), live=world) == digest
        assert given.given_back()
        assert world.rows("SELECT id FROM prioritised_set")
        assert world.rows("SELECT id FROM discard")


def test_a_second_handing_of_every_record_leaves_the_same_rows(tmp_path: Path) -> None:
    """Handing the arrived records again changes no row (C52 of D-1079)."""
    with PartitionWorld.open(tmp_path / "world", coordinators=FakeCoordinators()) as world:
        _acts(world)
        before = _all_rows(world)

        world.bus.catch_up()

        assert _all_rows(world) == before
