"""This computer's copy of the media: brought photos join it, and it goes once access is lost.

Two reactions of Media need the local store, so they run outside the subscriber's transaction,
as the preparation of an assignment's media does (pacha.media.assignment_media):

- An expert brings a photo from outside PACHA as a reference photo (UC-49 main-create.2). Her
  computer keeps the photo without its metadata, its GPS position included, as a brought photo.
- A coordinator deletes a person or sets her inactive (UC-36 main-delete.2, main-update.2).
  Once that record reaches her computer, it receives no more media, and its next start erases
  the organisation's media (D-769).

For example, Ivo gives the left flank of a bear as a photo of 3 MB whose EXIF names the camera
and the GPS position. The next run keeps the photo's pixels under ``brought/<medium>`` with no
EXIF, and the photo's own file stays where Ivo keeps it.
"""

import io
import json
import uuid
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, cast

import pi_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from pacha.media.adapters import MediumPaths
from pacha.media.assignment_media import access_lost_here, fits_above_floor
from pacha.media.ports import MediaPorts
from pacha.media.reactions import REFERENCE_PHOTO
from pacha.media.tables import BroughtPhotoRow, CardMediumRow, MediaRow, RowRecordRow
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId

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


class LocalCopy:
    """Keeps the photos brought here, and erases the copy once this computer's person loses access.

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
        """Keep each brought photo that this computer signed and the local store lacks.

        A photo whose file has gone from where the expert gave it, or that would leave less
        than 2 GB free, waits for a later run (D-593). The computer of a person who lost her
        access keeps no photo, so her own files never refill the copy that the erasure takes
        (UC-36 main-delete.2, main-update.2).

        Returns:
            How many photos this run kept.
        """
        if access_lost_here(self._ports.computers, self._ports.key):
            return 0
        store = self._ports.store
        kept = 0
        for medium, file in self._brought_here():
            if store.holds(medium):
                continue
            try:
                content = Path(file).read_bytes()
            except OSError:
                continue
            photo = without_metadata(content)
            if photo is None or not fits_above_floor(store.free_space(), len(photo)):
                continue
            store.receive_file(medium, photo)
            kept += 1
        return kept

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

    def _brought_here(self) -> list[tuple[MediaId, str]]:
        """Read the brought photos that this computer's key signed, with the file of each."""
        with self._own.bound():
            rows = RowRecordRow.select(RowRecordRow.row, RowRecordRow.body).where(
                (RowRecordRow.record_type == REFERENCE_PHOTO)
                & (RowRecordRow.computer == str(self._ports.key))
                & ~RowRecordRow.discarded
            )
            # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
            found = [_kept_file(row) for row in rows]
        return sorted(found, key=lambda pair: str(pair[0]))


def _kept_file(row: RowRecordRow) -> tuple[MediaId, str]:
    """Read a brought photo and the file that the expert gave from its ``row_record`` row."""
    return MediaId(uuid.UUID(row.row)), str(json.loads(str(row.body))["file"])


def _every_medium() -> set[MediaId]:
    """Read every medium of Media's file, card media and brought photos; call it in bound()."""
    found = {MediaId(uuid.UUID(row.id)) for row in cast("Iterable[MediaRow]", MediaRow.select())}
    found.update(
        MediaId(uuid.UUID(row.id))
        for row in cast("Iterable[BroughtPhotoRow]", BroughtPhotoRow.select())
    )
    return found
