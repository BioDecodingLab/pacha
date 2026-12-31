"""The box score of the blind batches of a scope, worked by hand (UC-09 main.2, D-796 to D-800)."""

import dataclasses
import sqlite3
import uuid
from pathlib import Path

import pytest

from pacha.annotation.box_agreement import (
    PlacedBox,
    chance_overlaps,
    figures_of,
)
from pacha.annotation.consensus.matching import Rectangle, overlap
from pacha.shared_kernel.dtos import BoxLeftOut
from pacha.shared_kernel.enumerations import AnswerState, BoxLeftOutReason
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId, TrackId
from tests.support.agreement_scene import AgreementScene
from tests.support.annotation import PartitionWorld

ALBA = PersonId(uuid.UUID(int=1))
BRUNO = PersonId(uuid.UUID(int=2))
FIRST_BATCH = BatchId(uuid.UUID(int=10))
SECOND_BATCH = BatchId(uuid.UUID(int=11))
LEFT_PHOTO = "m1"
RIGHT_PHOTO = "m2"
TOP_LEFT: Rectangle = (0.0, 0.0, 0.4, 0.4)
BOTTOM_RIGHT: Rectangle = (0.5, 0.5, 0.4, 0.4)
BOTTOM_RIGHT_SHIFTED: Rectangle = (0.55, 0.5, 0.4, 0.4)
TOP_LEFT_SHIFTED: Rectangle = (0.05, 0.0, 0.4, 0.4)
TOP_RIGHT: Rectangle = (0.5, 0.0, 0.3, 0.3)
BOTTOM_LEFT: Rectangle = (0.0, 0.6, 0.3, 0.3)
SHIFTED_OVERLAP = 0.14 / 0.18
"""Two boxes of 0.4 by 0.4 that shift by 0.05 share 0.35 by 0.4 of the 0.18 that they cover."""
WHOLE_PHOTO: Rectangle = (0.0, 0.0, 1.0, 1.0)


def strip(height: float) -> Rectangle:
    """Make a box as wide as the photo and of the height given, from its top edge.

    Two strips overlap by the shorter height over the taller, which lets a test choose the overlap
    of a pair and work the score out by hand.
    """
    return (0.0, 0.0, 1.0, height)


def named(text: str) -> str:
    """Give the identifier of an invented track or photo, the same one for the same name."""
    return str(uuid.uuid5(uuid.NAMESPACE_OID, text))


def placed(
    person: PersonId, track: str, medium: str, rectangle: Rectangle, batch: BatchId = FIRST_BATCH
) -> PlacedBox:
    """Make a box that a person placed in a sequence «s» of a blind batch."""
    return PlacedBox(
        batch=batch,
        sequence=SequenceId(uuid.uuid5(uuid.NAMESPACE_OID, "s")),
        person=person,
        track=TrackId(uuid.UUID(named(track))),
        medium=MediaId(uuid.UUID(named(medium))),
        rectangle=rectangle,
    )


def placed_as(person: PersonId, track: int, medium: str, rectangle: Rectangle) -> PlacedBox:
    """Make a box of the track whose identifier is the number given, to fix the order of tracks."""
    return dataclasses.replace(
        placed(person, "track", medium, rectangle), track=TrackId(uuid.UUID(int=track))
    )


def two_animals(batch: BatchId = FIRST_BATCH) -> list[PlacedBox]:
    """Both people box the animal of photo m1 alike, and that of photo m2 five hundredths apart."""
    return [
        placed(ALBA, "ax", LEFT_PHOTO, TOP_LEFT, batch),
        placed(BRUNO, "bx", LEFT_PHOTO, TOP_LEFT, batch),
        placed(ALBA, "ay", RIGHT_PHOTO, BOTTOM_RIGHT, batch),
        placed(BRUNO, "by", RIGHT_PHOTO, BOTTOM_RIGHT_SHIFTED, batch),
    ]


def test_the_overlap_of_two_boxes_is_the_shared_area_over_the_area_they_cover() -> None:
    """The shifted pair shares 0.14 of the 0.18 that it covers, and boxes apart share nothing."""
    assert overlap(TOP_LEFT, TOP_LEFT) == pytest.approx(1.0)
    assert overlap(BOTTOM_RIGHT, BOTTOM_RIGHT_SHIFTED) == pytest.approx(SHIFTED_OVERLAP)
    assert overlap(TOP_LEFT, BOTTOM_RIGHT) == 0.0
    # Boxes apart on one axis only share nothing, however much they overlap on the other.
    assert overlap(TOP_LEFT, TOP_RIGHT) == 0.0
    assert overlap(TOP_LEFT, BOTTOM_LEFT) == 0.0


