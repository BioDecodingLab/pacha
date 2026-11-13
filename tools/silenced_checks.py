"""Refuse a silenced check that gives no reason in words on the same line.

A check may be silenced only with its reason in words on the same line, because a developer
who reads only the code must learn why the rule does not apply there (CODING_RULES §2,
D-1063). A bare «noqa», «type: ignore», «eslint-disable» or «allow(...)» therefore fails. The
check knows the silencing comments of each language PACHA writes, and it reads only the real
comments of Python code, so a test may hold such a comment inside a string. A Rust attribute
may give its reason inside itself as «reason = "..."», as Rust's lint attributes allow.

A reason counts when the rest of the line, after the comment and the rule codes it names,
holds at least three words of two or more letters, such as «-- nightly.sh shows this line».

    python -m tools.silenced_checks <file> ...
"""

import argparse
import io
import re
import sys
import tokenize
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

# Three words make the shortest reason that says why, such as «the summary reads this».
MIN_REASON_WORDS: Final = 3
# A word stands alone: the letters of a rule code such as «AA0» make no word.
_WORD: Final = re.compile(r"\b[^\W\d_]{2,}\b")
# Comment markers and separators carry no reason, so they leave the line before counting.
_MARKERS: Final = re.compile(r"-->|\*/|<!--|/\*|//|--|#")
# Inline code in Markdown mentions a directive without using it.
_INLINE_CODE: Final = re.compile(r"`[^`]*`")
_RUST_REASON: Final = re.compile(r"reason\s*=\s*\"([^\"]*)\"")

_PYTHON: Final = (
    re.compile(r"#\s*(?:ruff:\s*)?noqa(?::\s*[A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*)?"),
    re.compile(r"#\s*type:\s*ignore(?:\[[^\]]*\])?"),
    re.compile(r"#\s*pyright:\s*ignore(?:\[[^\]]*\])?"),
    re.compile(r"#\s*mypy:\s*ignore-errors"),
    re.compile(r"#\s*pylint:\s*disable(?:-next)?=[\w-]+(?:\s*,\s*[\w-]+)*"),
    re.compile(r"#\s*nosec(?:\s+B\d+(?:\s*,\s*B\d+)*)?"),
    re.compile(r"#\s*pragma:\s*no\s+(?:cover|branch)"),
    re.compile(r"#\s*fmt:\s*(?:off|skip)"),
)
_SHELL: Final = (re.compile(r"#\s*shellcheck\s+disable=SC\d+(?:\s*,\s*SC\d+)*"),)
_SCRIPT: Final = (
    re.compile(
        r"(?://|/\*)\s*eslint-disable(?:-next-line|-line)?(?:\s+[@\w/-]+(?:\s*,\s*[@\w/-]+)*)?"
    ),
    re.compile(r"//\s*@ts-(?:ignore|expect-error|nocheck)"),
    re.compile(r"(?://|/\*)\s*prettier-ignore"),
    re.compile(r"/\*\s*(?:istanbul|v8|c8)\s+ignore(?:\s+(?:next|if|else|file|start|stop))?"),
)
_RUST: Final = (re.compile(r"#!?\[\s*(?:allow|expect)\s*\(([^\]]*)\)\s*\]"),)
_MARKDOWN: Final = (
    # A rule is named by its number, such as MD013, or by its hyphenated alias, such as
    # line-length, so the words of the reason that follow stay out of the match.
    re.compile(
        r"<!--\s*markdownlint-disable(?:-next-line|-line|-file)?"
        r"(?:\s+(?:MD\d{3}|[a-z]+(?:-[a-z]+)+))*"
    ),
    re.compile(r"<!--\s*vale\s+(?:off|[\w.]+\s*=\s*NO)"),
    re.compile(r"<!--\s*prettier-ignore(?:-start)?"),
)
# Every text file may hold gitleaks's own marker for a line that looks like a secret.
_ANY: Final = (re.compile(r"gitleaks:allow"),)

_BY_SUFFIX: Final[dict[str, tuple[re.Pattern[str], ...]]] = {
    ".py": _PYTHON,
    ".pyi": _PYTHON,
    ".sh": _SHELL,
    ".bash": _SHELL,
    **dict.fromkeys((".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"), _SCRIPT),
    ".rs": _RUST,
    ".md": _MARKDOWN,
}


@dataclass(frozen=True, slots=True)
class Silencing:
    """One silenced check without its reason.

    Attributes:
        path: The file, relative to the repository.
        line: The line of the silencing comment, counted from 1.
        directive: The silencing comment as written.
    """

    path: PurePosixPath
    line: int
    directive: str

    def describe(self) -> str:
        """Say where the silenced check sits and what it lacks.

        Returns:
            One line in the form that editors open.
        """
        return (
            f"{self.path}:{self.line}: «{self.directive}» needs its reason in words on the same"
            " line (CODING_RULES §2)"
        )


def has_reason(rest: str) -> bool:
    """Tell whether the text after a silencing comment states a reason.

    Args:
        rest: The rest of the line after the comment and its codes.

    Returns:
        True when the text holds at least three words of two or more letters.
    """
    return len(_WORD.findall(_MARKERS.sub(" ", rest))) >= MIN_REASON_WORDS


def _judge_line(text: str, patterns: Sequence[re.Pattern[str]]) -> Iterator[str]:
    for pattern in patterns:
        for match in pattern.finditer(text):
            inside = _RUST_REASON.search(match.group(1)) if pattern in _RUST else None
            if inside is not None and has_reason(inside.group(1)):
                continue
            if not has_reason(text[match.end() :]):
                yield match.group().strip()


def _python_comments(text: str) -> Iterator[tuple[int, str]]:
    # Only real comments count, so a directive inside a string, such as a test's input,
    # never fails the check. Code that does not parse yields its lines whole, which keeps
    # the check working on a file that Ruff will refuse anyway.
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        yield from enumerate(text.splitlines(), start=1)
        return
    for token in tokens:
        if token.type == tokenize.COMMENT:
            yield token.start[0], token.string


def _lines(path: PurePosixPath, text: str) -> Iterator[tuple[int, str]]:
    if path.suffix in {".py", ".pyi"}:
        yield from _python_comments(text)
    elif path.suffix == ".md":
        for number, line in enumerate(text.splitlines(), start=1):
            yield number, _INLINE_CODE.sub(" ", line)
    else:
        yield from enumerate(text.splitlines(), start=1)


def find_silencings(path: PurePosixPath, text: str) -> list[Silencing]:
    """Find each silenced check in a file that lacks its reason.

    Args:
        path: The file, relative to the repository; its suffix chooses the comments to read.
        text: The file's contents.

    Returns:
        One silencing per bare directive, in the order of the file.
    """
    patterns = (*_BY_SUFFIX.get(path.suffix, ()), *_ANY)
    return [
        Silencing(path, number, directive)
        for number, line in _lines(path, text)
        for directive in _judge_line(line, patterns)
    ]


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the check's output is the list of bare directives that the writer reads.


def main(argv: Sequence[str] | None = None) -> int:
    """Report every silenced check without its reason.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when every silenced check states its reason, and 1 otherwise.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.silenced_checks", description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, help="the files to check")
    arguments = parser.parse_args(argv)
    silencings = [
        silencing
        for path in arguments.files
        for silencing in find_silencings(
            PurePosixPath(path.as_posix()), path.read_text(encoding="utf-8", errors="replace")
        )
    ]
    for silencing in silencings:
        _print(silencing.describe())
    return 1 if silencings else 0


if __name__ == "__main__":
    sys.exit(main())
