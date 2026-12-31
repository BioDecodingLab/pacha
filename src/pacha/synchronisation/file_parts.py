"""The parts of a record file that an exchange reads or rewrites: lines, place and stamps.

The writer of the shared kernel makes a record file, and the Rust check judges one that arrives
(D-1046). An exchange also needs to read a file's place in its series, to find the file's
fingerprint without a check, to add the notaries' stamps to the last line after the signature
exists, and to name the file in the cloud store (D-581, D-582). Each of these keeps the bytes of
the lines as written, because a fingerprint hashes the bytes and never a serialised record
(D-1092).
"""

import datetime as dt
import re
from collections.abc import Sequence
from typing import Final

from pacha.shared_kernel.record_files import FirstLine, LastLine, signed_part
from pacha.shared_kernel.records import LINE_END, fingerprint_of
from pacha.shared_kernel.values import Fingerprint, SentFile

# D-582 names the file records/<upload day>/<UTC time>-<the first 16 characters of the key's
# fingerprint>-<a counter of four digits>.jsonl, so a person who opens the folder sees whose file
# each is and in which order they went up.
RECORDS_FOLDER: Final = "records"
FILE_SUFFIX: Final = ".jsonl"
_UPLOAD_DAY: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_KEY_PREFIX: Final = 16
_MINIMUM_LINES: Final = 3
# The shortest line that ``decode_record`` reads has 235 bytes, so a line under this limit holds
# no record. A file that no check has passed may hold millions of them, and a call for each would
# slow every exchange of each computer that reads its folder (RF-5 in
# docs/security/threat-model.md).
SHORTEST_RECORD_LINE: Final = 200
# The upload's time, the start of the key and the file's number, as ``store_path`` writes them.
_FILE_NAME: Final = re.compile(
    rf"\d{{6}}-(?P<key>[^/]{{{_KEY_PREFIX}}})-(?P<number>\d{{4,}}){re.escape(FILE_SUFFIX)}"
)


class HalfSentFileError(ValueError):
    """The file stops before its signed last line, as a file half sent does (D-590)."""


def lines_of(content: bytes) -> list[bytes]:
    """Split a record file into its lines, without their line ends.

    Args:
        content: The whole file, each line ended by a line feed.

    Returns:
        The first line, the record lines and the last line.

    Raises:
        HalfSentFileError: When the file does not end its last line with a line feed. A file that
            stops before its signed last line counts for nobody, and its author sends it again
            whole (D-590).
        ValueError: When the file holds fewer lines than a first line, a record and a last line.
    """
    if not content.endswith(LINE_END):
        message = "a record file ends its last line with a line feed, so this file stopped early"
        raise HalfSentFileError(message)
    lines = content[: -len(LINE_END)].split(LINE_END)
    if len(lines) < _MINIMUM_LINES:
        message = "a record file holds a first line, at least one record and a last line"
        raise ValueError(message)
    return lines


def first_line_of(content: bytes) -> FirstLine:
    """Read the signed first line of a record file, which places the file in its series.

    Args:
        content: The whole file.

    Returns:
        The first line.

    Raises:
        ValueError: When the file is no record file or its first line breaks a rule of D-581.
    """
    return FirstLine.model_validate_json(lines_of(content)[0])


def last_line_of(content: bytes) -> LastLine:
    """Read the last line of a record file: the fingerprints, the signature and the stamps.

    Args:
        content: The whole file.

    Returns:
        The last line.

    Raises:
        ValueError: When the file is no record file or its last line breaks a rule of D-581.
    """
    return LastLine.model_validate_json(lines_of(content)[-1])


def record_lines_of(content: bytes) -> list[bytes]:
    """Give the records' lines of a file as written.

    Args:
        content: The whole file.

    Returns:
        The lines between the first and the last, in file order.

    Raises:
        ValueError: When the file is no record file.
    """
    return lines_of(content)[1:-1]


def fingerprint_of_file(content: bytes) -> Fingerprint:
    """Compute a file's fingerprint from its signed first line and its listed fingerprints.

    The fingerprint covers what the signature covers, so a blank in a record leaves it
    unchanged (D-953). The Rust check also computes it, and it is the one that counts for an
    arriving file; this one serves a file that this computer wrote itself.

    Args:
        content: The whole file.

    Returns:
        The file's fingerprint.

    Raises:
        ValueError: When the file is no record file.
    """
    lines = lines_of(content)
    last = LastLine.model_validate_json(lines[-1])
    return fingerprint_of(signed_part(lines[0], last.fingerprints))