def test_the_score_averages_the_alpha_of_ten_lines_and_the_chance_comes_from_other_photos() -> None:
    """The pair at 1.0 matches at every line and the pair at 0.78 at the first six of the ten.

    The two boxes of one person and the other's, set on different photos, share nothing, so the
    chance of a failing pair is 1 at each line. At each of the lines 0.80 to 0.95 half of the
    animals fail, so alpha is 0.5 there and 1 at the other six: (6 + 4 * 0.5) / 10 = 0.8.
    """
    figures = figures_of(two_animals())
    assert figures.score == pytest.approx(0.8)
    assert [(each.batch, each.animals) for each in figures.batches] == [(FIRST_BATCH, 2)]
    assert [each.score for each in figures.batches] == pytest.approx([0.8])
    assert figures.mean_overlap == pytest.approx((1.0 + SHIFTED_OVERLAP) / 2)
    assert not figures.left_out


def test_the_score_of_the_scope_weights_each_batch_by_its_animals() -> None:
    """A batch of two animals at 0.8 and another of one at 1.0 give (1.6 + 1.0) / 3 = 0.867."""
    second = [
        placed(ALBA, "ax", LEFT_PHOTO, TOP_LEFT, SECOND_BATCH),
        placed(BRUNO, "bx", LEFT_PHOTO, TOP_LEFT, SECOND_BATCH),
        placed(ALBA, "ay", RIGHT_PHOTO, BOTTOM_RIGHT, SECOND_BATCH),
    ]
    figures = figures_of([*second, *two_animals()])
    assert [(each.batch, each.animals) for each in figures.batches] == [
        (FIRST_BATCH, 2),
        (SECOND_BATCH, 1),
    ]
    assert [each.score for each in figures.batches] == pytest.approx([0.8, 1.0])
    assert figures.score == pytest.approx(2.6 / 3)


def test_an_animal_whose_boxes_overlap_by_exactly_the_line_matches_at_that_line() -> None:
    """Boxes that share half of what they cover match at 0.50 and at no line above it."""
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, (0.0, 0.0, 1.0, 1.0)),
            placed(BRUNO, "bx", LEFT_PHOTO, (0.0, 0.0, 1.0, 0.5)),
            placed(ALBA, "ay", RIGHT_PHOTO, (0.2, 0.6, 0.1, 0.1)),
        ]
    )
    assert figures.mean_overlap == pytest.approx(0.5)
    assert figures.score == pytest.approx(0.1)


