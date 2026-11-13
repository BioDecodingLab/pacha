"""Find the forbidden names of D-1082 in the repository without writing them down.

PACHA's code, tests, documents and commit messages name no organisation, no university and
no person of the project's documents (D-1082). A list of those names inside the repository
would itself break the rule, so the check compares digests instead: a file outside the
repository holds the SHA-256 digest of each forbidden name, and the check hashes every run of
one to five words in each text it reads. The variable PACHA_NAMES_FILE names that file. When
the variable is unset, the check reads ~/.config/pacha/forbidden-names.sha256, beside the
node's other private settings.

Names and texts fold the same way before hashing: accents dropped, letters in lower case,
and words split at spaces, punctuation, underscores and each change from lower to upper case,
never between a letter and a digit.
«Fundación Ejemplo», «fundacion_ejemplo» and «FundacionEjemplo» therefore give one digest.

Check files, or print the digest of each name read from the standard input, one per line::

    python -m tools.names_check README.md src/pacha/__init__.py
    python -m tools.names_check --digest < names.txt >> ~/.config/pacha/forbidden-names.sha256
"""

import argparse
import hashlib
import os
import re
import sys
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

NAMES_FILE_VARIABLE: Final = "PACHA_NAMES_FILE"
DEFAULT_NAMES_FILE: Final = Path.home() / ".config" / "pacha" / "forbidden-names.sha256"
# The longest forbidden name has four words, so runs of five words leave room for a fuller
# form of a name without hashing every sentence of a file.
MAX_WORDS: Final = 5
# Git calls a file binary when its first 8,000 bytes hold a NUL byte, and an image always
# does. The check follows git, so it skips the contents of exactly the files that git does
# not diff as text, such as the logo, whose bytes would read as random words.
BINARY_SNIFF_BYTES: Final = 8000
# A SHA-256 digest in hexadecimal, as hashlib writes it.
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
# Runs of letters and digits; the underscore separates words, as in snake_case names.
_RUN: Final = re.compile(r"[^\W_]+")
# Inside a run, a word ends where a lower-case letter meets a capital, or where capitals meet
# a capitalised word: «FundacionEjemplo», «HTMLParser». Letters and digits stay together, so
# a hexadecimal digest such as «9fca095» stays one word and never matches a short name.
_CAMEL_BOUNDARY: Final = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_EXIT_FOUND: Final = 1
_EXIT_UNUSABLE: Final = 2


class NamesFileError(Exception):
    """The file of digests is missing or holds a line that is not a digest."""


@dataclass(frozen=True, slots=True)
class Word:
    """One folded word of a text and the line it starts on.

    Attributes:
        text: The word without accents, in lower case.
        line: The line of the text, counted from 1.
    """

    text: str
    line: int


@dataclass(frozen=True, slots=True)
class Finding:
    """One place where a forbidden name appears.

    The finding gives the place and the number of words, never the name itself, so the
    check's own output never repeats a forbidden name in a log.

    Attributes:
        source: The file or the text that holds the name.
        line: The line where the name starts, or 0 when the name sits in the file's path.
        words: The number of words of the name.
    """

    source: str
    line: int
    words: int

    def describe(self) -> str:
        """Say where the name sits, in the form that editors open.

        Returns:
            One line such as «docs/README.md:12: a forbidden name of 2 words (D-1082)».
        """
        place = f"{self.source}:{self.line}" if self.line else f"{self.source} (its path)"
        unit = "word" if self.words == 1 else "words"
        return f"{place}: a forbidden name of {self.words} {unit} (D-1082)"


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def fold_words(text: str) -> list[Word]:
    """Split a text into folded words, each with its line.

    Args:
        text: Any text, such as a file's contents or a name.

    Returns:
        The words in order, without accents and in lower case.
    """
    words: list[Word] = []
    plain = _strip_accents(text)
    line = 1
    position = 0
    for run in _RUN.finditer(plain):
        line += plain.count("\n", position, run.start())
        position = run.start()
        words.extend(Word(part.lower(), line) for part in _CAMEL_BOUNDARY.split(run.group()))
    return words


