"""The runs of a person follow from their records, on the real SQLite file and record file.

An ML practitioner runs the detector over a card, cancels a second run and asks again for the
proposals of one sequence. The records of the three runs go into a real signed record file, and a
second computer applies them to a fresh file of its own. Both files must then hold the same runs,
model uses and sequences, and the second computer must hold no proposal for the cancelled run
(QA-4, D-570, D-835, S2 of D-1061).
"""

# pylint: disable=duplicate-code  # Every module writes its record file in the same steps.

import uuid
from pathlib import Path

from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobOutcome, JobSheet
from pacha.shared_kernel.dtos import Box, RecomputeSettings
from pacha.shared_kernel.identifiers import InferenceRunId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from tests.support.bus import arrival
from tests.support.inference import current_detector, request_over_batches
from tests.support.models import ORGANISATION, PRACTITIONER, ModelsWorld
from tests.support.records import signer_for_test

_BOX = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4), category=0, score=0.9
)
_TABLES = (
    (
        "SELECT id, state, period, stop_reason, uses_usual_settings, uses_brighter_copy, batch,"
        " cards, covered_sequences, started_by, record FROM inference_run ORDER BY id"
    ),
    "SELECT * FROM model_use ORDER BY id",
    "SELECT * FROM run_sequence ORDER BY inference_run, sequence",
)


def _finish(world: ModelsWorld, sheet: JobSheet, *media: int) -> None:
    for position in media:
        world.runs.receive(
            Detected(subject=sheet.subject, medium=sheet.media_paths[position], boxes=(_BOX,))
        )
    world.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
    world.runs.deliver()


def _through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read them back from its lines."""
    signer = signer_for_test()
    first = FirstLine(
        format=1,
        organisation=ORGANISATION,
        folder="shared",
        key=signer.key,
        number=1,
        previous=None,
    )
    written = write_record_file(first, [encode_record(r) for r in records], signer)
    lines = written.content.split(b"\n")[1 : 1 + len(records)]
    return [decode_record(line) for line in lines]


def test_a_second_computer_rebuilds_the_runs_of_a_person_from_the_record_file(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path / "author") as author:
        current_detector(author)
        imported = author.import_card([2, 1])
        author.service.start_inference_run(PRACTITIONER, request_over_batches(author, imported))
        (queued,) = [r for r in author.outbox.waiting.made if r.body.get("state") == "Queued"]
        author.service.cancel_inference_run(
            PRACTITIONER, InferenceRunId(uuid.UUID(str(queued.body["id"])))
        )
        sheet = author.worker.submitted[0]
        _finish(author, sheet, *range(len(sheet.media_paths)))
        author.service.recompute_proposals(
            PRACTITIONER,
            imported.sequences[0],
            RecomputeSettings(detection_threshold=0.1, brighter_copy=True),
        )
        records = list(author.outbox.waiting.made)
        read_back = _through_a_record_file(records)
        with ModelsWorld.open(tmp_path / "reader") as reader:
            reader.history.land(*(arrival(r, minute) for minute, r in enumerate(read_back)))
            reader.outbox.bus.catch_up()
            rebuilt = [reader.rows(query) for query in _TABLES]
            kept = [author.rows(query) for query in _TABLES]
            states = reader.rows(
                "SELECT state, uses_usual_settings, uses_brighter_copy FROM inference_run"
            )
    assert read_back == records
    assert rebuilt == kept
    assert sorted(states) == [("Failed", 1, 0), ("Finished", 1, 0), ("Running", 0, 1)]
    (proposal,) = [r for r in records if r.type == "Proposal"]
    assert proposal.body["inference_run"] == sheet.subject
