"""The three-way comparison of a visit's answers (D-656): imported, held and Epicollect's now."""

import pytest

from pacha.field_register.visit_answers import (
    COMPARED_ANSWERS,
    AnswerDifference,
    compare_answers,
)
from pacha.shared_kernel.enumerations import VisitAnswerKind

_TIME = VisitAnswerKind.DATE_AND_TIME
_IMPORTED = dict.fromkeys(COMPARED_ANSWERS, "") | {_TIME: "11:53"}


@pytest.mark.parametrize(
    ("held", "now", "expected"),
    [
        pytest.param("11:53", "10:00", [("11:53", "10:00", None)], id="only-epicollect"),
        pytest.param("09:53", "11:53", [], id="only-she-so-not-listed"),
        pytest.param("09:53", "09:53", [("09:53", "09:53", "09:53")], id="both-to-one-value"),
        pytest.param("09:53", "10:00", [("09:53", "10:00", "09:53")], id="both-to-two-values"),
        pytest.param("11:53", "11:53", [], id="neither"),
    ],
)
def test_an_answer_is_compared_three_ways(
    held: str, now: str, expected: list[tuple[str, str | None, str | None]]
) -> None:
    """Each side that left the imported value shows its own value in its own column."""
    differences = compare_answers(_IMPORTED, _IMPORTED | {_TIME: held}, _IMPORTED | {_TIME: now})

    assert differences == [AnswerDifference(_TIME, *row) for row in expected]


def test_a_listed_visit_shows_every_answer_that_either_side_changed() -> None:
    """Her correction of one answer shows beside Epicollect's change of another (D-656)."""
    camera = VisitAnswerKind.CAMERA
    imported = _IMPORTED | {camera: "CAM 22"}

    differences = compare_answers(
        imported, imported | {_TIME: "09:53"}, imported | {camera: "CAM 23"}
    )

    assert differences == [
        AnswerDifference(_TIME, "09:53", None, "09:53"),
        AnswerDifference(camera, "CAM 22", "CAM 23", None),
    ]
