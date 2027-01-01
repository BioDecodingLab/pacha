"""Unit tests of the rules that shape the reports of later changes to imported media (UC-14)."""

import dataclasses
import datetime as dt
import itertools
import uuid
from pathlib import PurePosixPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.domain import ArchiveFolder, Card, CardMedium
from pacha.media.later_changes import (
    DRIVE_DAILY_LIMIT,
    blocked_sequences,
    changed_sequences,
    copied_again,
    files_to_copy_again,
    first_photo,
    import_estimate,
    medium_of_each_path,
    night_share,
    repeat_counts,
    sequence_summaries,
    waiting_reason,
)
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    CopyProblem,
    FileState,
    WaitingReason,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    DeploymentId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.values import Interval
from tests.support.media_world import DEPLOYMENT, RETRIEVAL, invented_file

T0 = dt.datetime(2025, 11, 3, 10, 0, tzinfo=dt.UTC)
FIRST = SequenceId(uuid.UUID(int=1))
SECOND = SequenceId(uuid.UUID(int=2))
NADIA = PersonId(uuid.UUID(int=7))
ELSEWHERE = DeploymentId(uuid.UUID(int=32))
PERIOD = Interval(T0 - dt.timedelta(days=30), T0 + dt.timedelta(days=1))
_HOUR = dt.timedelta(hours=1)
_DAYS_AFTER: Final = 20 * 86_400
"""The seconds from ``T0`` to a time 19 days after the end of ``PERIOD``."""
_DAYS_BEFORE: Final = -40 * 86_400
"""The seconds from ``T0`` to a time 10 days before the start of ``PERIOD``."""


def invented_medium(**changes: object) -> CardMedium:
    """Make a medium of an invented card, with the fields that a test changes."""
    card = Card.create("CAM03_R4", dt.timedelta(seconds=30), DEPLOYMENT, RETRIEVAL, period=PERIOD)
    medium = CardMedium.create(
        invented_file("IMG_0001.JPG", T0),
        card,
        DEPLOYMENT,
        NADIA,
        T0,
        CaptureMethod.ACTIVITY_DETECTION,
        T0,
        T0,
        FileState.AVAILABLE,
        time_confirmed=True,
        time_unrecoverable=False,
        marked_camera_setup=False,
        store_path=PurePosixPath("CAM03_R4/IMG_0001.JPG"),
    )
    return dataclasses.replace(medium, **changes)  # type: ignore[arg-type]  # Each test names fields of CardMedium.


def test_a_file_without_medium_is_never_copied_and_an_unverified_one_failed_its_check() -> None:
    """A file no medium holds needs a copy, as does one whose medium stays unverified (V1.1)."""
    files = [invented_file(f"IMG_000{n}.JPG", T0, seed=n) for n in range(1, 4)]
    states = {
        str(files[0].fingerprint): FileState.AVAILABLE,
        str(files[1].fingerprint): FileState.UNVERIFIED,
    }

    found = files_to_copy_again(files, states)

    assert [(item.file.file_name, item.problem) for item in found] == [
        ("IMG_0002.JPG", CopyProblem.FAILED_CHECK),
        ("IMG_0003.JPG", CopyProblem.NEVER_COPIED),
    ]


def test_an_unreadable_medium_needs_no_copy_again() -> None:
    """A copy kept unreadable passed its check, so a repeated import leaves it (UC-14 E6.1)."""
    file = invented_file("MOV_0001.MP4", T0)

    found = files_to_copy_again([file], {str(file.fingerprint): FileState.UNREADABLE})

    assert not found


def test_each_sequence_shows_its_count_and_its_first_and_last_time() -> None:
    """A summary spans the sequence's media, and sequences go by their start (UC-14 V8.2)."""
    media = [
        invented_medium(sequence=SECOND, timestamp=T0 + dt.timedelta(minutes=5)),
        invented_medium(sequence=FIRST, timestamp=T0 + dt.timedelta(seconds=10)),
        invented_medium(sequence=FIRST, timestamp=T0),
    ]

    summaries = sequence_summaries(media)

    assert [(s.sequence, s.media_count, s.start, s.end) for s in summaries] == [
        (FIRST, 2, T0, T0 + dt.timedelta(seconds=10)),
        (SECOND, 1, T0 + dt.timedelta(minutes=5), T0 + dt.timedelta(minutes=5)),
    ]


