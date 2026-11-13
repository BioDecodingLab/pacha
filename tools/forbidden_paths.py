"""Refuse the files that must never enter the repository (C22 and C23 of D-1066).

Nothing private enters PACHA's repository: no key or secret, no module's database, no model
weights, no real media and nothing from the organisation's private folder (C22 and C23 of
D-1066, D-1107). Each rule below names a kind of file and its reason. Media and spreadsheets
may sit under tests/fixtures/ only, because the integration tests read one invented sample of
each format (D-1119), and each such sample stays under 512 KiB, since a camera's photo weighs
several megabytes. No file of any kind passes 5 MiB, which also stops a real file whose
suffix no rule names.

    python -m tools.forbidden_paths <file> ...
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Final

FIXTURES: Final = PurePosixPath("tests/fixtures")
# Five mebibytes hold the largest lock file of a scaffold with room to spare, and stop a
# camera's video or a model's weights.
MAX_FILE_BYTES: Final = 5 * 1024 * 1024
# An invented sample photo of a few pixels weighs a few kilobytes; a camera's photo weighs
# several megabytes.
MAX_FIXTURE_BYTES: Final = 512 * 1024
# The organisation's camera cards, form, R script and spreadsheet live in this folder outside
# the repository, and tests reach them only through PACHA_PRIVATE_DATA (D-1107).
PRIVATE_FOLDER: Final = "private_data"


class Kind(Enum):
    """Why a kind of file stays out of the repository."""

    CREDENTIAL = "a key or a password, kept in GitHub's encrypted store (C26 of D-1066)"
    DATABASE = "a module's SQLite or DuckDB file, which PACHA rebuilds from the record files"
    WEIGHTS = "model weights, which live in the shared folder (C23 of D-1066, S6 of D-1061)"
    MEDIA = "a photo, a video or a sound, which may enter only as a small invented fixture"
    SPREADSHEET = "a spreadsheet, which may enter only as a small invented fixture"
    DOCUMENT = "a Word document; docs/ holds Markdown only (C28 of D-1070)"


@dataclass(frozen=True, slots=True)
class Rule:
    """One pattern of file names and the kind of file it catches.

    Attributes:
        pattern: A shell pattern matched against the file's name in lower case.
        kind: The kind of file, which gives the reason.
    """

    pattern: str
    kind: Kind


def _rules(kind: Kind, *patterns: str) -> tuple[Rule, ...]:
    return tuple(Rule(pattern, kind) for pattern in patterns)


RULES: Final[tuple[Rule, ...]] = (
    *_rules(
        Kind.CREDENTIAL,
        *("*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.kdbx"),
        *("id_rsa*", "id_ecdsa*", "id_ed25519*", ".env", ".env.*", "*_token", "*.token"),
        *(".netrc", ".pypirc", "rclone.conf", "credentials.json"),
    ),
    *_rules(
        Kind.DATABASE,
        *("*.sqlite", "*.sqlite3", "*.db", "*.duckdb"),
        *("*.sqlite-wal", "*.sqlite-shm", "*.db-wal", "*.db-shm"),
    ),
    *_rules(Kind.WEIGHTS, "*.onnx", "*.pt", "*.pth", "*.ckpt", "*.safetensors", "*.tflite"),
    *_rules(
        Kind.MEDIA,
        *("*.jpg", "*.jpeg", "*.heic", "*.heif", "*.tif", "*.tiff", "*.dng", "*.cr2", "*.nef"),
        *("*.arw", "*.mp4", "*.mov", "*.avi", "*.mts", "*.m2ts", "*.m4v", "*.mkv"),
        *("*.wav", "*.mp3", "*.m4a"),
    ),
    *_rules(Kind.SPREADSHEET, "*.xlsx", "*.xls", "*.ods"),
    *_rules(Kind.DOCUMENT, "*.docx", "*.doc"),
)
# Media and spreadsheets may enter as fixtures; a credential, a database, weights or a Word
# document never may.
_FIXTURE_KINDS: Final = frozenset({Kind.MEDIA, Kind.SPREADSHEET})


@dataclass(frozen=True, slots=True)
class Refusal:
    """One file that may not enter, and why.

    Attributes:
        path: The file, relative to the repository.
        reason: Why the file stays out.
    """

    path: PurePosixPath
    reason: str

    def describe(self) -> str:
        """Say which file stays out and why.

        Returns:
            One line that starts with the file's path and the rule that refuses it.
        """
        return f"{self.path}: refused (C22 of D-1066), {self.reason}"


def kind_of(path: PurePosixPath) -> Kind | None:
    """Find the kind of a file from its name.

    Args:
        path: The file, relative to the repository.

    Returns:
        The kind of the first rule whose pattern matches the name, or None.
    """
    name = path.name.lower()
    return next((rule.kind for rule in RULES if fnmatchcase(name, rule.pattern)), None)


def judge(path: PurePosixPath, size: int) -> Refusal | None:
    """Decide whether one file may enter the repository.

    Args:
        path: The file, relative to the repository.
        size: The file's size in bytes.

    Returns:
        The refusal, or None when the file may enter.
    """
    if PRIVATE_FOLDER in path.parts:
        return Refusal(path, "a file of the organisation's private folder (D-1107)")
    kind = kind_of(path)
    in_fixtures = path.is_relative_to(FIXTURES)
    if kind is not None and not (kind in _FIXTURE_KINDS and in_fixtures):
        return Refusal(path, kind.value)
    if kind is not None and size > MAX_FIXTURE_BYTES:
        return Refusal(path, f"a fixture of {size} bytes, over the {MAX_FIXTURE_BYTES} of a sample")
    if size > MAX_FILE_BYTES:
        return Refusal(path, f"a file of {size} bytes, over the limit of {MAX_FILE_BYTES}")
    return None


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the check's output is the list of refused files that the writer reads.


def main(argv: Sequence[str] | None = None) -> int:
    """Refuse each file that may not enter the repository.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when every file may enter, and 1 otherwise.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.forbidden_paths", description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, help="the files to check")
    arguments = parser.parse_args(argv)
    refusals = [
        refusal
        for path in arguments.files
        if (refusal := judge(PurePosixPath(path.as_posix()), path.stat().st_size)) is not None
    ]
    for refusal in refusals:
        _print(refusal.describe())
    return 1 if refusals else 0


if __name__ == "__main__":
    sys.exit(main())
