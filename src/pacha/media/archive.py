"""What an archive import decides for each card folder of the tree (UC-14 V9).

The service reads the tree, the saved pattern and mappings, the stations and the visits, then
asks this module three questions: which station a folder comes from, which cards the coordinator
confirmed, and what she would have confirmed for each card imported alone. The import of a single
card asks the first question too. It also asks for the name under which a mapping of the folder is
saved (UC-14 main.1). The reading of the tree asks one more: which file of a card folder places it.
None of these rules opens a file or writes a row, since the caller of the last one passes in the
reading of a file, so a unit test checks each one alone.
"""

import datetime as dt
from collections.abc import Callable, Collection, Iterable, Mapping
from pathlib import PurePosixPath
from typing import Final

from pacha.media.card_files import FileReading
from pacha.media.domain import ProposedCard
from pacha.media.readers import CLIP_EXTENSIONS, PHOTO_READERS
from pacha.media.rules import station_code_of, without_copy_prefix
from pacha.shared_kernel.dtos import ArchiveConfirmation, CardImportConfirmation
from pacha.shared_kernel.enumerations import FilesWithoutTimeChoice
from pacha.shared_kernel.identifiers import StationId
from pacha.shared_kernel.numbering import natural_key

CAMERA_FOLDER: Final = "DCIM"
"""The folder in which a camera writes its files on a card (Design rule for Camera File system)."""


def marks_card_folder(name: str, *, is_folder: bool) -> bool:
    """Tell whether an entry makes the folder that holds it a card folder (UC-14 V9.2).

    Only what a camera writes marks a card: a photo, a clip or its DCIM folder. A spreadsheet,
    a note or desktop.ini beside the card folders marks nothing, so the tree goes on down to the
    card folders (MI24 in docs/design/media.md).

    Args:
        name: The entry's name.
        is_folder: Whether the entry is a folder.

    Returns:
        True for a camera's file or its DCIM folder.
    """
    if is_folder:
        return name.upper() == CAMERA_FOLDER
    extension = PurePosixPath(name).suffix.lower()
    return extension in PHOTO_READERS or extension in CLIP_EXTENSIONS


def photos_in_order(paths: Iterable[PurePosixPath]) -> list[PurePosixPath]:
    """List the card's photos in the camera's numbering, the first of which dates it (D-683).

    Args:
        paths: The paths of the card folder's files.

    Returns:
        The paths of the photos, first taken first.
    """
    photos = (path for path in paths if path.suffix.lower() in PHOTO_READERS)
    return sorted(photos, key=lambda path: natural_key(str(path)))


def reading_that_dates(
    paths: Iterable[PurePosixPath], read: Callable[[PurePosixPath], FileReading]
) -> FileReading | None:
    """Give the reading whose time places a card folder of an archive (UC-14 V9.2).

    The first photo that gives its bytes places the card, since the first photos of a card are
    right (D-683). When no photo does, the first other file that does and holds a time stands
    in, so the card still imports the clips that read (UC-14 main.4).

    Args:
        paths: The paths of the card folder's files.
        read: Reads one file, and raises OSError when the computer cannot give its bytes.

    Returns:
        The reading, or None when the folder holds no photo, or when no photo gives its bytes
        and no other file that does holds a time.

    Raises:
        OSError: When the folder holds photos and no file of it gives its bytes (UC-14 E18).
    """
    listed = list(paths)
    photos = photos_in_order(listed)
    if not photos:
        return None
    others = sorted(set(listed).difference(photos), key=lambda path: natural_key(str(path)))
    failure: OSError | None = None
    bytes_given = False
    for path in (*photos, *others):
        try:
            reading = read(path)
        except OSError as unreadable:
            failure = unreadable
            continue
        if path in photos or reading.time is not None:
            return reading
        bytes_given = True
    if failure is not None and not bytes_given:
        raise failure
    return None


def station_of(
    folder_name: str,
    pattern: str | None,
    mappings: Mapping[str, StationId],
    find_station: Callable[[str], StationId | None],
) -> StationId | None:
    """Find the station that a card folder comes from (UC-14 V9.2, V11).

    A mapping that the coordinator saved wins over the pattern, since she made it for a name that
    the pattern did not match. A mapping names either the whole folder name or the station's code
    that the pattern reads, so mapping CAM22 once matches CAM22_R1 and CAM22_R2 (MI23 in
    docs/design/media.md). A copy's prefix never takes part in the match.

    Args:
        folder_name: The folder's own name.
        pattern: The organisation's pattern, or None before she saved one.
        mappings: The station of each mapped name.
        find_station: Gives the station with a code, or None when no station has it.

    Returns:
        The station, or None when the folder matches nothing.
    """
    name, code = _name_and_code(folder_name, pattern)
    for mapped in (name, code):
        if mapped is not None and mapped in mappings:
            return mappings[mapped]
    return None if code is None else find_station(code)


def mapping_name(folder_name: str, pattern: str | None) -> str:
    """Give the name under which a mapping of a card folder is saved (UC-14 main.1, V11).

    The camera's later cards carry the same code and another revision, so a mapping of the code
    serves them too: CAM22 covers CAM22_R1 and CAM22_R2 (MI23 in docs/design/media.md). A name
    that gives no code is mapped whole.

    Args:
        folder_name: The folder's own name.
        pattern: The organisation's pattern, or None before she saved one.

    Returns:
        The station's code that the pattern reads, or else the name without a copy's prefix.
    """
    name, code = _name_and_code(folder_name, pattern)
    return name if code is None else code


def _name_and_code(folder_name: str, pattern: str | None) -> tuple[str, str | None]:
    """Read the two names that a mapping may hold: the folder's own name and its station's code."""
    name = without_copy_prefix(folder_name)
    return name, None if pattern is None else station_code_of(name, pattern)


def select_cards(
    proposed: Iterable[ProposedCard],
    confirmation: ArchiveConfirmation,
    imported: Collection[str],
) -> list[ProposedCard]:
    """Keep the cards of the deployments she confirmed, less those she skipped (UC-14 V9.3).

    A card whose label an earlier import already made stays out, as the proposal hides it
    (UC-14 V9.2, V10.2, D-653).

    Args:
        proposed: The cards of the proposal, in the order of their first photos.
        confirmation: What she confirmed.
        imported: The labels of the cards already imported.

    Returns:
        The cards to import, in the order they came.
    """
    return [
        card
        for card in proposed
        if card.key in confirmation.confirmed_deployments
        and card.folder not in confirmation.skipped_folders
        and card.card_label not in imported
    ]


def card_confirmation(
    card: ProposedCard, grouping_interval: dt.timedelta
) -> CardImportConfirmation:
    """Give the confirmation of one archive card, as if she imported the card alone.

    An archive asks no question of a card while it copies: the card's problems wait for her
    answer after the copy (D-684). The card therefore carries the default grouping interval, no
    time-lapse choice, no placement, no exclusion and no answer on the clock (UC-14 V9.3). A file
    without a readable time keeps the date of the file system and the mark that its time cannot
    be recovered, so the card copies whole and she decides about the file later (UC-14 E5.2).

    Args:
        card: The card.
        grouping_interval: The organisation's default grouping interval (D-260).

    Returns:
        The confirmation that the single-card import reads.
    """
    return CardImportConfirmation(
        card_folder=card.folder,
        visit=card.visit.visit,
        grouping_interval=grouping_interval,
        time_lapse=False,
        camera_details=None,
        excluded_files=frozenset(),
        file_placements=(),
        control_photo_times=(),
        arrival_photo_answers=(),
        files_without_time=FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE,
    )
