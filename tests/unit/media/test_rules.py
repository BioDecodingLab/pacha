"""The rules of a card's import, with their classes and boundary values (D-260, D-683, D-1094)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CameraTags, CardFile, FileReading, MediaDigests
from pacha.media.rules import (
    ClockReading,
    Firing,
    ReadingKind,
    SequenceSpans,
    TimeCorrection,
    find_arrival_photo,
    first_visit_taking_out,
    plan_times,
)
from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import DeploymentState, MediaKind, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, SequenceId, VisitId
from pacha.shared_kernel.numbering import (
    natural_key,
)
from tests.support.media_world import local

START = dt.datetime(2025, 11, 2, 10, 0, tzinfo=dt.UTC)
INTERVAL = dt.timedelta(seconds=30)


def at(seconds: float, length: float = 0) -> Firing:
    """Make the firing that starts a number of seconds after the start and lasts a length."""
    begin = START + dt.timedelta(seconds=seconds)
    return Firing(begin, begin + dt.timedelta(seconds=length))


def sequence(number: int) -> SequenceId:
    """Make the identifier of an invented sequence."""
    return SequenceId(uuid.UUID(int=number))


def test_a_firing_cannot_end_before_it_starts() -> None:
    with pytest.raises(ValueError, match="cannot end"):
        Firing(START, START - dt.timedelta(seconds=1))


@pytest.mark.parametrize(
    ("other", "gap"),
    [(at(40), 30), (at(10, 5), 0), (at(3, 1), 0), (at(-9, 4), 5)],
    ids=["after", "touching", "inside", "before"],
)
def test_the_distance_counts_from_the_end_of_the_earlier_firing(other: Firing, gap: int) -> None:
    # The firing in hand covers ten seconds, from 0 to 10.
    assert at(0, 10).distance_to(other) == dt.timedelta(seconds=gap)


def test_the_gap_after_a_clip_counts_from_the_clips_end() -> None:
    assert at(0, 20).distance_to(at(45)) == dt.timedelta(seconds=25)


def test_a_file_within_the_interval_of_a_sequence_joins_it() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(0))

    assert spans.within(at(29.999999), INTERVAL) == sequence(1)


def test_a_file_a_whole_interval_after_the_end_opens_a_new_sequence() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(0))

    assert spans.within(at(30), INTERVAL) is None


def test_a_clip_extends_its_sequence_by_its_length() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(0, 60))

    assert spans.within(at(85), INTERVAL) == sequence(1)
    assert spans.within(at(90), INTERVAL) is None


def test_a_time_lapse_photo_joins_nothing() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(0))

    assert spans.within(at(1), None) is None


def test_a_file_joins_the_closest_of_two_sequences_and_never_joins_them() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(0))
    spans.add(sequence(2), at(50))

    assert spans.within(at(35), INTERVAL) == sequence(2)
    assert len(spans) == 2


def test_two_sequences_as_close_give_the_earlier_one() -> None:
    spans = SequenceSpans()
    spans.add(sequence(2), at(0))
    spans.add(sequence(1), at(40))

    assert spans.within(at(20), INTERVAL) == sequence(2)


def test_a_file_before_the_first_sequence_joins_it_within_the_interval() -> None:
    spans = SequenceSpans()
    spans.add(sequence(1), at(100))

    assert spans.within(at(80), INTERVAL) == sequence(1)


@given(
    gaps=st.lists(st.integers(min_value=0, max_value=120), min_size=1, max_size=40),
    interval=st.integers(min_value=1, max_value=90),
)
def test_the_sequences_of_a_card_in_order_are_cut_where_the_gap_reaches_the_interval(
    gaps: list[int], interval: int
) -> None:
    # Arrange: stills in time order, each a number of seconds after the one before.
    spans, moment, count = SequenceSpans(), 0, 0
    span = dt.timedelta(seconds=interval)
    # Act
    for gap in [0, *gaps]:
        moment += gap
        joined = spans.within(at(moment), span)
        if joined is None:
            count += 1
            joined = sequence(count)
        spans.add(joined, at(moment))
    # Assert: a new sequence starts exactly where a gap reaches the interval.
    assert len(spans) == 1 + sum(gap >= interval for gap in gaps)


def test_the_numbers_of_a_camera_order_as_numbers() -> None:
    names = ["IMG_10.JPG", "IMG_9.JPG", "IMG_100.JPG"]

    assert sorted(names, key=natural_key) == ["IMG_9.JPG", "IMG_10.JPG", "IMG_100.JPG"]


def test_a_folder_orders_before_its_files_by_name() -> None:
    names = ["DCIM/101/IMG_1.JPG", "DCIM/100/IMG_9.JPG"]

    assert min(names, key=natural_key) == "DCIM/100/IMG_9.JPG"


def test_a_name_dated_by_the_camera_orders_by_its_counter_across_a_new_year() -> None:
    # The camera names a file by the month and day it wrote, then a counter that runs across the
    # card (MMDDNNNN). The card crosses a new year, so the counter and not the date gives the order.
    names = ["02100005.JPG", "01050004.JPG", "11200001.JPG", "12280003.JPG", "12100002.JPG"]

    assert sorted(names, key=natural_key) == [
        "11200001.JPG",
        "12100002.JPG",
        "12280003.JPG",
        "01050004.JPG",
        "02100005.JPG",
    ]


def test_a_dated_name_after_a_prefix_orders_by_its_counter() -> None:
    # A copy of a card keeps the camera's name behind a prefix, and a clip keeps it behind a
    # station code with its own digits.
    copies = ["Copy of 01050002.JPG", "Copy of 12280001.JPG"]
    clips = ["CAM03R1_01050002.MP4", "CAM03R1_12280001.MP4"]

    assert sorted(copies, key=natural_key) == copies[::-1]
    assert sorted(clips, key=natural_key) == clips[::-1]


@pytest.mark.parametrize(
    ("larger", "smaller"),
    [
        pytest.param("13020001", "13010009", id="month 13"),
        pytest.param("00020001", "00010009", id="month 0"),
        pytest.param("01320001", "01310009", id="day 32"),
        pytest.param("02000001", "01000009", id="day 0"),
    ],
)
def test_a_name_of_eight_digits_that_is_no_date_is_one_number(larger: str, smaller: str) -> None:
    # No month and day reads from the first four digits, so the eight digits are one counter. Read
    # as a date, the larger number would sort first by its counter, so the order tells them apart.
    names = [f"{larger}.JPG", f"{smaller}.JPG"]

    assert sorted(names, key=natural_key) == names[::-1]


def test_a_run_of_more_than_eight_digits_is_one_number() -> None:
    # The form is MMDDNNNN in exactly eight digits. A run of nine digits that starts like a month
    # and a day is one counter: read by its first eight digits, both names would share a key and
    # keep the order they came in, so the larger number goes first to expose that reading.
    names = ["110234568.JPG", "110234567.JPG"]

    assert sorted(names, key=natural_key) == names[::-1]


def test_a_stopped_clock_leaves_the_dated_names_of_a_folder_in_counter_order() -> None:
    # A camera card keeps its files in folders, and the camera's form is read in the file's own
    # name wherever the file lies. Read as plain numbers, the date 0101 of the second file would
    # put it before the first file, which the stopped clock gave a later date.
    names = [
        "DCIM/100MEDIA/05100004.JPG",
        "DCIM/100MEDIA/01010005.JPG",
        "DCIM/100MEDIA/06010006.JPG",
    ]

    assert sorted([names[2], names[0], names[1]], key=natural_key) == names


def test_a_folder_of_eight_digits_is_never_read_as_a_dated_name() -> None:
    folders = ["DCIM/12312025/IMG_1.JPG", "DCIM/01012026/IMG_1.JPG"]

    assert sorted(folders, key=natural_key) == folders[::-1]


def test_a_folder_decides_before_the_dated_name_of_its_files() -> None:
    names = ["101RECNX/01010001.JPG", "100RECNX/12310002.JPG"]

    assert sorted(names, key=natural_key) == names[::-1]


@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=12),
            st.integers(min_value=1, max_value=28),
            st.integers(min_value=0, max_value=9999),
        ),
        unique_by=lambda dated: dated[2],
        min_size=2,
    )
)
def test_dated_names_always_sort_by_their_counter(files: list[tuple[int, int, int]]) -> None:
    names = {f"{month:02d}{day:02d}{counter:04d}.JPG": counter for month, day, counter in files}

    ordered = sorted(names, key=natural_key)

    assert [names[name] for name in ordered] == sorted(names.values())


@given(st.lists(st.integers(min_value=0, max_value=99999), unique=True, min_size=2))
def test_unpadded_numbers_sort_as_the_numbers_do(numbers: list[int]) -> None:
    names = [f"IMG_{number}.JPG" for number in numbers]

    ordered = sorted(names, key=natural_key)

    assert [int(name[4:-4]) for name in ordered] == sorted(numbers)


def card_visit(action: VisitAction, hours: int) -> CardVisit:
    """Make an invented visit a number of hours after the start."""
    return CardVisit(
        visit=VisitId(uuid.uuid4()),
        action=action,
        moment=START + dt.timedelta(hours=hours),
        camera=CameraId(uuid.UUID(int=1)),
        deployment=DeploymentId(uuid.UUID(int=2)),
        deployment_state=DeploymentState.ACTIVE,
        station="CAM03",
    )


def test_the_card_goes_to_the_first_visit_after_its_first_photo() -> None:
    visits = [
        card_visit(VisitAction.PLACEMENT, -48),
        card_visit(VisitAction.REVISION, 24),
        card_visit(VisitAction.RETRIEVAL, 72),
    ]

    picked = first_visit_taking_out(START, visits)

    assert picked is visits[1]


def test_a_placement_puts_a_card_in_and_never_takes_one_out() -> None:
    visits = [card_visit(VisitAction.PLACEMENT, 1), card_visit(VisitAction.RETRIEVAL, 5)]

    assert first_visit_taking_out(START, visits) is visits[1]


def test_a_visit_at_the_time_of_the_first_photo_counts() -> None:
    visit = card_visit(VisitAction.REVISION, 0)

    assert first_visit_taking_out(START, [visit]) is visit


def test_no_visit_after_the_photo_gives_none() -> None:
    assert first_visit_taking_out(START, [card_visit(VisitAction.RETRIEVAL, -1)]) is None


def card_file(name: str, hour: int | None, minute: int = 0) -> CardFile:
    """Make a file of an invented card, taken at a time on the same day, or without a time."""
    return taken_file(name, None if hour is None else local(2025, 11, 2, hour, minute))


def taken_file(name: str, time: dt.datetime | None) -> CardFile:
    """Make a file of an invented card, taken at the given camera time, or without a time."""
    return CardFile(
        file=name,
        file_name=name.rsplit("/", maxsplit=1)[-1],
        size_bytes=10,
        file_system_time=local(2025, 11, 5),
        digests=MediaDigests(b"\0" * 32, b"\0" * 20, b"\0" * 16, b"\0" * 20),
        reading=FileReading(
            kind=MediaKind.STILL,
            time=time,
            duration=None,
            camera=CameraTags(),
            carries_gps=False,
            unreadable=None,
        ),
    )


TOLERANCE = dt.timedelta(minutes=30)


def test_a_card_whose_control_photos_came_from_a_phone_gives_its_last_file() -> None:
    files = [card_file("IMG_10.JPG", 5), card_file("IMG_9.JPG", 4), card_file("IMG_2.JPG", 3)]

    found = find_arrival_photo(
        files, control_photo=None, controls_from_phone=True, tolerance=TOLERANCE
    )

    assert found is files[0]


def test_the_last_file_of_a_card_that_crosses_a_new_year_follows_the_cameras_counter() -> None:
    # The camera names each file by the month and day it wrote, then a counter (MMDDNNNN), so the
    # file of 10 February has the highest counter although its name sorts before the file of
    # 28 December as a number. The team's photo of 10 February is the arrival photo (D-1094).
    names = {
        "11200001.JPG": local(2025, 11, 20, 9, 58),
        "12100002.JPG": local(2025, 12, 10, 9, 58),
        "12280003.JPG": local(2025, 12, 28, 9, 58),
        "01050004.JPG": local(2026, 1, 5, 9, 58),
        "02100005.JPG": local(2026, 2, 10, 9, 58),
    }
    files = [taken_file(name, time) for name, time in names.items()]

    found = find_arrival_photo(
        files, control_photo=None, controls_from_phone=True, tolerance=TOLERANCE
    )

    assert found is not None
    assert found.file == "02100005.JPG"


def test_the_arrival_photo_is_the_last_file_before_the_step_back_of_the_correction() -> None:
    # The clock ran 5 hours ahead; the team took a photo that read 15:00, set the clock right and
    # took more photos at 10:01 and its control photo at 10:03. The step from 15:00 back to 10:01
    # is the jump that the correction left.
    files = [
        card_file("IMG_1.JPG", 14),
        card_file("IMG_2.JPG", 15, 0),
        card_file("IMG_3.JPG", 10, 1),
        card_file("IMG_4.JPG", 10, 3),
    ]

    found = find_arrival_photo(
        files, control_photo="IMG_4.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[1]


def test_a_step_forward_before_the_visit_is_no_jump_so_the_arrival_photo_is_the_last_file() -> None:
    # An animal at 02:14, then the team at 10:00 and 10:01 with the clock right, then the control
    # photo at 10:03. The step from 02:14 to 10:00 is a night without photos, like the one that
    # precedes every visit, so the rule offers the team's last photo and never the animal's.
    files = [
        card_file("IMG_1.JPG", 2, 14),
        card_file("IMG_2.JPG", 10, 0),
        card_file("IMG_3.JPG", 10, 1),
        card_file("IMG_4.JPG", 10, 3),
    ]

    found = find_arrival_photo(
        files, control_photo="IMG_4.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[2]


def test_a_card_that_starts_inside_the_tolerance_gives_the_last_file_before_the_control() -> None:
    files = [
        card_file("IMG_1.JPG", 10, 0),
        card_file("IMG_2.JPG", 10, 1),
        card_file("IMG_3.JPG", 10, 3),
    ]

    found = find_arrival_photo(
        files, control_photo="IMG_3.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[1]


def test_the_last_file_before_a_control_photo_taken_alone_is_the_arrival_photo() -> None:
    # The clock ran 5 hours behind and no photo follows the arrival photo before the control photo
    # (UC-14 E19): the last file before the control photo is the arrival photo.
    files = [card_file("IMG_1.JPG", 3), card_file("IMG_2.JPG", 5), card_file("IMG_3.JPG", 10, 3)]

    found = find_arrival_photo(
        files, control_photo="IMG_3.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[1]


def test_a_file_at_the_edge_of_the_tolerance_still_counts_as_after_the_correction() -> None:
    # The file at 10:30 lies exactly 30 minutes from the control photo, so it is no arrival photo:
    # the step back from 11:00 to 10:30 is the jump, and the file at 11:00 is the last before it.
    files = [
        card_file("IMG_1.JPG", 11, 0),
        card_file("IMG_2.JPG", 10, 30),
        card_file("IMG_3.JPG", 10, 0),
    ]

    found = find_arrival_photo(
        files, control_photo="IMG_3.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[0]


def test_a_file_without_a_time_cannot_show_the_jump() -> None:
    files = [
        card_file("IMG_1.JPG", 15),
        card_file("IMG_2.JPG", None),
        card_file("IMG_3.JPG", 10, 1),
        card_file("IMG_4.JPG", 10, 3),
    ]

    found = find_arrival_photo(
        files, control_photo="IMG_4.JPG", controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is files[0]


@pytest.mark.parametrize(
    "control", [None, "IMG_9.JPG", "IMG_1.JPG"], ids=["none", "absent", "first"]
)
def test_no_control_photo_on_the_card_or_nothing_before_it_gives_none(control: str | None) -> None:
    files = [card_file("IMG_1.JPG", 10), card_file("IMG_2.JPG", 11)]

    found = find_arrival_photo(
        files, control_photo=control, controls_from_phone=False, tolerance=TOLERANCE
    )

    assert found is None


def test_an_empty_card_has_no_arrival_photo() -> None:
    assert (
        find_arrival_photo([], control_photo=None, controls_from_phone=True, tolerance=TOLERANCE)
        is None
    )


@given(
    offsets=st.lists(st.integers(min_value=-600, max_value=600), min_size=1, max_size=12),
    tolerance=st.integers(min_value=1, max_value=120),
)
def test_the_arrival_photo_always_comes_before_the_control_photo(
    offsets: list[int], tolerance: int
) -> None:
    # Arrange: files in the camera's numbering, each some minutes away from the control photo.
    control_minute = 12 * 60
    files = [
        card_file(
            f"IMG_{number}.JPG", (control_minute + offset) // 60, (control_minute + offset) % 60
        )
        for number, offset in enumerate([*offsets, 0])
    ]
    # Act
    found = find_arrival_photo(
        files,
        control_photo=files[-1].file,
        controls_from_phone=False,
        tolerance=dt.timedelta(minutes=tolerance),
    )
    # Assert
    assert found in files[:-1]


def when(minute: int) -> dt.datetime:
    """Make an instant a number of minutes after midnight of the invented day."""
    return dt.datetime(2025, 11, 2, 0, 0, tzinfo=dt.UTC) + dt.timedelta(minutes=minute)


def reading(
    minute: int,
    error_minutes: int,
    file: str | None = None,
    kind: ReadingKind = ReadingKind.CONTROL,
) -> ClockReading:
    """Make a reading that the camera wrote at a minute, with a clock error in minutes."""
    return ClockReading(when(minute), dt.timedelta(minutes=error_minutes), kind, file)


def card(*minutes: int) -> dict[str, dt.datetime]:
    """Make the camera times of a card's files, numbered IMG_1, IMG_2 and so on."""
    return {f"IMG_{number}.JPG": when(minute) for number, minute in enumerate(minutes, start=1)}


