"""What one import decides for each file: the new files, their places and their times."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CardFile
from pacha.media.card_import import (
    ImportRun,
    clock_readings,
    clocks_disagree,
    folder_label,
    select_new_files,
)
from pacha.media.rules import ClockReading, ReadingKind
from pacha.shared_kernel.dtos import (
    ArrivalPhotoAnswer,
    CardImportConfirmation,
    CardVisit,
    ControlPhotoTime,
    FilePlacement,
)
from pacha.shared_kernel.enumerations import DeploymentState, FilesWithoutTimeChoice, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, MediaId, PersonId
from pacha.shared_kernel.views import Visit
from tests.support.media_world import (
    DEPLOYMENT,
    PERIOD,
    RETRIEVAL,
    UTC_MINUS_5,
    deployment_view,
    invented_file,
    local,
    plain_confirmation,
)

OFFSET = dt.timezone(UTC_MINUS_5)


def confirmation(**changes: object) -> CardImportConfirmation:
    """Make the plain confirmation of the card of these tests, with some fields changed."""
    return plain_confirmation("/cards/CAM03_R4", **changes)


@pytest.mark.parametrize(
    ("folder", "label"),
    [("/cards/CAM03_R4", "CAM03_R4"), ("CAM03_R4", "CAM03_R4"), ("/cards/CAM03_R4/", "CAM03_R4")],
)
def test_the_folders_own_name_names_the_card(folder: str, label: str) -> None:
    assert folder_label(folder) == label


@pytest.mark.parametrize("folder", ["/", "", ".", ".."])
def test_a_folder_without_a_name_cannot_name_a_card(folder: str) -> None:
    with pytest.raises(ValueError, match="no name of its own"):
        folder_label(folder)


def test_a_recorded_file_is_not_new() -> None:
    old, new = invented_file("A.JPG", None, 1), invented_file("B.JPG", None, 2)

    assert select_new_files([old, new], confirmation(), {str(old.fingerprint)}) == [new]


def test_an_excluded_file_is_not_new() -> None:
    old, new = invented_file("A.JPG", None, 1), invented_file("B.JPG", None, 2)
    excluded = frozenset({str(old.fingerprint)})

    assert select_new_files([old, new], confirmation(excluded_files=excluded), set()) == [new]


def test_two_files_with_one_fingerprint_are_one_medium() -> None:
    first, copy = invented_file("A.JPG", None, 7), invented_file("B.JPG", None, 7)

    assert select_new_files([first, copy], confirmation(), set()) == [first]


@pytest.mark.parametrize(
    ("choice", "kept"),
    [
        (FilesWithoutTimeChoice.LEAVE_OUT, False),
        (FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE, True),
        (None, True),
    ],
)
def test_a_file_without_a_time_stays_unless_she_leaves_it_out(
    choice: FilesWithoutTimeChoice | None, *, kept: bool
) -> None:
    file = invented_file("A.JPG", None, 1)

    found = select_new_files([file], confirmation(files_without_time=choice), set())

    assert (found == [file]) is kept


@given(st.lists(st.integers(min_value=0, max_value=5), max_size=12))
def test_each_fingerprint_comes_out_once_in_the_order_it_came(seeds: list[int]) -> None:
    files = [invented_file(f"F{number}.JPG", None, seed) for number, seed in enumerate(seeds)]

    found = select_new_files(files, confirmation(), set())

    assert [file.digests.sha256[-1] for file in found] == list(dict.fromkeys(seeds))


def visit(*, offset: dt.timedelta | None = None, hour: int = 20) -> Visit:
    """Make an invented visit at a time of day, with its answer on the clock."""
    return Visit(
        moment=dt.datetime(2025, 11, 3, hour, 0, tzinfo=dt.UTC),
        action=VisitAction.REVISION,
        camera_found=True,
        camera_on=True,
        photo_dates=None,
        clock_found_wrong=None if offset is None else True,
        camera_time_before_correction=None,
        added_by_hand=False,
        clock_disagrees=False,
        clock_offset_on_arrival=offset,
        card_taken_out=None,
        card_put_in=None,
    )


def test_a_control_photo_with_a_real_time_gives_the_error_between_them() -> None:
    shown = dt.datetime(2025, 11, 2, 10, 5, tzinfo=OFFSET)
    control = ControlPhotoTime(control_photo="IMG_1.JPG", real_time=local(2025, 11, 2, 10, 0))

    readings = clock_readings(
        confirmation=confirmation(control_photo_times=(control,)),
        camera_times={"IMG_1.JPG": shown},
        known_media={},
        visits=[],
        visit_moments={},
        offset=UTC_MINUS_5,
    )

    assert readings == [
        ClockReading(shown, dt.timedelta(minutes=5), ReadingKind.CONTROL, "IMG_1.JPG")
    ]


def test_a_control_photo_without_a_real_time_gives_no_reading() -> None:
    control = ControlPhotoTime(control_photo="IMG_1.JPG", real_time=None)

    readings = clock_readings(
        confirmation=confirmation(control_photo_times=(control,)),
        camera_times={"IMG_1.JPG": dt.datetime(2025, 11, 2, tzinfo=OFFSET)},
        known_media={},
        visits=[],
        visit_moments={},
        offset=UTC_MINUS_5,
    )

    assert not readings


def test_a_control_photo_that_is_a_medium_reads_its_stored_camera_time() -> None:
    medium = MediaId(uuid.UUID(int=5))
    shown = dt.datetime(2025, 11, 2, 15, 0, tzinfo=dt.UTC)
    control = ControlPhotoTime(
        control_photo=medium, real_time=dt.datetime(2025, 11, 2, 10, 0, tzinfo=OFFSET)
    )

    readings = clock_readings(
        confirmation=confirmation(control_photo_times=(control,)),
        camera_times={},
        known_media={str(medium): shown},
        visits=[],
        visit_moments={},
        offset=UTC_MINUS_5,
    )

    # A medium of an earlier card names no file of this card, so it takes no file's time.
    assert readings == [ClockReading(shown, dt.timedelta(0), ReadingKind.CONTROL, None)]


def test_an_arrival_photo_she_confirms_is_measured_against_the_visits_time() -> None:
    shown = dt.datetime(2025, 11, 3, 10, 0, tzinfo=dt.UTC)
    moment = dt.datetime(2025, 11, 3, 15, 0, tzinfo=dt.UTC)
    answer = ArrivalPhotoAnswer(
        visit=RETRIEVAL, arrival_photo="IMG_2.JPG", shows_team_arriving=True
    )

    readings = clock_readings(
        confirmation=confirmation(arrival_photo_answers=(answer,)),
        camera_times={"IMG_2.JPG": shown},
        known_media={},
        visits=[],
        visit_moments={str(RETRIEVAL): moment},
        offset=UTC_MINUS_5,
    )

    assert readings == [
        ClockReading(shown, dt.timedelta(hours=-5), ReadingKind.ARRIVAL, "IMG_2.JPG")
    ]


def test_an_arrival_photo_she_denies_gives_no_reading() -> None:
    answer = ArrivalPhotoAnswer(
        visit=RETRIEVAL, arrival_photo="IMG_2.JPG", shows_team_arriving=False
    )

    readings = clock_readings(
        confirmation=confirmation(arrival_photo_answers=(answer,)),
        camera_times={"IMG_2.JPG": dt.datetime(2025, 11, 3, tzinfo=dt.UTC)},
        known_media={},
        visits=[],
        visit_moments={str(RETRIEVAL): dt.datetime(2025, 11, 3, tzinfo=dt.UTC)},
        offset=UTC_MINUS_5,
    )

    assert not readings


def test_a_visits_own_answer_gives_the_error_on_arrival() -> None:
    arrived = visit(offset=dt.timedelta(hours=-5))

    readings = clock_readings(
        confirmation=confirmation(),
        camera_times={},
        known_media={},
        visits=[arrived, visit()],
        visit_moments={},
        offset=UTC_MINUS_5,
    )

    assert readings == [
        ClockReading(
            arrived.moment - dt.timedelta(hours=5), dt.timedelta(hours=-5), ReadingKind.ARRIVAL
        )
    ]


def reading_with_error(minutes: int) -> ClockReading:
    """Make a control photo reading of the file IMG_1 with a clock error in minutes."""
    return ClockReading(
        dt.datetime(2025, 11, 2, 10, 0, tzinfo=OFFSET),
        dt.timedelta(minutes=minutes),
        ReadingKind.CONTROL,
        "IMG_1.JPG",
    )


@pytest.mark.parametrize(
    ("visits", "readings", "disagree"),
    [
        pytest.param([], [], False, id="nothing to read"),
        pytest.param([visit()], [reading_with_error(0)], False, id="visit and reading agree"),
        pytest.param(
            [visit().model_copy(update={"clock_disagrees": True})], [], True, id="visit disagrees"
        ),
        pytest.param([visit(offset=dt.timedelta(hours=1))], [], True, id="visit found it wrong"),
        pytest.param([visit()], [reading_with_error(5)], True, id="only a reading disagrees"),
        pytest.param([], [reading_with_error(-5)], True, id="only a reading behind disagrees"),
    ],
)
def test_the_clocks_disagree_when_a_visit_or_a_reading_shows_a_wrong_clock(
    visits: list[Visit], readings: list[ClockReading], *, disagree: bool
) -> None:
    assert clocks_disagree(visits, readings) is disagree


OTHER_DEPLOYMENT = DeploymentId(uuid.UUID(int=99))
VISIT = CardVisit(
    visit=RETRIEVAL,
    action=VisitAction.RETRIEVAL,
    moment=dt.datetime(2025, 11, 3, 20, 0, tzinfo=dt.UTC),
    camera=CameraId(uuid.UUID(int=1)),
    deployment=DEPLOYMENT,
    deployment_state=DeploymentState.ACTIVE,
    station="CAM03",
)


def run(
    *,
    files: tuple[CardFile, ...] = (),
    readings: tuple[ClockReading, ...] = (),
    disagreement: bool = False,
    setup: frozenset[str] = frozenset(),
    placements: tuple[FilePlacement, ...] = (),
) -> ImportRun:
    """Make the run of an import over the card's files with the given readings."""
    return ImportRun(
        coordinator=PersonId(uuid.UUID(int=1)),
        label="CAM03_R4",
        card_folder="/cards/CAM03_R4",
        confirmation=confirmation(file_placements=placements),
        visit=VISIT,
        deployment=deployment_view(PERIOD),
        card=None,
        new_files=files,
        card_files=files,
        readings=readings,
        disagreement=disagreement,
        setup_files=setup,
    )


