"""This computer's copy of the media: brought photos join it, and it goes once access is lost.

Two reactions of Media need the local store, so they run outside the subscriber's transaction,
as the preparation of an assignment's media does (pacha.media.assignment_media):

- An expert brings a photo from outside PACHA as a reference photo (UC-49 main-create.2). Her
  computer keeps the photo without its metadata, its GPS position included, as a brought photo,
  and sends that copy to the shared folder, so every other computer can fetch it.
- A coordinator deletes a person or sets her inactive (UC-36 main-delete.2, main-update.2).
  Once that record reaches her computer, it receives no more media, and its next start erases
  the organisation's media (D-769).

For example, Ivo gives the left flank of a bear as a photo of 3 MB whose EXIF names the camera
and the GPS position. The next run keeps the photo's pixels under ``brought/<medium>`` with no
EXIF, sends them to ``media/<medium>`` of the shared folder, and records their fingerprint. The
photo's own file stays where Ivo keeps it.
"""

import dataclasses
import datetime as dt
import io
import json
import uuid
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, cast

import pi_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from pacha.media.assignment_media import access_lost_here, fits_above_floor
from pacha.media.card_files import MediaDigests
from pacha.media.domain import BroughtPhoto
from pacha.media.ports import MediaPorts
from pacha.media.reactions import BROUGHT_BY, REFERENCE_PHOTO
from pacha.media.records import RecordWriter
from pacha.media.store_paths import MediumPaths
from pacha.media.tables import BroughtPhotoRow, CardMediumRow, MediaRow, RowRecordRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, MediaKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId, PersonId

if TYPE_CHECKING:
    from collections.abc import Iterable

BROUGHT_FOLDER: Final = PurePosixPath("brought")
"""The local store's folder of brought photos, beside the one folder per card (TC-11)."""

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


def stored_paths(own: OwnRows) -> MediumPaths:
    """Give the local store the path of each medium: a card's file, or a brought photo.

    Args:
        own: Media's own file.

    Returns:
        The function that LocalMediaStore asks for each medium's path.
    """

    def path_of(medium: MediaId) -> PurePosixPath | None:
        with own.bound():
            card_medium = CardMediumRow.get_or_none(CardMediumRow.id == str(medium))
            brought = BroughtPhotoRow.get_or_none(BroughtPhotoRow.id == str(medium))
        if card_medium is not None:
            return PurePosixPath(card_medium.store_path)
        return None if brought is None else brought_photo_path(medium)

    return path_of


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
    the local API's addresses (S1 of D-1061). The core runs ``keep_brought_photos`` after records
    arrive and ``erase_if_access_lost`` at each start. Each run reads what the records say now, so a
    run that a full disk or a missing file stopped continues at the next one.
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

        Returns:
            How many photos this run kept.
        """
        if access_lost_here(self._ports.computers, self._ports.key):
            return 0
        store = self._ports.store
        kept = 0
        for photo in self._brought_here():
            held = store.holds(photo.medium)
            if not held and self._keep(photo):
                held = True
                kept += 1
            if held and not photo.recorded:
                self._send(photo, store.read(photo.medium))
        return kept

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
        store.receive_file(photo.medium, kept)
        return True

    def _send(self, photo: _Brought, content: bytes) -> None:
        """Send one kept photo to the shared folder, and record it once the store holds it intact.

        The shared folder takes the photo because it carries no GPS position, and every member
        reaches that folder (D-354, QA-0). The provider's hash must equal the copy's SHA-256
        before the record goes out (D-584). A full store, a refusal or a lost connection leaves
        no record, so the next run sends the photo again (QA-9).
        """
        try:
            checked = self._ports.cloud.restore_file(
                photo.medium, content, FolderKind.SHARED_FOLDER
            )
        except ConnectionError:
            return  # No record names a file that the store lacks; the next run sends it again.
        if not checked:
            return
        clock = self._ports.clock
        medium = brought_medium(photo.medium, content, photo.brought_by, clock.now())
        RecordWriter(self._ports.outbox, clock, self._ports.key).append(photo.brought_by, medium)

    def erase_if_access_lost(self) -> int:
        """Erase the organisation's media from the local store once this person has lost her access.

        A removal or an inactive status reaches this computer only through an exchange, so its
        arrival is the connection after which D-769 erases the copy. The erasure therefore asks
        the cloud store nothing, since both acts withdraw the shared folder. Every held file goes,
        the cards imported here included: the coordinator saw the media still waiting to go up
        before the act, and the card keeps their originals (UC-36 main-delete.2, main-update.2,
        V10).

        Returns:
            How many files this run erased.
        """
        if not access_lost_here(self._ports.computers, self._ports.key):
            return 0
        with self._own.bound():
            media = _every_medium()
        store = self._ports.store
        erased = 0
        for medium in sorted(media, key=str):
            if store.holds(medium):
                store.remove_file(medium)
                erased += 1
        return erased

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