def test_two_tracks_that_overlap_by_less_than_half_are_no_one_animal() -> None:
    """Boxes of two people that share a seventh of what they cover are two animals (UC-37, D-687).

    Each person boxed one of them on a photo that the other also boxed, so neither animal sits on a
    different photo.
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, TOP_LEFT),
            placed(BRUNO, "bx", LEFT_PHOTO, (0.3, 0.0, 0.4, 0.4)),
        ]
    )
    assert figures.mean_overlap is None
    assert figures.left_out == (BoxLeftOut(reason=BoxLeftOutReason.BOXED_BY_ONE_PERSON, animals=2),)


def test_an_animal_that_one_person_boxed_or_that_sits_on_different_photos_stays_out() -> None:
    """The score counts an animal only when two people boxed it on the same photo (D-798)."""
    boxes = [
        *two_animals(),
        placed(ALBA, "az", LEFT_PHOTO, TOP_RIGHT),
        placed(ALBA, "aw", LEFT_PHOTO, BOTTOM_LEFT),
        placed(BRUNO, "bw", RIGHT_PHOTO, BOTTOM_LEFT),
    ]
    figures = figures_of(boxes)
    assert figures.left_out == (
        BoxLeftOut(reason=BoxLeftOutReason.BOXES_ON_DIFFERENT_PHOTOS, animals=1),
        BoxLeftOut(reason=BoxLeftOutReason.BOXED_BY_ONE_PERSON, animals=1),
    )
    assert figures.batches[0].animals == 2


def test_a_batch_with_boxes_on_one_photo_has_no_chance_to_measure_against_and_no_score() -> None:
    """Without a pair of boxes from different photos the share of chance failures is unknown."""
    figures = figures_of(
        [placed(ALBA, "ax", LEFT_PHOTO, TOP_LEFT), placed(BRUNO, "bx", LEFT_PHOTO, TOP_LEFT)]
    )
    assert (figures.score, figures.batches) == (None, ())
    assert figures_of([]).mean_overlap is None


def test_two_tracks_of_one_person_never_make_one_animal() -> None:
    """The match and the pairing of left-over tracks join the tracks of two people only.

    Alba's two tracks on one photo would match, and her track on the other photo would pair with
    either of them as an animal on different photos, if one person's tracks could join.
    """
    figures = figures_of(
        [
            placed(ALBA, "a1", LEFT_PHOTO, TOP_LEFT),
            placed(ALBA, "a2", LEFT_PHOTO, TOP_LEFT),
            placed(ALBA, "a3", RIGHT_PHOTO, TOP_LEFT),
        ]
    )
    assert figures.mean_overlap is None
    assert figures.left_out == (BoxLeftOut(reason=BoxLeftOutReason.BOXED_BY_ONE_PERSON, animals=3),)


@pytest.mark.parametrize("alba_tracks", [(1, 2), (2, 1)])
@pytest.mark.parametrize("bruno_tracks", [(3, 4), (4, 3)])
def test_the_left_over_tracks_form_the_most_pairs_whatever_their_identifiers(
    alba_tracks: tuple[int, int], bruno_tracks: tuple[int, int]
) -> None:
    """Four left-over tracks make two animals on different photos under every order of identifiers.

    Alba's first track and Bruno's first box photo m1 apart, so they cannot pair. Alba's first
    pairs with Bruno's second, on m3, and her second, on m2, with Bruno's first. A walk that took
    her second and his second first would leave the two that share m1, and count one animal fewer
    (UC-09 main.2, D-798).
    """
    first_of_alba, second_of_alba = alba_tracks
    first_of_bruno, second_of_bruno = bruno_tracks
    figures = figures_of(
        [
            placed_as(ALBA, first_of_alba, "m1", TOP_LEFT),
            placed_as(ALBA, second_of_alba, "m2", TOP_LEFT),
            placed_as(BRUNO, first_of_bruno, "m1", BOTTOM_RIGHT),
            placed_as(BRUNO, second_of_bruno, "m3", TOP_LEFT),
        ]
    )
    assert figures.mean_overlap is None
    assert figures.left_out == (
        BoxLeftOut(reason=BoxLeftOutReason.BOXES_ON_DIFFERENT_PHOTOS, animals=2),
    )


def test_a_herd_that_two_people_boxed_on_different_photos_is_counted_at_once() -> None:
    """Thirty animals that Alba boxed on m1 and Bruno on m2 make thirty pairs on different photos.

    Every track of Alba may pair with every track of Bruno, the case that a search over the
    pairings meets 2^30 times. A maximum matching counts the thirty pairs in a moment (UC-02 main
    step 3, UC-09 main.2, D-798).
    """
    herd = 30
    figures = figures_of(
        [
            *(placed_as(ALBA, track, LEFT_PHOTO, TOP_LEFT) for track in range(1, herd + 1)),
            *(placed_as(BRUNO, track, RIGHT_PHOTO, TOP_LEFT) for track in range(101, herd + 101)),
        ]
    )
    assert figures.mean_overlap is None
    assert figures.left_out == (
        BoxLeftOut(reason=BoxLeftOutReason.BOXES_ON_DIFFERENT_PHOTOS, animals=herd),
    )


def test_each_batch_takes_its_chance_from_the_other_photos_of_that_batch_alone() -> None:
    """The second batch meets a chance that the boxes of the first batch would change (D-800).

    The second batch holds one animal at 0.78 and two pairs of boxes from different photos, at 0
    and at 0.78. The chance of failing is therefore 0.5 below the line 0.80 and 1 from it. Alpha is
    1 at the six lines that the animal matches and 0 at the four that it fails: 0.6. The first
    batch keeps 0.8. With the first batch's boxes in the chance, the two batches would score 0.73
    and 0.47.
    """
    second = [
        placed(ALBA, "cx", "m3", TOP_LEFT, SECOND_BATCH),
        placed(BRUNO, "dx", "m3", TOP_LEFT_SHIFTED, SECOND_BATCH),
        placed(ALBA, "cy", "m4", TOP_LEFT, SECOND_BATCH),
        placed(BRUNO, "dy", "m4", BOTTOM_RIGHT, SECOND_BATCH),
    ]
    figures = figures_of([*two_animals(), *second])
    assert [(each.batch, each.animals) for each in figures.batches] == [
        (FIRST_BATCH, 2),
        (SECOND_BATCH, 1),
    ]
    assert [each.score for each in figures.batches] == pytest.approx([0.8, 0.6])
    assert figures.score == pytest.approx((2 * 0.8 + 0.6) / 3)


def test_an_animal_boxed_on_two_photos_has_the_mean_of_its_overlaps_on_them() -> None:
    """The overlaps 1 and 0.46 give 0.73, which fails the five lines from 0.75 (D-796, UC-37).

    The chance pairs from different photos overlap by 0.01, 0.01, 0.46 and 1, so three of four
    fail at each line. Alpha is 1 at the five lines that the animal reaches and 1 - 1 / 0.75 = -1/3
    at the other five: (5 - 5/3) / 10 = 1/3. The best of the two overlaps, 1, would score 1.
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, WHOLE_PHOTO),
            placed(ALBA, "ax", RIGHT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bx", LEFT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bx", RIGHT_PHOTO, strip(0.46)),
            placed(BRUNO, "by", "m3", (0.0, 0.0, 0.1, 0.1)),
        ]
    )
    assert figures.mean_overlap == pytest.approx(0.73)
    assert figures.score == pytest.approx(1 / 3)
    assert figures.left_out == (BoxLeftOut(reason=BoxLeftOutReason.BOXED_BY_ONE_PERSON, animals=1),)


