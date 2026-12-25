"""A model choice that PACHA took back, which the expert makes again (UC-01 E6, CE-4, CE-5).

The first choice never reached the cloud store. Nobody else touched the setting, so the second try
is saved. A choice by another expert that comes between the two is still refused (UC-26 E2, E6).
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.models.errors import (
    ComparisonSettingChanged,
    CurrentModelChanged,
    DetectionThresholdChanged,
)
from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.identifiers import DetectorId, ModelId, PersonId
from tests.support.models import COLLEAGUE, EXPERT, SPECIES, ModelsWorld
from tests.support.settings import (
    accepted_species_model,
    comparison_of,
    current_of,
    species_in_use,
    threshold_of,
)
from tests.support.taken_back import RivalChanges, take_back


def _of_the_current_model(world: ModelsWorld) -> RivalChanges:
    detector = world.detector()
    current = accepted_species_model(world, detector, "SpeciesNet in use")
    mine = accepted_species_model(world, detector, "SpeciesNet mine")
    others = accepted_species_model(world, detector, "SpeciesNet theirs")
    use = world.service.set_current_model
    use(COLLEAGUE, SPECIES, current, warning_confirmed=True)
    return RivalChanges(
        read=lambda: world.service.post_choice_notice(EXPERT, SPECIES),
        hers=lambda: use(EXPERT, SPECIES, mine, warning_confirmed=True),
        theirs=lambda: use(COLLEAGUE, SPECIES, others, warning_confirmed=True),
        shown=lambda: current_of(world, SPECIES),
        before=current,
        after=mine,
        refusal=CurrentModelChanged,
    )


def _compare(world: ModelsWorld, expert: PersonId, model: ModelId) -> None:
    # The world writes an acceptance into the row alone, so the rows that PACHA builds again from
    # the records after a take-back lack it.
    world.set_state(model, ModelState.ACCEPTED)
    world.service.set_comparison_model(expert, model)


def _of_the_comparison_model(world: ModelsWorld) -> RivalChanges:
    detector, _ = species_in_use(world)
    mine = accepted_species_model(world, detector, "SpeciesNet mine")
    others = accepted_species_model(world, detector, "SpeciesNet theirs")
    compared = accepted_species_model(world, detector, "SpeciesNet compared")
    world.service.set_comparison_model(COLLEAGUE, compared)
    return RivalChanges(
        read=lambda: world.service.post_choice_notice(EXPERT, SPECIES),
        hers=lambda: _compare(world, EXPERT, mine),
        theirs=lambda: _compare(world, COLLEAGUE, others),
        shown=lambda: comparison_of(world),
        before=compared,
        after=mine,
        refusal=ComparisonSettingChanged,
    )


def _of_a_threshold(world: ModelsWorld) -> RivalChanges:
    detector = world.detector()
    threshold = world.service.set_detection_threshold
    threshold(COLLEAGUE, DetectorId(detector), 0.2)
    return RivalChanges(
        read=lambda: world.service.post_choice_notice(EXPERT, SPECIES),
        hers=lambda: threshold(EXPERT, DetectorId(detector), 0.3),
        theirs=lambda: threshold(COLLEAGUE, DetectorId(detector), 0.4),
        shown=lambda: threshold_of(world, detector),
        before=threshold_of(world, detector),
        after=0.3,
        refusal=DetectionThresholdChanged,
    )


_choices = pytest.mark.parametrize(
    "choice_of",
    [_of_the_current_model, _of_the_comparison_model, _of_a_threshold],
    ids=["current model", "comparison model", "threshold"],
)
_reads_first = pytest.mark.parametrize("reads_first", [True, False], ids=["read", "never read"])


@_reads_first
@_choices
def test_a_choice_that_went_back_is_saved_when_she_makes_it_again(
    tmp_path: Path, choice_of: Callable[[ModelsWorld], RivalChanges], *, reads_first: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        choice = choice_of(world)
        choice.take_hers_back(world.outbox.waiting, world.outbox.bus, reads_first=reads_first)

        choice.hers()

        assert choice.shown() == choice.after


@_reads_first
@_choices
def test_a_choice_by_another_expert_after_hers_went_back_still_refuses_hers(
    tmp_path: Path, choice_of: Callable[[ModelsWorld], RivalChanges], *, reads_first: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        choice = choice_of(world)
        choice.take_hers_back(world.outbox.waiting, world.outbox.bus, reads_first=reads_first)
        choice.theirs()
        theirs = choice.shown()

        with pytest.raises(choice.refusal):
            choice.hers()

        assert choice.shown() == theirs != choice.before


def _compared(world: ModelsWorld) -> tuple[ModelId, ModelId]:
    """Let another expert compare a species model with the current one; give it and a third one."""
    detector, _ = species_in_use(world)
    compared = accepted_species_model(world, detector, "SpeciesNet compared")
    other = accepted_species_model(world, detector, "SpeciesNet other")
    world.service.set_comparison_model(COLLEAGUE, compared)
    return compared, other


def test_the_slot_that_her_choice_emptied_is_full_again_once_the_choice_went_back(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        compared, other = _compared(world)
        # The compared model becomes the current one, which empties the slot (UC-26 V2.5).
        take_back(
            world.outbox.waiting,
            world.outbox.bus,
            lambda: world.service.set_current_model(
                EXPERT, SPECIES, compared, warning_confirmed=True
            ),
        )
        assert comparison_of(world) == compared

        _compare(world, EXPERT, other)

        assert comparison_of(world) == other
