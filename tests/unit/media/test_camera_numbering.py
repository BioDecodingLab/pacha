"""The camera's numbering of a card whose counter wraps after 9999 in one folder (MI16, D-1094).

A camera that names each file MMDDNNNN starts its four-digit counter again after 9999. Two names
of one folder that share a counter show the wrap, and that folder then orders its files by their
camera times, while every other folder keeps the order of natural_key. The arrival photo rule
offers no photo that rests on a wrapped folder, so the coordinator picks it (UC-14 E4). The time
plan ends the first photos before such a folder, and a pair of two errors that reaches it leaves
unrecoverable every file there that no pair of one error confirms.
"""

import datetime as dt

from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CardFile
from pacha.media.rules import (
    ClockReading,
    ReadingKind,
    TimeCorrection,
    find_arrival_photo,
    in_camera_numbering,
    plan_times,
)
from pacha.shared_kernel.numbering import (
    camera_numbering,
    natural_key,
    wrapped_folders,
)
from tests.support.media_world import invented_file, local

FOLDER = "DCIM/100MEDIA"
NEXT_FOLDER = "DCIM/101MEDIA"
TOLERANCE = dt.timedelta(minutes=30)
FIRST = local(2025, 10, 1, 8, 0)
"""The camera time of the card's first photo, on an invented deployment."""


def _wrapped_card() -> dict[str, dt.datetime | None]:
    """Give a folder whose counter runs from 0001 to 9999 and then from 0001 to 0002.

    The camera took one photo a minute, so the 9,999 photos dated 1 October end on 8 October,
    and the two photos after the wrap, dated 3 November, are the team's arrival photo and its
    control photo.

    Returns:
        The camera time of each file, by its path, in the order the camera took them.
    """
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/1001{counter:04d}.JPG": FIRST + dt.timedelta(minutes=counter)
        for counter in range(1, 10_000)
    }
    times[f"{FOLDER}/11030001.JPG"] = local(2025, 11, 3, 15, 0)
    times[f"{FOLDER}/11030002.JPG"] = local(2025, 11, 3, 15, 2)
    return times


def _files(times: dict[str, dt.datetime | None]) -> list[CardFile]:
    """Make the card's files from their camera times, the last one first."""
    return [invented_file(path, time) for path, time in reversed(times.items())]


def test_a_counter_that_runs_over_9999_orders_its_folder_by_camera_time() -> None:
    # Arrange
    times = _wrapped_card()

    # Act
    ordered = camera_numbering(times)

    # Assert: MI16 alone would put 11030001 second, beside 10010001, its twin counter.
    assert wrapped_folders(times) == frozenset({FOLDER})
    assert ordered == list(times)
    assert ordered[-4:] == [
        f"{FOLDER}/10019998.JPG",
        f"{FOLDER}/10019999.JPG",
        f"{FOLDER}/11030001.JPG",
        f"{FOLDER}/11030002.JPG",
    ]


def test_a_wrapped_folder_proposes_no_arrival_photo_of_its_own() -> None:
    # Arrange
    files = _files(_wrapped_card())

    # Act
    by_phone = find_arrival_photo(
        files, control_photo=None, controls_from_phone=True, tolerance=TOLERANCE
    )
    by_control = find_arrival_photo(
        files,
        control_photo=f"{FOLDER}/11030002.JPG",
        controls_from_phone=False,
        tolerance=TOLERANCE,
    )

    # Assert: the coordinator picks the photo on the card (UC-14 E4, D-1094).
    assert by_phone is None
    assert by_control is None


def test_one_repeated_counter_shows_that_the_counter_wrapped() -> None:
    # Arrange: counter 0001 of 3 November follows 0002 of 2 November.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 9, 0),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 10, 0),
    }

    # Act
    ordered = camera_numbering(times)

    # Assert: MI16 alone would put 11030001 second, before 11020002.
    assert wrapped_folders(times) == frozenset({FOLDER})
    assert ordered == list(times)


