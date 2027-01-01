"""An exchange's report lists the fields that a late act changed once it counts (UC-10, CE-7).

Two annotators agree on the count of a sequence, and a third answer arrives after its author's
time. A coordinator then counts it in a later exchange, and the field becomes Final there. A fake
says which exchange brought each record, and the decision is a real one of Synchronisation and
membership (D-1114). The people are invented.
"""

import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import ExchangeLog, FieldView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.exchanges_of_records import FakeExchanges
from tests.support.late_answers import LateAnswerScene
from tests.support.late_desk import LateDesk


def _states_in_the_report(world: PartitionWorld, exchange: ExchangeLog) -> list[FieldState]:
    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    reader = PersonId(uuid.uuid4())
    return [
        change.state for change in view.changed_by([exchange], reader, frozenset({Role.ANNOTATOR}))
    ]


@pytest.mark.parametrize("refused", [True, False], ids=["the arrival check", "Annotation"])
def test_a_late_answer_changes_its_field_in_the_exchange_since_which_it_counts(
    tmp_path: Path, *, refused: bool
) -> None:
    # The two answers that agree came in an exchange before the late one.
    exchanges = FakeExchanges.in_one()
    with LateAnswerScene.open(tmp_path, landed=False, exchanges=exchanges) as scene:
        with LateDesk.beside(scene.world) as desk:
            brought_in = exchanges.bring(scene.answer)
            desk.arrive(scene.answer, refused=refused)
            left_out = scene.state()
            decision = desk.decide(scene.late)
            counted_in = exchanges.bring(decision)
            exchanges.counted[scene.late] = counted_in

            desk.arrive(decision)

        # Whoever left the answer out, its own exchange changed nothing.
        assert left_out is FieldState.OPEN
        assert _states_in_the_report(scene.world, brought_in) == []
        assert _states_in_the_report(scene.world, counted_in) == [FieldState.FINAL]
