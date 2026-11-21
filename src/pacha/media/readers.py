"""The readers of Media: one reader for each family of file formats, behind one interface.

Pillow reads JPEG, PNG, TIFF, BMP and WebP photos, pillow-heif reads HEIC photos, and PyAV reads
every video format that FFmpeg reads (D-1048). A file that no reader opens is kept and marked
unreadable with its reason, and so is a recording that holds only sound (D-1052); the import keeps
each such file as an unreadable video, so it reads as a clip. A new family of formats takes one
reader and its lines in the table PHOTO_READERS (C13 of D-1066).

Each reader takes a file's bytes, which Media has already read whole for the Rust digests, so a
file leaves the card once.
"""

import datetime as dt
import io
import math
import re
from collections.abc import Callable, Iterator, Mapping
from fractions import Fraction
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Final, Protocol

import av
import av.container
import pillow_heif
from av.rational import AVRational
from PIL import ExifTags, Image

from pacha.media.card_files import CameraTags, FileReading
from pacha.shared_kernel.enumerations import MediaKind, UnreadableReason


class FileReader(Protocol):
    """The one interface of every reader, so the import never asks which library reads a file."""

    def read(self, content: bytes) -> FileReading:
        """Reads what a file shows and what its camera wrote into it.

        Args:
            content: The whole file, as the card holds it.

        Returns:
            The file's kind, time, length, camera tags, GPS mark and any reason it is unreadable.
        """


# Pillow and pillow-heif raise these for a file they cannot identify, a broken header or a file
# cut short; the reader turns each into an unreadable mark, because no file is dropped (D-1048).
_PHOTO_ERRORS: Final = (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError)
_EXIF_TIME: Final = re.compile(r"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}")
_EXIF_TIME_LENGTH: Final = 19
_MICROSECOND_DIGITS: Final = 6
# A clip's metadata names a GPS position under one of these keys: MP4 and 3GP write
# «location», a phone writes Apple's key, and some muxers add the language to the key.
_CLIP_LOCATION_KEYS: Final = (
    "location",
    "location-eng",
    "com.apple.quicktime.location.iso6709",
)
_CLIP_MAKE_KEYS: Final = ("make", "com.apple.quicktime.make")
_CLIP_MODEL_KEYS: Final = ("model", "com.apple.quicktime.model")
_ISO_6709: Final = re.compile(r"^\s*([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)")
_CLOCK: Final = re.compile(r"\d{1,2}:\d{2}")
_BOX_HEADER: Final = 8
_LONG_BOX_HEADER: Final = 16


def tag_text(value: object) -> str | None:
    """Turns a text tag into clean text, or None when the camera left it empty.

    Cameras pad text tags with spaces or NUL bytes, and a few write them as bytes.

    Args:
        value: The tag's value, as Pillow or PyAV gives it.

    Returns:
        The text without padding, or None for an empty tag or a value that is no text.
    """
    if isinstance(value, bytes):
        value = value.decode("ascii", errors="ignore")
    if not isinstance(value, str):
        return None
    text = value.strip(" \x00\t\r\n")
    return text or None


def exif_time(date_time: str | None, sub_seconds: str | None = None) -> dt.datetime | None:
    """Reads an EXIF time, such as ``2025:05:16 14:11:02``, as the camera's clock showed it.

    The camera writes its clock's local time without a time zone, so the time stays without
    one; the import corrects the clock's error later (D-1036). A burst writes the fraction of a
    second apart, which keeps its photos in order.

    Args:
        date_time: The EXIF date and time text.
        sub_seconds: The digits of the fraction of a second, such as ``37`` for 0.37 s.

    Returns:
        The time, or None when the text holds no valid date and time, such as the
        ``0000:00:00 00:00:00`` of a camera that never had its clock set.
    """
    if date_time is None or _EXIF_TIME.fullmatch(date_time[:_EXIF_TIME_LENGTH]) is None:
        return None
    try:
        # EXIF separates the date's parts with colons, and ISO 8601 with hyphens.
        time = dt.datetime.fromisoformat(date_time[:_EXIF_TIME_LENGTH].replace(":", "-", 2))
    except ValueError:
        return None
    if sub_seconds and sub_seconds.isascii() and sub_seconds.isdigit():
        digits = sub_seconds[:_MICROSECOND_DIGITS].ljust(_MICROSECOND_DIGITS, "0")
        time = time.replace(microsecond=int(digits))
    return time


