"""The species that a person read stay noted when the core composes its services again (CE-5).

The core makes its services again when the computer gets another key. The notes of what each person
last saw belong to the core, so the new service still refuses a change made over a species that
someone else moved meanwhile (UC-43 E4, D-284).
"""

from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from pacha.annotation.errors import FieldChangedMeanwhile
from pacha.local_api.annotation_parts import annotation_wiring
from pacha.local_api.version_notes import VersionNotes
from tests.support.fields import COORDINATOR, EXPERT
from tests.support.species_list import listing, species_list

if TYPE_CHECKING:
    from pacha.local_api.composed_module import ComposedModule


def test_a_service_made_again_refuses_a_species_moved_after_she_read_it(tmp_path: Path) -> None:
    with species_list(tmp_path) as species:
        world = species.scene.world
        # The wiring takes these parts of the start-up; a read and a refusal need no other one.
        parts = cast(
            "ComposedModule",
            SimpleNamespace(
                own=world.own,
                outbox=world.outbox,
                bus=world.bus,
                clock=world.clock,
                key=world.key,
                people=world.people,
                folder=world.folder,
                exchange=SimpleNamespace(cloud=None, folders=None),
                seen=VersionNotes.following(world.bus),
            ),
        )
        annotation_wiring(parts).get_observation_field(COORDINATOR, species.species_field)
        species.move(joining=(species.bear,), member=EXPERT)

        with pytest.raises(FieldChangedMeanwhile):
            annotation_wiring(parts).update_observation_field(
                COORDINATOR, species.species_field, listing(joining=(species.bear,))
            )
