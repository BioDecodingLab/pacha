"""The rules that shape what Media's queries on media answer (UC-02, UC-13, UC-29, UC-45)."""

import dataclasses
import datetime as dt
import uuid
from pathlib import PurePosixPath

import pytest

from pacha.media.domain import Card, CardMedium
from pacha.media.media_queries import reading_problem, sequence_problem, summary_status, time_bounds
from pacha.shared_kernel.dtos import MediaTimeBounds
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    FileState,
    MediaFileStatus,
    MediaKind,
    MediaProblem,
)
from pacha.shared_kernel.identifiers import CardId, DeploymentId, PersonId, VisitId
from pacha.shared_kernel.values import Interval
from tests.support.media_world import invented_file

_FIRST = dt.datetime(2025, 10, 5, 10, 0, tzinfo=dt.UTC)
_CARD_A = CardId(uuid.UUID(int=1))
_CARD_B = CardId(uuid.UUID(int=2))
_GONE_CARD = CardId(uuid.UUID(int=0))
_LABELS = {_CARD_A: "CAM03_R1", _CARD_B: "CAM03_R2"}


@pytest.mark.parametrize(
    ("state", "held", "status"),
    [
        (FileState.ERASED, True, MediaFileStatus.ERASED),
        (FileState.ERASED, False, MediaFileStatus.ERASED),
        (FileState.IN_THE_RECYCLE_BIN, True, MediaFileStatus.IN_RECYCLE_BIN),
        (FileState.IN_THE_RECYCLE_BIN, False, MediaFileStatus.IN_RECYCLE_BIN),
        (FileState.UNREADABLE, True, MediaFileStatus.DAMAGED),
        (FileState.UNREADABLE, False, MediaFileStatus.DAMAGED),
        (FileState.AVAILABLE, True, None),
        (FileState.AVAILABLE, False, MediaFileStatus.NOT_ON_THIS_COMPUTER),
        (FileState.LOST, False, MediaFileStatus.NOT_ON_THIS_COMPUTER),
        (FileState.UNVERIFIED, True, None),
    ],
)
def test_a_medium_says_why_this_computer_cannot_show_it(
    state: FileState, *, held: bool, status: MediaFileStatus | None
) -> None:
    assert summary_status(state, held=held) is status


@pytest.mark.parametrize(
    ("state", "held", "problem"),
    [
        (FileState.AVAILABLE, True, None),
        (FileState.AVAILABLE, False, MediaProblem.NOT_ON_THIS_COMPUTER),
        (FileState.IN_THE_RECYCLE_BIN, True, MediaProblem.NOT_ON_THIS_COMPUTER),
        (FileState.UNVERIFIED, True, MediaProblem.UNVERIFIED),
        (FileState.UNREADABLE, True, MediaProblem.UNREADABLE),
        (FileState.LOST, True, MediaProblem.MARKED_LOST),
        (FileState.ERASED, False, MediaProblem.ERASED),
        (FileState.RETAINED, True, MediaProblem.RETAINED),
    ],
)
def test_only_an_available_medium_with_its_file_reads_for_a_training(
    state: FileState, *, held: bool, problem: MediaProblem | None
) -> None:
    assert reading_problem(state, held=held) is problem


@pytest.mark.parametrize(
    ("state", "problem"),
    [
        (FileState.UNVERIFIED, MediaProblem.UNVERIFIED),
        (FileState.UNREADABLE, MediaProblem.UNREADABLE),
        (FileState.AVAILABLE, None),
        (FileState.LOST, None),
        (FileState.IN_THE_RECYCLE_BIN, None),
        (FileState.ERASED, None),
        (FileState.RETAINED, None),
    ],
)
def test_only_an_unverified_or_unreadable_medium_keeps_its_sequence_out(
    state: FileState, problem: MediaProblem | None
) -> None:
    assert sequence_problem(state) is problem