def test_a_folder_of_9999_names_without_a_repeat_keeps_the_numbering() -> None:
    # Arrange: the clock stopped at 1 January after counter 5000, so the camera's times run
    # back there while the counter runs on (UC-14 E4).
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/1001{counter:04d}.JPG": FIRST + dt.timedelta(minutes=counter)
        for counter in range(1, 5001)
    }
    times.update(
        (f"{FOLDER}/0101{counter:04d}.JPG", local(2025, 1, 1) + dt.timedelta(minutes=counter))
        for counter in range(5001, 10_000)
    )

    # Act
    ordered = camera_numbering(times)
    arrival = find_arrival_photo(
        _files(times), control_photo=None, controls_from_phone=True, tolerance=TOLERANCE
    )

    # Assert
    assert wrapped_folders(times) == frozenset()
    assert ordered == list(times)
    assert arrival is not None
    assert arrival.file == f"{FOLDER}/01019999.JPG"


def test_a_wrapped_folder_leaves_the_numbering_of_the_next_folder() -> None:
    # Arrange: the next folder's clock stopped at 1 January, so its counter, not its time,
    # gives its order.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 9, 0),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 10, 0),
        f"{NEXT_FOLDER}/11030003.JPG": local(2025, 11, 3, 11, 0),
        f"{NEXT_FOLDER}/01010004.JPG": local(2025, 1, 1, 0, 0),
    }

    # Act
    ordered = camera_numbering(times)

    # Assert
    assert wrapped_folders(times) == frozenset({FOLDER})
    assert ordered == list(times)


def test_a_counter_shared_by_two_folders_shows_no_wrap() -> None:
    # Arrange: each folder starts its own counter. A folder's eight digits and a name without
    # eight digits carry no counter, so 0001 appears once in each folder.
    paths = [
        f"{FOLDER}/11020001.JPG",
        f"{FOLDER}/IMG_0001.JPG",
        f"{NEXT_FOLDER}/11030001.JPG",
        "DCIM/11030001/IMG_0005.JPG",
        "DCIM/11030001/11020001.JPG",
    ]

    # Act
    wrapped = wrapped_folders(paths)

    # Assert
    assert wrapped == frozenset()


def test_a_file_without_a_time_keeps_its_place_in_a_wrapped_folder() -> None:
    # Arrange: counter 0002 holds no readable time and lies between the two counters 0001.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 10, 0),
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11020002.JPG": None,
        f"{FOLDER}/11020003.JPG": local(2025, 11, 2, 9, 0),
    }

    # Act
    ordered = camera_numbering(times)

    # Assert: MI16 reads 11020001, 11030001, 11020002, 11020003, and the three timed files
    # fill the places of the timed files in the order of their times.
    assert ordered == [
        f"{FOLDER}/11020001.JPG",
        f"{FOLDER}/11020003.JPG",
        f"{FOLDER}/11020002.JPG",
        f"{FOLDER}/11030001.JPG",
    ]


def test_files_of_one_camera_time_in_a_wrapped_folder_keep_the_order_of_their_names() -> None:
    # Arrange: a burst of three photos in one second, after the counter wrapped.
    burst = local(2025, 11, 3, 10, 0)
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11030004.JPG": burst,
        f"{FOLDER}/11030001.JPG": burst,
        f"{FOLDER}/11030003.JPG": burst,
    }

    # Act
    ordered = camera_numbering(times)

    # Assert
    assert ordered == [
        f"{FOLDER}/11020001.JPG",
        f"{FOLDER}/11030001.JPG",
        f"{FOLDER}/11030003.JPG",
        f"{FOLDER}/11030004.JPG",
    ]


def test_an_arrival_photo_in_an_unwrapped_folder_stays_when_another_folder_wrapped() -> None:
    # Arrange: the next folder holds an animal at 14:20, the team at 14:58 and the control
    # photo at 15:01, so the walk back from the control photo stops inside that folder.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 10, 0),
        f"{NEXT_FOLDER}/11030002.JPG": local(2025, 11, 3, 14, 20),
        f"{NEXT_FOLDER}/11030003.JPG": local(2025, 11, 3, 14, 58),
        f"{NEXT_FOLDER}/11030004.JPG": local(2025, 11, 3, 15, 1),
    }

    # Act
    arrival = find_arrival_photo(
        _files(times),
        control_photo=f"{NEXT_FOLDER}/11030004.JPG",
        controls_from_phone=False,
        tolerance=TOLERANCE,
    )

    # Assert
    assert arrival is not None
    assert arrival.file == f"{NEXT_FOLDER}/11030003.JPG"