def shifts(plan_of: dict[str, dt.datetime], *readings: ClockReading) -> dict[str, int]:
    """Give the shift in minutes of each file that the readings move, by its number."""
    plan = plan_times(plan_of, list(readings))
    return {
        path[4:-4]: int(correction.shift.total_seconds() // 60)
        for path, correction in plan.corrections.items()
        if correction.shift
    }


def test_two_readings_with_one_error_move_the_files_between_them() -> None:
    times = card(0, 20, 40, 60, 120)
    first = reading(0, 5, "IMG_1.JPG")
    last = reading(120, 5, "IMG_5.JPG", ReadingKind.ARRIVAL)

    plan = plan_times(times, [first, last])

    for number in (2, 3, 4):
        correction = plan.correction_of(f"IMG_{number}.JPG")
        assert correction.shift == dt.timedelta(minutes=-5)
        assert correction.confirmed
        assert not correction.unrecoverable


def test_two_readings_with_no_error_confirm_the_files_between_them_without_moving_them() -> None:
    plan = plan_times(card(0, 20, 120), [reading(0, 0, "IMG_1.JPG"), reading(120, 0, "IMG_3.JPG")])

    correction = plan.correction_of("IMG_2.JPG")

    assert (correction.shift, correction.confirmed, correction.unrecoverable) == (
        dt.timedelta(0),
        True,
        False,
    )


def test_a_reading_moves_only_the_file_it_names_when_others_share_its_camera_time() -> None:
    # Arrange: five photos that the stopped clock wrote at one same time; the last one is named.
    times = card(10, 500, 500, 500, 500)
    named = reading(500, -300, "IMG_5.JPG", ReadingKind.ARRIVAL)
    # Act
    plan = plan_times(times, [reading(10, 0, "IMG_1.JPG"), named])
    # Assert: the named file moves by its error and no other file takes it.
    assert plan.correction_of("IMG_5.JPG").shift == dt.timedelta(minutes=300)
    assert all(plan.correction_of(f"IMG_{n}.JPG").shift == dt.timedelta(0) for n in (1, 2, 3, 4))


def test_a_file_outside_every_pair_is_not_corrected() -> None:
    times = card(0, 20, 60, 120, 200)
    plan = plan_times(times, [reading(20, 5, "IMG_2.JPG"), reading(120, 5, "IMG_4.JPG")])

    assert plan.correction_of("IMG_1.JPG") == plan.correction_of("IMG_5.JPG")
    assert not plan.correction_of("IMG_1.JPG").confirmed
    assert plan.correction_of("IMG_3.JPG").shift == dt.timedelta(minutes=-5)


def test_no_reading_corrects_nothing() -> None:
    assert plan_times(card(1, 2), []).corrections == {}


def test_a_clock_that_fell_behind_is_corrected_from_its_jump_to_the_later_reading() -> None:
    # Arrange: the clock restarted 5 hours (300 minutes) behind after IMG_3, which the card shows
    # as a step back in time from 475 to 190; the arrival photo shows the error (UC-14 E19).
    times = card(0, 100, 475, 190, 400, 500)
    installation = reading(0, 0, "IMG_1.JPG")
    arrival = reading(500, -300, "IMG_6.JPG", ReadingKind.ARRIVAL)
    # Act
    plan = plan_times(times, [installation, arrival])
    # Assert: the files before the jump keep their times and the files after it move forward.
    assert shifts(times, installation, arrival) == {"4": 300, "5": 300, "6": 300}
    assert plan.correction_of("IMG_3.JPG").confirmed
    assert not any(plan.correction_of(f"IMG_{n}.JPG").unrecoverable for n in range(1, 7))


def test_a_clock_that_stopped_leaves_the_photos_it_froze_unrecoverable() -> None:
    # Arrange: the clock froze at minute -1000 after IMG_2, so IMG_3 to IMG_5 share one time, and
    # the last of them is the arrival photo; the camera's time of that reading sorts before the
    # installation photo's, but the visits order the pair (UC-14 E4).
    times = card(0, 100, -1000, -1000, -1000, -1000)
    installation = reading(0, 0, "IMG_1.JPG")
    arrival = reading(-1000, -3000, "IMG_6.JPG", ReadingKind.ARRIVAL)
    # Act
    plan = plan_times(times, [arrival, installation])
    # Assert: the frozen photos keep their camera times, and only the named photo moves.
    for number in (3, 4, 5):
        correction = plan.correction_of(f"IMG_{number}.JPG")
        assert correction.unrecoverable
        assert not correction.confirmed
        assert correction.shift == dt.timedelta(0)
    assert plan.correction_of("IMG_2.JPG").confirmed
    assert plan.correction_of("IMG_6.JPG").shift == dt.timedelta(minutes=3000)
    assert not plan.correction_of("IMG_6.JPG").unrecoverable


@pytest.mark.parametrize(
    ("minutes", "change"),
    [
        pytest.param((0, 100, 200, 300), -300, id="no step back in time"),
        pytest.param((0, 400, 100, 500, 300, 600), -300, id="two steps back in time"),
        pytest.param((0, 100, 200, 400), 300, id="no step as long as the change"),
        pytest.param((0, 100, 600, 700, 1300), 300, id="two steps as long as the change"),
    ],
)
def test_a_failure_that_no_single_step_explains_leaves_the_span_unrecoverable(
    minutes: tuple[int, ...], change: int
) -> None:
    times = card(*minutes)
    last = len(minutes)
    first = reading(minutes[0], 0, "IMG_1.JPG")
    later = reading(minutes[-1], change, f"IMG_{last}.JPG", ReadingKind.ARRIVAL)

    plan = plan_times(times, [first, later])

    between = [plan.correction_of(f"IMG_{n}.JPG") for n in range(2, last)]
    assert all(c.unrecoverable and c.shift == dt.timedelta(0) for c in between)


def test_a_clock_that_ran_ahead_is_corrected_from_the_one_step_as_long_as_its_change() -> None:
    # The clock jumped 120 minutes ahead after IMG_2: the one step of 180 minutes explains it.
    times = card(0, 30, 210, 240, 270)
    first = reading(0, 0, "IMG_1.JPG")
    later = reading(270, 120, "IMG_5.JPG", ReadingKind.ARRIVAL)

    assert shifts(times, first, later) == {"3": -120, "4": -120, "5": -120}


def test_an_earlier_card_gives_the_error_on_arrival_a_pair_with_no_file_of_this_card() -> None:
    # Arrange: the installation photo lies on an earlier card, and the visit's own answer gives the
    # error on arrival; neither names a file here, so they sit before and after the card.
    times = card(100, 475, 190, 400)
    installation = reading(-50, 0)
    answer = reading(500, -300, kind=ReadingKind.ARRIVAL)
    # Act and assert
    assert shifts(times, installation, answer) == {"3": 300, "4": 300}


def test_a_control_photo_and_the_next_visits_arrival_form_the_pair_in_the_order_of_the_visits() -> (
    None
):
    # Arrange: two visits. The first control photo says the clock is right, the second visit's
    # error on arrival says it ran 60 minutes behind, and the second control photo is right again.
    times = card(0, 100, 50, 200, 280)
    first_control = reading(0, 0, "IMG_1.JPG")
    arrival = reading(200, -60, "IMG_4.JPG", ReadingKind.ARRIVAL)
    second_control = reading(280, 0, "IMG_5.JPG")
    # Act
    plan = plan_times(times, [second_control, arrival, first_control])
    # Assert: the pair is the first control photo and the arrival, so the span of IMG_2 and IMG_3
    # splits at the step back; the second control photo opens no pair that reaches them.
    assert plan.correction_of("IMG_2.JPG").shift == dt.timedelta(0)
    assert plan.correction_of("IMG_3.JPG").shift == dt.timedelta(minutes=60)
    assert plan.correction_of("IMG_4.JPG").shift == dt.timedelta(minutes=60)


def test_a_stopped_clock_leaves_the_dated_names_of_a_camera_in_the_order_of_its_counter() -> None:
    # Arrange: E4 in small on a camera that names each file by the month and day it wrote, then a
    # counter (MMDDNNNN). The installation photo and three photos of March to May read right, the
    # clock stopped at 1 January 2019 and wrote four photos and the arrival photo, and the revision
    # and retrieval control photos follow. The stopped photos' names begin with 0101, yet their
    # counters come after May's.
    frozen = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)
    visit_moment = dt.datetime(2025, 6, 1, 10, 0, tzinfo=dt.UTC)
    times = {
        "03040001.JPG": dt.datetime(2025, 3, 4, 9, 15, tzinfo=dt.UTC),
        "03150002.JPG": dt.datetime(2025, 3, 15, 2, 14, tzinfo=dt.UTC),
        "04200003.JPG": dt.datetime(2025, 4, 20, 3, 30, tzinfo=dt.UTC),
        "05100004.JPG": dt.datetime(2025, 5, 10, 4, 0, tzinfo=dt.UTC),
        **{f"0101{number:04d}.JPG": frozen for number in range(5, 10)},
        "06010010.JPG": visit_moment + dt.timedelta(minutes=2),
        "07150011.JPG": dt.datetime(2025, 7, 15, 10, 5, tzinfo=dt.UTC),
    }
    readings = [
        ClockReading(times["03040001.JPG"], dt.timedelta(0), ReadingKind.CONTROL, "03040001.JPG"),
        ClockReading(frozen, frozen - visit_moment, ReadingKind.ARRIVAL, "01010009.JPG"),
        ClockReading(times["06010010.JPG"], dt.timedelta(0), ReadingKind.CONTROL, "06010010.JPG"),
        ClockReading(times["07150011.JPG"], dt.timedelta(0), ReadingKind.CONTROL, "07150011.JPG"),
    ]
    # Act
    plan = plan_times(times, readings)
    # Assert: the photos of March to May keep their times, confirmed, and are the first photos; the
    # four stopped photos keep the camera's time, unrecoverable; only the arrival photo moves.
    for name in ("03150002.JPG", "04200003.JPG", "05100004.JPG"):
        assert plan.correction_of(name) == TimeCorrection(confirmed=True)
    for number in range(5, 9):
        assert plan.correction_of(f"0101{number:04d}.JPG") == TimeCorrection(unrecoverable=True)
    assert plan.correction_of("01010009.JPG") == TimeCorrection(
        shift=visit_moment - frozen, confirmed=True
    )
    assert plan.first_photos == {"03040001.JPG", "03150002.JPG", "04200003.JPG", "05100004.JPG"}