def test_a_camera_time_takes_the_deployments_offset() -> None:
    file = invented_file("A.JPG", local(2025, 11, 2, 10, 0))

    assert run().camera_time(file) == dt.datetime(2025, 11, 2, 15, 0, tzinfo=dt.UTC)


def test_a_file_without_a_time_takes_the_date_of_the_file_system() -> None:
    file = invented_file("A.JPG", None)

    assert run().camera_time(file) == dt.datetime(2025, 11, 5, 8, 0, tzinfo=OFFSET)


def test_a_file_belongs_to_the_deployment_of_her_visit_unless_she_placed_it() -> None:
    file = invented_file("DCIM/A.JPG", None)
    placed = FilePlacement(file="DCIM/A.JPG", deployment=OTHER_DEPLOYMENT)

    assert run().placement(file) == DEPLOYMENT
    assert run(placements=(placed,)).placement(file) == OTHER_DEPLOYMENT


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    """Make a camera time of November 2025 at the deployment's offset."""
    return dt.datetime(2025, 11, day, hour, minute, tzinfo=OFFSET)


def test_the_correction_is_the_opposite_of_the_clocks_error() -> None:
    files = (
        invented_file("IMG_1.JPG", local(2025, 11, 2, 12, 0), 1),
        invented_file("IMG_2.JPG", local(2025, 11, 2, 13, 0), 2),
        invented_file("IMG_3.JPG", local(2025, 11, 2, 14, 0), 3),
    )
    readings = (
        ClockReading(at(2, 12), dt.timedelta(hours=2), ReadingKind.CONTROL, "IMG_1.JPG"),
        ClockReading(at(2, 14), dt.timedelta(hours=2), ReadingKind.CONTROL, "IMG_3.JPG"),
    )

    assert run(files=files, readings=readings).clock_error(files[1]) == dt.timedelta(hours=-2)


