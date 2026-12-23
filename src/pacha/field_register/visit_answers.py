"""The answers of a visit that a later import compares, three ways (D-656, D-647).

The register keeps each of these answers as the last import that a coordinator confirmed read it.
Three values therefore tell her own correction from Epicollect's change. Epicollect changed an
answer when its value now differs from the imported one. She corrected it when the visit's value
differs from the imported one.
"""

import dataclasses
import datetime as dt
from collections.abc import Mapping
from typing import Final

from pacha.shared_kernel.enumerations import VisitAction, VisitAnswerKind

# The order in which a later import lists the answers. The other answers stay as written and
# follow their own question (D-650, D-656).
COMPARED_ANSWERS: Final = (
    VisitAnswerKind.DATE_AND_TIME,
    VisitAnswerKind.ACTION,
    VisitAnswerKind.CAMERA_ON,
    VisitAnswerKind.CLOCK_FOUND_WRONG,
    VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION,
    VisitAnswerKind.CAMERA,
)


@dataclasses.dataclass(frozen=True)
class VisitAnswers:
    """The six answers of one visit that one source holds.

    Attributes:
        moment: The date and time of the visit, with its offset.
        action: What the team did.
        camera_on: Whether the camera was on; None when the question was left empty.
        clock_found_wrong: Whether the clock was found wrong; None when left empty.
        camera_time_before_correction: The time that the camera showed before the correction.
        camera: The camera's label, as the source writes it.
    """

    moment: dt.datetime
    action: VisitAction
    camera_on: bool | None
    clock_found_wrong: bool | None
    camera_time_before_correction: dt.datetime | None
    camera: str


@dataclasses.dataclass(frozen=True)
class AnswerDifference:
    """One answer of a listed visit that Epicollect or the coordinator changed.

    Attributes:
        meaning: Which answer.
        held: The value that PACHA holds.
        epicollect: Epicollect's value now, or None when Epicollect did not change it.
        coordinator: Her corrected value, or None when she did not correct it.
    """

    meaning: VisitAnswerKind
    held: str
    epicollect: str | None
    coordinator: str | None


def compare_answers(
    imported: Mapping[VisitAnswerKind, str],
    held: Mapping[VisitAnswerKind, str],
    now: Mapping[VisitAnswerKind, str],
) -> list[AnswerDifference]:
    """List the answers of a visit that Epicollect changed or the coordinator corrected.

    Args:
        imported: Each compared answer as the last confirmed import read it.
        held: Each compared answer as PACHA holds the visit.
        now: Each compared answer as Epicollect holds it now.

    Returns:
        One difference per answer that either side changed, in the order of the compared answers.
        Empty when Epicollect changed none, because the visit is then not listed (D-656).
    """
    changed = {meaning for meaning in COMPARED_ANSWERS if now[meaning] != imported[meaning]}
    if not changed:
        return []
    return [
        AnswerDifference(
            meaning,
            held[meaning],
            now[meaning] if meaning in changed else None,
            held[meaning] if held[meaning] != imported[meaning] else None,
        )
        for meaning in COMPARED_ANSWERS
        if meaning in changed or held[meaning] != imported[meaning]
    ]
