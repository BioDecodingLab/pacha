"""A filter by a proposed value reads Annotation's real file and Models' real file together.

The test writes the Final value and the proposals into Annotation's file, and the jobs and their
models into Models' file, each in its own folder. Then it reads them through the real adapter,
as a new start of the module does (D-1038, D-1057, UC-06 main.1).
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.annotation.adapters import OwnerViews, PartitionViews
from pacha.annotation.filter_reads import FilterRows
from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ModelId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import field_id, give_restricted_and_open_fields, named
from tests.support.partition_evidence import (
    DEER,
    PERSON,
    SPECIES,
    TYPE,
    arrange_filter_fields,
    give_proposal,
    give_row,
)

_CURRENT: Final = ModelId(named("model", "current"))
_REMOVED: Final = ModelId(named("model", "removed"))
_REFUSED: Final = ModelId(named("model", "refused"))
_UNASKED: Final = ModelId(named("model", "unasked"))
_NEST: Final = field_id("Nido")
_SEX: Final = field_id("Sexo")
_AGE: Final = field_id("Edad")


def _arrange_models(folder: Path) -> ModuleFiles:
    """Give the species a current model, the type a removed one and the nest none.

    The removal of the sex's model does not count, and the test asks nothing of the age.
    """
    folder.mkdir()
    models = ModuleFiles(folder)
    models.arrange(
        Module.MODELS, "model", *({"id": each} for each in (_CURRENT, _REMOVED, _REFUSED, _UNASKED))
    )
    models.arrange(
        Module.MODELS,
        "job_setting",
        {"job": SPECIES, "current_model": _CURRENT},
        {"job": TYPE, "current_model": _REMOVED},
        {"job": _NEST, "current_model": None},
        {"job": _SEX, "current_model": _REFUSED},
        {"job": _AGE, "current_model": _UNASKED},
    )
    models.arrange(
        Module.MODELS,
        "model_removal",
        {"record": uuid.UUID(int=2), "model": _REMOVED, "counted": 1},
        {"record": uuid.UUID(int=3), "model": _REFUSED, "counted": 0},
    )
    return models


def test_the_filters_read_the_two_files_that_a_restart_finds(tmp_path: Path) -> None:
    """A job's current model counts, and a removal that counts ends it."""
    folder, sequence = tmp_path / "annotation", SequenceId(uuid.UUID(int=1))
    models = _arrange_models(tmp_path / "data")
    with PartitionWorld.open(folder) as first:
        give_restricted_and_open_fields(first)
        arrange_filter_fields(first)
        give_row(first, sequence, SPECIES, final=DEER)
        seen = give_row(first, sequence, TYPE)
        give_proposal(first, sequence, seen, PERSON, model=_CURRENT)

    with PartitionWorld.open(folder) as again:
        reads = PartitionViews(again.own, OwnerViews.in_folder(models.folder))
        found = reads.current_models([SPECIES, TYPE, _NEST, _SEX])
        rows = FilterRows(again.own.connection)
        fields = rows.species_fields() | rows.type_fields()
        final = rows.final_names(fields, [sequence])
        proposals = rows.current_proposals({TYPE: _CURRENT}, [sequence])

    assert found == {SPECIES: _CURRENT, _SEX: _REFUSED}
    assert fields == {SPECIES, TYPE}
    assert final[sequence].species == {str(DEER)}
    assert [each.proposal.named.types for each in proposals] == [{TrackKind.PERSON}]