def test_two_tracks_are_one_animal_when_one_shared_photo_overlaps_by_half() -> None:
    """Boxes that overlap by 0.9 on one photo and by 0 on the other are one animal at 0.45.

    The best overlap of a shared photo decides whether the tracks show one animal, and the mean
    over both photos, 0.45, is the animal's overlap (UC-37, D-687, D-796).
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bx", LEFT_PHOTO, strip(0.9)),
            placed(ALBA, "ax", RIGHT_PHOTO, TOP_LEFT),
            placed(BRUNO, "bx", RIGHT_PHOTO, BOTTOM_RIGHT),
        ]
    )
    assert figures.mean_overlap == pytest.approx(0.45)
    assert not figures.left_out


def test_the_boxes_of_one_person_on_two_photos_are_no_chance_to_fail() -> None:
    """Only a pair of two people's boxes is chance, so Alba's own two boxes stay out of it.

    The only pair of two people on different photos overlaps by 0.5 / 0.875 = 0.57, so the chance
    of failing is 1 from the line 0.60 and the animal at 0.875 fails the lines 0.90 and 0.95: alpha
    is 1 at the six lines between and 0 at those two, 6 / 8 = 0.75. Alba's own pair, at 0.5, would
    add a line at 0.55 and give 7 / 9.
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bx", LEFT_PHOTO, strip(0.875)),
            placed(ALBA, "ay", RIGHT_PHOTO, strip(0.5)),
        ]
    )
    assert figures.score == pytest.approx(0.75)


