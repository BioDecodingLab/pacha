"""The judgement of an Open field that nobody answered, for the tests that change one part of it."""

from typing import Final

from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.rule import Points
from pacha.shared_kernel.enumerations import FieldState

OPEN_JUDGEMENT: Final = FieldJudgement(
    state=FieldState.OPEN,
    final_kind=None,
    final_number=None,
    lead=Points(0),
    answers_still_needed=1,
    superseded=frozenset(),
)
"""An Open field that asks one more answer."""
