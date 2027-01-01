"""The contract binding of get_model_comparison: the species job with three models, one timed."""

import datetime as dt

from pacha.shared_kernel.dtos import (
    ErrorsPer1000,
    MeasureFigure,
    MeasureReading,
    ModelComparison,
    ModelRow,
)
from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.identifiers import ModelId
from tests.contract_bindings.models.comparison import is_expert
from tests.contract_bindings.models.reads import (
    Arrangement,
    QueryBinding,
    job_exists,
    opener,
)
from tests.support.comparison import evaluate
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, SPECIES, ModelsWorld

# QA-3's bound of 2.88 seconds for one image, over the 64 photos of a timing.
_TO_TIME = dt.timedelta(seconds=184.32)
_MEASURE = (
    "UnseenStationAccuracy",
    "UnseenStationAccuracyMeaning",
    "UnseenStationAccuracyMethod",
)


def _row(model: ModelId, **values: object) -> ModelRow:
    plain: dict[str, object] = {
        "model": model,
        "model_size": "MDV6-mit-yolov9-c",
        "state": ModelState.REGISTERED,
        "is_current": False,
        "minutes_per1000_media": None,
        "minutes_to_time": _TO_TIME,
        "errors": None,
        "evaluation_measures": (),
        "untested": True,
        "test_result": None,
        "detection_threshold": None,
    }
    return ModelRow.model_validate(plain | values)


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    world.timing_log.measured[scene.current] = dt.timedelta(minutes=32)
    evaluate(world, scene.candidate, accuracy=0.9)
    figure = MeasureFigure(category=None, value=0.9, range_low=None, range_high=None)
    name, what, how = _MEASURE
    measure = MeasureReading(
        measure=name, figures=frozenset({figure}), what_it_measures=what, how_to_read=how
    )
    rows = (
        _row(
            scene.current,
            state=ModelState.CURRENT,
            is_current=True,
            minutes_per1000_media=dt.timedelta(minutes=32),
            minutes_to_time=dt.timedelta(),
        ),
        _row(
            scene.candidate,
            state=ModelState.ACCEPTED,
            errors=ErrorsPer1000(animals_missed=None, false_alarms=None, animals_named_wrongly=100),
            evaluation_measures=(measure,),
        ),
        _row(scene.untested),
    )
    expected = ModelComparison(job=SPECIES, models=rows, other_chooser=None, suggestion=None)
    return Arrangement({"expert": EXPERT, "job": SPECIES}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": job_exists}))
