"""Tests of the reading of a diff into the lines that a branch wrote."""

from pathlib import PurePosixPath
from typing import TYPE_CHECKING, cast

import pytest

from tools.docs_changes import Changes, parse_diff

if TYPE_CHECKING:
    from collections.abc import MutableMapping

PAGE = PurePosixPath("docs/page.md")
OTHER = PurePosixPath("docs/other.md")


def _diff(path: str, *hunks: str) -> str:
    header = [f"diff --git a/{path} b/{path}", "index 1111111..2222222 100644"]
    return "\n".join([*header, f"--- a/{path}", f"+++ b/{path}", *hunks])


@pytest.mark.parametrize(
    ("hunk", "lines"),
    [
        ("@@ -3,0 +4,3 @@ context", {4, 5, 6}),
        ("@@ -7 +7 @@", {7}),
        ("@@ -7,2 +7,2 @@", {7, 8}),
        ("@@ -5 +4,0 @@", set()),
    ],
    ids=["added lines", "one line changed", "two lines changed", "lines deleted only"],
)
def test_a_hunk_gives_the_new_lines_it_adds_or_changes(hunk: str, lines: set[int]) -> None:
    changes = parse_diff(_diff("docs/page.md", hunk))

    assert changes.get(PAGE, frozenset()) == lines


def test_each_file_of_a_diff_keeps_the_lines_of_its_own_hunks() -> None:
    text = "\n".join(
        [
            _diff("docs/page.md", "@@ -1 +1 @@", "@@ -9,0 +10,2 @@"),
            _diff("docs/other.md", "@@ -2,0 +3 @@"),
        ]
    )

    assert parse_diff(text) == {PAGE: frozenset({1, 10, 11}), OTHER: frozenset({3})}


def test_the_lines_that_a_diff_gives_cannot_be_changed_by_the_one_who_reads_them() -> None:
    changes = cast(
        "MutableMapping[PurePosixPath, frozenset[int]]",
        parse_diff(_diff("docs/page.md", "@@ -7 +7 @@")),
    )

    with pytest.raises(TypeError):
        changes[OTHER] = frozenset({1})


def test_a_deleted_file_has_no_new_lines() -> None:
    text = _diff("docs/page.md", "@@ -1,3 +0,0 @@").replace("+++ b/docs/page.md", "+++ /dev/null")

    assert parse_diff(text) == {}


def test_a_path_with_a_space_keeps_its_whole_name() -> None:
    text = _diff("docs/a page.md", "@@ -1 +1 @@").replace(
        "+++ b/docs/a page.md", "+++ b/docs/a page.md\t"
    )

    assert parse_diff(text) == {PurePosixPath("docs/a page.md"): frozenset({1})}


@pytest.mark.parametrize(
    ("numbers", "touched"),
    [({10}, True), ({9, 10, 11}, True), ({9, 11}, False), (set(), False)],
    ids=["a new line", "one of three", "none of the lines", "no line"],
)
def test_a_tracked_page_is_touched_by_one_of_its_new_lines(
    *, numbers: set[int], touched: bool
) -> None:
    changes = Changes({PAGE: frozenset({10})}, frozenset())

    assert changes.touches(PAGE, numbers) is touched


def test_a_page_that_git_does_not_track_is_touched_on_every_line() -> None:
    changes = Changes({}, frozenset({PAGE}))

    assert changes.touches(PAGE, {1})


def test_a_page_with_no_change_is_never_touched() -> None:
    changes = Changes({PAGE: frozenset({1})}, frozenset())

    assert not changes.touches(OTHER, {1})
