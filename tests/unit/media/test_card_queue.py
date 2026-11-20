"""The rule of the card's last file, the whole-card grouping and the sequences' identifiers.

Two computers may import one card at once (UC-14 E16.1). The import that records a file after
which every new file has a medium recorded the card's last file and groups the card, and the
grouping gives the same sequences on every computer.
"""

import datetime as dt
import random
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_import import CardQueue
from pacha.media.domain import Sequence
from pacha.media.rules import Firing, group_firings
from pacha.shared_kernel.identifiers import CardId, SequenceId
from pacha.shared_kernel.values import Fingerprint
from tests.support.media_world import invented_file, local

_CARD = CardId(uuid.UUID(int=7))
_FILES = [invented_file(f"DCIM/IMG_{n}.JPG", local(2025, 11, 2), seed=n) for n in range(1, 5)]
_AT = dt.datetime(2025, 11, 2, 15, 0, tzinfo=dt.UTC)
_HALF_MINUTE = dt.timedelta(seconds=30)


class _Media:
    """The fingerprints that Media's file holds, which a test fills as records arrive."""

    def __init__(self) -> None:
        self.held: set[str] = set()

    def recorded(self, fingerprints: list[str]) -> set[str]:
        return self.held & set(fingerprints)

    def hold(self, *numbers: int) -> None:
        self.held.update(str(_FILES[n - 1].fingerprint) for n in numbers)


def test_the_queue_gives_the_files_in_order_and_skips_one_that_the_other_computer_recorded() -> (
    None
):
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    media.hold(2)

    assert queue.next_file(media.recorded) == _FILES[0]
    assert queue.next_file(media.recorded) == _FILES[2]


def test_the_file_recorded_here_last_leaves_the_queue_empty() -> None:
    # Arrange: the other computer recorded files 1 to 3, and this one copies file 4.
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    media.hold(1, 2, 3)
    last = queue.next_file(media.recorded)
    # Act: this computer records file 4.
    media.hold(4)
    # Assert: every new file now has a medium, so file 4 was the card's last file.
    assert (last, queue.next_file(media.recorded)) == (_FILES[3], None)


def test_a_last_file_that_the_other_computer_recorded_ends_the_queue_before_this_one_records() -> (
    None
):
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    media.hold(1, 2, 3, 4)

    assert queue.next_file(media.recorded) is None


def test_both_computers_that_record_the_last_two_files_at_once_each_find_the_queue_empty() -> None:
    # Arrange: each computer copies one of the two files that remain, before the other's record
    # arrives; both records then arrive on both computers.
    media = _Media()
    media.hold(1, 2)
    here, there = CardQueue(_FILES, _FILES), CardQueue(_FILES, _FILES)
    assert (here.next_file(media.recorded), there.next_file(media.recorded)) == (_FILES[2],) * 2
    # Act: both record a file, and each record arrives on the other computer.
    media.hold(3, 4)
    # Assert: each import finds every file with a medium right after its record, so both group.
    assert (here.next_file(media.recorded), there.next_file(media.recorded)) == (None, None)


def test_the_queue_is_complete_only_once_every_new_file_has_a_medium() -> None:
    # Arrange: this computer copies file 4 after files 1 to 3 got their media.
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    media.hold(1, 2, 3)
    last = queue.next_file(media.recorded)
    before = queue.complete(media.recorded)
    # Act: the failed copy of file 4 still records its medium, unverified (UC-14 E3.1).
    media.hold(4)
    # Assert: the card is complete, and the check gave no file.
    assert (last, before, queue.complete(media.recorded), queue.given) == (
        _FILES[3],
        False,
        True,
        1,
    )


def test_a_file_whose_medium_a_discarded_card_took_away_returns_before_the_import_ends() -> None:
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    media.hold(1, 2)
    assert queue.next_file(media.recorded) == _FILES[2]
    media.hold(3, 4)
    # The other computer's discarded card withdraws its records of files 1 and 2.
    media.held -= {str(_FILES[0].fingerprint), str(_FILES[1].fingerprint)}

    assert queue.next_file(media.recorded) == _FILES[0]
    assert queue.next_file(media.recorded) == _FILES[1]


def test_a_file_recorded_before_the_read_returns_after_a_discard_as_one_more_file() -> None:
    # Arrange: the other computer recorded files 1 and 2 before this import read the card, so
    # the read gave files 3 and 4; this computer records them.
    media = _Media()
    media.hold(1, 2)
    queue = CardQueue(_FILES[2:], _FILES)
    for number in (3, 4):
        assert queue.next_file(media.recorded) == _FILES[number - 1]
        media.hold(number)
    # Act: the other computer's discarded card withdraws its records of files 1 and 2.
    media.held -= {str(_FILES[0].fingerprint), str(_FILES[1].fingerprint)}
    # Assert: both files come back, and the queue counts four files given, two more than the read.
    assert (queue.next_file(media.recorded), queue.next_file(media.recorded)) == tuple(_FILES[:2])
    assert queue.given == 4


