"""The run after a card's import, through the bus, the real SQLite files and the real worker.

Media imports a card of invented photos, and its records reach the models' subscriber over the
same bus, as PACHA's start wires it (D-1056). The worker's process then runs the tiny detector
of tests.support.detectors over the card's copies, and the core turns its results into records
(D-833, S10 of D-1061).
"""

import json
from pathlib import Path
from typing import TYPE_CHECKING

from pacha.models.adapters import WorkerProcess
from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.run_bodies import ProposalBody
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.shared_kernel.enumerations import InferenceRunState, TaskKind, TaskState
from tests.support.classification import DETECTOR, FakeModelFiles, add_current_detector
from tests.support.detectors import tiny_detector
from tests.support.media_world import FIRST_PHOTO, KEY, MediaWorld, burst
from tests.support.run_fields import FakeRunFields

if TYPE_CHECKING:
    from pacha.models.worker_messages import FromWorker

_CARD = "/cards/RIV07_R2"
_WAIT_SECONDS = 120.0


# pylint: disable-next=too-many-locals  # One journey arranges every part of the run.
def test_an_imported_cards_sequences_get_the_detectors_proposals(tmp_path: Path) -> None:
    # Arrange: three photos, the first two 10 seconds apart and the third a minute later.
    store = tmp_path / "store"
    taken: list[FromWorker] = []
    with (
        MediaWorld.open(tmp_path / "data") as media,
        open_own_file(tmp_path / "data") as own,
        WorkerProcess(taken.append) as worker,
    ):
        media.outbox.bus.subscribe(ModelsSubscriber(own).subscriber)
        files = FakeModelFiles({DETECTOR: tiny_detector(tmp_path / "tiny.onnx")})
        ports = ClassificationPorts(
            outbox=media.outbox,
            clock=media.shell.clock,
            key=lambda: KEY,
            person_of=lambda _: None,
            work=media.shell.work,
            worker=worker,
            model_files=files,
            media_store=store,
            left_out=lambda _sequences: frozenset(),
            camera_order=lambda _sequences: (),
            journals=tmp_path / "journals",
            fields=FakeRunFields(),
        )
        classifications = CardClassifications(own, ports)
        add_current_detector(own)
        media.source.add_card(_CARD, burst(FIRST_PHOTO, [10, 60]))
        media.import_card(_CARD)
        for path, content in media.store.copies.items():
            (store / path).parent.mkdir(parents=True, exist_ok=True)
            (store / path).write_bytes(content)

        # Act
        (run,) = classifications.start_owed()
        assert worker.wait_until_stopped(_WAIT_SECONDS)
        for message in taken:
            classifications.receive(message)
        classifications.deliver()

        # Assert
        sequences = {str(row.id) for row in media.sequences()}
        made = media.outbox.waiting.made
        proposals = [
            ProposalBody.model_validate_json(json.dumps(record.body))
            for record in made
            if record.type == "Proposal"
        ]
        assert len(sequences) == 2
        assert proposals
        assert {str(proposal.sequence) for proposal in proposals} <= sequences
        assert all(proposal.inference_run == run for proposal in proposals)
        assert all(
            box.score <= proposal.classification_probability
            for proposal in proposals
            for box in proposal.boxes
        )
        state, covered = own.connection.execute(
            "SELECT state, covered_sequences FROM inference_run WHERE id = ?", (str(run),)
        ).fetchone()
        assert state == InferenceRunState.FINISHED.value
        assert set(json.loads(covered)) == sequences
        states = {task.kind: task.state for task in media.tasks()}
        assert states == {
            TaskKind.IMPORT: TaskState.FINISHED,
            TaskKind.INFERENCE: TaskState.FINISHED,
        }
