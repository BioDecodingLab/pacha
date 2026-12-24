"""Which values name a sensitive species, as Models and datasets reads them from Annotation."""

import uuid
from pathlib import Path

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldValueId, SpeciesId
from pacha.shared_kernel.views import FieldValueView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.rule_contract import RuleScene


def test_only_the_species_that_the_rule_marks_are_sensitive(tmp_path: Path) -> None:
    marked, unasked, unmarked, no_species = (SpeciesId(uuid.uuid4()) for _ in range(4))
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        scene.add_species_row(marked, "Tremarctos inventus", sensitive=True)
        scene.add_species_row(unasked, "Tapirus inventus", sensitive=True)
        scene.add_species_row(unmarked, "Cuniculus inventus")
        view = FieldValueView(OwnerFile.of(world.folder, Module.ANNOTATION))

        found = view.sensitive_among(
            {FieldValueId(each) for each in (marked, unmarked, no_species)}
        )

    assert found == {FieldValueId(marked)}
