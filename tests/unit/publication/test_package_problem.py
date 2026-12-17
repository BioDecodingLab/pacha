"""Unit tests of how a problem of a package says where it sits (UC-11 E3)."""

import pytest

from pacha.publication.checks import Problem


@pytest.mark.parametrize(
    ("problem", "text"),
    [
        (
            Problem("deployments.csv", 3, "cameraTilt", "deployment ST04_R1", "above 90"),
            "deployments.csv, row 3 (deployment ST04_R1), cameraTilt: above 90",
        ),
        (
            Problem("datapackage.json", None, "contributors/0/role", None, "not a role"),
            "datapackage.json, contributors/0/role: not a role",
        ),
        (Problem("media.csv", None, None, None, "file not found"), "media.csv: file not found"),
        (Problem("media.csv", 2, None, None, "blank row"), "media.csv, row 2: blank row"),
    ],
)
def test_a_problem_says_its_file_row_subject_and_field_in_one_line(
    problem: Problem, text: str
) -> None:
    assert problem.text == text