def test_a_walk_back_that_reaches_a_wrapped_folder_proposes_no_arrival_photo() -> None:
    # Arrange: the next folder starts with the team at 14:58, so the walk back from the control
    # photo reads the wrapped folder's last file to find where the team's photos begin.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 10, 0),
        f"{NEXT_FOLDER}/11030003.JPG": local(2025, 11, 3, 14, 58),
        f"{NEXT_FOLDER}/11030004.JPG": local(2025, 11, 3, 15, 1),
    }

    # Act
    arrival = find_arrival_photo(
        _files(times),
        control_photo=f"{NEXT_FOLDER}/11030004.JPG",
        controls_from_phone=False,
        tolerance=TOLERANCE,
    )

    # Assert
    assert arrival is None


def test_the_card_files_follow_the_numbering_of_their_paths_and_times() -> None:
    # Arrange
    times = _wrapped_card()

    # Act
    ordered = in_camera_numbering(_files(times))

    # Assert
    assert [file.file for file in ordered] == list(times)


_DATED_FILES = st.lists(
    st.tuples(
        st.integers(min_value=1, max_value=12),
        st.integers(min_value=1, max_value=28),
        st.integers(min_value=0, max_value=9999),
        st.one_of(st.none(), st.integers(min_value=0, max_value=10**6)),
    ),
    unique_by=lambda dated: dated[2],
    min_size=2,
)
"""Dated names of one folder with no repeated counter, each with any time or none."""


@given(_DATED_FILES)
def test_a_folder_without_a_repeated_counter_keeps_the_order_of_mi16(
    files: list[tuple[int, int, int, int | None]],
) -> None:
    times = {
        f"{FOLDER}/{month:02d}{day:02d}{counter:04d}.JPG": (
            None if minutes is None else FIRST + dt.timedelta(minutes=minutes)
        )
        for month, day, counter, minutes in files
    }

    ordered = camera_numbering(times)

    assert ordered == sorted(times, key=natural_key)


@given(_DATED_FILES, st.integers(min_value=0, max_value=10**6))
def test_a_folder_with_a_repeated_counter_orders_its_timed_files_by_time(
    files: list[tuple[int, int, int, int | None]], minutes: int
) -> None:
    month, day, counter, _ = files[0]
    twin = f"{FOLDER}/{month % 12 + 1:02d}{day:02d}{counter:04d}.JPG"
    times = {
        f"{FOLDER}/{month:02d}{day:02d}{counter:04d}.JPG": (
            None if moment is None else FIRST + dt.timedelta(minutes=moment)
        )
        for month, day, counter, moment in files
    } | {twin: FIRST + dt.timedelta(minutes=minutes)}

    ordered = camera_numbering(times)

    timed = [time for path in ordered if (time := times[path]) is not None]
    numbered = sorted(times, key=natural_key)
    assert timed == sorted(timed)
    assert sorted(ordered) == sorted(times)
    assert all(ordered.index(path) == numbered.index(path) for path in times if times[path] is None)


def test_a_control_photo_without_a_time_after_a_wrapped_folder_proposes_no_arrival_photo() -> None:
    # Arrange: the next folder holds only the control photo, which carries no readable time,
    # so the rule takes the file before it, the wrapped folder's last file.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 14, 58),
        f"{NEXT_FOLDER}/11030002.JPG": None,
    }

    # Act
    arrival = find_arrival_photo(
        _files(times),
        control_photo=f"{NEXT_FOLDER}/11030002.JPG",
        controls_from_phone=False,
        tolerance=TOLERANCE,
    )

    # Assert
    assert arrival is None


def test_a_walk_back_through_every_file_that_reads_a_wrapped_folder_proposes_none() -> None:
    # Arrange: every file lies within the tolerance of the control photo, so the walk back reads
    # the whole card, the wrapped folder included, and finds no file outside the tolerance.
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 3, 14, 40),
        f"{FOLDER}/11030001.JPG": local(2025, 11, 3, 14, 45),
        f"{NEXT_FOLDER}/11030003.JPG": local(2025, 11, 3, 14, 58),
        f"{NEXT_FOLDER}/11030004.JPG": local(2025, 11, 3, 15, 1),
    }

    # Act
    arrival = find_arrival_photo(
        _files(times),
        control_photo=f"{NEXT_FOLDER}/11030004.JPG",
        controls_from_phone=False,
        tolerance=TOLERANCE,
    )

    # Assert
    assert arrival is None


