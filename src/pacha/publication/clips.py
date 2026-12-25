"""Copy a clip without its tags and, where the rules say so, without its sound (UC-11 main.4, V1).

A clip can say where it was filmed in more places than a still: in the tags of its container and
of its streams, in a track or an attached picture of its own, and in notes inside its picture
stream. No GPS data may leave in a package, from a clip as from a still (D-354, D-355). So
``write_clip_copy`` builds a new file and takes into it only the pictures and, where allowed, the
sound (D-1006). PACHA's own file stays as it is. The copy moves each picture and each piece of
sound as recorded and encodes nothing, so no image changes. PyAV, with FFmpeg's libraries under
the LGPL, does the work (D-1048).

Two places inside a stream can also hold a position, so each needs a cut of its own:

- The picture stream: H.264 and H.265 keep user data in SEI units, which ``picture_notes`` cuts,
  and each frame of Motion JPEG is a JPEG, which loses its tag segments as a still does.
- The stream's header, which FFmpeg calls extradata and copies apart from the packets.

``clip_holds_gps`` then tells whether a file may leave, and the scan of a package asks it too.
"""

import mmap
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import Final

import av
import av.container
import av.stream

from pacha.publication.gps import XMP_POSITION_WORDS
from pacha.publication.picture_notes import (
    SEI_CODECS,
    header_without_user_data,
    packet_without_user_data,
)
from pacha.shared_kernel.jpeg import without_tag_segments

# FFmpeg's AVI reader takes the chunk «strd» of a stream into its header, where a camera writes
# an EXIF block, GPS data included, after this mark.
_EXIF_MARK: Final = b"AVIF"
# A tag of a place names it so: «location», «location-eng», «com.apple.quicktime.location.ISO6709».
_PLACE_WORDS: Final = ("location", "gps")
_QUICKTIME: Final[Mapping[str, str]] = MappingProxyType({".mov": "mov", ".3gp": "3gp"})

type _Packet = av.Packet[av.stream.Stream]
type _Cut = Callable[[_Packet], _Packet]
"""What leaves of one packet."""


class UnreadableClipError(ValueError):
    """FFmpeg cannot read the clip or write its copy, so nobody can tell what the clip holds."""


def write_clip_copy(source: Path, target: Path, *, keeps_sound: bool) -> None:
    """Write a clip's pictures, and its sound where allowed, into a new file with no tags.

    The copy keeps the clip's own container where it can. An MP4 whose sound is in a form that
    MP4 refuses, such as µ-law, goes into QuickTime's container, which holds it.

    Args:
        source: The clip as PACHA keeps it.
        target: Where the copy goes, in a folder that exists; its suffix names the container.
        keeps_sound: Whether the sound goes into the copy (D-1006).

    Raises:
        UnreadableClipError: When FFmpeg cannot read the clip, finds no picture in it or can
            write no copy of it. No file stays at the target.
        OSError: When the disk refuses the write, which is no fault of the clip.
    """
    with _opened(source) as clip:
        containers = _containers_for(clip.format.name, target.suffix.lower())
    for container in containers[:-1]:
        with suppress(UnreadableClipError):
            _copy_into(container, source, target, keeps_sound=keeps_sound)
            return
    _copy_into(containers[-1], source, target, keeps_sound=keeps_sound)


