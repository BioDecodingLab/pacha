"""A new mapping of a model protects the stations of its earlier guesses (UC-28 V4.2, D-949).

Models and datasets writes its Model records from its own file, and the Field register reads their
lines and keeps its rows in its own file (D-1056, D-1057).
"""

import uuid
from pathlib import Path

from pacha.field_register.tables import StationRow
from pacha.shared_kernel.dtos import CategoryMapping
from pacha.shared_kernel.identifiers import FieldValueId, StationId
from pacha.shared_kernel.records import decode_record, encode_record
from tests.support.field_register_reactions import (
    PACA,
    Placed,
    Scene,
    arrive_waiting,
    at,
    guessed_by,
    hand,
    medium,
    protected_since,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _carry_model_records(models: ModelsWorld, scene: Scene) -> None:
    """Hand the register the line of each Model record that Models and datasets wrote."""
    for record in models.outbox.waiting.made:
        if record.type == "Model":
            hand(scene.world, decode_record(encode_record(record)))


def test_a_new_mapping_protects_the_stations_of_the_earlier_guesses(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path / "models") as models, Scene.open(tmp_path / "field") as scene:
        classifier = models.classifier(models.detector())
        _carry_model_records(models, scene)
        world = scene.world
        first_photo = medium(world, 1, Placed(scene.first, sequence=40), 0)
        second_photo = medium(world, 2, Placed(scene.second, sequence=41), 0)
        hand(world, first_photo, second_photo)
        arrive_waiting(world, minute=1)
        guesses = (
            guessed_by(world, 40, 10, "animal", model=classifier),
            guessed_by(world, 41, 11, "person", model=classifier),
        )
        hand(world, *guesses)
        first, second = (
            StationId(uuid.UUID(str(row.id)))
            for row in sorted(world.rows(StationRow), key=lambda row: str(row.code))
        )
        assert {row.protected_since for row in world.rows(StationRow)} == {None}

        models.service.update_category_mappings(
            PRACTITIONER,
            classifier,
            {CategoryMapping(model_category="animal", mapped_value=FieldValueId(PACA))},
        )
        _carry_model_records(models, scene)

        changed = models.outbox.waiting.made[-1].time
        assert protected_since(world, first) == max(at(10), changed)
        assert protected_since(world, second) is None