def _medium(taken: dt.datetime, *, confirmed: bool = True) -> CardMedium:
    """Make one invented photo, taken at an instant, in a deployment of an invented card."""
    deployment = DeploymentId(uuid.UUID(int=31))
    card = Card.create(
        "CAM03_R1",
        dt.timedelta(seconds=30),
        deployment,
        VisitId(uuid.UUID(int=51)),
        period=Interval(_FIRST, None),
    )
    return CardMedium.create(
        invented_file("DCIM/IMG_0001.JPG", None, seed=1),
        card,
        deployment,
        PersonId(uuid.UUID(int=1)),
        _FIRST,
        CaptureMethod.ACTIVITY_DETECTION,
        taken,
        taken,
        FileState.AVAILABLE,
        time_confirmed=confirmed,
        time_unrecoverable=False,
        marked_camera_setup=False,
        store_path=PurePosixPath("CAM03_R1/DCIM/IMG_0001.JPG"),
    )


def _photo(minutes: int, *, confirmed: bool, card: CardId = _CARD_A, name: str = "a") -> CardMedium:
    return dataclasses.replace(
        _medium(_FIRST + dt.timedelta(minutes=minutes), confirmed=confirmed),
        card=card,
        store_path=PurePosixPath(f"{card}/{name}.JPG"),
    )


def test_a_later_photo_with_an_unconfirmed_time_sets_no_last_confirmed_time() -> None:
    media = [
        _photo(0, confirmed=True),
        _photo(5, confirmed=True, name="b"),
        _photo(90, confirmed=False, name="c"),
    ]

    bounds = time_bounds(media, _LABELS)

    assert bounds.first_medium_time == _FIRST
    assert bounds.last_confirmed_medium_time == _FIRST + dt.timedelta(minutes=5)
    assert bounds.card == "CAM03_R1"


def test_a_photo_with_an_unconfirmed_time_sets_no_first_time() -> None:
    media = [_photo(0, confirmed=False), _photo(5, confirmed=True, name="b")]

    bounds = time_bounds(media, _LABELS)

    assert bounds.first_medium_time == _FIRST + dt.timedelta(minutes=5)


def test_two_media_at_the_last_time_name_the_card_of_the_smallest_path() -> None:
    media = [
        _photo(5, confirmed=True, card=_CARD_B, name="z"),
        _photo(5, confirmed=True, card=_CARD_A, name="y"),
    ]

    bounds = time_bounds(media, _LABELS)

    # The paths start with the card's identifier, so card A's path sorts first.
    assert bounds.card == "CAM03_R1"


def test_a_photo_whose_card_has_no_label_sets_no_bound() -> None:
    # Only its erasure keeps the photo of a cancelled import, whose card left (UC-14 V15.3).
    media = [
        _photo(-5, confirmed=True, card=_GONE_CARD),
        _photo(0, confirmed=True, name="b"),
        _photo(0, confirmed=True, card=_GONE_CARD, name="c"),
        _photo(5, confirmed=True, card=_GONE_CARD, name="d"),
    ]

    bounds = time_bounds(media, _LABELS)

    assert bounds == MediaTimeBounds(
        first_medium_time=_FIRST, last_confirmed_medium_time=_FIRST, card="CAM03_R1"
    )


def test_a_deployment_without_a_confirmed_time_has_empty_bounds() -> None:
    bounds = time_bounds([_photo(0, confirmed=False)], _LABELS)

    assert (bounds.first_medium_time, bounds.last_confirmed_medium_time, bounds.card) == (
        None,
        None,
        None,
    )


def test_a_deployment_without_media_has_empty_bounds() -> None:
    bounds = time_bounds([], {})

    assert (bounds.first_medium_time, bounds.last_confirmed_medium_time, bounds.card) == (
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("kind", "instant", "fits"),
    [
        (MediaKind.CLIP, None, True),
        (MediaKind.CLIP, dt.timedelta(0), True),
        (MediaKind.CLIP, dt.timedelta(seconds=15), True),
        (MediaKind.CLIP, dt.timedelta(seconds=15, microseconds=1), False),
        (MediaKind.CLIP, dt.timedelta(seconds=-1), False),
        (MediaKind.STILL, None, True),
        (MediaKind.STILL, dt.timedelta(0), False),
    ],
)
def test_only_a_clip_takes_an_instant_within_its_length(
    kind: MediaKind, instant: dt.timedelta | None, *, fits: bool
) -> None:
    medium = dataclasses.replace(
        _medium(_FIRST),
        kind=kind,
        # A still carries a length here too, so only its kind refuses the instant.
        duration=dt.timedelta(seconds=15),
    )

    assert medium.check_instant(instant) is fits