def clip_holds_gps(path: Path) -> bool:
    """Tell whether a clip may carry a position: in a tag, a track, a stream's header or XMP text.

    Any track that holds neither pictures nor sound counts, an attached picture among them,
    because cameras write positions there and a copy never holds one. So does a header that a copy
    would not keep whole. The scan reads no packet, so it finds no position inside the pictures.

    Args:
        path: The clip's file.

    Returns:
        True when the file may name a GPS position.

    Raises:
        UnreadableClipError: When FFmpeg cannot open the file or has no decoder for one of its
            streams, so its tags or that stream's header cannot be read.
    """
    with _opened(path) as clip:
        tags = [*clip.metadata, *(name for stream in clip.streams for name in stream.metadata)]
        if any(word in tag.lower() for tag in tags for word in _PLACE_WORDS):
            return True
        if any(stream.type != "audio" and not _is_picture(stream) for stream in clip.streams):
            return True
        for stream in clip.streams:
            context = _context_of(stream)
            if context is None:
                message = "FFmpeg has no decoder for a stream of the clip"
                raise UnreadableClipError(message)
            if _kept_header(context.name, context.extradata) != context.extradata:
                return True
    # A map of the file lets the search run through a long clip without holding it in memory.
    with path.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as text:
        return any(text.find(word) >= 0 for word in XMP_POSITION_WORDS)


@contextmanager
def _opened(path: Path) -> Iterator[av.container.InputContainer]:
    """Open a clip to read it, and close it at the end of the block."""
    with _reading():
        clip = av.open(path)
    with clip:
        yield clip


@contextmanager
def _reading() -> Iterator[None]:
    """Turn each error that FFmpeg raises over the clip into ``UnreadableClipError``.

    FFmpeg reports some damaged clips as an ``OSError``, as it reports a full disk, so only the
    place of an error tells the two apart. A clip that cannot be read is left out of a package.
    """
    try:
        yield
    except (av.FFmpegError, ValueError) as error:
        message = f"FFmpeg cannot read or copy the clip: {error}"
        raise UnreadableClipError(message) from error


@contextmanager
def _writing() -> Iterator[None]:
    """Turn FFmpeg's refusal of a copy into ``UnreadableClipError`` and let a disk error go on.

    A full disk is no fault of the clip: the export must stop rather than leave the clip out
    (UC-11 E6). FFmpeg reports it as an ``OSError``, and a clip that a container cannot hold as
    another of its errors or as a ``ValueError``.
    """
    try:
        yield
    except (av.FFmpegError, ValueError) as error:
        if isinstance(error, OSError | UnreadableClipError):
            raise
        message = f"FFmpeg cannot read or copy the clip: {error}"
        raise UnreadableClipError(message) from error


def _containers_for(family: str, suffix: str) -> tuple[str, ...]:
    """Name the containers that may hold the copy, the clip's own first, as FFmpeg names them."""
    name = family.split(",", maxsplit=1)[0]
    if name == "mov":
        # FFmpeg reads MP4, MOV and 3GP as one family. QuickTime's container takes each codec
        # that the other two refuse.
        return tuple(dict.fromkeys((_QUICKTIME.get(suffix, "mp4"), "mov")))
    if name == "matroska":
        return ("webm",) if suffix == ".webm" else ("matroska",)
    # FFmpeg reads an MPEG programme stream as «mpeg», whose writer of that name makes MPEG-1
    # streams only, while «vob» keeps MPEG-2.
    return ("vob",) if name == "mpeg" else (name,)


def _copy_into(container: str, source: Path, target: Path, *, keeps_sound: bool) -> None:
    """Write the copy into one container, and leave no file behind when that fails."""
    try:
        with _opened(source) as clip, _writing():
            options = _writer_options(container, clip)
            with av.open(target, "w", format=container, options=options) as copy:
                _move_streams(clip, copy, keeps_sound=keeps_sound)
    except UnreadableClipError:
        target.unlink(missing_ok=True)
        raise


def _writer_options(container: str, clip: av.container.InputContainer) -> dict[str, str]:
    """Choose the form of an MPEG transport stream by the clip's sound.

    FFmpeg's writer turns to Blu-ray's form for a name that ends in «.m2ts». That form holds the
    LPCM sound of AVCHD, which the plain form loses, and the plain form holds MP2 and AAC, which
    Blu-ray's form loses.
    """
    if container != "mpegts":
        return {}
    # A sound that FFmpeg cannot decode has no codec context, and it may stay out of the copy.
    contexts = (_context_of(sound) for sound in clip.streams.audio)
    blu_ray = any(context is not None and context.name == "pcm_bluray" for context in contexts)
    return {"mpegts_m2ts_mode": "1" if blu_ray else "0"}


