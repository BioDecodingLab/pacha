"""Read the lines that a branch writes with real git, and keep the writing check to them.

The pages of docs/ held faults that no pull request wrote when the check began, so the check
reads only the lines that the branch adds or changes since its base (D-1119). These tests
arrange a throwaway repository with a main, an origin/main and a branch, and ask git for the
difference as the check does, committed or not.
"""

import os
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest

from tests.support.throwaway_repository import ThrowawayRepository, start_branch
from tools.docs_changes import Changes, read_changes
from tools.docs_rules import main

DECISIONS = (
    "# Decisions\n\n## Rules of the code\n\n| Decision | A |\n| --- | --- |\n| D-1063 | x |\n"
)
# Line 7 holds a cell of three sentences that every branch inherits from main; line 8 holds
# a cell that is fine until a branch writes a fault into it.
OLD_PAGE = """# Old

The following table gives rows:

| A | B |
| --- | --- |
| One. Two. Three. | x |
| fine | y |
"""
A_CELL_OF_THREE = "| Four. Five. Six. | y |"


@pytest.fixture(name="repository")
def _repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ThrowawayRepository:
    """Arrange a throwaway main that holds the decisions and one page, and a branch from it.

    The test stands in the repository, and git reads only the settings of the test's own folder.
    """
    repository = start_branch(
        tmp_path,
        {
            "docs/decisions.md": DECISIONS,
            "docs/old.md": OLD_PAGE,
            "README.md": "A readme.\n",
            ".gitignore": "docs/scratch/\n",
        },
    )
    for name in set(os.environ) - set(repository.environment):
        monkeypatch.delenv(name)
    for name, value in repository.environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(repository.folder)
    return repository


def test_the_lines_of_a_commit_an_edit_and_a_new_page_are_the_branchs_own(
    repository: ThrowawayRepository,
) -> None:
    committed = OLD_PAGE.replace("| fine | y |", A_CELL_OF_THREE)
    repository.write("docs/old.md", committed)
    repository.commit_all()
    repository.write("docs/old.md", committed + "\nAn edit on disk.\n")
    repository.write("docs/new.md", "# New\n")
    repository.write("docs/scratch/ignored.md", "The rule is D-1063.\n")
    repository.write("README.md", "An edited readme.\n")
    repository.write("notes.md", "A page outside docs/.\n")

    changes = read_changes("origin/main", [Path("docs")])

    assert changes == Changes(
        {PurePosixPath("docs/old.md"): frozenset({8, 9, 10})},
        frozenset({PurePosixPath("docs/new.md")}),
    )


def test_a_branch_fails_on_the_faults_of_its_own_lines_and_not_on_the_older_ones(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.write("docs/old.md", OLD_PAGE.replace("| fine | y |", A_CELL_OF_THREE))
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["docs/old.md:8", "cell-sentences"]]


def test_an_edit_that_git_has_not_committed_counts_as_the_branchs_own(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.write("docs/old.md", OLD_PAGE.replace("The following", "D-1063 and the following"))

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["docs/old.md:3", "decision-link"]]


def test_a_new_page_that_git_does_not_track_is_checked_on_every_line(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.write(
        "docs/new.md", "# New\n\nThe rule is D-1063.\n\n- A list, no sentence first.\n"
    )

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [
        ["docs/new.md:3", "decision-link"],
        ["docs/new.md:5", "colon-introduction"],
    ]


def test_a_page_with_a_letter_beyond_ascii_in_its_name_is_checked_on_its_lines(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.write("docs/café.md", "# Café\n\nThe rule is D-1063.\n")
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["docs/café.md:3", "decision-link"]]


def test_a_run_from_a_folder_below_the_repository_reads_the_pages_under_it(
    repository: ThrowawayRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.write("docs/old.md", OLD_PAGE.replace("| fine | y |", A_CELL_OF_THREE))
    repository.commit_all()
    monkeypatch.chdir(repository.folder / "docs")

    status = main(["--since", "origin/main", "--decisions", "decisions.md", "."])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["old.md:8", "cell-sentences"]]


@pytest.mark.parametrize(
    ("setting", "value"),
    [("color.ui", "always"), ("diff.external", "true")],
    ids=["colour", "external diff program"],
)
def test_a_developers_diff_settings_do_not_change_the_lines_that_the_check_reads(
    repository: ThrowawayRepository,
    capsys: pytest.CaptureFixture[str],
    setting: str,
    value: str,
) -> None:
    repository.git("config", setting, value)
    repository.write("docs/old.md", OLD_PAGE.replace("| fine | y |", A_CELL_OF_THREE))
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["docs/old.md:8", "cell-sentences"]]


def test_a_branch_that_writes_no_page_passes_although_main_holds_older_faults(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.write("README.md", "A readme.\n")
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    assert (status, capsys.readouterr().out) == (0, "")
    assert main(["docs"]) == 1


def test_a_page_that_the_branch_only_moves_keeps_its_older_faults(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    # A developer's setting must not change what the check reads, so the check asks for renames.
    repository.git("config", "diff.renames", "false")
    repository.git("mv", "docs/old.md", "docs/moved.md")
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    assert (status, capsys.readouterr().out) == (0, "")


def test_a_moved_page_is_checked_on_the_lines_that_the_branch_changes_in_it(
    repository: ThrowawayRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.git("mv", "docs/old.md", "docs/moved.md")
    repository.write("docs/moved.md", OLD_PAGE.replace("| fine | y |", A_CELL_OF_THREE))
    repository.commit_all()

    status = main(["--since", "origin/main", "docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [["docs/moved.md:8", "cell-sentences"]]


def test_a_deleted_page_has_no_line_to_check(repository: ThrowawayRepository) -> None:
    (repository.folder / "docs" / "old.md").unlink()
    repository.commit_all()

    assert main(["--since", "origin/main", "docs"]) == 0


@pytest.mark.usefixtures("repository")
def test_a_base_that_is_no_commit_fails_the_check_and_says_why(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["--since", "no-such-commit", "docs"])

    captured = capsys.readouterr()
    assert (status, captured.out) == (2, "")
    assert captured.err.startswith("git diff failed:")


def test_a_run_without_git_on_the_path_fails_the_check_and_says_why(
    repository: ThrowawayRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", str(repository.folder))

    status = main(["--since", "origin/main", "docs"])

    assert (status, capsys.readouterr().err) == (2, "git is not on the PATH of this computer\n")


_Edit = Callable[[str], str]


@pytest.mark.parametrize(
    "edit",
    [lambda page: page.replace("| fine | y |", "| fine | z |"), lambda page: page + "\nMore.\n"],
    ids=["a cell changed", "a paragraph added"],
)
def test_a_branch_that_writes_clean_lines_passes_although_the_page_holds_an_older_fault(
    repository: ThrowawayRepository, edit: _Edit
) -> None:
    repository.write("docs/old.md", edit(OLD_PAGE))
    repository.commit_all()

    assert main(["--since", "origin/main", "docs"]) == 0
