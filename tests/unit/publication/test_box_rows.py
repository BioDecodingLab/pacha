"""The rows of the level «media» that the boxes in force give (UC-11 main.2).

Each test hands the function invented boxes, rows of animals and media, so it checks which box
gives a row and what the row repeats, without a file (D-1082).
"""

import dataclasses
import datetime as dt
import uuid

from pacha.publication.box_rows import rows_of_boxes
from pacha.publication.rows import (
    BoxRow,
    FoundBox,
    MediumRow,
    ObservationRow,
    ObservationTag,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import MediaId, ObservationFieldId, SequenceId, TrackId
from tests.support.package_sources import medium, observation

SEQUENCE = SequenceId(uuid.UUID(int=2001))
TRACK = TrackId(uuid.UUID(int=4001))
PHOTO = medium(1)
BOX = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)
ANIMAL = dataclasses.replace(
    observation(1),
    track=TRACK,
    count=2,
    life_stage="adult",
    sex="female",
    individual="T-001",
    behavior="Walks",
    comments="hora no recuperable",
    tags=(ObservationTag("Coat", "Wet", ObservationFieldId(uuid.UUID(int=5))),),
)


def _box(media: MediaId = PHOTO.id, instant: dt.timedelta | None = None) -> FoundBox:
    return FoundBox(SEQUENCE, TRACK, media, instant, BOX)


def _rows(
    *found: FoundBox, animal: ObservationRow = ANIMAL, held: tuple[MediumRow, ...] = (PHOTO,)
) -> list[BoxRow]:
    return rows_of_boxes(found, {(SEQUENCE, TRACK): animal}, {item.id: item for item in held})


def test_a_box_row_repeats_what_the_animal_is_and_counts_and_does_nothing() -> None:
    (row,) = _rows(_box())

    assert row.observation == dataclasses.replace(
        ANIMAL,
        observation_id=row.observation.observation_id,
        event_start=PHOTO.timestamp,
        event_end=PHOTO.timestamp,
        count=None,
        behavior=None,
        tags=(),
    )
    assert (row.medium, row.box) == (PHOTO.id, BOX)
    assert row.observation.observation_id != ANIMAL.observation_id


def test_a_box_in_a_clip_takes_the_moment_of_its_frame() -> None:
    (row,) = _rows(_box(instant=dt.timedelta(seconds=3.5)))

    assert row.observation.event_start == PHOTO.timestamp + dt.timedelta(seconds=3.5)


def test_a_box_of_a_photo_that_the_package_does_not_list_gives_no_row() -> None:
    # A photo in «Papelera» is in no row of media.csv (D-956).
    assert _rows(_box(media=medium(2).id)) == []


def test_a_box_of_an_animal_without_a_row_of_the_level_event_gives_no_row() -> None:
    assert rows_of_boxes([_box()], {}, {PHOTO.id: PHOTO}) == []


def test_the_box_rows_come_in_the_order_of_their_moments_with_identifiers_that_repeat() -> None:
    later, clip = medium(2), dt.timedelta(seconds=1)
    held = (PHOTO, later)
    boxes = [_box(later.id), _box(instant=clip), _box()]

    rows = _rows(*boxes, held=held)

    assert [(row.medium, row.observation.event_start) for row in rows] == [
        (PHOTO.id, PHOTO.timestamp),
        (PHOTO.id, PHOTO.timestamp + clip),
        (later.id, later.timestamp),
    ]
    assert len({row.observation.observation_id for row in rows}) == 3
    assert rows == _rows(*reversed(boxes), held=held)


def test_the_boxes_of_two_animals_on_photos_of_one_moment_keep_their_order_and_identifiers() -> (
    None
):
    other = TrackId(uuid.UUID(int=4002))
    twin = dataclasses.replace(medium(2), timestamp=PHOTO.timestamp)
    animals: dict[tuple[SequenceId, TrackId | None], ObservationRow] = {
        (SEQUENCE, TRACK): ANIMAL,
        (SEQUENCE, other): dataclasses.replace(ANIMAL, track=other),
    }
    media = {item.id: item for item in (PHOTO, twin)}
    found = [
        FoundBox(SEQUENCE, track, photo, None, BOX)
        for photo in (twin.id, PHOTO.id)
        for track in (other, TRACK)
    ]

    rows = rows_of_boxes(found, animals, media)

    assert len({row.observation.observation_id for row in rows}) == 4
    assert rows == rows_of_boxes(reversed(found), animals, media)