def test_a_chance_pair_that_overlaps_by_exactly_a_line_matches_at_that_line() -> None:
    """Chance counts a pair at 0.50 as a match, as an animal at 0.50 does (D-800).

    The one chance pair overlaps by exactly 0.5, so it fails no line, and the line 0.50 has no
    chance to fail and leaves the mean. The animal at 0.875 reaches the lines 0.55 to 0.85, seven,
    and misses 0.90 and 0.95, where alpha is 0: 7 / 9. A pair at the line that counted as failing
    there would add a line at 0.50 and give 0.8.
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bx", LEFT_PHOTO, strip(0.875)),
            placed(ALBA, "ay", RIGHT_PHOTO, strip(0.4375)),
        ]
    )
    assert figures.score == pytest.approx(7 / 9)


def test_a_track_joins_the_other_track_that_overlaps_it_most() -> None:
    """Alba's track overlaps Bruno's by 0.9 and by 0.6, and the pair at 0.9 makes the animal.

    The track with the smaller identifier overlaps by 0.6, so the order of the pairs, not the
    order of the identifiers, picks the animal; Bruno's other track stays alone.
    """
    figures = figures_of(
        [
            placed(ALBA, "ax", LEFT_PHOTO, WHOLE_PHOTO),
            placed(BRUNO, "bhigh", LEFT_PHOTO, strip(0.9)),
            placed(BRUNO, "blow", LEFT_PHOTO, strip(0.6)),
        ]
    )
    assert figures.mean_overlap == pytest.approx(0.9)
    assert figures.left_out == (BoxLeftOut(reason=BoxLeftOutReason.BOXED_BY_ONE_PERSON, animals=1),)


def test_a_batch_with_more_pairs_than_the_limit_compares_every_second_pair_from_the_first() -> None:
    """Six pairs of boxes from different photos, taken at a stride that keeps at most the limit.

    The boxes of Alba, then Bruno's, give the pairs in the order 0.4, 0.1, 0.4, 0.2, 0.8 and 0.625.
    A limit of 3 or 4 takes the first, third and fifth, and a limit of 6 takes them all.
    """
    boxes = [
        placed(ALBA, "a1", "m1", strip(0.1)),
        placed(ALBA, "a2", "m2", strip(0.2)),
        placed(ALBA, "a3", "m3", strip(0.4)),
        placed(BRUNO, "b1", "m1", strip(0.5)),
        placed(BRUNO, "b2", "m2", strip(0.25)),
        placed(BRUNO, "b3", "m3", strip(1.0)),
    ]
    assert chance_overlaps(boxes, most_pairs=6) == pytest.approx([0.1, 0.2, 0.4, 0.4, 0.625, 0.8])
    for most in (3, 4):
        assert chance_overlaps(boxes, most_pairs=most) == pytest.approx([0.4, 0.4, 0.8])


def _insert_box(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One column each.
    connection: sqlite3.Connection,
    identifier: str,
    observation: str,
    *,
    track: str,
    kind: str,
    medium: str,
    rectangle: Rectangle,
) -> None:
    """Write a box row as the commands of the boxes write it, on an answer's observation."""
    connection.execute(
        "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
        " VALUES (?, ?, ?, NULL, NULL, ?, ?, ?)",
        (identifier, str(list(rectangle)), kind, named(medium), observation, named(track)),
    )


