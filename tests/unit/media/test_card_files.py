"""Unit tests of the values that Media reads from a card folder: the digests and one card file."""

import datetime as dt
import hashlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CameraTags, CardFile, FileReading, MediaDigests
from pacha.shared_kernel.dtos import FileView
from pacha.shared_kernel.enumerations import FileProblem, MediaKind, UnreadableReason

TIME = dt.datetime.fromisoformat("2025-05-16T14:11:02")
FILE_SYSTEM_TIME = dt.datetime.fromisoformat("2025-05-20T09:30:00")


def _card_file(
    kind: MediaKind, time: dt.datetime | None, duration: dt.timedelta | None
) -> CardFile:
    return CardFile(
        file="DCIM/100MEDIA/CLIP_0002.AVI",
        file_name="CLIP_0002.AVI",
        size_bytes=1_024,
        file_system_time=FILE_SYSTEM_TIME,
        digests=MediaDigests.of(b"invented clip"),
        reading=FileReading(
            kind=kind,
            time=time,
            duration=duration,
            camera=CameraTags(make="ACME"),
            carries_gps=False,
            unreadable=None,
        ),
    )


@given(st.binary(max_size=2_000))
def test_the_fingerprint_is_the_sha_256_of_the_bytes_in_hexadecimal(content: bytes) -> None:
    digests = MediaDigests.of(content)

    assert digests.fingerprint == hashlib.sha256(content).hexdigest()
    assert (digests.sha1, digests.md5) == (
        hashlib.sha1(content).digest(),  # noqa: S324 -- Google Drive reports SHA-1, so PACHA compares it.
        hashlib.md5(content).digest(),  # noqa: S324 -- Google Drive reports MD5, so PACHA compares it.
    )


@pytest.mark.parametrize("field", ["sha256", "sha1", "md5", "quick_xor"])
def test_digests_of_the_wrong_length_are_refused(field: str) -> None:
    lengths = {"sha256": 32, "sha1": 20, "md5": 16, "quick_xor": 20}
    digests = {name: bytes(length) for name, length in lengths.items()}
    digests[field] = bytes(lengths[field] - 1)

    with pytest.raises(ValueError, match="digest lengths"):
        MediaDigests(**digests)


def test_a_still_ends_when_it_was_taken() -> None:
    assert _card_file(MediaKind.STILL, TIME, None).end == TIME


def test_a_clip_ends_at_its_start_plus_its_length() -> None:
    card_file = _card_file(MediaKind.CLIP, TIME, dt.timedelta(seconds=15.2))

    assert card_file.end == TIME + dt.timedelta(seconds=15.2)


def test_a_clip_without_a_length_has_no_known_end() -> None:
    assert _card_file(MediaKind.CLIP, TIME, None).end is None


def test_a_file_without_a_time_has_no_end_and_asks_the_coordinator() -> None:
    card_file = _card_file(MediaKind.STILL, None, None)

    assert card_file.end is None
    assert card_file.problem is FileProblem.NO_READABLE_TIME


def test_a_file_with_a_time_shows_no_problem_of_its_own() -> None:
    assert _card_file(MediaKind.CLIP, TIME, None).problem is None


def test_the_window_sees_the_five_fields_of_the_file() -> None:
    card_file = _card_file(MediaKind.STILL, None, None)

    assert card_file.file_view() == FileView(
        file="DCIM/100MEDIA/CLIP_0002.AVI",
        file_name="CLIP_0002.AVI",
        size_bytes=1_024,
        time=None,
        problem=FileProblem.NO_READABLE_TIME,
    )


def test_an_unopened_file_reads_as_nothing_but_its_reason() -> None:
    reading = FileReading.unread(MediaKind.CLIP, UnreadableReason.SOUND_ONLY)

    assert reading == FileReading(
        kind=MediaKind.CLIP,
        time=None,
        duration=None,
        camera=CameraTags(),
        carries_gps=False,
        unreadable=UnreadableReason.SOUND_ONLY,
    )