def test_a_sequence_changes_when_the_latest_import_adds_a_medium_from_its_start() -> None:
    """A medium recorded at the import's start belongs to that import; one before does not."""
    since = T0 + dt.timedelta(days=1)
    media = [
        invented_medium(sequence=FIRST, timestamp=T0, imported_at=since - dt.timedelta(1)),
        invented_medium(sequence=FIRST, timestamp=T0, imported_at=since),
        invented_medium(sequence=SECOND, timestamp=T0, imported_at=since - dt.timedelta(1)),
    ]

    changed = changed_sequences(media, since, {FIRST}, lambda _: frozenset({NADIA}))

    assert [(c.sequence, c.is_new, c.carries_answers, c.authors) for c in changed] == [
        (FIRST, False, True, frozenset({NADIA}))
    ]


def test_a_sequence_whose_every_medium_came_with_the_latest_import_is_new() -> None:
    """An added file within no sequence opens its own, which holds only that import's media."""
    since = T0
    media = [invented_medium(sequence=SECOND, timestamp=T0, imported_at=since)]

    changed = changed_sequences(media, since, set(), lambda _: frozenset({NADIA}))

    assert [(c.is_new, c.carries_answers, c.authors) for c in changed] == [
        (True, False, frozenset())
    ]


def test_a_file_copied_again_changes_its_sequence_from_the_import_start() -> None:
    """A copy that matched at the import's start replaced the file; one before did not (V1.2)."""
    since = T0 + dt.timedelta(days=1)
    earlier = since - dt.timedelta(days=1)
    replaced = invented_medium(sequence=FIRST, imported_at=earlier, file_state_since=since)
    before = invented_medium(sequence=SECOND, imported_at=earlier, file_state_since=earlier)

    changed = changed_sequences([replaced, before], since, set(), lambda _: frozenset())

    assert copied_again(replaced, since)
    assert not copied_again(before, since)
    assert not copied_again(dataclasses.replace(replaced, file_state=FileState.UNVERIFIED), since)
    assert [(c.sequence, c.is_new) for c in changed] == [(FIRST, False)]


def test_a_repeated_import_counts_what_it_replaced_and_added_and_a_first_one_nothing() -> None:
    """The counts read the latest import's start; a first import replaced and added nothing."""
    since = T0 + dt.timedelta(days=1)
    earlier = since - dt.timedelta(days=1)
    media = [
        invented_medium(imported_at=earlier, file_state_since=since),
        invented_medium(imported_at=earlier, file_state_since=earlier),
        invented_medium(imported_at=since, file_state_since=since),
    ]

    assert repeat_counts(media, since) == (1, 1)
    assert repeat_counts(media[2:], since) == (0, 0)


def test_an_answer_and_an_open_batch_each_block_a_regrouping() -> None:
    """A held sequence names its batch's code; a free sequence does not show (UC-14 E12.1)."""
    batch = BatchId(uuid.UUID(int=9))
    third = SequenceId(uuid.UUID(int=3))

    blocked = blocked_sequences(
        [third, SECOND, FIRST], {FIRST}, {SECOND: batch}, lambda _: BatchCode("B-1")
    )

    assert [(b.sequence, b.carries_answers, b.open_batch) for b in blocked] == [
        (FIRST, True, None),
        (SECOND, False, BatchCode("B-1")),
    ]


def test_each_sequence_shows_the_code_of_its_own_batch_and_each_batch_is_read_once() -> None:
    larger, smaller = BatchId(uuid.UUID(int=8)), BatchId(uuid.UUID(int=9))
    codes = {larger: BatchCode("B-2"), smaller: BatchCode("B-1")}
    third = SequenceId(uuid.UUID(int=3))
    reads: list[BatchId] = []

    def code_of(asked: BatchId) -> BatchCode:
        reads.append(asked)
        return codes[asked]

    blocked = blocked_sequences(
        [FIRST, SECOND, third], (), {FIRST: larger, SECOND: smaller, third: larger}, code_of
    )

    assert [b.open_batch for b in blocked] == ["B-2", "B-1", "B-2"]
    assert sorted(reads, key=str) == [larger, smaller]


def test_the_night_share_counts_only_the_media_whose_night_is_measured() -> None:
    """A medium no task measured counts in neither part of the share (D-874)."""
    media = [
        invented_medium(is_night=True),
        invented_medium(is_night=False),
        invented_medium(is_night=None),
    ]

    assert night_share(media) == 0.5
    assert night_share([]) == 0.0


def numbered(*media: CardMedium) -> list[CardMedium]:
    """Give the media the names IMG_0001.JPG onwards, in the order given, as a camera numbers."""
    names = [f"IMG_{number:04d}.JPG" for number in range(1, len(media) + 1)]
    return [
        dataclasses.replace(medium, file_name=name, store_path=PurePosixPath("CAM03_R4") / name)
        for name, medium in zip(names, media, strict=True)
    ]


