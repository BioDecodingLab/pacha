"""The contract binding of list_recomputed_proposals: the proposal of the annotator's recompute."""

from pacha.shared_kernel.dtos import RecomputedProposal
from pacha.shared_kernel.enumerations import MediaInput
from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    ANNOTATOR,
    first_sequence,
    run_scene,
    scene_opener,
)
from tests.support.models import ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    return Arrangement(
        {"annotator": ANNOTATOR, "sequence": first_sequence(scene)},
        [
            RecomputedProposal(
                proposal=scene.proposal, detection_threshold=0.1, input=MediaInput.BRIGHTER_COPY
            )
        ],
    )


open_world = scene_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": lambda world, arguments: arguments["annotator"] in world.people,
            "P2": lambda world, arguments: any(
                arguments["sequence"] in part for part in world.scopes.cards.values()
            ),
        },
    )
)
