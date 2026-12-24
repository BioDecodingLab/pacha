"""The contract binding of get_survey: an expert opens «Monitoring 2026» (UC-35 main-retrieve)."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.field_register.rules import generalise
from pacha.shared_kernel.dtos import SurveyDetail
from pacha.shared_kernel.views import GENERALISED_KM
from tests.contract_bindings.field_register.queries import (
    OPEN_NIGHTS,
    QueryBinding,
    member_exists,
    query_opener,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import EXPERT, NAME, scene
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import HERE, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    survey = scene(world).survey
    world.answers.species[survey] = ["puma"]
    return {"member": EXPERT, "survey": survey}


def _shows_what_an_expert_sees(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected detail.
    assert isinstance(result, SurveyDetail)
    assert result.area is not None
    assert result.deployments is not None
    return (
        result.name == NAME
        # One station makes a rectangle whose two corners are the same place (C4.generalisedArea).
        and result.area.positions == (generalise(HERE), generalise(HERE))
        and result.area.precision == GENERALISED_KM
        and result.contributors == ()
        and [item.nights_counted for item in result.deployments] == [OPEN_NIGHTS]
        and result.trap_nights == OPEN_NIGHTS
        and result.species == ("puma",)
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": member_exists,
            "P2": lambda world, args: survey_exists(world, args["survey"]),
        },
        result=_shows_what_an_expert_sees,
    )
)