def test_the_first_photos_end_before_a_wrapped_folder() -> None:
    # Arrange: the next folder repeats counter 0003, so its camera times, which never fall
    # back, cannot show that its clock was right (MI9, MI16).
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 8, 0),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 9, 0),
        f"{NEXT_FOLDER}/11030003.JPG": local(2025, 11, 3, 8, 0),
        f"{NEXT_FOLDER}/11030004.JPG": local(2025, 11, 3, 9, 0),
        f"{NEXT_FOLDER}/11040003.JPG": local(2025, 11, 4, 8, 0),
    }

    # Act
    plan = plan_times(times, [])

    # Assert
    assert plan.first_photos == frozenset({f"{FOLDER}/11020001.JPG", f"{FOLDER}/11020002.JPG"})


INSTALLATION = f"{FOLDER}/03040001.JPG"
REVISION = f"{FOLDER}/07150005.JPG"
RETRIEVAL_PHOTO = f"{FOLDER}/10290002.JPG"
STOPPED = (f"{FOLDER}/01010003.JPG", f"{FOLDER}/01010004.JPG")
"""The two photos that the stopped clock dated 1 January 2019."""
STOPPED_AT = local(2019, 1, 1, 0, 0)
REVISED_AT = local(2025, 7, 15, 10, 0)
"""The real time at which the team arrived at the revision, when the clock read 2019."""


def _stopped_clock_card() -> dict[str, dt.datetime | None]:
    """Give UC-14 E4 in small, in one folder whose counter wrapped after the revision.

    The clock read right at installation, stopped at 1 January 2019 in May, and was set again
    at the revision of 15 July. Counters 0001 and 0002 then repeat, so the folder goes by the
    camera's times, and the two photos of 2019 sort before the installation photo.

    Returns:
        The camera time of each file, by its path, in the order the camera took them.
    """
    return {
        INSTALLATION: local(2025, 3, 4, 9, 15),
        f"{FOLDER}/05010002.JPG": local(2025, 5, 1, 8, 0),
        STOPPED[0]: STOPPED_AT,
        STOPPED[1]: STOPPED_AT,
        REVISION: local(2025, 7, 15, 10, 2),
        f"{FOLDER}/07200001.JPG": local(2025, 7, 20, 8, 0),
        RETRIEVAL_PHOTO: local(2025, 10, 29, 11, 2),
    }


def _control(path: str, times: dict[str, dt.datetime | None]) -> ClockReading:
    """Make a control photo that shows no error, as each control photo of E4 does."""
    time = times[path]
    assert time is not None
    return ClockReading(time, dt.timedelta(0), ReadingKind.CONTROL, path)