def test_the_report_scores_the_boxes_that_people_placed_in_a_blind_batch(  # pylint: disable=too-many-locals  # One world of boxes.
    tmp_path: Path,
) -> None:
    """The service reads only counted, current boxes that people placed, on tracks still there."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        sequence = scene.sequences[0]
        scene.give_blind_batch(FIRST_BATCH, sequence)
        extra = (SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4()))
        world.reads.agreed[scene.scope] = frozenset({*scene.sequences, *extra})
        for each in extra:
            scene.answer(0, each, scene.values[0])
            scene.answer(1, each, scene.values[0])
        second, third = scene.sequences[1], scene.sequences[2]
        outside = SequenceId(uuid.uuid4())
        plain_assignments = scene.give_plain_batch(SECOND_BATCH, third)
        # Alba's current box of a track was moved, so its first version is removed, and the
        # old version sorts after the new one: only the removal keeps the move from being read.
        current, old = (0.45, 0.4, 0.04, 0.04), (0.92, 0.92, 0.05, 0.05)
        drawn = [
            (0, sequence, "ax", "placed", LEFT_PHOTO, TOP_LEFT, "box-ax"),
            (1, sequence, "bx", "placed", LEFT_PHOTO, TOP_LEFT, "box-bx"),
            (0, sequence, "ay", "placed", RIGHT_PHOTO, BOTTOM_RIGHT, "box-ay"),
            (1, sequence, "by", "placed", RIGHT_PHOTO, BOTTOM_RIGHT_SHIFTED, "box-by"),
            (0, sequence, "az", "placed", LEFT_PHOTO, TOP_RIGHT, "box-az"),
            (1, sequence, "bz", "filled", LEFT_PHOTO, TOP_RIGHT, "box-bz"),
            (0, sequence, "aw", "placed", LEFT_PHOTO, BOTTOM_LEFT, "box-aw"),
            (1, sequence, "bw", "placed", LEFT_PHOTO, BOTTOM_LEFT, "box-bw"),
            (0, second, "ac", "placed", "m3", old, "box-zz-old"),
            (0, second, "ac", "placed", "m3", current, "box-aa-new"),
            (1, second, "bc", "placed", "m3", current, "box-bc"),
            (0, extra[0], "ae", "placed", "m4", (0.45, 0.1, 0.04, 0.04), "box-ae"),
            (1, extra[0], "be", "placed", "m4", (0.45, 0.1, 0.04, 0.04), "box-be"),
            (0, extra[1], "af", "placed", "m5", (0.45, 0.2, 0.04, 0.04), "box-af"),
            (1, extra[1], "bf", "placed", "m5", (0.45, 0.2, 0.04, 0.04), "box-bf"),
        ]
        observations = {
            (person, each): str(
                world.rows(
                    "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
                    " WHERE a.classified_by = ? AND o.sequence = ?",
                    str(scene.annotators[person]),
                    str(each),
                )[0][0]
            )
            for person in (0, 1)
            for each in (sequence, second, third, *extra)
        }
        # Two pairs of boxes that would each make an animal if the score read them, and one box
        # that would add an animal boxed by one person. The score leaves them out: the pairs
        # come from the answers of a sequence outside the scope and from those of a batch that
        # hides no proposal, and the box from a Superseded answer that Alba replaced.
        outside_answers = [scene.answer(person, outside, scene.values[0]) for person in (0, 1)]
        plain_answers = [
            scene.scene.seed_answer(
                scene.annotators[person], third, scene.field, assignment=plain_assignments[person]
            )
            for person in (0, 1)
        ]
        superseded = scene.scene.seed_answer(
            scene.annotators[0],
            second,
            scene.field,
            state=AnswerState.SUPERSEDED.value,
            assignment=scene.assignments[0],
        )
        with world.own.transaction() as connection:
            for who, where, track, kind, medium, rectangle, identifier in drawn:
                _insert_box(
                    connection,
                    identifier,
                    observations[(who, where)],
                    track=track,
                    kind=kind,
                    medium=medium,
                    rectangle=rectangle,
                )
            for place, answer in enumerate((*outside_answers, *plain_answers)):
                _insert_box(
                    connection,
                    f"box-far-{place}",
                    answer,
                    track=f"far{place}",
                    kind="placed",
                    medium=f"m{6 + place // 2}",
                    rectangle=TOP_LEFT,
                )
            _insert_box(
                connection,
                "box-old",
                superseded,
                track="old",
                kind="placed",
                medium="m8",
                rectangle=TOP_LEFT,
            )
            connection.execute(
                "INSERT INTO removal_record (id, removed, arrived_at) VALUES ('gone', ?, NULL),"
                " ('moved', 'box-zz-old', NULL)",
                (named("bw"),),
            )
            # Bruno's answer on the first extra sequence does not count, and the one on the
            # second was discarded for its field.
            connection.execute(
                "UPDATE answer SET counted = 0 WHERE id = ?", (observations[(1, extra[0])],)
            )
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
                " VALUES ('d', ?1, 'wrong boxes', ?1)",
                ("2030-01-08T00:00:00.000000+00:00",),
            )
            connection.execute(
                "INSERT INTO discard_discarded_answers (discard, answer) VALUES ('d', ?)",
                (observations[(1, extra[1])],),
            )
        boxes = world.service.get_agreement_figures(
            scene.coordinator, scene.scope, {scene.field}, None
        ).box_agreement
        assert boxes.no_blind_batch is False
        assert boxes.reference_overlap == 0.875
        # The detector's boxes that two people kept or changed are stored by no merged operation.
        assert boxes.keep_or_fix_alpha is None
        assert (boxes.boxes_kept_share, boxes.boxes_corrected_share) == (0.0, 0.0)
        assert (boxes.both_kept_share, boxes.both_corrected_share, boxes.split_share) == (
            0.0,
            0.0,
            0.0,
        )
        assert boxes.box_score == pytest.approx((6 + 4 * 2 / 3) / 10)
        assert [(each.batch, each.animals) for each in boxes.blind_batch_scores] == [
            (FIRST_BATCH, 3)
        ]
        assert boxes.mean_overlap == pytest.approx((1.0 + SHIFTED_OVERLAP + 1.0) / 3)
        assert [(each.reason, each.animals) for each in boxes.animals_left_out] == [
            (BoxLeftOutReason.BOXED_BY_ONE_PERSON, 4)
        ]


def test_a_scope_that_no_blind_batch_holds_has_no_box_score(tmp_path: Path) -> None:
    """A blind batch that holds only sequences outside the scope leaves the scope without one."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        scene.give_blind_batch(FIRST_BATCH, SequenceId(uuid.uuid4()))
        boxes = world.service.get_agreement_figures(
            scene.coordinator, scene.scope, {scene.field}, None
        ).box_agreement
        assert boxes.no_blind_batch is True
        assert (boxes.box_score, boxes.blind_batch_scores, boxes.animals_left_out) == (None, (), ())