def test_an_answer_sits_just_before_the_next_file_that_a_reading_names() -> None:
    # Arrange: IMG_4 is the control photo of the visit that took the card out, and IMG_5 follows
    # it. The placement's control photo lies on an earlier card, and the visit's own answer gives
    # the same error on arrival. The answer sits just before IMG_4, so the pair spans IMG_1 to IMG_3
    # and never reaches IMG_5.
    times = card(0, 20, 40, 60, 80)
    earlier_card = reading(-60, 5)
    answer = reading(55, 5, kind=ReadingKind.ARRIVAL)
    control = reading(60, 5, "IMG_4.JPG")
    # Act and assert
    assert shifts(times, earlier_card, answer, control) == {"1": -5, "2": -5, "3": -5, "4": -5}


def test_an_answer_that_names_no_file_sits_before_the_control_photo_that_opens_the_card() -> None:
    # Arrange: the revision's control photo is the card's first file, IMG_1, and 18 night photos
    # follow. The placement's control photo lies on an earlier card, and the revision's own answer
    # says the clock ran 60 minutes ahead on arrival. The answer sits just before IMG_1, so the
    # pair reaches no file of this card.
    times = card(*range(0, 190, 10))
    earlier_card = reading(-3000, 0)
    answer = reading(55, 60, kind=ReadingKind.ARRIVAL)
    control = reading(0, 0, "IMG_1.JPG")
    # Act
    plan = plan_times(times, [earlier_card, answer, control])
    # Assert: the night photos keep the camera's times and none turns unrecoverable.
    assert all(plan.correction_of(path) == TimeCorrection() for path in list(times)[1:])


