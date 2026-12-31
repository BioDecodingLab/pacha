"""A change of the register that PACHA took back, which she makes again (UC-01 E6, CE-4, CE-5).

The first change never reached the cloud store. Nobody else touched the object, so her second try
is saved. A change by someone else that arrives between the two is still refused (UC-12 E5, UC-13
E7, UC-35 E5).
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.field_register.errors import (
    CameraEditedMeanwhile,
    DeploymentEditedMeanwhile,
    SurveyEditedMeanwhile,
)
from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.enumerations import SamplingDesign
from tests.contract_bindings.field_register.cameras import details, row_of
from tests.contract_bindings.field_register.scenes import SECOND_COORDINATOR, change, placed
from tests.contract_bindings.field_register.surveys import EXPERT, changes, scene, survey_row
from tests.support.field_register import COORDINATOR, RegisterWorld
from tests.support.taken_back import RivalChanges


def _of_a_camera(world: RegisterWorld) -> RivalChanges:
    camera = world.camera("CAM 212")
    hers = details("CAM 212", comment="64 GB card")
    theirs = details("CAM 212", comment="Strap worn")
    return RivalChanges(
        read=lambda: world.service.get_camera(SECOND_COORDINATOR, camera),
        hers=lambda: world.service.update_camera(SECOND_COORDINATOR, camera, hers),
        theirs=lambda: world.service.update_camera(COORDINATOR, camera, theirs),
        shown=lambda: row_of(world, camera).comment,
        before=row_of(world, camera).comment,
        after="64 GB card",
        refusal=CameraEditedMeanwhile,
    )


def _of_a_deployment(world: RegisterWorld) -> RivalChanges:
    deployment = placed(world).deployment

    def team() -> object:
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
        return row.setup_by

    hers, theirs = change(set_up_by=frozenset({"a"})), change(set_up_by=frozenset({"b"}))
    return RivalChanges(
        read=lambda: world.service.get_deployment(SECOND_COORDINATOR, deployment),
        hers=lambda: world.service.update_deployment(SECOND_COORDINATOR, deployment, hers),
        theirs=lambda: world.service.update_deployment(COORDINATOR, deployment, theirs),
        shown=team,
        before=team(),
        after="a",
        refusal=DeploymentEditedMeanwhile,
    )


def _of_a_survey(world: RegisterWorld) -> RivalChanges:
    survey = scene(world).survey
    hers = changes(design=SamplingDesign.TARGETED)
    theirs = changes(design=SamplingDesign.OPPORTUNISTIC)
    return RivalChanges(
        read=lambda: world.service.get_survey(EXPERT, survey),
        hers=lambda: world.service.update_survey(EXPERT, survey, hers, warning_confirmed=False),
        theirs=lambda: world.service.update_survey(
            COORDINATOR, survey, theirs, warning_confirmed=False
        ),
        shown=lambda: survey_row(world, survey).sampling_design,
        before=survey_row(world, survey).sampling_design,
        after=SamplingDesign.TARGETED.value,
        refusal=SurveyEditedMeanwhile,
    )


_edits = pytest.mark.parametrize(
    "edit_of",
    [_of_a_camera, _of_a_deployment, _of_a_survey],
    ids=["camera", "deployment", "survey"],
)
_reads_first = pytest.mark.parametrize("reads_first", [True, False], ids=["read", "never read"])


@_reads_first
@_edits
def test_a_change_that_went_back_is_saved_when_she_makes_it_again(
    tmp_path: Path, edit_of: Callable[[RegisterWorld], RivalChanges], *, reads_first: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        edit = edit_of(world)
        edit.take_hers_back(world.outbox.waiting, world.outbox.bus, reads_first=reads_first)

        edit.hers()

        assert edit.shown() == edit.after


@_reads_first
@_edits
def test_a_change_by_someone_else_after_hers_went_back_still_refuses_hers(
    tmp_path: Path, edit_of: Callable[[RegisterWorld], RivalChanges], *, reads_first: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        edit = edit_of(world)
        edit.take_hers_back(world.outbox.waiting, world.outbox.bus, reads_first=reads_first)
        edit.theirs()
        theirs = edit.shown()

        with pytest.raises(edit.refusal):
            edit.hers()

        assert edit.shown() == theirs != edit.before