def sent_file_of(content: bytes) -> SentFile:
    """Name a file by its place in its key's series and its fingerprint.

    Args:
        content: The whole file.

    Returns:
        The key, folder, number and fingerprint, as the outbox remembers a file it wrote.

    Raises:
        ValueError: When the file is no record file.
    """
    first = first_line_of(content)
    return SentFile(
        key=first.key,
        folder=first.folder,
        number=first.number,
        fingerprint=fingerprint_of_file(content),
    )


def with_stamps(content: bytes, stamps: Sequence[str]) -> bytes:
    """Give a file the stamps of its notaries, in place of the stamps its last line holds.

    The stamps sit outside the signature, because the notaries stamp the file's fingerprint
    after the signature exists (D-371). Every other byte of the file stays as written, so the
    fingerprint stays the same.

    Args:
        content: The whole file.
        stamps: The stamps, as the last line carries them.

    Returns:
        The file with the new last line.

    Raises:
        ValueError: When the file is no record file.
    """
    lines = lines_of(content)
    last = LastLine.model_validate_json(lines[-1])
    stamped = LastLine(
        fingerprints=last.fingerprints, signature=last.signature, stamps=tuple(stamps)
    )
    lines[-1] = stamped.model_dump_json().encode()
    return LINE_END.join(lines) + LINE_END


def store_path(first: FirstLine, uploaded_at: dt.datetime) -> str:
    """Give the path of a record file in the cloud store, as D-582 names it.

    Args:
        first: The file's first line, which names the folder, the key and the number.
        uploaded_at: When the file was packed, in UTC.

    Returns:
        The path from the store's root, such as
        ``shared/records/2030-01-07/094500-ab12cd34ef56ab12-0003.jsonl``.
    """
    moment = uploaded_at.astimezone(dt.UTC)
    return (
        f"{first.folder}/{RECORDS_FOLDER}/{moment:%Y-%m-%d}/"
        f"{moment:%H%M%S}-{first.key[:_KEY_PREFIX]}-{first.number:04d}{FILE_SUFFIX}"
    )


def names_an_upload_day(folder: str) -> bool:
    """Tell whether a folder inside «records» carries the name of an upload day (D-582).

    Args:
        folder: The folder's name, without its path.

    Returns:
        True for a name such as «2030-01-07», the form that ``store_path`` writes.
    """
    return _UPLOAD_DAY.fullmatch(folder) is not None


def store_name_matches(path: str, folder: str, key: str, number: int) -> bool:
    """Tell whether a file's path still names the folder, key and number of its first line.

    The name holds the first 16 characters of the key's fingerprint and the number, and the path
    starts with the folder of records (D-582). The upload day and time in the name are left out,
    since they vary with each upload of the same file (UC-10 E14).

    Args:
        path: The file's path in the cloud store.
        folder: The folder that the first line names.
        key: The key that the first line names.
        number: The number that the first line names.

    Returns:
        True when the path matches, False when someone renamed or moved the file (UC-10 E21).
    """
    head, _, name = path.rpartition("/")
    expected_end = f"-{key[:_KEY_PREFIX]}-{number:04d}{FILE_SUFFIX}"
    return head.startswith(f"{folder}/{RECORDS_FOLDER}/") and name.endswith(expected_end)


def key_start(key: str) -> str:
    """Give the start of a key's fingerprint, which names the key in its files' names (D-582).

    Args:
        key: The key's fingerprint.

    Returns:
        Its first 16 characters.
    """
    return key[:_KEY_PREFIX]


def key_start_in_name(path: str) -> str | None:
    """Read from a record file's name the start of the key that sent the file (D-582).

    Args:
        path: The file's path in the cloud store.

    Returns:
        The first 16 characters of the key's fingerprint, or None for a name of another form.
    """
    named = _FILE_NAME.fullmatch(path.rpartition("/")[2])
    return None if named is None else named.group("key")


def number_in_name(path: str) -> int | None:
    """Read from a record file's name the file's number in its key's series (D-582).

    Args:
        path: The file's path in the cloud store.

    Returns:
        The number, or None for a name of another form.
    """
    named = _FILE_NAME.fullmatch(path.rpartition("/")[2])
    return None if named is None else int(named.group("number"))


def folder_of_path(path: str) -> str:
    """Give the folder that holds a record file, from its path in the cloud store.

    Args:
        path: The file's path, such as ``shared/records/2030-01-07/name.jsonl``.

    Returns:
        The part before the folder of records, such as ``shared``.
    """
    return path.partition(f"/{RECORDS_FOLDER}/")[0]