def test_a_control_photo_of_a_later_card_sits_after_the_card_when_a_file_precedes_it() -> None:
    # Arrange: IMG_1 is a control photo of this card, and the next visit's control photo lies on
    # the next card, so the pair spans the rest of this card.
    times = card(0, 20, 40, 60)
    first = reading(0, 5, "IMG_1.JPG")
    next_card = reading(500, 5)
    # Act and assert
    assert shifts(times, first, next_card) == {"1": -5, "2": -5, "3": -5, "4": -5}


def test_the_first_photos_are_the_earliest_files_in_the_numbering_before_time_falls_back() -> None:
    plan = plan_times(card(10, 20, 30, 5, 40), [])

    assert plan.first_photos == {"IMG_1.JPG", "IMG_2.JPG", "IMG_3.JPG"}


def test_every_file_of_a_card_in_order_is_among_its_first_photos() -> None:
    plan = plan_times(card(10, 10, 20), [])

    assert len(plan.first_photos) == 3


def test_the_first_photos_end_before_the_first_file_that_a_reading_shows_with_an_error() -> None:
    times = card(10, 20, 30, 40)
    plan = plan_times(times, [reading(20, 0, "IMG_2.JPG"), reading(30, 5, "IMG_3.JPG")])

    assert plan.first_photos == {"IMG_1.JPG", "IMG_2.JPG"}


