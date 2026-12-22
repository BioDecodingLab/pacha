"""The contract binding of post_choice_notice: an expert opens the choice of the detector."""

from typing import TYPE_CHECKING, cast

from pacha.shared_kernel.files import to_column
from tests.contract_bindings.models.table import Binding, opener
from tests.support.models import EXPERT, OBSERVATION_TYPE

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import ObservationFieldId
    from tests.support.models import ModelsWorld


def _written_at(world: "ModelsWorld") -> object:
    """Give the trusted time of the notice's record, which the notice names as its start."""
    return to_column(world.outbox.waiting.made[-1].time)


open_world = opener(
    Binding(
        plain=lambda _world: {"expert": EXPERT, "job": OBSERVATION_TYPE},
        meets={
            "P1": lambda world, args: world.holds_role(args["expert"], "Expert"),
            "P2": lambda world, args: world.fields.has_job(cast("ObservationFieldId", args["job"])),
        },
        holds={
            "Q1": lambda world, args: (
                world.rows("SELECT expert, job, since FROM choice_notice")
                == [(str(args["expert"]), str(args["job"]), _written_at(world))]
            ),
        },
    )
)
