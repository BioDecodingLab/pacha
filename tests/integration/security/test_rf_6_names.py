"""Threat RF-6: an answer in another person's name takes nothing from that person (UC-10 E23).

A changed copy of PACHA can sign an answer with its author's own key and name somebody else as the
person who gave it. The arrival check refuses such a record, and Annotation keeps no row of it. A
row would lock the named person out of a field that she never answered, since a person answers a
field once (UC-18 E5, D-338).
"""

import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.records import Record, Verdict
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.correction_scenes import correction_scene


def _correction_by_greta_in_henriks_name(
    scene: CorrectionScene, assignment: str | None
) -> list[Record]:
    """Make Greta's correction of the scene's field, unsent, and put Henrik's name in its answer."""
    with scene.queue.world.outbox.held() as written:
        scene.save("Greta", value="juvenile")
    named = {"classified_by": str(scene.people["Henrik"]), "assignment": assignment}
    return [
        each.model_copy(update={"body": {**each.body, **named}}) if each.type == "Answer" else each
        for each in written
    ]


@pytest.mark.parametrize(
    ("verdict", "assignment"),
    [
        pytest.param(Verdict.COUNTS, None, id="counted by the arrival check"),
        pytest.param(Verdict.NOT_COUNTED, None, id="refused by the arrival check"),
        pytest.param(
            Verdict.NOT_COUNTED, str(uuid.UUID(int=7)), id="refused, with an invented assignment"
        ),
    ],
)
def test_an_answer_in_another_experts_name_keeps_no_row_and_locks_nobody(
    tmp_path: Path, verdict: Verdict, assignment: str | None
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        before = (scene.state(), scene.waiting())
        forged = _correction_by_greta_in_henriks_name(scene, assignment)

        scene.queue.world.arrive(*forged, verdict=verdict)

        assert scene.answers() == scene.before
        assert (scene.state(), scene.waiting()) == before
        henrik = scene.people["Henrik"]
        assert not scene.queue.world.service.get_answer_lock(henrik, scene.field_of(None)).locked