def test_a_stopped_clock_in_a_wrapped_folder_leaves_its_photos_unrecoverable() -> None:
    # Arrange: the revision's own answer says the clock read 1 January 2019 on arrival.
    times = _stopped_clock_card()
    arrival = ClockReading(STOPPED_AT, STOPPED_AT - REVISED_AT, ReadingKind.ARRIVAL)
    readings = [
        _control(INSTALLATION, times),
        arrival,
        _control(REVISION, times),
        _control(RETRIEVAL_PHOTO, times),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: no first photo, and the photos that the failed span may hold keep the camera's
    # time, marked unrecoverable (UC-14 E4, E2.1); the pair of one error still confirms its span.
    assert plan.first_photos == frozenset()
    for path in (*STOPPED, f"{FOLDER}/05010002.JPG"):
        assert plan.correction_of(path) == TimeCorrection(unrecoverable=True)
    after = plan.correction_of(f"{FOLDER}/07200001.JPG")
    assert after.confirmed
    assert not after.unrecoverable
    for path in (INSTALLATION, REVISION, RETRIEVAL_PHOTO):
        assert plan.correction_of(path) == TimeCorrection(confirmed=True)


def test_an_arrival_photo_that_the_stopped_clock_dated_still_marks_the_folder() -> None:
    # Arrange: she picked the last photo of 2019 as the arrival photo (UC-14 E4.1, E19.3). It
    # sorts before the installation photo, so the pair's second reading comes first.
    times = _stopped_clock_card()
    arrival = ClockReading(STOPPED_AT, STOPPED_AT - REVISED_AT, ReadingKind.ARRIVAL, STOPPED[1])
    readings = [
        _control(INSTALLATION, times),
        arrival,
        _control(REVISION, times),
        _control(RETRIEVAL_PHOTO, times),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert
    for path in (STOPPED[0], f"{FOLDER}/05010002.JPG"):
        assert plan.correction_of(path) == TimeCorrection(unrecoverable=True)
    assert plan.correction_of(STOPPED[1]) == TimeCorrection(
        shift=REVISED_AT - STOPPED_AT, confirmed=True
    )


def test_a_clock_that_failed_in_a_numbered_folder_keeps_its_jump_beside_a_wrapped_one() -> None:
    # Arrange: the first folder's counter runs on, and its clock stopped after 12:00; the next
    # folder wrapped, and no pair reaches it.
    stopped = local(2019, 1, 1, 0, 0)
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 9, 15),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 12, 0),
        f"{FOLDER}/01010003.JPG": stopped,
        f"{FOLDER}/01010004.JPG": stopped,
        f"{NEXT_FOLDER}/11040005.JPG": local(2025, 11, 4, 8, 0),
        f"{NEXT_FOLDER}/11050005.JPG": local(2025, 11, 5, 8, 0),
    }
    readings = [
        _control(f"{FOLDER}/11020001.JPG", times),
        ClockReading(
            stopped,
            stopped - local(2025, 11, 3, 10, 0),
            ReadingKind.ARRIVAL,
            f"{FOLDER}/01010004.JPG",
        ),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: the step back to 2019 is the jump (MI14), and the wrapped folder takes nothing.
    assert plan.correction_of(f"{FOLDER}/11020002.JPG") == TimeCorrection(confirmed=True)
    assert plan.correction_of(f"{FOLDER}/01010003.JPG") == TimeCorrection(unrecoverable=True)
    assert plan.correction_of(f"{NEXT_FOLDER}/11040005.JPG") == TimeCorrection()
    assert plan.correction_of(f"{NEXT_FOLDER}/11050005.JPG") == TimeCorrection()


def test_a_file_without_a_time_shows_the_time_plan_that_the_counter_wrapped() -> None:
    # Arrange: only 10010001, which has no readable time, repeats counter 0001 of the team's
    # 11030001, so the timed names alone would show no wrap.
    times: dict[str, dt.datetime | None] = {f"{FOLDER}/10010001.JPG": None}
    times.update(
        (f"{FOLDER}/1001{counter:04d}.JPG", FIRST + dt.timedelta(minutes=counter))
        for counter in range(2, 6)
    )
    times[f"{FOLDER}/11030001.JPG"] = local(2025, 11, 3, 15, 0)
    readings = [
        _control(f"{FOLDER}/10010002.JPG", times),
        _control(f"{FOLDER}/11030001.JPG", times),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: the timed files go by camera time, so the pair confirms the three between its
    # readings; MI16 would put 11030001 first and leave it the only first photo.
    for counter in (3, 4, 5):
        assert plan.correction_of(f"{FOLDER}/1001{counter:04d}.JPG") == TimeCorrection(
            confirmed=True
        )
    assert plan.correction_of(f"{FOLDER}/10010001.JPG") == TimeCorrection()
    assert plan.first_photos == frozenset()


def test_a_wrapped_folder_that_only_pairs_of_one_error_reach_keeps_its_other_files() -> None:
    # Arrange: the clock ran an hour ahead all along, so no pair shows a failure; counter 0001
    # repeats on 4 November.
    hour = dt.timedelta(hours=1)
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 9, 0),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 10, 0),
        f"{FOLDER}/11030003.JPG": local(2025, 11, 3, 9, 0),
        f"{FOLDER}/11040001.JPG": local(2025, 11, 4, 8, 0),
    }
    readings = [
        ClockReading(local(2025, 11, 2, 9, 0), hour, ReadingKind.CONTROL, f"{FOLDER}/11020001.JPG"),
        ClockReading(local(2025, 11, 3, 9, 0), hour, ReadingKind.CONTROL, f"{FOLDER}/11030003.JPG"),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: the pair moves the file between its readings, and the file after it stays as the
    # camera wrote it.
    assert plan.correction_of(f"{FOLDER}/11020002.JPG") == TimeCorrection(
        shift=-hour, confirmed=True
    )
    assert plan.correction_of(f"{FOLDER}/11040001.JPG") == TimeCorrection()


def test_a_reading_in_a_wrapped_folder_marks_it_while_a_numbered_span_keeps_its_jump() -> None:
    # Arrange: she picked the next folder's 2019 photo as the arrival photo. The files between
    # the pair's readings lie in the numbered folder, so the step back to 2019 is the jump.
    stopped = local(2019, 1, 1, 0, 0)
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/11020001.JPG": local(2025, 11, 2, 9, 15),
        f"{FOLDER}/11020002.JPG": local(2025, 11, 2, 12, 0),
        f"{NEXT_FOLDER}/01010003.JPG": stopped,
        f"{NEXT_FOLDER}/11030004.JPG": local(2025, 11, 3, 10, 2),
        f"{NEXT_FOLDER}/11040003.JPG": local(2025, 11, 4, 8, 0),
    }
    arrival = ClockReading(
        stopped,
        stopped - local(2025, 11, 3, 10, 0),
        ReadingKind.ARRIVAL,
        f"{NEXT_FOLDER}/01010003.JPG",
    )
    readings = [
        _control(f"{FOLDER}/11020001.JPG", times),
        arrival,
        _control(f"{NEXT_FOLDER}/11030004.JPG", times),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: the clock failed into the wrapped folder, so its file that no reading names is
    # unrecoverable.
    assert plan.correction_of(f"{FOLDER}/11020002.JPG") == TimeCorrection(confirmed=True)
    assert plan.correction_of(f"{NEXT_FOLDER}/11040003.JPG") == TimeCorrection(unrecoverable=True)


def test_a_failed_wrapped_folder_leaves_the_jump_of_a_later_numbered_folder() -> None:
    # Arrange: the first folder wrapped and its clock stopped before the revision; the next
    # folder's counter runs on, and its clock stopped again before the retrieval.
    stopped = local(2019, 1, 1, 0, 0)
    times: dict[str, dt.datetime | None] = {
        f"{FOLDER}/03040001.JPG": local(2025, 3, 4, 9, 15),
        f"{FOLDER}/05010002.JPG": local(2025, 5, 1, 8, 0),
        f"{FOLDER}/05020001.JPG": local(2025, 5, 2, 8, 0),
        f"{FOLDER}/01010003.JPG": stopped,
        f"{NEXT_FOLDER}/07150004.JPG": local(2025, 7, 15, 10, 2),
        f"{NEXT_FOLDER}/08010005.JPG": local(2025, 8, 1, 8, 0),
        f"{NEXT_FOLDER}/01010006.JPG": stopped,
        f"{NEXT_FOLDER}/01010007.JPG": stopped,
    }
    readings = [
        _control(f"{FOLDER}/03040001.JPG", times),
        ClockReading(stopped, stopped - REVISED_AT, ReadingKind.ARRIVAL),
        _control(f"{NEXT_FOLDER}/07150004.JPG", times),
        ClockReading(
            stopped,
            stopped - local(2025, 10, 29, 10, 0),
            ReadingKind.ARRIVAL,
            f"{NEXT_FOLDER}/01010007.JPG",
        ),
    ]

    # Act
    plan = plan_times(times, readings)

    # Assert: the wrapped folder's photos are unrecoverable, and the numbered folder keeps the
    # earlier error up to its step back to 2019 (MI14).
    for name in ("05010002", "05020001", "01010003"):
        assert plan.correction_of(f"{FOLDER}/{name}.JPG") == TimeCorrection(unrecoverable=True)
    assert plan.correction_of(f"{NEXT_FOLDER}/08010005.JPG") == TimeCorrection(confirmed=True)
    assert plan.correction_of(f"{NEXT_FOLDER}/01010006.JPG") == TimeCorrection(unrecoverable=True)
    assert plan.first_photos == frozenset()
