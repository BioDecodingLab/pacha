"""The reads on a model, over the real SQLite file of Models and datasets.

The test arranges the rows of every kind of use in one world, closes it, and reads them through a
second connection to the same file, as the core does after a restart (D-1057).
"""

from pathlib import Path

from pacha.models.store import ModelStore
from pacha.models.tables import open_own_file
from tests.support.model_reads import uses_scene
from tests.support.models import PRACTITIONER, ModelsWorld


def test_a_second_connection_reads_the_uses_and_the_summary_that_the_file_holds(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        scene = uses_scene(world)
        summary = world.service.get_model_summary(
            PRACTITIONER, "MegaDetector", "v6", "MDV6-mit-yolov9-c"
        )
    with open_own_file(tmp_path) as reopened:
        store = ModelStore(reopened)
        stored = [
            (use.kind.value, use.since, use.other_model, use.training_run, use.job)
            for use in store.model_uses(scene.detector)
        ]
        read = store.summary("MegaDetector", "v6", "MDV6-mit-yolov9-c")
    assert stored == [
        (use.use_kind.value, use.since, use.other_model, use.training_run, use.job)
        for use in scene.expected
    ]
    assert (read.id, read.name, read.state) == (summary.model, "MegaDetector", summary.state)
    assert dict(read.mapping) == {
        line.model_category: line.mapped_value for line in summary.mapping
    }