def test_a_photo_before_the_deployments_start_is_not_a_first_photo_after_the_numbering_breaks() -> (
    None
):
    # Arrange: the clock failed after the first photo, so the second reads 2019, before the
    # deployment's start. Its early time marks a wrong clock and never a right first photo.
    files = (
        invented_file("IMG_1.JPG", local(2025, 11, 2, 8, 0), 1),
        invented_file("IMG_2.JPG", local(2019, 1, 1, 0, 0), 2),
    )
    # Act
    marks = run(files=files, disagreement=True).time_marks(files[1])
    # Assert: the photo stays unconfirmed, so the question of E2 never takes it for a stray file.
    assert not marks.time_confirmed
    assert run(files=files, disagreement=True).time_marks(files[0]).time_confirmed


def test_the_first_files_in_the_numbering_are_confirmed_even_after_the_deployments_start() -> None:
    # A card taken out at a revision (V7) starts after the deployment's start.
    files = (
        invented_file("IMG_1.JPG", local(2025, 10, 20, 8, 0), 1),
        invented_file("IMG_2.JPG", local(2025, 10, 20, 9, 0), 2),
    )

    marks = run(files=files, disagreement=True).time_marks(files[0])

    assert marks.time_confirmed


def test_a_later_photo_stays_unconfirmed_while_a_reading_disagrees() -> None:
    files = (
        invented_file("IMG_1.JPG", local(2025, 11, 2, 9, 0), 1),
        invented_file("IMG_2.JPG", local(2025, 11, 2, 8, 0), 2),
    )

    assert not run(files=files, disagreement=True).time_marks(files[1]).time_confirmed
    assert run(files=files, disagreement=False).time_marks(files[1]).time_confirmed


