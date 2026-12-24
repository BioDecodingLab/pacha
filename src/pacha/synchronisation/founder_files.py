"""The commitment that a shared folder holds, read before a person joins its organisation.

A person accepts her organisation's commitment before PACHA saves her record (UC-44 main.3, D-959),
while the organisation's records reach her computer only after she signs up. Her computer therefore
reads the text from the shared folder, in the record files of the founder's first key. Trust starts
at that key: the join code vouches for the founding record, and the founding record names the key
(D-772, D-954). The founder writes the text as the first step of the founding checklist (UC-46
main.4, D-992), so it lies among her first files, and the reading never opens her whole series. A
text that another key signed, or that the founder wrote after those files, reaches the computer
with its first exchange (D-1114).
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import decode_record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import records as record_bodies
from pacha.synchronisation.arrival_check import FORMAT_READERS
from pacha.synchronisation.blanked_lines import ListedLine, listed_lines_of
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.file_parts import (
    RECORDS_FOLDER,
    first_line_of,
    key_start,
    key_start_in_name,
    number_in_name,
)
from pacha.synchronisation.ports import CloudStore, CloudStoreError, StoredFile

FILES_READ: Final = 20
"""How many of the founder's first files the reading opens.

A computer sends at most every fifteen minutes (D-583), so twenty files cover hours of the
founder's work, while her whole series may hold thousands.
"""


@dataclass(frozen=True, slots=True)
class _CountedFile:
    """A file that holds its place in the founder's series.

    Attributes:
        fingerprint: The file's fingerprint, which the next file of the series names (D-581).
        text: The last commitment among the lines that still match; None when they hold none.
        changed: The record lines that no longer match the fingerprint that the founder signed.
    """

    fingerprint: Fingerprint
    text: str | None
    changed: tuple[ListedLine, ...]

    @property
    def is_edited(self) -> bool:
        """Tell whether a changed line shows an edit, and not the act of a coordinator."""
        return any(_shows_an_edit(line) for line in self.changed)


@dataclass(frozen=True, slots=True)
class _Place:
    """A place in the founder's series, which decides the files that count there.

    Attributes:
        organisation: The organisation that the file must name.
        founder_key: The 32 bytes of the founder's first public key, which must sign the file.
        number: The file's number in the series.
        previous: The fingerprint of the file that counted before; None at number 1.
    """

    organisation: OrganisationId
    founder_key: bytes
    number: int
    previous: Fingerprint | None

    def read(self, content: bytes) -> _CountedFile | None:
        """Read a file whose name puts it at this place.

        Any member may write in the shared folder, so the name proves nothing. The signed first
        line decides, as it does for the exchange (UC-10 E21). The folder in that line keeps out a
        file of the founder's series for another folder, which someone copied here.

        Args:
            content: The file's bytes, as the cloud store holds them.

        Returns:
            The file, or None when it does not count here.
        """
        try:
            first, listed = first_line_of(content), listed_lines_of(content)
        except ValueError:
            # The signature leaves the stamps out, so a file that passes the check below may still
            # hold a last line that does not read. The exchange rejects such a file as well.
            return None
        if (
            first.organisation != self.organisation
            or first.number != self.number
            or not _names_the_shared_folder(first.folder)
        ):
            return None
        # The check also refuses a first line that names another key than the founder's.
        checked = FORMAT_READERS.check(content, self.founder_key, self.previous)
        if checked.fingerprint is None:
            return None
        lines = list(zip(listed, checked.records_match, strict=True))
        unchanged = (each.line for each, matches in lines if matches)
        return _CountedFile(
            checked.fingerprint,
            text=_last_text_in(unchanged, self.organisation),
            changed=tuple(each for each, matches in lines if not matches),
        )


def commitment_in(
    store: CloudStore, shared_folder: str, organisation: OrganisationId, founder_key: bytes
) -> str:
    """Give the commitment that the founder's first files in a shared folder hold.

    The files count in the order of their numbers, each after the one before it, and the reading
    stops at the first number that no file fills. The numbers of the files and the order of the
    lines give the order of one key's acts, so the last text read is the founder's latest.

    Args:
        store: The cloud store that holds the folder.
        shared_folder: The organisation's shared folder, from the store's root.
        organisation: The organisation whose commitment it is.
        founder_key: The public part of the first trusted key of the folder's founding record.

    Returns:
        The text; empty when the founder's files hold none.

    Raises:
        CloudStoreError: When the store did not answer, or when the reading finds no text and
            notices that a founder's file is damaged, edited or missing. A person must not accept
            an empty commitment because of such a file. The reading cannot notice two losses: the
            founder's last file was removed or renamed, or someone rewrote the text's line as a
            blanked record of another type. The answer is then the last text that is left, or the
            empty one. A computer that holds a removed or rewritten file sends the file again
            (UC-10 E13, E14). The exchange takes a renamed file as whole (UC-10 E21), so that file
            stays lost to this reading until someone gives the file its name back.
    """
    listed = store.list_files(f"{shared_folder}/{RECORDS_FOLDER}")
    named = _files_by_number(listed, key_start(computer_key_of(founder_key)))
    text = ""
    first_lost: int | None = None
    previous: Fingerprint | None = None
    for number in range(1, FILES_READ + 1):
        place = _Place(organisation, founder_key, number, previous)
        counted = _file_that_fills(store, named.get(number, ()), place)
        if counted is None:
            # File 1 holds the founding record through which the folder opened. When no file fills
            # its number, someone changed or removed the file, or the storage now denies the
            # folder of records. A later number is lost only when a founder's file carries it or
            # a number after it; otherwise the series ends here.
            if number == 1 or any(later >= number for later in named):
                first_lost = first_lost or number
            break
        if counted.is_edited:
            first_lost = first_lost or number
        text = counted.text or text
        previous = counted.fingerprint
    if not text and first_lost is not None:
        message = (
            f"file {first_lost} of the founder's series in {shared_folder} is damaged, edited or"
            " missing, and no sound file holds the organisation's commitment"
        )
        raise CloudStoreError(message)
    return text


def _files_by_number(
    listed: Iterable[StoredFile], founder_key_start: str
) -> Mapping[int, Sequence[str]]:
    """List the paths of the founder's files under the number that each name carries.

    Args:
        listed: The record files of the shared folder, in path order.
        founder_key_start: The first characters of the founder's key, as her files' names carry
            them (D-582).

    Returns:
        The paths of each number, in path order.
    """
    named: defaultdict[int, list[str]] = defaultdict(list)
    for stored in listed:
        number = number_in_name(stored.path)
        if number is not None and key_start_in_name(stored.path) == founder_key_start:
            named[number].append(stored.path)
    return named


def _file_that_fills(store: CloudStore, paths: Iterable[str], place: _Place) -> _CountedFile | None:
    """Give the file at a place: an unedited one before an edited one, then the least changed.

    A forged file counts for nothing, so it hides no sound one. An edited copy must hide none
    either: it stays in the store when a computer that holds the file sends the file again under
    a later name (UC-10 E13). The copy sent again lacks the bodies that a coordinator's act took
    (UC-10 V7), so perhaps no copy matches every fingerprint. An edit adds a changed line to those
    of the act, so the copy sent again has fewer. A copy edited before the act may have fewer
    still, so an edit weighs more than any number of blanked records. Of equal files, the first in
    path order is taken.
    """
    readings = (place.read(store.read_file(path)) for path in paths)
    counted = (reading for reading in readings if reading is not None)
    return min(counted, key=lambda each: (each.is_edited, len(each.changed)), default=None)


def _names_the_shared_folder(folder: str) -> bool:
    """Tell whether a first line names the shared folder, by its name or by a path to it.

    A first line may hold the folder's name alone or its path from the founder's own root, which
    differs from the path on another computer. Both end in the folder's name.
    """
    return folder.rpartition("/")[2] == SHARED_FOLDER


def _shows_an_edit(listed: ListedLine) -> bool:
    """Tell whether a line that lost its fingerprint was changed, and not blanked by an act.

    A coordinator's act takes the body of an answer, a message or a station's record (D-953), and
    never of a commitment. A commitment without its body therefore counts as edited. The type
    comes from the changed line itself, since the store holds nothing else to compare, so a
    commitment rewritten as a blanked record of another type passes for an act's work.
    """
    if not listed.is_blanked:
        return True
    return decode_record(listed.line).type == record_bodies.CONFIDENTIALITY_COMMITMENT


def _last_text_in(lines: Iterable[bytes], organisation: OrganisationId) -> str | None:
    """Give the last commitment of the organisation among record lines, or None without one."""
    last: str | None = None
    for line in lines:
        try:
            record = decode_record(line)
            if record.type != record_bodies.CONFIDENTIALITY_COMMITMENT:
                continue
            body = record_bodies.read_body(record_bodies.ConfidentialityCommitmentBody, record)
        except ValueError:
            # The handler of the commitments also passes over a body that does not read, so this
            # computer shows the text that every other computer shows.
            continue
        if body.organisation == organisation:
            last = body.text
    return last
