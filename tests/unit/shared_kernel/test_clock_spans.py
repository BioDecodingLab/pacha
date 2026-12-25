"""Where a stretch of unrecoverable time opens and closes on a deployment's cards (D-981).

The files are invented. Their numbers give the camera's order, while the marked files carry the
times of a clock that fell back to 2019 (UC-14 E4).
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.clock_spans import (
    CardFileTime,
    CardStay,
    Stretch,
    unrecoverable_stretches,
)
from pacha.shared_kernel.values import Interval

PLACED: Final = dt.datetime(2029, 3, 1, 15, 0, tzinfo=dt.UTC)
FIRST_VISIT: Final = dt.datetime(2029, 4, 1, 15, 0, tzinfo=dt.UTC)
SECOND_VISIT: Final = dt.datetime(2029, 5, 1, 15, 0, tzinfo=dt.UTC)
FALLEN: Final = dt.datetime(2019, 1, 1, 0, 0, tzinfo=dt.UTC)


def _from(start: dt.datetime, end: dt.datetime) -> Stretch:
    return Stretch(start=start, end=end)


def _march(day: int) -> dt.datetime:
    return dt.datetime(2029, 3, day, 12, 0, tzinfo=dt.UTC)


def _good(number: int, time: dt.datetime) -> CardFileTime:
    return CardFileTime(
        path=f"ST07_R1/IMG_{number}.JPG",
        camera_time=time,
        time=time,
        confirmed=True,
        unrecoverable=False,
    )


def _marked(number: int) -> CardFileTime:
    return CardFileTime(
        path=f"ST07_R1/IMG_{number}.JPG",
        camera_time=FALLEN,
        time=FALLEN,
        confirmed=False,
        unrecoverable=True,
    )


def _card(*files: CardFileTime, until: dt.datetime | None = FIRST_VISIT) -> CardStay:
    return CardStay(period=Interval(PLACED, until), files=files)


def test_a_last_stretch_runs_from_the_last_confirmed_time_to_the_visit() -> None:
    # The camera's numbers put IMG_10 after IMG_9, while the marked times would put it first.
    card = _card(_marked(10), _good(9, _march(20)), _good(1, _march(2)), _marked(11))

    assert unrecoverable_stretches([card]) == [_from(_march(20), FIRST_VISIT)]


def test_a_stretch_closes_at_the_next_confirmed_time_of_the_numbering() -> None:
    # The team reset the clock at a visit and took its control photo, IMG_3 (D-1036).
    card = _card(_good(1, _march(2)), _marked(2), _good(3, _march(12)), _good(4, _march(20)))

    assert unrecoverable_stretches([card]) == [_from(_march(2), _march(12))]


def test_a_file_that_is_neither_confirmed_nor_marked_bounds_nothing() -> None:
    unconfirmed = CardFileTime(
        path="ST07_R1/IMG_3.JPG",
        camera_time=_march(12),
        time=_march(12),
        confirmed=False,
        unrecoverable=False,
    )
    card = _card(_good(1, _march(2)), _marked(2), unconfirmed)

    assert unrecoverable_stretches([card]) == [_from(_march(2), FIRST_VISIT)]


def test_a_card_that_opens_with_marked_files_starts_at_the_card_before_it() -> None:
    before = _card(_good(1, _march(2)), _good(2, _march(30)))
    after = _card(_marked(1), until=SECOND_VISIT)

    # The cards arrive in any order, and the visit that took each out orders them.
    found = unrecoverable_stretches([after, before])

    assert found == [_from(_march(30), SECOND_VISIT)]


def test_two_cards_whose_stretches_overlap_give_one_stretch() -> None:
    # No confirmed time follows the failure on the first card, so the stretch of the second
    # card opens where the first one did, and no night may count twice.
    first = _card(_good(1, _march(2)), _marked(2))
    second = _card(_marked(3), until=SECOND_VISIT)

    assert unrecoverable_stretches([first, second]) == [_from(_march(2), SECOND_VISIT)]


def test_a_joined_stretch_keeps_the_earlier_start() -> None:
    # The control photo of the next card bears a time shortly before the visit's typed time.
    control = FIRST_VISIT - dt.timedelta(minutes=5)
    first = _card(_good(1, _march(2)), _marked(2))
    second = _card(_good(3, control), _marked(4), until=SECOND_VISIT)

    assert unrecoverable_stretches([first, second]) == [_from(_march(2), SECOND_VISIT)]


def test_two_failures_with_a_confirmed_time_between_them_stay_two_stretches() -> None:
    card = _card(_good(1, _march(2)), _marked(2), _good(3, _march(12)), _marked(4))

    assert unrecoverable_stretches([card]) == [
        _from(_march(2), _march(12)),
        _from(_march(12), FIRST_VISIT),
    ]


def test_the_first_card_that_opens_with_marked_files_starts_at_the_deployment_s_start() -> None:
    card = _card(_marked(1), _good(2, _march(12)))

    assert unrecoverable_stretches([card]) == [_from(PLACED, _march(12))]


def test_a_card_still_in_its_camera_comes_last_and_closes_no_last_stretch() -> None:
    open_card = _card(_marked(1), _good(2, _march(25)), _marked(3), until=None)
    taken_out = _card(_good(1, _march(2)), _good(2, _march(20)))

    found = unrecoverable_stretches([open_card, taken_out])

    assert found == [_from(_march(20), _march(25))]


def test_a_stretch_that_ends_no_later_than_it_starts_is_none() -> None:
    card = _card(_good(1, _march(12)), _marked(2), _good(3, _march(12)))

    assert not unrecoverable_stretches([card])