def test_a_photo_that_a_pair_corrected_is_confirmed() -> None:
    files = (
        invented_file("IMG_1.JPG", local(2025, 11, 2, 12, 0), 1),
        invented_file("IMG_2.JPG", local(2025, 11, 2, 11, 0), 2),
        invented_file("IMG_3.JPG", local(2025, 11, 2, 14, 0), 3),
    )
    readings = (
        ClockReading(at(2, 12), dt.timedelta(hours=2), ReadingKind.CONTROL, "IMG_1.JPG"),
        ClockReading(at(2, 14), dt.timedelta(hours=2), ReadingKind.CONTROL, "IMG_3.JPG"),
    )

    marks = run(files=files, readings=readings, disagreement=True).time_marks(files[1])

    assert marks.time_confirmed
    assert not marks.time_unrecoverable


def test_the_files_of_a_frozen_clock_are_unrecoverable_and_never_confirmed() -> None:
    # Arrange: E4 in small. The installation photo reads right, three photos read 1 January 2019
    # at 00:00, and the last of them is the arrival photo that she confirmed for a visit at 10:00.
    files = (
        invented_file("IMG_1.JPG", local(2025, 11, 2, 9, 15), 1),
        invented_file("IMG_2.JPG", local(2025, 11, 2, 12, 0), 2),
        invented_file("IMG_3.JPG", local(2019, 1, 1, 0, 0), 3),
        invented_file("IMG_4.JPG", local(2019, 1, 1, 0, 0), 4),
        invented_file("IMG_5.JPG", local(2019, 1, 1, 0, 0), 5),
    )
    visit_moment = at(3, 10)
    frozen = dt.datetime(2019, 1, 1, tzinfo=OFFSET)
    readings = (
        ClockReading(at(2, 9, 15), dt.timedelta(0), ReadingKind.CONTROL, "IMG_1.JPG"),
        ClockReading(frozen, frozen - visit_moment, ReadingKind.ARRIVAL, "IMG_5.JPG"),
    )
    arrived = run(files=files, readings=readings, disagreement=True)
    # Act
    marks = {file.file: arrived.time_marks(file) for file in files}
    # Assert: the two frozen photos keep their camera time, and only the arrival photo moves.
    for name in ("IMG_3.JPG", "IMG_4.JPG"):
        assert marks[name].time_unrecoverable
        assert not marks[name].time_confirmed
        assert arrived.clock_error(next(f for f in files if f.file == name)) == dt.timedelta(0)
    assert marks["IMG_2.JPG"].time_confirmed
    assert not marks["IMG_2.JPG"].time_unrecoverable
    assert marks["IMG_5.JPG"].time_confirmed
    assert arrived.clock_error(files[4]) == visit_moment - frozen


