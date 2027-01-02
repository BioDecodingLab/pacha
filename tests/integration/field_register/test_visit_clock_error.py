"""The clock's error of a visit follows the answers that a coordinator accepts from the form.

The season is that of the visit corrections, whose revision of May says that the camera's clock was
wrong (UC-13 V14, D-1036). A file of its own keeps each module under Pylint's 1,000 lines.
"""

import datetime as dt
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import AnswerChoice
from pacha.shared_kernel.enumerations import AnswerSource
from tests.integration.field_register.test_visit_corrections import (
    MAY,
    _change_in_epicollect,
    _changes,
    _season,
    _visit,
)
from tests.support.field_register import COORDINATOR, RegisterWorld, typed_time


@pytest.mark.parametrize(
    ("answers", "question", "error"),
    [
        pytest.param(
            {"camera_time_before_correction": typed_time(2025, 5, 7, 11, 30)},
            "8_Hora_camara",
            dt.timedelta(minutes=-23),
            id="another time on the camera",
        ),
        pytest.param(
            {"clock_found_wrong": False}, "7_Reloj", dt.timedelta(0), id="a clock found right"
        ),
    ],
)
def test_an_accepted_answer_on_the_clock_gives_the_visit_its_new_error(
    tmp_path: Path, answers: dict[str, object], question: str, error: dt.timedelta
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        # May's camera showed 11:40 at a visit typed at 11:53.
        registered = _visit(world, MAY).clock_offset_on_arrival
        _change_in_epicollect(world, MAY, **answers)
        visit = _visit(world, MAY).id
        accepted = AnswerChoice(
            visit=visit, question=question, chosen_source=AnswerSource.EPICOLLECT
        )

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))

        assert (registered, _visit(world, MAY).clock_offset_on_arrival) == (
            dt.timedelta(minutes=-13),
            error,
        )