STOPPED: Final = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)
"""The time at which a stopped clock writes its photos in UC-14 E4."""


def stopped_clock(*, unrecoverable: bool, serial: str | None = None) -> list[CardMedium]:
    """Make UC-14 E4 in small: two photos at 1 January 2019 between two runs inside the period.

    The clock check finds one jump, back and out of the period, which holds the two 2019 photos.
    """
    lost = {"time_confirmed": False, "time_unrecoverable": unrecoverable}
    return numbered(
        invented_medium(timestamp=T0 - dt.timedelta(days=10), camera_serial_number=serial),
        invented_medium(timestamp=STOPPED, **lost),
        invented_medium(timestamp=STOPPED, **lost),
        invented_medium(timestamp=T0 - dt.timedelta(days=5), time_confirmed=False),
    )


def test_one_jump_out_of_the_period_with_unconfirmed_times_waits_for_the_clock() -> None:
    """One stopped stretch is enough, and it decides before another camera's files (UC-14 E4)."""
    media = stopped_clock(unrecoverable=False, serial="OTHER")

    assert waiting_reason(media, DEPLOYMENT, PERIOD, "SN0001") is WaitingReason.CLOCK_FAILED


def test_a_span_marked_unrecoverable_waits_no_more() -> None:
    """Once correct_clock marks the span «hora no recuperable», E4 asks nothing (UC-14 E4.4)."""
    media = stopped_clock(unrecoverable=True)

    assert waiting_reason(media, DEPLOYMENT, PERIOD, None) is None


def test_a_jump_needs_one_unconfirmed_time_and_a_time_off_a_jump_tells_nothing() -> None:
    """A jump of confirmed times asks nothing of the clock, nor does a later unconfirmed time."""
    back = numbered(invented_medium(timestamp=T0), invented_medium(timestamp=T0 - _HOUR))
    one_lost = [back[0], dataclasses.replace(back[1], time_confirmed=False)]
    forward = numbered(
        invented_medium(timestamp=T0), invented_medium(timestamp=T0 + _HOUR, time_confirmed=False)
    )

    assert waiting_reason(back, DEPLOYMENT, PERIOD, None) is None
    assert waiting_reason(one_lost, DEPLOYMENT, PERIOD, None) is WaitingReason.CLOCK_FAILED
    assert waiting_reason(forward, DEPLOYMENT, PERIOD, None) is None


def taken_at(moment: dt.datetime, **changes: object) -> CardMedium:
    """Make a medium whose time is the one that its camera wrote."""
    return invented_medium(timestamp=moment, camera_timestamp=moment, **changes)


def same_name(medium: CardMedium, seconds: int, **changes: object) -> CardMedium:
    """Make the medium of another file that took a medium's name, some seconds after it."""
    return dataclasses.replace(
        taken_at(medium.timestamp + dt.timedelta(seconds=seconds), **changes),
        file_name=medium.file_name,
        store_path=medium.store_path.with_name(f"{medium.store_path.stem}-9f3a61c0.JPG"),
    )


def test_the_earliest_file_with_a_time_stands_for_its_path_in_any_order() -> None:
    """A marked time stands only where every medium of the path has the mark (MI39)."""
    [photo] = numbered(taken_at(T0))
    later = same_name(photo, 5)
    # The file system dated the cut photo before the camera took the whole one.
    cut = same_name(photo, -5, time_confirmed=False, time_unrecoverable=True)
    [path] = {medium.card_path for medium in (photo, later, cut)}

    for media in itertools.permutations([photo, later, cut]):
        assert medium_of_each_path(media) == {path: photo}
        assert first_photo(media) == photo
    assert medium_of_each_path([cut]) == {path: cut}


def test_a_time_outside_the_period_stands_for_its_path_once_a_reader_gives_the_period() -> None:
    """A second file dated after the deployment shows, although the first one is earlier (MQ5)."""
    [photo] = numbered(taken_at(T0))
    late = same_name(photo, _DAYS_AFTER)
    lost = same_name(photo, _DAYS_BEFORE, time_confirmed=False, time_unrecoverable=True)
    media = [photo, late, lost]
    [path] = {medium.card_path for medium in media}

    assert medium_of_each_path(media, PERIOD) == {path: late}
    assert medium_of_each_path(media) == {path: photo}


