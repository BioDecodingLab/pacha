"""This computer's copy of the media: brought photos join it, and it goes once access is lost.

Two reactions of Media need the local store, so they run outside the subscriber's transaction,
as the preparation of an assignment's media does (pacha.media.assignment_media):

- An expert brings a photo from outside PACHA as a reference photo (UC-49 main-create.2). Her
  computer keeps the photo without its metadata, its GPS position included, as a brought photo,
  and sends that copy to the shared folder, so every other computer can fetch it.
- A coordinator deletes a person or sets her inactive (UC-36 main-delete.2, main-update.2).
  Once that record, or the storage's refusal of the shared folder, reaches her computer, it
  receives no more media, and its next start erases the organisation's media (D-769).

For example, Ivo gives the left flank of a bear as a photo of 3 MB whose EXIF names the camera
and the GPS position. The next run keeps the photo's pixels under ``brought/<medium>`` with no
EXIF, sends them to ``media/<medium>`` of the shared folder, and records their fingerprint. The
photo's own file stays where Ivo keeps it.
"""

import dataclasses
import datetime as dt
import io
import json
import logging
import uuid
from collections.abc import Callable, Collection, Mapping
from contextlib import suppress
from functools import partial
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, cast

import pi_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from pacha.media.assignment_media import (
    access_lost_here,
    fits_above_floor,
    in_chunks,
    remove_files,
)
from pacha.media.card_files import MediaDigests
from pacha.media.domain import BroughtPhoto
from pacha.media.ports import MediaPorts
from pacha.media.reactions import BROUGHT_BY, REFERENCE_PHOTO
from pacha.media.records import RecordWriter
from pacha.media.store_paths import PathsAmong
from pacha.media.store_ports import CloudReach
from pacha.media.tables import BroughtPhotoRow, CardMediumRow, MediaRow, RowRecordRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, MediaKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.work import (
    CoreClosingError,
    SameThread,
    ThreadApart,
    WorkApart,
    answer_of,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

_LOG: Final = logging.getLogger(__name__)

BROUGHT_FOLDER: Final = PurePosixPath("brought")
"""The local store's folder of brought photos, beside the one folder per card (TC-11)."""

PHOTO_WORK: Final = "brought photos' upload"
"""The name of the photos' work apart; one such run goes on at a time on each computer."""

# EXIF's tag 274 says how to turn the pixels upright; the copy drops EXIF, so it turns them first.
_ORIENTATION: Final = 274
_UPRIGHT: Final = 1
# PNG holds these modes. A palette, CMYK or other image becomes RGB, or RGBA where it has an
# alpha band or a transparent colour, so its pixels keep their colours.
_PNG_MODES: Final = frozenset({"1", "L", "LA", "I", "I;16", "RGB", "RGBA"})
# Pillow and pi-heif raise these for bytes they cannot identify, a broken header or a photo cut
# short, as the readers of the import list them (pacha.media.readers).
_NOT_DECODED: Final = (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError)


def without_metadata(content: bytes) -> bytes | None:
    """Write a photo again with its pixels only, so no EXIF, XMP, ICC, GPS or comment remains.

    A JPEG stays a JPEG with its own quantisation tables, or at quality 95 when EXIF turns it
    upright first. Any other photo, a phone's HEIC included, is turned upright and becomes a PNG,
    which keeps its decoded pixels whole (UC-49 main-create.2, D-354).

    Args:
        content: The photo's bytes, as the expert gave it.

    Returns:
        The photo without metadata; None when neither Pillow nor pi-heif decodes the bytes.
    """
    try:
        with _decoded(content) as image:
            turned = image.getexif().get(_ORIENTATION, _UPRIGHT) != _UPRIGHT
            output = io.BytesIO()
            if image.format == "JPEG" and not turned:
                _without_blocks(image).save(output, format="JPEG", quality="keep")
            elif image.format == "JPEG":
                upright = _without_blocks(ImageOps.exif_transpose(image))
                upright.save(output, format="JPEG", quality=95)
            else:
                _pixels_only(ImageOps.exif_transpose(image)).save(output, format="PNG")
    except _NOT_DECODED:
        # A file that no library decodes, such as a photo cut short, has no pixels to keep;
        # UC-49 E5 and E7 refuse such a file, so the copy keeps nothing for it.
        return None
    return output.getvalue()


def opens_as_image(content: bytes) -> bool:
    """Tell whether the bytes decode whole as a photo, by the decoders that make its kept copy.

    An act that refuses a photo must agree with the copy that Media keeps later, so both read
    with ``_decoded`` (UC-49 E5, E7).

    Args:
        content: The photo's bytes, as the expert gave it.

    Returns:
        False when neither Pillow nor pi-heif decodes every pixel.
    """
    try:
        _decoded(content).close()
    except _NOT_DECODED:
        return False
    return True


def _decoded(content: bytes) -> Image.Image:
    """Decode a photo with Pillow, or with pi-heif when Pillow does not know its format."""
    try:
        image = Image.open(io.BytesIO(content))
    except UnidentifiedImageError:
        # Pillow reads no HEIC, so a phone's photo decodes through pi-heif, as the import's
        # HeifReader does (D-1048). pi-heif turns the pixels upright and sets EXIF's tag to 1.
        return pi_heif.open_heif(io.BytesIO(content)).to_pillow()
    image.load()
    return image


def _without_blocks(image: Image.Image) -> Image.Image:
    """Empty a JPEG's info, which holds its comment, XMP and ICC, so that no save writes them.

    Pillow 13 writes a JPEG's comment again by default; an empty info leaves Pillow nothing to
    write, whatever a later version reads from it.
    """
    image.info = {}
    return image


def _pixels_only(image: Image.Image) -> Image.Image:
    """Copy an image's pixels into a new image, which takes none of its EXIF or text blocks."""
    if image.mode not in _PNG_MODES:
        alpha = image.mode.endswith(("A", "a")) or "transparency" in image.info
        image = image.convert("RGBA" if alpha else "RGB")
    return Image.frombytes(image.mode, image.size, image.tobytes())


def brought_photo_path(medium: MediaId) -> PurePosixPath:
    """Give the place of a brought photo's file inside the local store.

    Args:
        medium: The brought photo.

    Returns:
        The path, such as ``brought/0b9e…``.
    """
    return BROUGHT_FOLDER / str(medium)


def brought_medium(
    medium: MediaId, content: bytes, brought_by: PersonId, kept_at: dt.datetime
) -> BroughtPhoto:
    """Describe a kept photo as the medium that its BroughtPhoto record carries.

    The fingerprint comes from the Rust digests, as an imported file's does (D-1046, D-584).
    The record goes out only once the shared folder holds the checked file, so the file is
    available. No answer has marked the photo yet, so ``file_public`` starts false, as a card
    medium's does at its import (D-760, D-883).

    Args:
        medium: The brought photo, whose identifier Annotation derived (A76).
        content: The kept copy without metadata, as the shared folder holds it.
        brought_by: The expert who gave the photo, who imports it (A27).
        kept_at: The trusted time of the record (D-371).

    Returns:
        The medium, a still with its fingerprint and size in bytes.
    """
    return BroughtPhoto(
        id=medium,
        kind=MediaKind.STILL,
        fingerprint=MediaDigests.of(content).fingerprint,
        size_bytes=len(content),
        imported_at=kept_at,
        file_state=FileState.AVAILABLE,
        file_state_reason=None,
        file_state_since=None,
        file_public=False,
        imported_by=brought_by,
    )


def stored_paths(own: OwnRows) -> PathsAmong:
    """Give the local store the paths of some media: a card's file, or a brought photo.

    Args:
        own: Media's own file.

    Returns:
        The function that LocalMediaStore asks for the paths, with two statements for each 500
        media.
    """

    def paths_among(media: Collection[MediaId]) -> Mapping[MediaId, PurePosixPath]:
        found: dict[MediaId, PurePosixPath] = {}
        with own.bound():
            for chunk in in_chunks(media):
                # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
                for photo in BroughtPhotoRow.select().where(BroughtPhotoRow.id.in_(chunk)):
                    medium = MediaId(uuid.UUID(photo.id))
                    found[medium] = brought_photo_path(medium)
                files = CardMediumRow.select(CardMediumRow.id, CardMediumRow.store_path)
                rows = files.where(CardMediumRow.id.in_(chunk)).tuples()
                # Peewee's stubs type a query of tuples as no iterable, so the cast states the
                # columns.
                for card_medium, path in cast("Iterable[tuple[str, str]]", rows):
                    found[MediaId(uuid.UUID(card_medium))] = PurePosixPath(path)
        return found

    return paths_among


@dataclasses.dataclass(frozen=True, slots=True)
class _Brought:
    """A brought photo that this computer's key signed.

    Attributes:
        medium: The brought photo.
        file: The file that the expert gave, on this computer.
        brought_by: The expert, who wrote the reference photo's record.
        recorded: Whether a BroughtPhoto record already gave the medium its ``media`` row.
    """

    medium: MediaId
    file: str
    brought_by: PersonId
    recorded: bool


class LocalCopy:
    """Keeps and sends the photos brought here, and erases the copy once its person loses access.

    No operation of the catalog runs it, so it stays off MediaService, whose public methods are
    the local API's addresses (S1 of D-1061). The core runs ``start`` after each exchange, once
    the arrived records reached the subscribers, and ``erase_if_access_lost`` at each start of
    PACHA. Each run reads what the records say now, so a run that a full disk, a missing file or
    a silent store stopped continues at the next one.
    """

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Keep the module's file and the ports that reach both stores and Synchronisation.

        Args:
            own: The module's own file.
            ports: Media's ports.
        """
        self._own = own
        self._ports = ports

    def keep_brought_photos(self) -> int:
        """Keep each brought photo that this computer signed, then send it to the shared folder.

        A photo whose file has gone from where the expert gave it, or that would leave less
        than 2 GB free, waits for a later run (D-593). Each kept photo goes up until a
        BroughtPhoto record gives it its ``media`` row; the record follows the file, so no
        computer fetches a file that the store lacks (UC-48 E7). The computer of a person who
        lost her access keeps and sends no photo, so her own files never refill the copy that
        the erasure takes (UC-36 main-delete.2, main-update.2).

        The run sends on the caller's thread, so the core uses ``start`` instead.

        Returns:
            How many photos this run kept.
        """
        kept, unsent = self._keep_photos()
        self._send(unsent, self._ports.cloud.restore_file, SameThread())
        return kept

    def start(self, apart: WorkApart, reach: CloudReach) -> bool:
        """Keep the brought photos, then start the upload of those that the shared folder lacks.

        The caller's thread is the core's, which keeps the photos and writes their records; a
        thread apart sends them, so the core goes on answering the window (D-1059). While an
        upload runs, a later start only keeps photos, since one such run goes on at a time.
        Before a sign-in no store answers, so the kept photos wait for the next exchange.

        Args:
            apart: Runs work on a thread of its own.
            reach: Fixes the cloud store that the thread apart may use.

        Returns:
            True when an upload started.
        """
        _, unsent = self._keep_photos()
        if not unsent:
            return False
        try:
            cloud = reach.cloud_for([photo.medium for photo in unsent])
        except ConnectionError:
            return False
        return apart.run_apart(PHOTO_WORK, partial(self._send, unsent, cloud.restore_file))

    def _keep_photos(self) -> tuple[int, list[_Brought]]:
        """Keep the photos brought here, and give how many arrived and which still go up."""
        if access_lost_here(self._ports.computers, self._ports.key):
            return 0, []
        photos = self._brought_here()
        held = self._ports.store.held_among([photo.medium for photo in photos])
        kept = {p.medium for p in photos if p.medium not in held and self._keep(p)}
        here = held | kept
        return len(kept), [p for p in photos if p.medium in here and not p.recorded]

    def _keep(self, photo: _Brought) -> bool:
        """Keep one photo without its metadata, and tell whether the local store took it."""
        store = self._ports.store
        try:
            content = Path(photo.file).read_bytes()
        except OSError:
            return False
        kept = without_metadata(content)
        if kept is None or not fits_above_floor(store.free_space(), len(kept)):
            return False
        try:
            store.receive_file(photo.medium, kept)
        except OSError as refusal:
            # A photo that this computer cannot write waits, and the photos after it still arrive.
            _LOG.warning("the local store kept no brought photo: %s", type(refusal).__name__)
            return False
        return True

    def _send(
        self,
        unsent: list[_Brought],
        send: Callable[[MediaId, bytes, FolderKind], bool],
        apart: ThreadApart,
    ) -> None:
        """Send kept photos to the shared folder, and record each once the store holds it intact.

        The shared folder takes the photos because they carry no GPS position, and every member
        reaches that folder (D-354, QA-0). The provider's hash must equal the copy's SHA-256
        before the record goes out (D-584). A full store, a refusal, a lost connection or the
        core's closing leaves no record, so the next run sends the rest again (QA-9).

        The upload alone runs on the calling thread; the core's thread reads each photo and
        writes its record.
        """
        # No record names a file that the store lacks, so the next run sends it again.
        with suppress(ConnectionError, CoreClosingError):
            for photo in unsent:
                try:
                    content = answer_of(apart, partial(self._ports.store.read, photo.medium))
                except OSError as refusal:
                    # A photo that this computer cannot read waits, and the ones after it go up.
                    _LOG.warning("a brought photo stays unsent: %s", type(refusal).__name__)
                    continue
                if send(photo.medium, content, FolderKind.SHARED_FOLDER):
                    answer_of(apart, partial(self._record, photo, content))

    def _record(self, photo: _Brought, content: bytes) -> None:
        """Record a photo that the shared folder holds, unless its expert lost her access since."""
        if access_lost_here(self._ports.computers, self._ports.key):
            return
        clock = self._ports.clock
        medium = brought_medium(photo.medium, content, photo.brought_by, clock.now())
        RecordWriter(self._ports.outbox, clock, self._ports.key).append(photo.brought_by, medium)

    def erase_if_access_lost(self) -> int:
        """Erase the organisation's media from the local store once this person has lost her access.

        Her removal, her inactive status and the storage's refusal of the shared folder each reach
        this computer only through an exchange, which is the connection after which D-769 erases
        the copy. The erasure therefore asks the cloud store nothing, since her account no longer
        reaches the shared folder. Every held file goes, the cards imported here included: the
        coordinator saw the media still waiting to go up before the act, and the card keeps their
        originals (UC-36 main-delete.2, main-update.2, V10).

        Returns:
            How many files this run erased.
        """
        if not access_lost_here(self._ports.computers, self._ports.key):
            return 0
        with self._own.bound():
            media = _every_medium()
        store = self._ports.store
        return remove_files(store, store.held_among(media))

    def _brought_here(self) -> list[_Brought]:
        """Read the brought photos that this computer's key signed, in the order of their media."""
        with self._own.bound():
            rows = list(
                RowRecordRow.select(RowRecordRow.row, RowRecordRow.body).where(
                    (RowRecordRow.record_type == REFERENCE_PHOTO)
                    & (RowRecordRow.computer == str(self._ports.key))
                    & ~RowRecordRow.discarded
                )
            )
            media = MediaRow.select(MediaRow.id).where(MediaRow.id.in_([row.row for row in rows]))
            # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
            recorded = {str(row.id) for row in media}
        found = [_brought(row, recorded) for row in rows]
        return sorted(found, key=lambda photo: str(photo.medium))


def _brought(row: RowRecordRow, recorded: set[str]) -> _Brought:
    """Read a brought photo, its file and its expert from its ``row_record`` row."""
    body = json.loads(str(row.body))
    return _Brought(
        medium=MediaId(uuid.UUID(row.row)),
        file=str(body["file"]),
        brought_by=PersonId(uuid.UUID(str(body[BROUGHT_BY]))),
        recorded=str(row.row) in recorded,
    )


def _every_medium() -> set[MediaId]:
    """Read every medium of Media's file, card media and brought photos; call it in bound()."""
    found = {MediaId(uuid.UUID(row.id)) for row in cast("Iterable[MediaRow]", MediaRow.select())}
    found.update(
        MediaId(uuid.UUID(row.id))
        for row in cast("Iterable[BroughtPhotoRow]", BroughtPhotoRow.select())
    )
    return found