def clip_time(text: str | None) -> dt.datetime | None:
    """Reads a clip's own start time as local time, as D-260 asks.

    MP4 marks its time as UTC, but a camera trap writes its clock's local time there, so the
    reader keeps the written clock time and drops the zone (D-260, Q28). A date without a time
    of day is no start time.

    Args:
        text: The clip's ``creation_time`` or ``date`` text, such as
            ``2025-05-16T14:11:02.000000Z``.

    Returns:
        The start time without a time zone, or None when the text holds no date and time.
    """
    if text is None or _CLOCK.search(text) is None:
        return None
    try:
        time = dt.datetime.fromisoformat(text.strip())
    except ValueError:
        return None
    return time.replace(tzinfo=None)


def clip_length(
    stream_duration: int | None,
    time_base: Fraction | None,
    container_duration: int | None,
) -> dt.timedelta | None:
    """Gives a clip's length from its video stream, or else from its container.

    Args:
        stream_duration: The video stream's length, in units of its time base.
        time_base: The length of one unit of the stream, in seconds.
        container_duration: The container's length, in microseconds, as FFmpeg gives it.

    Returns:
        The clip's length, or None when neither the stream nor the container gives a length
        above zero.
    """
    if stream_duration is not None and time_base is not None and stream_duration * time_base > 0:
        return dt.timedelta(seconds=float(stream_duration * time_base))
    if container_duration is not None and container_duration > 0:
        return dt.timedelta(microseconds=container_duration)
    return None


def has_position(latitude: object, longitude: object) -> bool:
    """Tells whether an EXIF latitude and longitude hold a position.

    A camera without a GPS receiver may still write a GPS block with zero degrees, zero minutes
    and zero seconds. That block holds no position, so it does not send the photo to the
    coordinators' folder (QA-0, D-355).

    Args:
        latitude: The GPSLatitude tag: degrees, minutes and seconds.
        longitude: The GPSLongitude tag: degrees, minutes and seconds.

    Returns:
        True when either coordinate has a part that is a number other than zero.
    """
    return _has_nonzero_part(latitude) or _has_nonzero_part(longitude)


def _has_nonzero_part(coordinate: object) -> bool:
    if not isinstance(coordinate, tuple):
        return False
    for part in coordinate:
        try:
            value = float(part)
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if value != 0 and not math.isnan(value):
            return True
    return False


def iso_6709_has_position(text: str | None) -> bool:
    """Tells whether a clip's ISO 6709 location, such as ``+10.5000-075.2500/``, is a position.

    As for photos, a latitude and longitude of zero hold no position.

    Args:
        text: The location text that the clip's metadata holds.

    Returns:
        True when the text starts with a latitude and a longitude that are not both zero.
    """
    if text is None:
        return False
    match = _ISO_6709.match(text)
    if match is None:
        return False
    return float(match.group(1)) != 0 or float(match.group(2)) != 0


