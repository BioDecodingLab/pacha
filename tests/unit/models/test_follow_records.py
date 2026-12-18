"""The reactions of Models and datasets to the boxes and photos that Annotation records.

A box that a person placed on this computer owes a following of the animal, a removal that names
a refill owes the refill of its stretch, and a reference photo that an expert gave here owes the
check for a person (UC-02 V1.3, V14.4; UC-49 main-create.2). A record that the arrival check
refuses leaves no row, and a record handed twice changes nothing (C52 of D-1079).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.bus import arrival
from tests.support.following import (
    ANNOTATOR,
    OTHER_ANNOTATOR,
    TRACK,
    box_record,
    photo_record,
    refill_record,
    removal_record,
)
from tests.support.models import ModelsWorld


@pytest.fixture
def world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as opened:
        yield opened


def _owed(world: ModelsWorld) -> list[tuple[object, ...]]:
    return world.rows("SELECT kind, track, box, taken FROM fill_owed ORDER BY rowid")


def _land(world: ModelsWorld, *records: Record, verdict: Verdict = Verdict.COUNTS) -> None:
    """Land records that another computer made, one after another."""
    start = len(world.history.arrivals)
    world.history.land(*(arrival(r, start + n, verdict) for n, r in enumerate(records)))
    world.outbox.bus.catch_up()


def test_a_box_that_a_person_placed_here_owes_a_following_and_is_mirrored(
    world: ModelsWorld,
) -> None:
    card = world.import_card([2])
    sequence, (first, _) = card.sequences[0], card.media[card.sequences[0]]
    placed = box_record(world, sequence, first)

    world.outbox.append(placed)

    assert _owed(world) == [("placement", str(TRACK), str(placed.identifier), 0)]
    assert world.rows("SELECT kind, author, x, instant FROM track_box") == [
        ("placed", str(ANNOTATOR), 0.2, None)
    ]


def test_a_second_handing_of_a_waiting_box_keeps_the_mark_that_a_job_took_it(
    world: ModelsWorld,
) -> None:
    card = world.import_card([1])
    placed = box_record(world, card.sequences[0], card.media[card.sequences[0]][0])
    world.outbox.append(placed)
    with world.own.transaction() as connection:
        connection.execute("UPDATE fill_owed SET taken = 1")
    before = world.snapshot()

    world.outbox.bus.hand_on_waiting([placed])

    assert world.snapshot() == before


def test_a_box_that_arrives_from_another_computer_is_mirrored_and_owes_nothing(
    world: ModelsWorld,
) -> None:
    card = world.import_card([1])
    placed = box_record(world, card.sequences[0], card.media[card.sequences[0]][0])

    _land(world, placed)

    assert _owed(world) == []
    assert world.rows("SELECT count(*) FROM track_box") == [(1,)]


@pytest.mark.parametrize("kind", [BoxKind.DETECTED, BoxKind.FILLED])
def test_a_box_that_no_person_placed_owes_nothing(world: ModelsWorld, kind: BoxKind) -> None:
    card = world.import_card([1])

    world.outbox.append(
        box_record(world, card.sequences[0], card.media[card.sequences[0]][0], kind=kind)
    )

    assert _owed(world) == []
    assert world.rows("SELECT kind FROM track_box") == [(kind.value,)]


def test_a_box_that_a_give_moved_to_another_animal_hides_its_old_version_and_owes_nothing(
    world: ModelsWorld,
) -> None:
    card = world.import_card([1])
    sequence, medium = card.sequences[0], card.media[card.sequences[0]][0]
    original = box_record(world, sequence, medium)
    world.outbox.append(original)
    with world.own.transaction() as connection:
        connection.execute("UPDATE fill_owed SET taken = 1")

    moved = box_record(world, sequence, medium, supersedes=original)
    world.outbox.append(moved)

    assert world.rows("SELECT box FROM removed_box") == [(str(original.identifier),)]
    assert _owed(world) == [("placement", str(TRACK), str(original.identifier), 1)]


def test_a_refused_move_shows_the_old_version_again(world: ModelsWorld) -> None:
    card = world.import_card([1])
    sequence, medium = card.sequences[0], card.media[card.sequences[0]][0]
    original = box_record(world, sequence, medium)
    moved = box_record(world, sequence, medium, supersedes=original)
    world.outbox.append(original, moved)

    _land_refused(world, moved)

    assert world.rows("SELECT count(*) FROM removed_box") == [(0,)]
    assert world.rows("SELECT record FROM track_box") == [(str(original.identifier),)]


def _land_refused(world: ModelsWorld, record: Record) -> None:
    start = len(world.history.arrivals)
    world.history.land(arrival(record, start, Verdict.NOT_COUNTED))
    world.outbox.bus.catch_up()


def test_a_record_that_lands_before_the_checkpoint_rebuilds_the_mirror_from_the_records(
    world: ModelsWorld,
) -> None:
    card = world.import_card([2])
    sequence, (first, second) = card.sequences[0], card.media[card.sequences[0]]
    earlier, later = box_record(world, sequence, first), box_record(world, sequence, second)
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track_box (record, sequence, track, observation, assignment, author,"
            " medium, instant, x, y, width, height, kind, score, recorded_at)"
            " VALUES ('stray', ?, ?, ?, ?, ?, ?, NULL, 0, 0, 1, 1, 'placed', NULL, 't')",
            (str(sequence), str(TRACK), "o", "a", str(ANNOTATOR), str(first)),
        )
        connection.execute("INSERT INTO removed_box (record, box) VALUES ('stray', 'stray')")
    world.history.land(arrival(later, 20))
    world.outbox.bus.catch_up()

    world.history.land(arrival(earlier, 10))
    world.outbox.bus.catch_up()

    assert world.rows("SELECT record FROM track_box ORDER BY record") == sorted(
        [(str(earlier.identifier),), (str(later.identifier),)]
    )
    assert world.rows("SELECT count(*) FROM removed_box") == [(0,)]


def test_a_placed_box_that_the_arrival_check_refuses_leaves_no_row_and_no_order(
    world: ModelsWorld,
) -> None:
    card = world.import_card([1])
    placed = box_record(world, card.sequences[0], card.media[card.sequences[0]][0])
    world.outbox.append(placed)

    _land_refused(world, placed)

    assert world.rows("SELECT count(*) FROM track_box") == [(0,)]
    assert _owed(world) == []


def _three_boxes(world: ModelsWorld) -> tuple[MediaId, list[Record]]:
    card = world.import_card([1])
    sequence, medium = card.sequences[0], card.media[card.sequences[0]][0]
    boxes = [
        box_record(world, sequence, medium, instant=dt.timedelta(seconds=step))
        for step in (1, 2, 3)
    ]
    world.outbox.append(*boxes)
    return medium, boxes


def test_a_refill_record_that_waits_here_owes_the_stretch_even_when_no_box_lies_inside(
    world: ModelsWorld,
) -> None:
    medium, boxes = _three_boxes(world)
    sequence = SequenceId(
        uuid.UUID(str(world.rows("SELECT sequence FROM track_box LIMIT 1")[0][0]))
    )
    refill = refill_record(world, sequence, ((medium, 500_000), (medium, 3_500_000)))

    world.outbox.append(refill)

    assert world.rows(
        "SELECT kind, track, first_medium, first_instant, last_medium, last_instant, taken"
        " FROM fill_owed WHERE kind = 'stretch'"
    ) == [("stretch", str(TRACK), str(medium), 500_000, str(medium), 3_500_000, 0)]
    assert world.rows("SELECT count(*) FROM removed_box") == [(0,)]
    assert len(boxes) == 3


def test_each_order_keeps_the_annotator_who_gave_it(world: ModelsWorld) -> None:
    """The job reads only her boxes and signs in her name (UC-02 V14.2, FF5)."""
    card = world.import_card([2])
    sequence, (first, second) = card.sequences[0], card.media[card.sequences[0]]
    placed = box_record(world, sequence, first, other_annotator=True)
    refill = refill_record(world, sequence, ((first, None), (second, None)))

    world.outbox.append(placed, refill)

    assert world.rows("SELECT kind, author FROM fill_owed ORDER BY kind") == [
        ("placement", str(OTHER_ANNOTATOR)),
        ("stretch", str(ANNOTATOR)),
    ]


def test_a_second_handing_of_a_waiting_refill_keeps_the_mark_that_a_job_took_it(
    world: ModelsWorld,
) -> None:
    medium, _ = _three_boxes(world)
    sequence = SequenceId(
        uuid.UUID(str(world.rows("SELECT sequence FROM track_box LIMIT 1")[0][0]))
    )
    refill = refill_record(world, sequence, ((medium, 500_000), (medium, 3_500_000)))
    world.outbox.append(refill)
    with world.own.transaction() as connection:
        connection.execute("UPDATE fill_owed SET taken = 1 WHERE kind = 'stretch'")
    before = world.snapshot()

    world.outbox.bus.hand_on_waiting([refill])

    assert world.snapshot() == before


def test_a_refill_record_that_arrives_from_another_computer_owes_nothing(
    world: ModelsWorld,
) -> None:
    medium, _ = _three_boxes(world)
    sequence = SequenceId(
        uuid.UUID(str(world.rows("SELECT sequence FROM track_box LIMIT 1")[0][0]))
    )

    _land(world, refill_record(world, sequence, ((medium, 0), (medium, 1))))

    assert world.rows("SELECT count(*) FROM fill_owed WHERE kind = 'stretch'") == [(0,)]


def test_a_refill_record_that_the_arrival_check_refuses_owes_nothing(world: ModelsWorld) -> None:
    medium, _ = _three_boxes(world)
    sequence = SequenceId(
        uuid.UUID(str(world.rows("SELECT sequence FROM track_box LIMIT 1")[0][0]))
    )
    refill = refill_record(world, sequence, ((medium, 0), (medium, 1)))
    world.outbox.append(refill)

    _land_refused(world, refill)

    assert world.rows("SELECT count(*) FROM fill_owed WHERE kind = 'stretch'") == [(0,)]


def test_a_removal_hides_the_box_and_owes_no_refill(world: ModelsWorld) -> None:
    _, boxes = _three_boxes(world)

    world.outbox.append(removal_record(world, boxes[0]))

    assert world.rows("SELECT box FROM removed_box") == [(str(boxes[0].identifier),)]
    assert world.rows("SELECT count(*) FROM fill_owed WHERE kind = 'stretch'") == [(0,)]


def test_a_removal_of_anything_but_a_box_changes_nothing(world: ModelsWorld) -> None:
    _, boxes = _three_boxes(world)

    world.outbox.append(removal_record(world, boxes[0], removes="Answer"))

    assert world.rows("SELECT count(*) FROM removed_box") == [(0,)]


def test_a_refused_removal_shows_its_box_again(world: ModelsWorld) -> None:
    _, boxes = _three_boxes(world)
    removal = removal_record(world, boxes[0])
    world.outbox.append(removal)

    _land_refused(world, removal)

    assert world.rows("SELECT count(*) FROM removed_box") == [(0,)]


def test_a_reference_photo_that_an_expert_gave_here_owes_the_check_for_a_person(
    world: ModelsWorld,
) -> None:
    photo = photo_record(world, file="/home/expert/left-flank.jpg")

    world.outbox.append(photo)

    assert world.rows("SELECT record, author, file, taken FROM photo_owed") == [
        (str(photo.identifier), str(photo.author), "/home/expert/left-flank.jpg", 0)
    ]


def test_a_second_handing_of_a_waiting_photo_keeps_the_mark_that_a_job_took_it(
    world: ModelsWorld,
) -> None:
    photo = photo_record(world, file="/home/expert/left-flank.jpg")
    world.outbox.append(photo)
    with world.own.transaction() as connection:
        connection.execute("UPDATE photo_owed SET taken = 1")
    before = world.snapshot()

    world.outbox.bus.hand_on_waiting([photo])

    assert world.snapshot() == before


def test_a_later_version_of_a_photo_owes_no_check_since_it_names_no_file(
    world: ModelsWorld,
) -> None:
    world.outbox.append(photo_record(world, file=None))

    assert world.rows("SELECT count(*) FROM photo_owed") == [(0,)]


def test_a_photo_that_arrives_from_another_computer_owes_no_check(world: ModelsWorld) -> None:
    _land(world, photo_record(world, file="/another/computer.jpg"))

    assert world.rows("SELECT count(*) FROM photo_owed") == [(0,)]


def test_a_reference_photo_that_the_arrival_check_refuses_owes_no_check(world: ModelsWorld) -> None:
    photo = photo_record(world, file="/home/expert/left-flank.jpg")
    world.outbox.append(photo)

    _land_refused(world, photo)

    assert world.rows("SELECT count(*) FROM photo_owed") == [(0,)]