def test_a_file_that_returns_after_a_discard_counts_once_among_the_files_given() -> None:
    # Arrange: this computer copies file 1 while the other computer records it, then files 2 to
    # 4; the other computer's discarded card then takes file 1's medium away.
    media, queue = _Media(), CardQueue(_FILES, _FILES)
    assert queue.given == 0
    assert queue.next_file(media.recorded) == _FILES[0]
    media.hold(1)
    for number in (2, 3, 4):
        assert queue.next_file(media.recorded) == _FILES[number - 1]
        media.hold(number)
    media.held.discard(str(_FILES[0].fingerprint))
    # Act: file 1 comes back, and this computer copies it again.
    again = queue.next_file(media.recorded)
    media.hold(1)
    # Assert: four files given, never more than the four new files of the read.
    assert (again, queue.given, queue.next_file(media.recorded), queue.given) == (
        _FILES[0],
        4,
        None,
        4,
    )


def _firing(seconds: int, length: int = 0) -> Firing:
    start = _AT + dt.timedelta(seconds=seconds)
    return Firing(start, start + dt.timedelta(seconds=length))


def test_a_gap_below_the_interval_joins_and_a_gap_equal_to_it_opens_a_sequence() -> None:
    firings = [("a", _firing(0), False), ("b", _firing(29), False), ("c", _firing(59), False)]

    assert list(group_firings(_CARD, firings, _HALF_MINUTE).values()) == [["a", "b"], ["c"]]


def test_the_gap_counts_from_the_end_of_a_clip() -> None:
    firings = [("clip", _firing(0, length=20), False), ("photo", _firing(45), False)]

    assert list(group_firings(_CARD, firings, _HALF_MINUTE).values()) == [["clip", "photo"]]


def test_a_medium_alone_opens_a_sequence_that_no_other_medium_joins() -> None:
    firings = [("a", _firing(0), False), ("b", _firing(5), True), ("c", _firing(10), False)]

    assert list(group_firings(_CARD, firings, _HALF_MINUTE).values()) == [["a", "c"], ["b"]]


def test_a_time_lapse_card_makes_each_medium_a_sequence() -> None:
    firings = [("a", _firing(0), False), ("b", _firing(1), False)]

    assert list(group_firings(_CARD, firings, None).values()) == [["a"], ["b"]]


def test_a_medium_in_hand_as_far_from_two_held_sequences_joins_the_earlier_one() -> None:
    # Arrange: the card's sequences hold photos at 0 and 10 s and at 50 and 60 s, so a photo at
    # 30 s lies 20 s from each. The earlier sequence takes the larger identifier, so only the
    # start breaks the tie (UC-14 V1.3).
    earlier, later = SequenceId(uuid.UUID(int=2)), SequenceId(uuid.UUID(int=1))
    grouped = [
        (earlier, _firing(0), False),
        (earlier, _firing(10), False),
        (later, _firing(50), False),
        (later, _firing(60), False),
    ]
    # Act
    placed = group_firings(_CARD, [("c", _firing(30), False)], _HALF_MINUTE, grouped)
    # Assert: the photo joins the earlier sequence, and no sequence opens.
    assert placed == {earlier: ["c"]}


def test_a_held_medium_alone_lets_no_medium_in_hand_join_its_sequence() -> None:
    alone = SequenceId(uuid.UUID(int=3))

    placed = group_firings(
        _CARD, [("b", _firing(5), False)], _HALF_MINUTE, [(alone, _firing(0), True)]
    )

    assert placed == {Sequence.id_of(_CARD, Fingerprint("b")): ["b"]}


@given(
    starts=st.lists(st.integers(min_value=0, max_value=600), min_size=1, max_size=12),
    seed=st.randoms(use_true_random=False),
)
def test_any_order_of_the_media_gives_the_same_grouping(
    starts: list[int], seed: random.Random
) -> None:
    firings = [(f"print-{n:02d}", _firing(start), False) for n, start in enumerate(starts)]
    shuffled = list(firings)
    seed.shuffle(shuffled)

    groups = group_firings(_CARD, shuffled, _HALF_MINUTE)

    assert groups == group_firings(_CARD, firings, _HALF_MINUTE)
    assert sorted(p for group in groups.values() for p in group) == sorted(p for p, _, _ in firings)


def test_a_sequence_takes_one_identifier_on_every_computer_from_its_card_and_first_medium() -> None:
    first = Fingerprint("a" * 64)

    opened = Sequence.opened_by(_CARD, first, _AT)

    assert opened.id == Sequence.id_of(_CARD, first)
    assert opened.id != Sequence.id_of(CardId(uuid.UUID(int=8)), first)
    assert opened.id != Sequence.id_of(_CARD, Fingerprint("b" * 64))
