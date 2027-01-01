"""The contract binding of list_model_timings: one of two models timed on this computer."""

import datetime as dt

from pacha.shared_kernel.dtos import ModelTiming
from tests.contract_bindings.models.comparison import is_expert, models_exist
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    world.timing_log.measured[scene.current] = dt.timedelta(minutes=32)
    expected = {ModelTiming(model=scene.current, minutes_per1000_media=dt.timedelta(minutes=32))}
    models = {scene.current, scene.candidate}
    return Arrangement({"expert": EXPERT, "models": models}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": models_exist}))