def test_a_file_without_a_time_shows_the_time_plan_that_the_counter_wrapped() -> None:
    # Arrange: counter 0001 repeats only through 10010001, which has no readable time, so the
    # timed names alone hide the wrap and put the team's 11030001 first (MI16).
    folder = "DCIM/100MEDIA"
    files = (
        invented_file(f"{folder}/10010001.JPG", None, 1),
        *(
            invented_file(
                f"{folder}/1001{counter:04d}.JPG", local(2025, 10, 1, 8, counter), counter
            )
            for counter in range(2, 6)
        ),
        invented_file(f"{folder}/11030001.JPG", local(2025, 11, 3, 15, 0), 6),
    )
    readings = (
        ClockReading(
            dt.datetime(2025, 10, 1, 8, 2, tzinfo=OFFSET),
            dt.timedelta(0),
            ReadingKind.CONTROL,
            f"{folder}/10010002.JPG",
        ),
        ClockReading(at(3, 15), dt.timedelta(0), ReadingKind.CONTROL, f"{folder}/11030001.JPG"),
    )
    imported = run(files=files, readings=readings, disagreement=True)

    # Act
    marks = {file.file: imported.time_marks(file) for file in files}

    # Assert: in the order of camera times, the pair of one error confirms the three photos
    # between its readings, and the untimed file stays unconfirmed (UC-14 E4.3, E5.2).
    for counter in (3, 4, 5):
        assert marks[f"{folder}/1001{counter:04d}.JPG"].time_confirmed
    assert not marks[f"{folder}/10010001.JPG"].time_confirmed


def test_a_file_without_a_time_of_its_own_is_unrecoverable_and_never_confirmed() -> None:
    # The date of the file system is when the copy was made, no time the camera wrote, so even a
    # card with no disagreeing reading leaves the file unconfirmed (UC-14 E5.2).
    marks = run().time_marks(invented_file("A.JPG", None))

    assert marks.time_unrecoverable
    assert not marks.time_confirmed


def test_a_named_arrival_or_control_photo_is_marked_camera_setup() -> None:
    marked = run(setup=frozenset({"A.JPG"}))

    assert marked.time_marks(invented_file("A.JPG", local(2025, 11, 2))).marked_camera_setup
    assert not marked.time_marks(invented_file("B.JPG", local(2025, 11, 2))).marked_camera_setup
