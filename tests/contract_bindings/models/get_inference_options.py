"""The contract binding of get_inference_options: one entry to pick from in each list.

The person is an ML practitioner. The organisation holds a card, a deployment and a batch that
every member may see, a model in each state, and the two jobs that the models serve, of which one
has a current model.
"""

from pacha.shared_kernel.dtos import InferenceOptions, JobOption
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.contract_bindings.models.run_queries import is_member
from tests.support.model_listing import listing_scene
from tests.support.models import OBSERVATION_TYPE, PRACTITIONER, SPECIES, ModelsWorld
from tests.support.run_options import card_option, deployment_option, held_batch, job_field


def _plain(world: ModelsWorld) -> Arrangement:
    scene = listing_scene(world)
    card, deployment, batch = (
        card_option("ZZZ01_R1"),
        deployment_option("ZZZ01-A"),
        held_batch("B1"),
    )
    views = world.option_views
    views.cards, views.deployments, views.batches = [card], [deployment], [batch]
    views.fields = [job_field(OBSERVATION_TYPE, "Tipo"), job_field(SPECIES, "Especie")]
    expected = InferenceOptions(
        cards=(card,),
        deployments=(deployment,),
        batches=(batch.option,),
        models=tuple(scene.expected),
        jobs=(
            JobOption(job=SPECIES, name="Especie", current_model=None, comparison_model=None),
            JobOption(
                job=OBSERVATION_TYPE,
                name="Tipo",
                current_model=scene.current,
                comparison_model=None,
            ),
        ),
    )
    return Arrangement({"member": PRACTITIONER}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_member}))
