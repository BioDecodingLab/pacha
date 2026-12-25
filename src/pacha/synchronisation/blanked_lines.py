"""Record files whose lines lost their body to a coordinator's act (D-953, D-957).

The last line of a record file lists the fingerprint of each record line, and the file's signature
covers the first line and that list. A record line may therefore lose its body while the file keeps
its fingerprint, its signature and its place in its series. The blanked line keeps the record's
envelope and holds an empty body, and nothing else, so every computer that blanks a record writes
the same bytes. The listed fingerprint stays the one of the line that the author signed.

These functions read and write bytes alone. ``blankings`` decides which records an act names.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.records import Record, decode_record, encode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.file_parts import last_line_of, lines_of, record_lines_of

_LINE_END: Final = b"\n"
# The shortest line that ``decode_record`` reads has 235 bytes, so a line under 200 bytes holds no
# text that an act took. A file that no check has passed may hold millions of empty lines, and a
# call for each of them would slow every exchange of each computer that reads its folder (RF-5 in
# docs/security/threat-model.md). The pattern therefore finds the long lines alone.
_RECORD_LINE: Final = re.compile(rb"^.{200,}", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class ListedLine:
    """One record line of a file, with the fingerprint that the author signed for it.

    Attributes:
        line: The line as this copy of the file holds it.
        fingerprint: The fingerprint in the file's signed list.
    """

    line: bytes
    fingerprint: Fingerprint

    @property
    def is_blanked(self) -> bool:
        """Tell whether the line is a record without its body, in the one form that may count."""
        if fingerprint_of(self.line) == self.fingerprint:
            return False
        try:
            return blanked(self.line) == self.line
        except ValueError:
            # The line does not read as a record, so someone edited it (UC-10 E13).
            return False


@dataclass(frozen=True, slots=True)
class CopyDifference:
    """How the store's copy of a record file differs from the held one in blanked lines alone.

    Attributes:
        blanked_there: The records that only the store's copy holds without their body.
        blanked_here: The records that only the held copy holds without their body.
    """

    blanked_there: tuple[Record, ...]
    blanked_here: tuple[Record, ...]


def blanked(line: bytes) -> bytes:
    """Write a record line again without the record's body.

    Args:
        line: The record's line, blanked already or not.

    Returns:
        The line with the same envelope and an empty body.

    Raises:
        ValueError: When the line does not read as a record.
    """
    return encode_record(decode_record(line).model_copy(update={"body": {}}))


def listed_lines_of(content: bytes) -> list[ListedLine]:
    """Pair each record line of a file with the fingerprint that the file's last line lists.

    Args:
        content: The bytes of a whole record file.

    Returns:
        The lines in the file's order.

    Raises:
        ValueError: When the file does not read, or lists more or fewer fingerprints than lines.
    """
    listed = last_line_of(content).fingerprints
    return [
        ListedLine(line, Fingerprint(fingerprint))
        for line, fingerprint in zip(record_lines_of(content), listed, strict=True)
    ]


def blank_records(content: bytes, goes: Callable[[Record], bool]) -> bytes:
    """Write a record file again without the bodies of the records that must go.

    The first and the last line stay as they are, so the file's fingerprint, signature and stamps
    still check. Example: a file of three answers whose second goes keeps the bytes of the first
    and the third.

    Args:
        content: The bytes of a whole record file.
        goes: Tells whether a record must lose its body.

    Returns:
        The file's bytes, unchanged when no record goes.
    """
    first, *records, last = lines_of(content)
    kept = [blanked(line) if goes(decode_record(line)) else line for line in records]
    return _LINE_END.join([first, *kept, last]) + _LINE_END


def blank_unchecked(content: bytes, goes: Callable[[Record], bool]) -> bytes:
    """Write a file that no check has passed yet again without the bodies of some records.

    The file may hold a line that someone edited, so a line that does not read as a record stays as
    it is, and the other lines still lose the bodies that go. A line too short for a record stays
    without being read. The first and the last line are no records, so they stay too.

    Args:
        content: The bytes of the file.
        goes: Tells whether a record must lose its body.

    Returns:
        The file's bytes, unchanged when no record goes.
    """
    return _RECORD_LINE.sub(lambda found: _blanked_if(found[0], goes), content)


def _blanked_if(line: bytes, goes: Callable[[Record], bool]) -> bytes:
    try:
        return blanked(line) if goes(decode_record(line)) else line
    except ValueError:
        return line


def with_records_of(content: bytes, held: bytes) -> bytes:
    """Give a copy of a file its own first and last lines, and the record lines of another copy.

    A copy with an earlier stamp takes the place of the held one (UC-10 E17.1). The held record
    lines stay, so a text that went from this computer never comes back with another copy.

    Args:
        content: The copy that takes the place.
        held: The copy that this computer holds, with the same signed fingerprints.

    Returns:
        The bytes to hold.
    """
    first, *_, last = lines_of(content)
    return _LINE_END.join([first, *record_lines_of(held), last]) + _LINE_END


def blanked_beyond(content: bytes, held: bytes) -> list[Record]:
    """List the records that one copy of a file holds blanked and the held copy holds whole.

    Args:
        content: A copy whose lines each match their fingerprint or are blanked.
        held: The copy that this computer holds, with the same signed fingerprints.

    Returns:
        The records, without their bodies.
    """
    pairs = zip(listed_lines_of(content), listed_lines_of(held), strict=True)
    return [
        decode_record(one.line) for one, ours in pairs if one.is_blanked and not ours.is_blanked
    ]


def difference_of(held: bytes, stored: bytes) -> CopyDifference | None:
    """Compare two copies of one record file, and say which blanked lines set them apart.

    Args:
        held: The bytes that this computer holds.
        stored: The bytes of the store's copy.

    Returns:
        The records blanked in one copy alone, or None when anything else differs, so that the
        store's copy is an altered one (UC-10 E13).
    """
    try:
        ours, theirs = lines_of(held), lines_of(stored)
        if len(ours) != len(theirs) or (ours[0], ours[-1]) != (theirs[0], theirs[-1]):
            return None
        there: list[Record] = []
        here: list[Record] = []
        for our, their in zip(listed_lines_of(held), listed_lines_of(stored), strict=True):
            if our.line == their.line:
                continue
            if their.is_blanked:
                there.append(decode_record(their.line))
            elif our.is_blanked and fingerprint_of(their.line) == their.fingerprint:
                here.append(decode_record(our.line))
            else:
                return None
    except ValueError:
        return None
    return CopyDifference(tuple(there), tuple(here))
