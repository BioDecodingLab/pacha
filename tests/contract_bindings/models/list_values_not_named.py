"""The contract binding of list_values_not_named: one value."""

import uuid
from typing import Final

from pacha.shared_kernel.dtos import CategoryMapping
from pacha.shared_kernel.enumerations import ModelKind
from pacha.shared_kernel.identifiers import DetectorId, FieldValueId
from tests.contract_bindings.models.comparison import is_expert, model_exists
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, job_exists, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, NO_SPECIES, SPECIES, ModelsWorld, declaration

# The value that the other model names instead of the current one's only value.
_FOX: Final = FieldValueId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607f01"))


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    world.source.categories["Otro"] = ("zorro",)
    other = world.import_model(
        declaration(
            "Otro",
            kind=ModelKind.CLASSIFIER,
            detector=DetectorId(scene.detector),
            job=SPECIES,
            mapping=frozenset({CategoryMapping(model_category="zorro", mapped_value=_FOX)}),
        )
    )
    arguments = {"expert": EXPERT, "job": SPECIES, "model": other}
    return Arrangement(arguments, {NO_SPECIES})


open_world = opener(
    QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": job_exists, "P3": model_exists})
)