def test_a_late_start_of_the_time_still_leaves_the_first_files_of_a_card_as_first_photos() -> None:
    # A card taken out at a revision starts well after the deployment's start, and its first
    # photos are right all the same, since the rule reads the numbering and not the date (V7).
    plan = plan_times(card(5000, 5010, 6000), [])

    assert "IMG_1.JPG" in plan.first_photos


@given(
    error=st.integers(min_value=-600, max_value=600),
    gaps=st.lists(st.integers(min_value=1, max_value=50), min_size=1, max_size=8),
)
def test_a_pair_with_one_error_restores_the_real_time(error: int, gaps: list[int]) -> None:
    # Arrange: files in order of time, each some minutes after the one before, between two
    # readings that show one same error.
    minutes = [0]
    for gap in gaps:
        minutes.append(minutes[-1] + gap)
    minutes.append(minutes[-1] + 1)
    times = card(*minutes)
    last = len(minutes)
    first = reading(0, error, "IMG_1.JPG")
    later = reading(minutes[-1], error, f"IMG_{last}.JPG", ReadingKind.ARRIVAL)
    # Act
    plan = plan_times(times, [first, later])
    # Assert: the camera shows the real time plus its error, so adding the shift gives it back.
    for number in range(2, last):
        path = f"IMG_{number}.JPG"
        camera = times[path]
        assert camera + plan.correction_of(path).shift == camera - dt.timedelta(minutes=error)