def test_the_camera_s_time_chooses_the_medium_of_a_path_after_a_correction_too() -> None:
    """The corrected times would choose the other file in both readings (MI39)."""
    [photo] = numbered(taken_at(T0))
    corrected = dataclasses.replace(photo, timestamp=T0 + _HOUR)
    second = same_name(photo, 5)
    back_inside = dataclasses.replace(same_name(photo, _DAYS_AFTER), timestamp=T0 + _HOUR)
    [path] = {medium.card_path for medium in (corrected, second, back_inside)}

    assert medium_of_each_path([second, corrected]) == {path: corrected}
    assert medium_of_each_path([second, back_inside], PERIOD) == {path: back_inside}


def test_the_first_photo_is_the_first_in_the_numbering_whatever_time_it_shows() -> None:
    """A clock that ran back dates the later photos before the first one (D-683)."""
    first, back = numbered(taken_at(T0), taken_at(T0 - _HOUR))

    assert first_photo([back, first]) == first


@pytest.mark.parametrize("seconds", [-5, 5])
def test_two_files_of_one_name_show_no_jump_of_the_clock(seconds: int) -> None:
    """Neither of two files of one name follows the other, so no step between them waits (E4).

    Two photos in a row, a second apart, come again. Read one file after another, their four times
    would step back at the second name.
    """
    lost = {"time_confirmed": False}
    media = numbered(taken_at(T0, **lost), taken_at(T0 + dt.timedelta(seconds=1), **lost))
    again = [same_name(medium, seconds, **lost) for medium in media]

    assert waiting_reason([*again, *media], DEPLOYMENT, PERIOD, None) is None


def test_a_jump_holds_both_files_of_its_name() -> None:
    """A second file without a confirmed time waits where the clock stepped back (MQ15, MI39).

    The media come in the reverse order, since the camera's numbering alone shows the step back.
    """
    first, back = numbered(taken_at(T0), taken_at(T0 - _HOUR))
    again = same_name(back, 5, time_confirmed=False)

    assert waiting_reason([back, first], DEPLOYMENT, PERIOD, None) is None
    assert waiting_reason([back, again, first], DEPLOYMENT, PERIOD, None) is (
        WaitingReason.CLOCK_FAILED
    )


@pytest.mark.parametrize(
    ("seconds", "confirmed", "reason"),
    [
        (_DAYS_AFTER, False, WaitingReason.CLOCK_FAILED),
        (_DAYS_AFTER, True, WaitingReason.FILES_OUTSIDE_PERIOD),
        (_DAYS_BEFORE, True, WaitingReason.FILES_OUTSIDE_PERIOD),
    ],
    ids=["after the end", "after the end, confirmed", "before the start, confirmed"],
)
def test_each_of_two_files_of_one_name_answers_for_its_own_time_outside_the_period(
    seconds: int, reason: WaitingReason, *, confirmed: bool
) -> None:
    """The first file, inside the period and not confirmed, neither hides the second nor waits.

    An archive card whose clock dated one file outside the period waits for her (UC-14 V9.4, E4.1).
    """
    lost = {"time_confirmed": False}
    media = numbered(taken_at(T0), taken_at(T0 + _HOUR, **lost), taken_at(T0 + 2 * _HOUR, **lost))
    again = same_name(media[1], seconds, time_confirmed=confirmed)

    assert waiting_reason([*media, again], DEPLOYMENT, PERIOD, None) is reason


@pytest.mark.parametrize("shown", [T0 - 2 * _HOUR, STOPPED], ids=["a step back", "out of it"])
def test_a_moved_photo_counts_in_no_numbering_of_the_card_it_left(shown: dt.datetime) -> None:
    """A photo that she moved, dated before its neighbours, makes none of them wait (V9.4, E7.2)."""
    lost = {"time_confirmed": False}
    media = numbered(
        taken_at(T0),
        taken_at(shown, deployment=ELSEWHERE, moved_from=DEPLOYMENT, **lost),
        taken_at(T0 + _HOUR, **lost),
    )

    assert waiting_reason(media, DEPLOYMENT, PERIOD, None) is None


def test_the_clock_rules_read_the_names_in_the_order_of_the_camera() -> None:
    """IMG_10 follows IMG_9, though a sort of the text puts it first (MI16)."""
    ninth, tenth = (
        dataclasses.replace(
            taken_at(moment, time_confirmed=False),
            file_name=name,
            store_path=PurePosixPath("CAM03_R4") / name,
        )
        for name, moment in (("IMG_9.JPG", T0), ("IMG_10.JPG", T0 + dt.timedelta(minutes=1)))
    )

    assert first_photo([tenth, ninth]) == ninth
    assert waiting_reason([tenth, ninth], DEPLOYMENT, PERIOD, None) is None


