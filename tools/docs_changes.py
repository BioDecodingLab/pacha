"""Read which lines of the pages a branch adds or changes.

The pages of docs/ held 238 table cells of more than two sentences and 567 lists and tables
without a colon before them on 16 December 2026, so a check that read every page would fail
each pull request on text that this pull request did not write. The writing check therefore
reads only the lines that the branch adds or changes since its base, as the check «pre-commit»
reads only the files that the branch changes (D-1119). A page keeps its older faults until
someone edits them.

    changes = read_changes(base, [Path("docs")])
    changes.touches(PurePosixPath("docs/checks.md"), {12, 13})
"""

import re
import shutil
import subprocess  # nosec B404 # the helper asks git, the repository's own tool, for a diff.
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final

# A hunk header of a diff with no context lines reads «@@ -12,0 +13,3 @@»: the new lines start
# at 13 and run for 3; a count that git leaves out means one line.
_HUNK: Final = re.compile(r"^@@ -\S+ \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")
# A deleted file's header reads «+++ /dev/null», which this pattern does not match.
_NEW_FILE: Final = re.compile(r"^\+\+\+ b/(?P<path>[^\t]+)")


@dataclass(frozen=True, slots=True)
class Changes:
    """The lines that a branch adds or changes in the pages it reads.

    Attributes:
        lines: For each page that git tracks, the lines of its new text that differ from the
            base, counted from 1.
        new_pages: The pages that git does not track yet, whose every line is new.
    """

    lines: Mapping[PurePosixPath, frozenset[int]]
    new_pages: frozenset[PurePosixPath]

    def touches(self, page: PurePosixPath, numbers: Iterable[int]) -> bool:
        """Tell whether the branch wrote one of the given lines of a page.

        Args:
            page: The page, relative to the repository.
            numbers: The lines to look at, counted from 1.

        Returns:
            True when the page is new, or when one of the lines is new or changed.
        """
        return page in self.new_pages or not self.lines.get(page, frozenset()).isdisjoint(numbers)


def parse_diff(diff: str) -> Mapping[PurePosixPath, frozenset[int]]:
    """Read the new lines of each file from a diff made with no context lines.

    Args:
        diff: The output of `git diff --unified=0` over the files of one repository.

    Returns:
        For each file that the diff does not delete, the lines of its new text that the diff
        adds or changes. A file whose hunks only delete lines is not listed.
    """
    found: dict[PurePosixPath, set[int]] = {}
    current: PurePosixPath | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            named = _NEW_FILE.match(line)
            current = PurePosixPath(named["path"]) if named else None
        elif current is not None and (hunk := _HUNK.match(line)):
            start = int(hunk["start"])
            count = int(hunk["count"]) if hunk["count"] is not None else 1
            # A hunk that only deletes lines has a count of 0, and its range is empty.
            found.setdefault(current, set()).update(range(start, start + count))
    return MappingProxyType({page: frozenset(numbers) for page, numbers in found.items()})


def _git(*arguments: str) -> str:
    git = shutil.which("git")
    if git is None:
        message = "git is not on the PATH of this computer"
        raise RuntimeError(message)
    result = subprocess.run(  # noqa: S603 -- git is the repository's own tool, with no shell.
        [git, "-c", "core.quotePath=false", *arguments],  # nosec B603 # no shell runs.
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        message = f"git {arguments[0]} failed: {result.stderr.strip()}"
        raise RuntimeError(message)
    return result.stdout


def _untracked(paths: Sequence[Path]) -> Iterator[PurePosixPath]:
    listing = _git("ls-files", "--others", "--exclude-standard", "-z", "--", *map(str, paths))
    for name in listing.split("\0"):
        if name:
            yield PurePosixPath(name)


def read_changes(base: str, paths: Sequence[Path]) -> Changes:
    """Ask git which lines of the pages under the given paths differ from the base.

    The comparison covers the files on disk, committed or not, as the check «pre-commit» does.

    Args:
        base: A commit of the repository, such as the merge base of the branch and main.
        paths: The files and folders to compare, relative to the current folder.

    Returns:
        The new lines of each tracked page, and the pages that git does not track yet.

    Raises:
        RuntimeError: When git cannot make the comparison, for instance when the base is no
            commit; a check must fail then and never pass on a doubt (D-1119).
    """
    # A page that a branch only moves keeps its older faults, so git pairs a renamed page with
    # its old text and lists only the lines that differ.
    diff = _git(
        "diff",
        "--unified=0",
        "--no-color",
        "--no-ext-diff",
        "--find-renames",
        "--relative",
        base,
        "--",
        *map(str, paths),
    )
    return Changes(parse_diff(diff), frozenset(_untracked(paths)))
