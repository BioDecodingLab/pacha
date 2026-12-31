"""The offer and assignment queries read Annotation's real SQLite file after it was closed.

A take's rows, written by the subscriber in WAL mode, survive the file's closing, and a second
opening of the same folder answers the queries from them alone (UC-01 main.4, QA-4). The review
list reads Media's real file and local store through the kernel's MediaView, to keep only the
batches whose media lie here in full (UC-01 V1.1, D-1120).
"""

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchFilter,
    RecommendationCriterion,
    Role,
    TakeResult,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.answers import given_value
from tests.support.consensus import FoundedBatch, land_waiting, open_track, record_track, take_batch
from tests.support.module_files import ModuleFiles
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
        facts, codes = dict(world.reads.facts), dict(world.reads.codes)
    # Act: a second opening of the same folder answers from the file's rows.
    with PartitionWorld.open(tmp_path) as reopened:
        reopened.people.give(ada, Role.ANNOTATOR)
        reopened.reads.facts.update(facts)
        reopened.reads.codes.update(codes)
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


def _keep_media(folder: Path, sequences: tuple[SequenceId, ...], *, here: int) -> None:
    """Record one medium of 900 MB per sequence, and keep the files of the first ones here.

    Each import records the path of its file inside the local store, and a medium that lies
    here has a file at that path, a few bytes long, since the view reads the recorded size.
    """
    files = ModuleFiles(folder)
    for number, sequence in enumerate(sequences):
        medium = str(uuid.uuid4())
        store_path = f"CAM07_R1/{medium}.JPG"
        files.arrange(Module.MEDIA, "media", {"id": medium, "size_bytes": 900_000_000})
        row = {"id": medium, "sequence": sequence, "store_path": store_path}
        files.arrange(Module.MEDIA, "card_medium", row)
        if number < here:
            target = folder / MEDIA_STORE_FOLDER / store_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"\xff\xd8")


def _media_view(folder: Path) -> MediaView:
    # The core gives the view the files of Media, Annotation and the Field register and the
    # folder of Media's store; the offer reads no deployment, so the register's file stays empty.
    batches = BatchView(OwnerFile.of(folder, Module.ANNOTATION))
    deployments = DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER))
    store = folder / MEDIA_STORE_FOLDER
    media = OwnerFile.of(folder, Module.MEDIA)
    return MediaView(media, batches, deployments, local_store=store)


def test_the_review_list_reads_which_batches_lie_here_from_media_s_file_and_store(
    tmp_path: Path,
) -> None:
    # Arrange: three review batches of two sequences, each with one medium of 900 MB. The local
    # store keeps both files of the first, one of the second and none of the third.
    with PartitionWorld.open(tmp_path) as world:
        scene = OfferScene(Scene(world))
        eva = scene.expert("Eva")
        whole, part, absent = scene.review(), scene.review(), scene.review()
        for offer, kept in ((whole, 2), (part, 1), (absent, 0)):
            _keep_media(tmp_path, offer.sequences, here=kept)
        view = _media_view(tmp_path)
        service = world.wired(view)
        # Act: the expert asks for the batches held here, then for every batch.
        here = service.list_offered_review_batches(eva, local_media_only=True)
        everywhere = service.list_offered_review_batches(eva, local_media_only=False)
    # Assert: only the batch whose 1.8 GB lie here stays; without the filter all three show.
    assert [o.batch for o in here] == [whole.batch]
    assert {o.batch for o in everywhere} == {whole.batch, part.batch, absent.batch}
    assert view.local_size(part.batch) == 900_000_000


_PER_KIND: Final = 30
"""Her answers of each kind that the second criterion needs (UC-01 main.2)."""


@dataclass(frozen=True)
class _Round:
    """Thirty sequences of one kind, with what she and the others answer on each.

    Attributes:
        night: Whether the sequences were taken at night.
        hers: The observation type that she names, in Spanish.
        theirs: The observation type that each other annotator names.
        others: How many other annotators take the batch.
    """

    night: bool
    hers: str
    theirs: str
    others: int


def _answer_thirty(
    world: PartitionWorld, batch: FoundedBatch, person: PersonId, turn: _Round
) -> None:
    """Let her and the others answer the sequences of a round, land them and end her batch."""
    scene = OfferScene(Scene(world))
    observation_field, values = batch.kinds
    offer = scene.scene.annotation_batch(sequences=_PER_KIND, founded=(observation_field,))
    scene.describe(offer.sequences, night=turn.night)
    world.media.sizes[offer.batch] = 1_000
    tracks = [open_track(world, s) for s in offer.sequences]
    others = [take_batch(world, offer) for _ in range(turn.others)]
    voters = [take_batch(world, offer, person), *others]
    land_waiting(world)
    for sequence, track in zip(offer.sequences, tracks, strict=True):
        for voter in voters:
            name = turn.hers if voter.person == person else turn.theirs
            record_track(
                world, voter, sequence, track, given_value(observation_field, str(values[name]))
            )
    world.service.end_batch(person, voters[0].assignment)
    land_waiting(world)


def test_the_answers_that_arrive_give_her_the_scores_that_pick_the_day_batch(
    tmp_path: Path,
) -> None:
    # Arrange: two other annotators agree with her on 30 day sequences, so each field becomes
    # Final as she answered. Four others outvote her on 30 night sequences.
    with PartitionWorld.open(tmp_path) as world:
        batch = FoundedBatch.found(world)
        ada = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
        _answer_thirty(
            world, batch, ada, _Round(night=False, hers="Animal", theirs="Animal", others=2)
        )
        _answer_thirty(
            world, batch, ada, _Round(night=True, hers="Persona", theirs="Animal", others=4)
        )
        scene = OfferScene(Scene(world))
        # The founding's batch of one sequence is the night batch on offer, so it takes her less
        # time than the day batch of five.
        scene.describe(batch.offer.sequences, night=True)
        day = scene.batch(sequences=5)
        # Act.
        shown = world.service.list_offered_batches(ada, BatchFilter.ALL)
        final = world.rows("SELECT count(*) FROM field_of_a_sequence WHERE state = 'Final'")
    # Assert: the day batch wins by the kind she answers best and comes first in the list,
    # although the night batch takes her less time.
    assert final == [(2 * _PER_KIND,)]
    assert [(o.batch, o.recommended_by) for o in shown] == [
        (day.batch, RecommendationCriterion.BEST_KIND),
        (batch.offer.batch, None),
    ]