def iso_media_ends_early(content: bytes) -> bool:
    """Tells whether an MP4, MOV or 3GP file ends before its camera finished writing it.

    These formats store their media in boxes, each led by its size and its type, and the camera
    writes the index box «moov» last. A battery that dies mid-clip leaves a box that runs past
    the end of the file, or a file without its index, and FFmpeg then cannot open it at all
    (UC-14 E6).

    Args:
        content: The whole file.

    Returns:
        True when the file starts as such a file and either a box runs past its end or the index
        box is missing.
    """
    if content[4:8] != b"ftyp":
        return False
    offset = 0
    found_index = False
    while offset + _BOX_HEADER <= len(content):
        size = int.from_bytes(content[offset : offset + 4], "big")
        header = _BOX_HEADER
        if size == 1:
            size = int.from_bytes(content[offset + 8 : offset + _LONG_BOX_HEADER], "big")
            header = _LONG_BOX_HEADER
        elif size == 0:
            size = len(content) - offset
        if size < header:
            return False
        found_index = found_index or content[offset + 4 : offset + 8] == b"moov"
        if offset + size > len(content):
            return True
        offset += size
    return not found_index


def _reading_from_exif(exif: Image.Exif) -> FileReading:
    details = exif.get_ifd(ExifTags.IFD.Exif)
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    time = exif_time(
        tag_text(details.get(ExifTags.Base.DateTimeOriginal)),
        tag_text(details.get(ExifTags.Base.SubsecTimeOriginal)),
    )
    # Cameras that leave the original time empty still write the time of the file.
    time = time or exif_time(tag_text(details.get(ExifTags.Base.DateTimeDigitized)))
    time = time or exif_time(tag_text(exif.get(ExifTags.Base.DateTime)))
    camera = CameraTags(
        make=tag_text(exif.get(ExifTags.Base.Make)),
        model=tag_text(exif.get(ExifTags.Base.Model)),
        serial_number=tag_text(details.get(ExifTags.Base.BodySerialNumber)),
    )
    return FileReading(
        kind=MediaKind.STILL,
        time=time,
        duration=None,
        camera=camera,
        carries_gps=has_position(
            gps.get(ExifTags.GPS.GPSLatitude), gps.get(ExifTags.GPS.GPSLongitude)
        ),
        unreadable=None,
    )


def _tags_of(load_exif: Callable[[], Image.Exif]) -> FileReading:
    """Reads a photo's EXIF tags, or none when its EXIF block is damaged.

    A damaged block loses the photo its time and camera tags, while its pixels may still show,
    so the reader goes on to decode the photo; the import then asks for its time (UC-14 E5).
    """
    try:
        return _reading_from_exif(load_exif())
    except _PHOTO_ERRORS:
        return FileReading(
            kind=MediaKind.STILL,
            time=None,
            duration=None,
            camera=CameraTags(),
            carries_gps=False,
            unreadable=None,
        )


def _heif_exif(heif: pillow_heif.HeifFile) -> Image.Exif:
    exif = Image.Exif()
    raw_exif = heif.info.get("exif")
    if isinstance(raw_exif, bytes):
        exif.load(raw_exif)
    return exif