def digest_of(words: Sequence[str]) -> str:
    """Hash folded words joined by single spaces.

    Args:
        words: Folded words, as fold_words gives them.

    Returns:
        The SHA-256 digest in hexadecimal.
    """
    return hashlib.sha256(" ".join(words).encode()).hexdigest()


def name_digest(name: str) -> str:
    """Hash a name the way the check hashes the words of a file.

    Args:
        name: A name, written in any case and with or without accents.

    Returns:
        The SHA-256 digest of the folded name.

    Raises:
        ValueError: The name holds no letter and no digit.
    """
    words = [word.text for word in fold_words(name)]
    if not words:
        msg = "a name needs at least one letter or digit"
        raise ValueError(msg)
    return digest_of(words)


def load_digests(path: Path) -> frozenset[str]:
    """Read the digests of the forbidden names.

    Each line holds one digest; blank lines and lines that start with «#» are skipped.

    Args:
        path: The file of digests.

    Returns:
        The digests.

    Raises:
        NamesFileError: The file cannot be read, or one of its lines is not a digest.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        msg = f"cannot read the file of digests {path}: {error.strerror}"
        raise NamesFileError(msg) from error
    digests: set[str] = set()
    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not _DIGEST.fullmatch(line):
            msg = f"{path}:{number} is not a SHA-256 digest in lower-case hexadecimal"
            raise NamesFileError(msg)
        digests.add(line)
    return frozenset(digests)


def find_names(text: str, digests: frozenset[str], source: str) -> list[Finding]:
    """Find every run of words in a text whose digest is forbidden.

    Args:
        text: The text to search.
        digests: The digests of the forbidden names.
        source: The name of the text, repeated in each finding.

    Returns:
        One finding per forbidden run, in the order of the text.
    """
    words = fold_words(text)
    findings: list[Finding] = []
    for start, first in enumerate(words):
        for size in range(1, MAX_WORDS + 1):
            run = words[start : start + size]
            if len(run) < size:
                break
            if digest_of([word.text for word in run]) in digests:
                findings.append(Finding(source, first.line, size))
    return findings


def check_file(path: Path, digests: frozenset[str]) -> list[Finding]:
    """Find forbidden names in a file's path and, unless the file is binary, in its contents.

    A file is binary when a NUL byte sits in its first BINARY_SNIFF_BYTES bytes, as git
    decides. In a text file, a byte that is not UTF-8 reads as a replacement character, so a
    file in another encoding is still searched.

    Args:
        path: The file, relative to the repository.
        digests: The digests of the forbidden names.

    Returns:
        The findings in the path first, then those in the contents.
    """
    in_path = [Finding(str(path), 0, found.words) for found in find_names(str(path), digests, "")]
    data = path.read_bytes()
    if b"\0" in data[:BINARY_SNIFF_BYTES]:
        return in_path
    text = data.decode("utf-8", errors="replace")
    return in_path + find_names(text, digests, str(path))


def names_file() -> Path:
    """Locate the file of digests.

    Returns:
        The path that PACHA_NAMES_FILE names, or the default path outside the repository.
    """
    configured = os.environ.get(NAMES_FILE_VARIABLE)
    return Path(configured) if configured else DEFAULT_NAMES_FILE


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the check's output is the list of findings that the writer reads.


def _digest_lines(lines: Iterator[str]) -> int:
    for line in lines:
        if line.strip():
            _print(name_digest(line))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Check files for forbidden names, or print the digests of names.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when no file names a forbidden name, 1 when one does, and 2 when the file of
        digests is missing or malformed.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.names_check", description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, help="the files to check")
    parser.add_argument(
        "--digest",
        action="store_true",
        help="print the digest of each name read from the standard input, one name per line",
    )
    arguments = parser.parse_args(argv)
    if arguments.digest:
        return _digest_lines(iter(sys.stdin))
    try:
        digests = load_digests(names_file())
    except NamesFileError as error:
        _print(f"names check: {error}")
        _print(f"Set {NAMES_FILE_VARIABLE} to the file of digests of D-1082.")
        return _EXIT_UNUSABLE
    findings = [finding for path in arguments.files for finding in check_file(path, digests)]
    for finding in findings:
        _print(finding.describe())
    return _EXIT_FOUND if findings else 0


if __name__ == "__main__":
    sys.exit(main())