def test_confirmed_first_photos_before_the_start_wait_as_files_outside_the_period() -> None:
    """The setup photos open a jump out of the period, but their times are right (UC-14 E2)."""
    early = PERIOD.start - dt.timedelta(days=2)
    media = numbered(
        invented_medium(timestamp=early),
        invented_medium(timestamp=early + dt.timedelta(seconds=10)),
        invented_medium(timestamp=T0, time_confirmed=False),
    )

    assert waiting_reason(media, DEPLOYMENT, PERIOD, None) is WaitingReason.FILES_OUTSIDE_PERIOD


def test_another_cameras_files_wait_and_a_missing_serial_tells_nothing() -> None:
    """A serial that differs from the camera's waits; a file without a serial does not (E7)."""
    other = [invented_medium(timestamp=T0, camera_serial_number="OTHER")]
    unknown = [invented_medium(timestamp=T0, camera_serial_number=None)]

    assert waiting_reason(other, DEPLOYMENT, PERIOD, "SN0001") is WaitingReason.OTHER_CAMERA_FILES
    assert waiting_reason(unknown, DEPLOYMENT, PERIOD, "SN0001") is None
    assert waiting_reason(other, DEPLOYMENT, PERIOD, None) is None


def test_a_confirmed_time_outside_the_period_waits_and_an_unconfirmed_one_asks_the_clock() -> None:
    """An unconfirmed time outside the period is a clock question, never a file outside it.

    Only a confirmed time says anything of the period (UC-14 E2.1, D-685).
    """
    late = T0 + dt.timedelta(days=2)
    confirmed = [invented_medium(timestamp=late, time_confirmed=True)]
    unconfirmed = [invented_medium(timestamp=late, time_confirmed=False)]

    assert waiting_reason(confirmed, DEPLOYMENT, PERIOD, None) is WaitingReason.FILES_OUTSIDE_PERIOD
    assert waiting_reason(unconfirmed, DEPLOYMENT, PERIOD, None) is WaitingReason.CLOCK_FAILED


@pytest.mark.parametrize(
    ("problem", "reason"),
    [
        ({"camera_serial_number": "OTHER"}, WaitingReason.OTHER_CAMERA_FILES),
        ({"timestamp": T0 + dt.timedelta(days=2)}, WaitingReason.FILES_OUTSIDE_PERIOD),
    ],
    ids=["another camera", "outside the period"],
)
def test_files_that_a_move_took_to_another_deployment_wait_no_more(
    problem: dict[str, object], reason: WaitingReason
) -> None:
    """Her move of the files that make the card wait settles it (UC-14 V9.4, E7.2, E2.2).

    The moved medium leaves the card's deployment, so only the medium that stays counts.
    """
    kept = invented_medium(timestamp=T0, camera_serial_number="SN0001")
    waiting = invented_medium(**{"camera_serial_number": "SN0001", "timestamp": T0, **problem})
    moved = dataclasses.replace(waiting, deployment=ELSEWHERE, moved_from=DEPLOYMENT)

    assert waiting_reason([kept, waiting], DEPLOYMENT, PERIOD, "SN0001") is reason
    assert waiting_reason([kept, moved], DEPLOYMENT, PERIOD, "SN0001") is None


@given(st.lists(st.integers(min_value=0, max_value=10**13), max_size=6))
def test_the_estimate_gives_the_whole_days_that_the_upload_needs(sizes: list[int]) -> None:
    """The days are the total over 750 GiB a day, rounded up (UC-14 V9.4)."""
    folders = [
        ArchiveFolder(f"/a/C{n}_R1", f"C{n}_R1", (), 1, size, T0, None)
        for n, size in enumerate(sizes)
    ]

    estimate = import_estimate(folders)

    assert estimate.total_size == sum(sizes)
    assert (
        (estimate.minimum_days - 1) * DRIVE_DAILY_LIMIT < sum(sizes) or not sizes or not any(sizes)
    )
    assert estimate.minimum_days * DRIVE_DAILY_LIMIT >= sum(sizes)


def test_one_and_a_half_terabytes_need_two_days() -> None:
    """The scenario's archive of 1.5 TB needs at least 2 days at Drive's limit (UC-14 V9)."""
    folders = [ArchiveFolder("/a/C1_R1", "C1_R1", (), 98_000, 1_500 * 10**9, T0, None)]

    assert import_estimate(folders).minimum_days == 2
