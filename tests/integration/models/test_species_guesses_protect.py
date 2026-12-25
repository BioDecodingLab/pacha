"""A species model's guess of a sensitive species protects the station in the Field register.

The fake worker names the animal in the detector's box, the core writes the Proposal records, and
the Field register's subscriber reads those very records (UC-33 main.3, D-949).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.models.worker_messages import (
    BoxRanking,
    Detected,
    DetectedBox,
    Ended,
    JobOutcome,
    RankedCategory,
)
from pacha.shared_kernel.dtos import Box, CategoryMapping
from pacha.shared_kernel.enumerations import FileState, ModelKind
from pacha.shared_kernel.identifiers import DetectorId, FieldValueId
from tests.support.field_register_reactions import Scene, hand, protected_since, record
from tests.support.inference import current_detector, request_over
from tests.support.models import PRACTITIONER, SPECIES, ModelsWorld, declaration

_DEER: Final = FieldValueId(uuid.UUID(int=61))
_CATEGORY: Final = "Mazama rufina"


@pytest.mark.parametrize("sensitive", [True, False], ids=["sensitive", "not sensitive"])
def test_the_station_of_a_guess_is_protected_when_the_species_is_sensitive(
    tmp_path: Path,
    sensitive: bool,  # noqa: FBT001  # pytest passes the parameter by position.
) -> None:
    with (
        ModelsWorld.open(tmp_path / "models", accepting=True) as models,
        Scene.open(tmp_path / "register") as scene,
    ):
        models.fields.values[SPECIES][_CATEGORY.casefold()] = _DEER
        models.run_fields.sensitive = {_DEER} if sensitive else set()
        models.source.categories["PACHA-Andes"] = (_CATEGORY,)
        detector = current_detector(models)
        species = models.import_model(
            declaration(
                "PACHA-Andes",
                kind=ModelKind.CLASSIFIER,
                detector=DetectorId(detector),
                job=SPECIES,
                mapping=frozenset({CategoryMapping(model_category=_CATEGORY, mapped_value=_DEER)}),
            )
        )
        models.choose_current(species, job=SPECIES)
        imported = models.import_card([1])
        models.service.start_inference_run(PRACTITIONER, request_over(imported))
        sheet = models.worker.submitted[-1]
        ranking = BoxRanking(
            classifier=0,
            field=SPECIES,
            categories=(RankedCategory(category=_CATEGORY, probability=0.88),),
        )
        box = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)
        found = DetectedBox(box=box, category=0, score=0.9, rankings=(ranking,))
        models.runs.receive(
            Detected(subject=sheet.subject, medium=sheet.media_paths[0], boxes=(found,))
        )
        models.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
        models.runs.deliver()
        (guess,) = [
            made
            for made in models.outbox.waiting.made
            if made.type == "Proposal" and made.body["proposed_by"] == str(species)
        ]
        placed = record(
            scene.world,
            "CardMedium",
            {
                "id": str(uuid.UUID(int=71)),
                "deployment": str(scene.first),
                "sequence": guess.body["sequence"],
                "file_state": FileState.AVAILABLE.value,
                "file_name": "IMG_0001.JPG",
            },
            0,
        )

        hand(scene.world, placed, guess)

        station = scene.world.station_of(scene.first)
        assert (protected_since(scene.world, station) is not None) is sensitive
