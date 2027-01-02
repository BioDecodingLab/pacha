"""The proposals that came after a person's own answer stay off her screen (UC-33 E6, D-247)."""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.identifiers import FieldValueId, ModelId, ObservationFieldId
from pacha.shared_kernel.model_results import RunSettings
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.proposals import FoundAnimal

_VALUE: Final = FieldValueId(uuid.UUID(int=52))


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield AnswerScene.take(world)


def _shown(scene: AnswerScene) -> int:
    """Count the proposals that the answering screen would give her of the sequence."""
    service = scene.world.service
    seen = service._proposals_of(  # noqa: SLF001  # pylint: disable=protected-access  # No operation shows an answered sequence.
        scene.sequence, scene.holder
    )
    return len(seen)


def _animal(scene: AnswerScene) -> FoundAnimal:
    return FoundAnimal(scene.sequence, scene.media, ModelId(uuid.uuid4()))


def _sent(scene: AnswerScene) -> None:
    """Let every record that she wrote so far reach the cloud store."""
    scene.world.arrive(*(record for act in scene.world.outbox.appended for record in act))


def test_a_proposal_that_arrived_before_her_answer_stays_on_her_screen(scene: AnswerScene) -> None:
    scene.world.arrive(_animal(scene).proposal(scene.world, scene.listed, _VALUE))
    scene.record()

    assert _shown(scene) == 1
    _sent(scene)
    assert _shown(scene) == 1


@pytest.mark.parametrize("arrived", [True, False], ids=["answer arrived", "answer waits"])
def test_a_proposal_that_waits_after_her_answer_stays_off_her_screen(
    scene: AnswerScene, *, arrived: bool
) -> None:
    scene.record()
    if arrived:
        _sent(scene)
    scene.world.clock.advance(dt.timedelta(seconds=1))
    found = _animal(scene).proposal(scene.world, scene.listed, _VALUE)

    scene.world.outbox.append(found)
    scene.world.bus.catch_up()

    assert scene.world.rows("SELECT COUNT(*) FROM proposal") == [(1,)]
    assert _shown(scene) == 0


def test_a_later_proposal_for_a_field_that_she_never_answered_shows(scene: AnswerScene) -> None:
    scene.record()
    _sent(scene)
    unasked = ObservationFieldId(uuid.uuid4())

    scene.world.arrive(_animal(scene).proposal(scene.world, unasked, _VALUE))

    assert _shown(scene) == 1


def test_her_own_recompute_shows_after_her_answer(scene: AnswerScene) -> None:
    scene.record()
    _sent(scene)
    animal = _animal(scene)
    scene.world.models.runs[animal.run] = RunSettings(
        finished=True, usual_settings=False, started_by=scene.holder, detection_threshold=0.1
    )

    scene.world.arrive(animal.proposal(scene.world, scene.listed, _VALUE))

    assert _shown(scene) == 1


def test_an_acceptance_takes_no_proposal_that_came_after_her_answer(scene: AnswerScene) -> None:
    scene.record()
    _sent(scene)
    scene.world.arrive(_animal(scene).proposal(scene.world, scene.listed, _VALUE))
    written = len(scene.world.outbox.appended)

    everything = ProposalAcceptance(
        scope=AcceptanceScope.AGREED_VALUES, track=None, field=None, value=None, model=None
    )
    scene.world.service.accept_proposals(scene.holder, scene.sequence, everything)

    assert not [
        record
        for act in scene.world.outbox.appended[written:]
        for record in act
        if record.type == "Answer"
    ]