def _move_streams(
    clip: av.container.InputContainer, copy: av.container.OutputContainer, *, keeps_sound: bool
) -> None:
    """Move the packets of the streams that leave into the copy, each through its cut."""
    pictures = [stream for stream in clip.streams if _is_picture(stream)]
    if not pictures:
        message = "the clip holds no picture"
        raise UnreadableClipError(message)
    kept = [*pictures, *(clip.streams.audio if keeps_sound else ())]
    outputs = {stream.index: copy.add_stream_from_template(stream) for stream in kept}
    for stream in kept:
        context = stream.codec_context
        outputs[stream.index].codec_context.extradata = _kept_header(
            context.name, context.extradata
        )
    cuts = {stream.index: _cut_for(stream) for stream in kept}
    # The container's head is written now, so a container that refuses a codec says so before any
    # packet, and a clip whose streams hold no packet still gives a file.
    copy.start_encoding()
    for packet in _packets(clip, kept):
        # Only an empty packet ends a stream: Matroska gives no decoding time to the first
        # pictures of a clip, and a packet without one still holds a picture.
        if packet.size:
            index = packet.stream.index
            leaving = cuts[index](packet)
            leaving.stream = outputs[index]
            copy.mux(leaving)


def _packets(
    clip: av.container.InputContainer, streams: Sequence[av.stream.Stream]
) -> Iterator[_Packet]:
    """Read the packets of the streams that leave; an error here is the clip's fault."""
    with _reading():
        yield from clip.demux(streams)


def _context_of(stream: av.stream.Stream) -> av.CodecContext | None:
    """Give a stream's codec context, or None for a codec that FFmpeg cannot decode.

    PyAV's type hints promise a context for every stream, while PyAV gives none for such a codec.
    """
    return stream.codec_context


def _kept_header(codec: str, header: bytes | None) -> bytes | None:
    """Give what of a stream's header may leave in a copy (D-355).

    Each frame of Motion JPEG is a whole JPEG, so its decoder needs no header.
    """
    if header is None or codec == "mjpeg" or header.startswith(_EXIF_MARK):
        return None
    return header_without_user_data(codec, header) if codec in SEI_CODECS else header


def _is_picture(stream: av.stream.Stream) -> bool:
    """Tell whether a stream holds the clip's pictures; an attached picture is a still apart."""
    return stream.type == "video" and not stream.disposition & av.stream.Disposition.attached_pic


def _cut_for(source: av.stream.Stream) -> _Cut:
    """Choose what takes positions out of one stream's packets, by the stream's codec."""
    codec = source.codec_context.name
    if codec in SEI_CODECS:
        rewrite = partial(packet_without_user_data, codec, source.codec_context.extradata)
        fault = "the units of a picture of the clip cannot be told apart"
        return _cut_that_rewrites(rewrite, fault)
    if codec == "mjpeg":
        fault = "a frame of the Motion JPEG clip is no well-formed JPEG"
        return _cut_that_rewrites(without_tag_segments, fault)
    return _as_recorded


def _as_recorded(packet: _Packet) -> _Packet:
    return packet


def _cut_that_rewrites(rewrite: Callable[[bytes], bytes | None], fault: str) -> _Cut:
    """Make a cut that rewrites a packet's bytes and keeps its times and its key mark.

    A rewrite that gives None cannot read the packet, so the clip stays out with ``fault``.
    """

    def cut(packet: _Packet) -> _Packet:
        content = rewrite(bytes(packet))
        if content is None:
            raise UnreadableClipError(fault)
        if content == bytes(packet):
            return packet
        rewritten = av.Packet(content)
        rewritten.pts, rewritten.dts = packet.pts, packet.dts
        rewritten.duration, rewritten.time_base = packet.duration, packet.time_base
        rewritten.is_keyframe = packet.is_keyframe
        return rewritten

    return cut