def _decode_reduced(image: Image.Image) -> None:
    """Decodes the whole photo, at an eighth of its size where the format allows it.

    A JPEG decodes at an eighth of its size about ten times faster and still reads every byte,
    so a photo cut short fails here; the other formats decode whole.
    """
    image.draft("RGB", (max(1, image.width // 8), max(1, image.height // 8)))
    image.load()


class PillowReader:
    """Reads the JPEG, PNG, TIFF, BMP and WebP photos of a card with Pillow (D-1048)."""

    def read(self, content: bytes) -> FileReading:
        """Reads a photo's EXIF tags, then decodes it to prove that it shows.

        Args:
            content: The whole file.

        Returns:
            The photo's reading; a photo that Pillow cannot open or decode is unreadable.
        """
        try:
            image = Image.open(io.BytesIO(content))
        except _PHOTO_ERRORS:
            return FileReading.unread(MediaKind.STILL, UnreadableReason.FORMAT_NOT_READ)
        with image:
            # A photo cut short still holds the tags at its start, so they are read first.
            tags = _tags_of(image.getexif)
            try:
                _decode_reduced(image)
            except _PHOTO_ERRORS:
                return _with_reason(tags, UnreadableReason.FORMAT_NOT_READ)
        return tags


class HeifReader:
    """Reads the HEIC photos of a card, which phones take, with pillow-heif (D-1048)."""

    def read(self, content: bytes) -> FileReading:
        """Reads a HEIC photo's EXIF tags, then decodes it to prove that it shows.

        Args:
            content: The whole file.

        Returns:
            The photo's reading; a photo that pillow-heif cannot open or decode is unreadable.
        """
        try:
            heif = pillow_heif.open_heif(io.BytesIO(content))
        except _PHOTO_ERRORS:
            return FileReading.unread(MediaKind.STILL, UnreadableReason.FORMAT_NOT_READ)
        tags = _tags_of(lambda: _heif_exif(heif))
        try:
            # Reading the pixels decodes the photo, and a photo cut short fails here.
            _ = heif.data
        except _PHOTO_ERRORS:
            return _with_reason(tags, UnreadableReason.FORMAT_NOT_READ)
        return tags


def _with_reason(reading: FileReading, reason: UnreadableReason) -> FileReading:
    return FileReading(
        kind=reading.kind,
        time=reading.time,
        duration=reading.duration,
        camera=reading.camera,
        carries_gps=reading.carries_gps,
        unreadable=reason,
    )


def _first_text(metadata: Mapping[str, str], keys: tuple[str, ...]) -> str | None:
    return next((text for key in keys if (text := tag_text(metadata.get(key)))), None)


def _clip_metadata(container: av.container.InputContainer) -> dict[str, str]:
    """Gathers the tags of the container and of its first video stream, by lower-case key.

    Matroska writes its keys in capitals, and some cameras write the time on the stream only;
    the container's tags win where both hold a key.
    """
    metadata: dict[str, str] = {}
    for stream in container.streams.video[:1]:
        metadata.update({key.lower(): value for key, value in stream.metadata.items()})
    metadata.update({key.lower(): value for key, value in container.metadata.items()})
    return metadata


class DemuxedPacket(Protocol):
    """What the check of a clip's end reads from each packet that FFmpeg demuxes."""

    @property
    def size(self) -> int:
        """The packet's bytes; the empty packet at the end only flushes the decoder."""

    @property
    def is_corrupt(self) -> bool:
        """Whether FFmpeg read fewer bytes than the packet's index promised."""


def ends_before_last_frame(packets: Iterator[DemuxedPacket], frames: int) -> bool:
    """Tells whether a clip's video ends before the last frame that its index promises (UC-14 E6).

    Each check below finds a cut that the others miss. A cut between two packets leaves fewer
    packets than the index of an MP4, MOV, 3GP or AVI promises. A cut inside the last packet
    leaves every packet there, and FFmpeg marks the short one corrupt. FFmpeg may also stop with
    an error at a packet it cannot read, and a clip in a format without a frame count, such as
    MTS, then has no other check.

    Args:
        packets: The packets of the clip's video, as FFmpeg demuxes them without decoding.
        frames: The frames that the clip's index promises, or 0 for a format without an index.

    Returns:
        True when a packet is corrupt, when FFmpeg stops with an error, or when fewer packets
        arrive than the index promises.
    """
    whole_packets = 0
    try:
        for packet in packets:
            if packet.size == 0:
                continue
            if packet.is_corrupt:
                return True
            whole_packets += 1
    except av.FFmpegError:
        return True
    return frames > whole_packets


def _decodes_a_frame(content: bytes) -> bool:
    """Tells whether FFmpeg decodes the clip's first frame, so that a person can watch it."""
    try:
        with av.open(io.BytesIO(content), mode="r") as container:
            frame = next(container.decode(video=0), None)
    except av.FFmpegError:
        return False
    return frame is not None


class PyAvReader:
    """Reads the clips of a card in every video format that FFmpeg reads, with PyAV (D-1048).

    The reader also takes every file whose name no photo reader claims, because FFmpeg finds a
    format from the file's bytes. A file it cannot open, or one that shows no picture, is
    unreadable, and a recording of sound alone is marked so (D-1052).
    """

    def read(self, content: bytes) -> FileReading:
        """Reads a clip's tags and length, then checks that it ends where its index says.

        Args:
            content: The whole file.

        Returns:
            The clip's reading, or an unreadable reading with its reason.
        """
        try:
            container = av.open(io.BytesIO(content), mode="r")
        except av.FFmpegError:
            return _unopened(content)
        with container:
            if container.streams.video:
                reading = _clip_reading(container)
            elif container.streams.audio:
                # Version 1.0 shows no sound alone, and the import keeps the recording as an
                # unreadable video, so it reads as a clip (D-1052, UC-14 E6.1).
                return FileReading.unread(MediaKind.CLIP, UnreadableReason.SOUND_ONLY)
            else:
                return _unopened(content)
        if reading.unreadable is None and not _decodes_a_frame(content):
            return _with_reason(reading, UnreadableReason.FORMAT_NOT_READ)
        return reading


def _fraction(rational: AVRational) -> Fraction | None:
    """Turns PyAV's time base into a fraction, or None for one without a unit."""
    if rational.denominator == 0:
        return None
    return Fraction(rational.numerator, rational.denominator)


def _unopened(content: bytes) -> FileReading:
    """Gives the reading of a file from which FFmpeg opens no stream.

    The import keeps every file that no reader opens as an unreadable video, so the file reads
    as a clip (UC-14 E6.1). A clip cut before its index is told apart by its reason.
    """
    if iso_media_ends_early(content):
        return FileReading.unread(MediaKind.CLIP, UnreadableReason.ENDS_BEFORE_LAST_FRAME)
    return FileReading.unread(MediaKind.CLIP, UnreadableReason.FORMAT_NOT_READ)


def _clip_reading(container: av.container.InputContainer) -> FileReading:
    stream = container.streams.video[0]
    metadata = _clip_metadata(container)
    time = clip_time(metadata.get("creation_time")) or clip_time(metadata.get("date"))
    return FileReading(
        kind=MediaKind.CLIP,
        time=time,
        duration=clip_length(stream.duration, _fraction(stream.time_base), container.duration),
        camera=CameraTags(
            make=_first_text(metadata, _CLIP_MAKE_KEYS),
            model=_first_text(metadata, _CLIP_MODEL_KEYS),
        ),
        carries_gps=any(iso_6709_has_position(metadata.get(key)) for key in _CLIP_LOCATION_KEYS),
        unreadable=(
            UnreadableReason.ENDS_BEFORE_LAST_FRAME
            if ends_before_last_frame(container.demux(stream), stream.frames)
            else None
        ),
    )


PILLOW_READER: Final = PillowReader()
HEIF_READER: Final = HeifReader()
PYAV_READER: Final = PyAvReader()

PHOTO_READERS: Final[Mapping[str, FileReader]] = MappingProxyType(
    {
        ".jpg": PILLOW_READER,
        ".jpeg": PILLOW_READER,
        ".png": PILLOW_READER,
        ".tif": PILLOW_READER,
        ".tiff": PILLOW_READER,
        ".bmp": PILLOW_READER,
        ".webp": PILLOW_READER,
        ".heic": HEIF_READER,
        ".heif": HEIF_READER,
    }
)
"""The photo reader of each file extension, in lower case; every other file goes to PyAV."""

CLIP_EXTENSIONS: Final = frozenset(
    {".3gp", ".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mts", ".webm", ".wmv"}
)
"""The extensions of the clips that cameras write, in lower case, which PyAV reads (MR8).

An archive's tree reads them to tell a camera's file from a spreadsheet or a note (MI24).
"""


def reader_for(file_name: str) -> FileReader:
    """Chooses the reader of a file by its extension, in any letter case.

    Args:
        file_name: The file's name, such as ``IMG_0042.JPG``.

    Returns:
        The photo reader of the extension, or the PyAV reader for every other file.
    """
    return PHOTO_READERS.get(PurePosixPath(file_name).suffix.lower(), PYAV_READER)
