"""The rules of an expert's doubt from an analysis, which sends a field to the queue (UC-21 V16).

Each test arranges a review batch that an expert took (tests/support/review_answers.py), doubts
a field, and asserts on the records, the rows or the refusal.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import ReviewReason
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld, fresh_id
from tests.support.bus import stamp_at
from tests.support.review_answers import ReviewScene

_WORDS = "la foto de la derecha muestra otra especie"


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ReviewScene]:
    """Open a world with a review batch that an expert took, and close it after the test."""
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewScene.take(world)


def _doubt(scene: ReviewScene, text: str | None = _WORDS, *, land: bool = True) -> list[Record]:
    doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=text)
    scene.world.service.doubt_field(scene.expert, scene.field, doubt)
    written = list(scene.world.outbox.appended[-1])
    if land:
        scene.world.arrive(*written)
    return written


def _entries(scene: ReviewScene) -> list[tuple[object, ...]]:
    return scene.world.rows(
        "SELECT reason, raised_by, field_of_a_sequence, waiting, entered_queue_at,"
        " entered_queue_record FROM review_queue_entry WHERE reason = ?",
        ReviewReason.DOUBTED_IN_AN_ANALYSIS.value,
    )


def test_a_doubt_with_words_writes_the_entry_and_the_message_in_one_act(
    scene: ReviewScene,
) -> None:
    """The entry is for the field, and the message keeps her words as an expert (Q1 to Q11)."""
    entry, message = _doubt(scene)

    assert (entry.type, message.type) == ("ReviewQueueEntry", "Message")
    assert entry.author == message.author == scene.expert
    assert entry.body["field_of_a_sequence"] == str(scene.field)
    assert message.body["text"] == _WORDS
    assert message.body["field_of_a_sequence"] == str(scene.field)
    assert message.body["author_role"] == "expert"
    assert message.body["escalation"] is None
    assert entry.time == message.time == scene.world.clock.now()


def test_a_doubt_without_words_writes_only_the_entry(scene: ReviewScene) -> None:
    """The message exists only if doubt.text is given (Q6)."""
    (entry,) = _doubt(scene, None)

    assert entry.type == "ReviewQueueEntry"
    assert not scene.world.rows("SELECT id FROM message")


def test_the_entry_waits_in_the_queue_from_the_arrival_of_its_record(scene: ReviewScene) -> None:
    """The reason follows from the type, the time from the arrival, the expert from the author."""
    (entry, message) = _doubt(scene)

    assert _entries(scene) == [
        (
            "doubted in an analysis",
            str(scene.expert),
            str(scene.field),
            1,
            to_column(stamp_at(scene.world.minutes - 1)),  # The entry arrives first of the two.
            str(entry.identifier),
        )
    ]
    assert scene.world.rows("SELECT text FROM message WHERE id = ?", str(message.identifier)) == [
        (_WORDS,)
    ]


def test_the_entry_names_the_author_of_the_record_whatever_the_body_says(
    scene: ReviewScene,
) -> None:
    """Another computer cannot name someone else as the expert who doubted (D-370)."""
    (entry, _) = _doubt(scene, land=False)
    forged = entry.model_copy(update={"body": {**entry.body, "raised_by": str(fresh_id())}})

    scene.world.arrive(forged)

    assert _entries(scene)[0][1] == str(scene.expert)


def test_two_experts_doubting_one_field_make_two_entries(scene: ReviewScene) -> None:
    """Each record is its own entry, and the rule's own entries stay apart (D-1014)."""
    _doubt(scene)
    other = scene.another_expert()
    scene.world.service.doubt_field(
        other, scene.field, Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
    )
    scene.world.arrive(*scene.world.outbox.appended[-1])

    assert len(_entries(scene)) == 2
    assert {row[1] for row in _entries(scene)} == {str(scene.expert), str(other)}


def test_a_record_that_waits_for_its_stamp_or_is_refused_leaves_no_entry(
    scene: ReviewScene,
) -> None:
    """The entry takes its time from an arrival that counts (C56 of the conceptual model)."""
    waiting = _doubt(scene, land=False)
    assert not _entries(scene)

    scene.world.arrive(*waiting, verdict=Verdict.NOT_COUNTED)

    assert not _entries(scene)


def test_a_record_that_the_arrival_check_refused_takes_its_entry_back(scene: ReviewScene) -> None:
    """A record that counted once and is judged again as not counted leaves no row."""
    (entry, message) = _doubt(scene)
    assert _entries(scene)

    scene.world.arrive(entry, message, verdict=Verdict.NOT_COUNTED)

    assert not _entries(scene)


def test_a_second_handing_leaves_the_same_entry(scene: ReviewScene) -> None:
    """The row's identifier is the record's, so a second handing finds it (C52 of D-1079)."""
    written = _doubt(scene)
    before = _entries(scene)

    scene.world.arrive(*written)

    assert _entries(scene) == before


def test_an_entry_body_without_its_field_changes_no_row(scene: ReviewScene) -> None:
    """One wrong body must not hold back every record behind it (D-370)."""
    (entry, _) = _doubt(scene, land=False)

    scene.world.arrive(entry.model_copy(update={"body": {"raised_by": str(scene.expert)}}))

    assert not _entries(scene)


def test_the_entry_survives_the_rule_judging_the_field_again(scene: ReviewScene) -> None:
    """The consensus rule rewrites only its own reasons, so the doubt stays (A5, D-1014)."""
    _doubt(scene)

    scene.world.service.record_answer(scene.expert, scene.field, scene.value_answer())
    scene.world.arrive(*scene.world.outbox.appended[-1])

    assert len(_entries(scene)) == 1


def test_a_field_the_file_lacks_is_refused_before_anything_is_written(scene: ReviewScene) -> None:
    """P2 broken names the identifier and writes nothing."""
    before = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.doubt_field(
            scene.expert,
            FieldOfASequenceId(fresh_id()),
            Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=_WORDS),
        )

    assert len(scene.world.outbox.appended) == before
