"""The offer and assignment queries read Annotation's real SQLite file after it was closed.

A take's rows, written by the subscriber in WAL mode, survive the file's closing, and a second
opening of the same folder answers the queries from them alone (UC-01 main.4, QA-4).
"""

from pathlib import Path

from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchFilter,
    Role,
    TakeResult,
)
from tests.support.annotation import PartitionWorld
from tests.support.offer_scene import OfferScene
from tests.support.take import Scene


def test_a_counted_take_reads_back_from_the_reopened_file(tmp_path: Path) -> None:
    # Arrange: one computer takes a batch, lands the take as counted and closes its file.
    with PartitionWorld.open(tmp_path) as world:
        scene = OfferScene(Scene(world))
        ada = scene.scene.person("Ada", Role.ANNOTATOR)
        offer = scene.batch(sequences=3)
        other = scene.batch(sequences=2)
        scene.take(ada, offer)
        facts = dict(world.reads.facts)
    # Act: a second opening of the same folder answers from the file's rows.
    with PartitionWorld.open(tmp_path) as reopened:
        reopened.people.give(ada, Role.ANNOTATOR)
        reopened.reads.facts.update(facts)
        service = reopened.service
        held = service.get_open_assignment(ada, AssignmentKind.ANNOTATION)
        result = service.get_take_result(ada, offer.batch)
        listed = service.list_open_assignments(ada, ada)
        bea = Scene(reopened).person("Bea", Role.ANNOTATOR)
        shown = service.list_offered_batches(bea, BatchFilter.ALL)
    # Assert: the take counts, and both batches stay on offer to another annotator.
    assert held is not None
    assert held.batch == offer.batch
    assert held.state is AssignmentState.ISSUED
    assert held.sequence_count == 3
    assert result is TakeResult.COUNTED
    assert listed == [held]
    assert {o.batch for o in shown} == {offer.batch, other.batch}
